import { NextRequest, NextResponse } from "next/server";
import nodemailer from "nodemailer";

// Nodemailer needs Node's `net`/`tls` modules, so this route must run on the
// Node.js runtime rather than the Edge runtime.
export const runtime = "nodejs";

const FIELDS = ["name", "email", "subject", "message"] as const;
type Field = (typeof FIELDS)[number];

// Mirrors the limits enforced by the existing Django contact form
// (backend/core/contact.py) and the client-side ContactForm.
const MAX_LENGTHS: Record<Field, number> = {
  name: 100,
  email: 254,
  subject: 200,
  message: 5000,
};

const MAX_BODY_BYTES = 40000;

const RATE_LIMIT_WINDOW_MS = 10 * 60 * 1000; // 10 minutes
const RATE_LIMIT_MAX_REQUESTS = 5;

// Best-effort, in-memory, per-IP rate limiting. This Map only lives for as
// long as a single warm serverless instance stays alive: it resets on cold
// starts and is NOT shared across concurrent instances. It is a simple
// deterrent against casual/scripted abuse, not a robust defence - see the
// completion report for details and possible upgrades (e.g. Vercel KV /
// Upstash) if real abuse appears.
const submissionTimestampsByIp = new Map<string, number[]>();

function isRateLimited(ip: string): boolean {
  const now = Date.now();
  const recentTimestamps = (submissionTimestampsByIp.get(ip) ?? []).filter(
    (timestamp) => now - timestamp < RATE_LIMIT_WINDOW_MS
  );
  recentTimestamps.push(now);
  submissionTimestampsByIp.set(ip, recentTimestamps);
  return recentTimestamps.length > RATE_LIMIT_MAX_REQUESTS;
}

function getClientIp(request: NextRequest): string {
  const forwardedFor = request.headers.get("x-forwarded-for");
  if (forwardedFor) {
    return forwardedFor.split(",")[0].trim();
  }
  return request.headers.get("x-real-ip") ?? "unknown";
}

// Deliberately simple: good enough to catch obviously malformed addresses
// and, combined with the control-character check below, to stop header
// injection.
const EMAIL_PATTERN = /^[^\s@<>"\r\n]+@[^\s@<>"\r\n]+\.[^\s@<>"\r\n]+$/;

// Matches the Django form's clean(): any ASCII control character (including
// CR/LF) in name/email/subject is rejected outright rather than stripped, so
// header injection can't hide behind trimming.
function containsControlCharacter(value: string): boolean {
  return /[\x00-\x1f\x7f]/.test(value);
}

function jsonResponse(data: unknown, status = 200) {
  const response = NextResponse.json(data, { status });
  response.headers.set("Cache-Control", "no-store");
  if (status === 429) {
    response.headers.set("Retry-After", "600");
  }
  return response;
}

export async function POST(request: NextRequest) {
  const contentType = request.headers.get("content-type")?.split(";")[0].trim();
  if (contentType !== "application/json") {
    return jsonResponse({ error: "invalid" }, 400);
  }

  const rawBody = await request.text();
  if (rawBody.length > MAX_BODY_BYTES) {
    return jsonResponse({ error: "invalid" }, 400);
  }

  let data: Record<string, unknown>;
  try {
    const parsed = JSON.parse(rawBody);
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
      return jsonResponse({ error: "invalid" }, 400);
    }
    data = parsed as Record<string, unknown>;
  } catch {
    return jsonResponse({ error: "invalid" }, 400);
  }

  // Honeypot: bots that blindly fill every field get a fake success
  // response, and no email is sent (nor is a rate-limit slot consumed).
  // Logged without the field's content, matching the Django view's
  // behaviour, in case a legitimate submission ever trips it.
  if (data.hp_field) {
    console.warn("Contact form: honeypot field was non-empty; skipping email delivery.");
    return jsonResponse({ ok: true });
  }

  if (FIELDS.some((field) => typeof data[field] !== "string")) {
    return jsonResponse({ error: "invalid" }, 400);
  }

  const values = Object.fromEntries(
    FIELDS.map((field) => [field, (data[field] as string).trim()])
  ) as Record<Field, string>;

  const invalidFields = FIELDS.filter((field) => {
    const value = values[field];
    if (!value || value.length > MAX_LENGTHS[field]) return true;
    if (field !== "message" && containsControlCharacter(value)) return true;
    if (field === "email" && !EMAIL_PATTERN.test(value)) return true;
    return false;
  });

  if (invalidFields.length > 0) {
    return jsonResponse({ error: "invalid", fields: invalidFields }, 400);
  }

  const ip = getClientIp(request);
  if (isRateLimited(ip)) {
    return jsonResponse({ error: "rate_limited" }, 429);
  }

  const smtpHost = process.env.CONTACT_SMTP_HOST;
  const smtpPort = process.env.CONTACT_SMTP_PORT;
  const smtpUser = process.env.CONTACT_SMTP_USER;
  const smtpPassword = process.env.CONTACT_SMTP_PASSWORD;
  const recipient = process.env.CONTACT_RECIPIENT_EMAIL || "info@projectodo.de";
  const fromName = process.env.CONTACT_FROM_NAME || "Projectodo";

  if (!smtpHost || !smtpPort || !smtpUser || !smtpPassword) {
    // Never leak configuration/internal details to the visitor.
    console.error("Contact form: missing one or more CONTACT_SMTP_* environment variables.");
    return jsonResponse({ error: "unavailable" }, 503);
  }

  const port = Number(smtpPort);
  // Default to a secure (SSL/TLS) connection; allow an explicit override for
  // STARTTLS-style setups (e.g. port 587).
  const secure = process.env.CONTACT_SMTP_SECURE !== "false";

  const transporter = nodemailer.createTransport({
    host: smtpHost,
    port,
    secure,
    auth: {
      user: smtpUser,
      pass: smtpPassword,
    },
  });

  try {
    await transporter.sendMail({
      // The authenticated mailbox is always the sender; most SMTP providers
      // (including STRATO) require this for anti-spoofing reasons.
      from: { name: fromName, address: smtpUser },
      to: recipient,
      replyTo: { name: values.name, address: values.email },
      subject: `[Projectodo contact] ${values.subject}`,
      text: `Name: ${values.name}\nEmail: ${values.email}\n\n${values.message}`,
    });
  } catch (error) {
    console.error("Contact form: failed to send email via SMTP.", error);
    return jsonResponse({ error: "unavailable" }, 503);
  }

  return jsonResponse({ ok: true });
}
