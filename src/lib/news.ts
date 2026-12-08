export const NEWS_LANGUAGES = ["de", "en", "es"] as const;
export type NewsLanguage = typeof NEWS_LANGUAGES[number];
export type NewsText = Partial<Record<NewsLanguage, string>>;
export type NewsImage = {
  id?: number; url: string; alt_translations: NewsText; position: "top" | "middle" | "bottom";
  alignment: "left" | "right"; collapsed: boolean;
};
export type NewsArticle = {
  id: string; headline_translations: NewsText; subheadline_translations: NewsText; body_translations: NewsText;
  body_sections: Partial<Record<NewsLanguage, [string, string]>>; images: NewsImage[];
  created_at: string; published_at: string | null; is_pinned: boolean;
};
export type ManagedNews = NewsArticle & {
  published: boolean; available_from: string | null; available_until: string | null;
  pin_slot: number | null; pin_starts_on: string | null; pin_ends_on: string | null;
};
export type NewsPin = { enabled: boolean; slot: number | null; starts_on: string; ends_on: string };
export type NewsPayload = {
  headline_translations: NewsText; subheadline_translations: NewsText; body_translations: NewsText;
  images: NewsImage[]; published: boolean; available_from: string | null; available_until: string | null;
  pin: { enabled: boolean; slot: number | null; starts_on: string | null; ends_on: string | null };
};
export type NewsPage<T extends NewsArticle = NewsArticle> = {
  articles: T[]; page: number; pages: number; count: number; unpublished_count?: number;
};

export function newsExpansion(state: { teaser: boolean; article: boolean }, action: "teaser" | "article") {
  return { ...state, [action]: !state[action] };
}

export function newsTeaser(subheadline: string) {
  const text = Array.from(subheadline.replace(/\s+/g, " ").trim());
  return text.length > 140 ? `${text.slice(0, 140).join("")}…` : text.join("");
}

export function newsText(values: NewsText): NewsText {
  return Object.fromEntries(NEWS_LANGUAGES.filter(language => values[language]?.trim())
    .map(language => [language, values[language]]));
}

// Used on each date edit, as well as when publication boundaries change.
export function constrainNewsPin(start: string, end: string, pin: NewsPin): NewsPin {
  const bound = (value: string, lower: string, upper: string) => {
    if (lower && (!value || value < lower)) return lower;
    if (upper && value && value > upper) return upper;
    return value;
  };
  let from = bound(pin.starts_on, start, end);
  let until = pin.ends_on;
  if (end && (!until || until > end)) until = end;
  if (start && until && until < start) until = start;
  if (from && until && from > until) from = until;
  return { ...pin, starts_on: from, ends_on: until };
}

export class NewsApiError extends Error {
  constructor(public code: string) { super(code); }
}

export async function newsRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { ...init, credentials: "include", cache: "no-store" });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) throw new NewsApiError(data?.error ?? (response.status === 403 ? "forbidden" : "load"));
  return data as T;
}
