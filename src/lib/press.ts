export type PressLocale = "en" | "de" | "es";
export type PressPhoto = { id: string; label: string; external_url: string; view_url: string; download_url: string; original_name: string };
export type PressPayload = {
  locale: PressLocale; release_group: string; headline: string; subheadline: string; issue_date: string;
  dateline: string; category: string; embargo_at: string; available_from: string | null; available_until: string | null;
  published: boolean; body: string; contact: string; include_boilerplate: boolean;
};
export type PressRelease = PressPayload & {
  id: string; boilerplate: string; boilerplate_frozen: boolean; photographs: PressPhoto[];
  embargo_active: boolean; server_now: string; pdf_url: string; equivalents: { id: string; locale: PressLocale }[];
};
export type PressPage = { releases: PressRelease[]; page: number; pages: number; count: number; categories: string[] };

export function pressListUrl(locale: string, page: number, query = "", category = "") {
  return `/api/press/?${new URLSearchParams({ locale, page: String(page), q: query, category })}`;
}

export function embargoRemaining(release: Pick<PressRelease, "embargo_at" | "server_now">, elapsed = 0) {
  return Math.max(0, Date.parse(release.embargo_at) - Date.parse(release.server_now) - elapsed);
}

export function berlinInput(timestamp: string) {
  // API timestamps already carry Berlin's UTC offset, including a repeated DST hour.
  return timestamp.slice(0, 19);
}

export function embargoText(timestamp: string, locale: string) {
  return new Intl.DateTimeFormat(locale, { dateStyle: "full", timeStyle: "long", timeZone: "Europe/Berlin" })
    .format(new Date(timestamp));
}

export function berlinToday(now = new Date()) {
  const parts = new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit", timeZone: "Europe/Berlin" }).formatToParts(now);
  return ["year", "month", "day"].map(type => parts.find(part => part.type === type)?.value).join("-");
}

export function newRelease(locale: PressLocale): PressPayload {
  return { locale, release_group: "", headline: "", subheadline: "", issue_date: berlinToday(), dateline: "", category: "",
    embargo_at: "", available_from: null, available_until: null, published: false, body: "", contact: "", include_boilerplate: true };
}

export function releasePayload(value: PressPayload): PressPayload {
  // Never send read-only server fields or accept a client-controlled boilerplate snapshot.
  return { locale: value.locale, release_group: value.release_group, headline: value.headline, subheadline: value.subheadline,
    issue_date: value.issue_date, dateline: value.dateline, category: value.category, embargo_at: value.embargo_at,
    available_from: value.available_from || null, available_until: value.available_until || null,
    published: value.published, body: value.body, contact: value.contact, include_boilerplate: value.include_boilerplate };
}

export class PressApiError extends Error {
  constructor(public code: string) { super(code); }
}

export async function pressRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { ...init, credentials: "include", cache: "no-store" });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new PressApiError(data?.error ?? "load");
  return data as T;
}
