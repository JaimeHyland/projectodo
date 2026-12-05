"use client";

import Link from "next/link";
import { useRef, useState, type FormEvent } from "react";
import { apiUrl } from "@/lib/api";
import { csrfJsonHeaders } from "@/lib/csrf";
import type en from "@/messages/contact/en.json";

type Field = "name" | "email" | "subject" | "message";
const fields: Field[] = ["name", "email", "subject", "message"];
const limits = { name: 100, email: 254, subject: 200, message: 5000 };

// TEMPORARY diagnostics: remove after investigation. Never log form values/tokens.
function trace(stage: string, details: Record<string, unknown> = {}) {
  if (process.env.NODE_ENV === "development") console.info("[contact-debug]", stage, details);
}

export default function ContactForm({ messages: m, locale }: { messages: typeof en.form; locale: string }) {
  const [pending, setPending] = useState(false);
  const busy = useRef(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    trace("submit_handler_invoked", { alreadySubmitting: busy.current });
    if (busy.current) return;
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    trace("request_constructed", { hpPresent: "hp_field" in data, hpNonempty: Boolean(data.hp_field) });
    const invalid: Partial<Record<Field, string>> = {};
    for (const field of fields) {
      const value = String(data[field] ?? "");
      if (!value.trim() || value.length > limits[field] ||
          (field !== "message" && /[\x00-\x1f\x7f]/.test(value))) invalid[field] = m.invalidField;
    }
    setErrors(invalid);
    setError("");
    if (Object.keys(invalid).length) {
      trace("frontend_validation_rejected", { fields: Object.keys(invalid) });
      form.querySelector<HTMLElement>(`#contact-${Object.keys(invalid)[0]}`)?.focus();
      return;
    }
    busy.current = true;
    setPending(true);
    try {
      // Reuse the site's same-origin proxy and existing CSRF cookie workflow.
      trace("csrf_request_sent");
      const csrf = await fetch(apiUrl("auth/csrf"), {
        credentials: "include", cache: "no-store", signal: AbortSignal.timeout(10000),
      });
      trace("csrf_response_received", { status: csrf.status });
      if (!csrf.ok) throw new Error();
      trace("contact_request_sent", { csrfHeaderPresent: Boolean((csrfJsonHeaders() as Record<string, string>)["X-CSRFToken"]) });
      const result = await fetch(apiUrl("contact"), {
        method: "POST", credentials: "include", headers: csrfJsonHeaders(),
        body: JSON.stringify(data), signal: AbortSignal.timeout(45000),
      });
      const body = await result.json().catch(() => null);
      // Log the response contract only. Never echo unexpected HTML or arbitrary JSON.
      trace("contact_response_received", { status: result.status, body: body && {
        ok: body.ok === true,
        error: ["invalid", "rate_limited", "unavailable"].includes(body.error) ? body.error : undefined,
        fields: Array.isArray(body.fields) ? fields.filter(field => body.fields.includes(field)) : undefined,
      } });
      if (result.ok && body?.ok === true) {
        trace("success_displayed_smtp_or_honeypot");
        setSent(true);
      } else {
        if (result.status === 400 && Array.isArray(body?.fields)) {
          const serverErrors: Partial<Record<Field, string>> = {};
          for (const field of fields) if (body.fields.includes(field)) serverErrors[field] = m.invalidField;
          setErrors(serverErrors);
        }
        setError(result.status === 429 ? m.rateLimited : m.error);
        trace("error_displayed", { rateLimited: result.status === 429 });
      }
    } catch {
      trace("request_failed_error_displayed");
      setError(m.error);
    } finally {
      busy.current = false;
      setPending(false);
    }
  }

  return (
    <div>
      <div role="status" aria-live="polite" aria-atomic="true">
        {sent && <p className="rounded-lg border border-green-700/20 bg-green-50 p-4 text-green-900">{m.success}</p>}
        {pending && <span className="sr-only">{m.submitting}</span>}
      </div>
      {!sent && <form onSubmit={submit} aria-busy={pending} className="space-y-4">
        {fields.map(field => {
          const shared = {
            id: `contact-${field}`, name: field, required: true, maxLength: limits[field],
            "aria-invalid": Boolean(errors[field]),
            "aria-describedby": errors[field] ? `contact-${field}-error` : undefined,
            className: "mt-1 w-full rounded-lg border border-black/25 bg-white px-3 py-2 focus:outline-none focus:ring-2 focus:ring-amber-600",
            onInvalid: () => {
              trace("browser_validation_rejected", { field });
              setErrors(previous => ({ ...previous, [field]: m.invalidField }));
            },
            onChange: () => setErrors(previous => ({ ...previous, [field]: undefined })),
          };
          return <div key={field}>
            <label htmlFor={shared.id} className="block font-medium">{m[field]}</label>
            {field === "message" ? <textarea {...shared} rows={6} /> :
              <input {...shared} type={field === "email" ? "email" : "text"}
                autoComplete={field === "name" ? "name" : field === "email" ? "email" : "off"} />}
            {errors[field] && <p id={`contact-${field}-error`} className="mt-1 text-sm text-red-800">{errors[field]}</p>}
          </div>;
        })}
        <div style={{ display: "none" }} aria-hidden="true">
          <input name="hp_field" type="text" tabIndex={-1} autoComplete="off" data-lpignore="true" data-1p-ignore="true"
            onInput={event => trace("honeypot_input_event", { nonempty: Boolean(event.currentTarget.value), trustedEvent: event.nativeEvent.isTrusted })} />
        </div>
        <p className="text-sm text-[#68645e]">{m.privacy} {" "}
          <Link href={`/${locale}/privacy/`} className="underline underline-offset-4">{m.privacyLink}</Link>
        </p>
        <div role="alert" aria-atomic="true">{error && <p className="text-red-800">{error}</p>}</div>
        <button type="submit" disabled={pending}
          className="rounded-lg bg-[#c79a45] px-5 py-2.5 font-semibold text-[#22211f] hover:bg-[#b98a35] disabled:cursor-wait disabled:opacity-60">
          {pending ? m.submitting : m.send}
        </button>
      </form>}
    </div>
  );
}
