export const VIDEO_LANGUAGES = ["de", "en", "es"] as const;
export type VideoLanguage = typeof VIDEO_LANGUAGES[number];
export type VideoTranslations = Partial<Record<VideoLanguage, string>>;
export type VideoRule = {
  id?: number; user_id: number | null; group_id: number | null;
  starts_on: string | null; ends_on: string | null;
};
export type Video = {
  id: string; youtube_id: string; title_translations: VideoTranslations;
  description_translations: VideoTranslations; languages: VideoLanguage[];
  published_at: string | null; is_pinned: boolean;
};
export type ManagedVideo = Video & {
  published: boolean; available_from: string | null; available_until: string | null;
  created_at: string; updated_at: string; created_by: number;
  visibility_rules: VideoRule[]; pin_slot: number | null; pin_expires_on: string | null;
};
export type VideoPage<T extends Video = Video> = { videos: T[]; page: number; pages: number; count: number };
export type VideoAudience = { users: { id: number; username: string }[]; groups: { id: number; name: string }[] };
export type VideoPayload = {
  youtube_id: string; title_translations: VideoTranslations; description_translations: VideoTranslations;
  published: boolean; available_from: string | null; available_until: string | null; visibility_rules: VideoRule[];
};
export type VideoRuleDraft = { key: string; kind: "user" | "group"; target: string; starts_on: string; ends_on: string };

export function videoPayload(values: {
  youtube: string; titles: VideoTranslations; descriptions: VideoTranslations;
  published: boolean; from: string; until: string; rules: VideoRuleDraft[];
}): VideoPayload {
  return {
    youtube_id: values.youtube, title_translations: suppliedVideoText(values.titles),
    description_translations: suppliedVideoText(values.descriptions), published: values.published,
    available_from: values.from || null, available_until: values.until || null,
    visibility_rules: values.rules.map(rule => ({ user_id: rule.kind === "user" ? Number(rule.target) : null,
      group_id: rule.kind === "group" ? Number(rule.target) : null,
      starts_on: rule.starts_on || null, ends_on: rule.ends_on || null })),
  };
}

export function suppliedVideoText(values: VideoTranslations): VideoTranslations {
  return Object.fromEntries(VIDEO_LANGUAGES.filter(language => values[language]?.trim())
    .map(language => [language, values[language]]));
}

export function videoEmbedUrl(id: string) {
  return `https://www.youtube-nocookie.com/embed/${encodeURIComponent(id)}?autoplay=0`;
}

export function videoWatchUrl(id: string) {
  return `https://www.youtube.com/watch?v=${encodeURIComponent(id)}`;
}

export class VideoApiError extends Error {
  constructor(public code: string) { super(code); }
}

export async function videoRequest<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, { ...init, credentials: "include", cache: "no-store" });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new VideoApiError(data?.error ?? (response.status === 403 ? "forbidden" : "load"));
  if (!data) throw new VideoApiError("load");
  return data as T;
}
