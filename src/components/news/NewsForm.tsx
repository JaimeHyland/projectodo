"use client";

import { useId, useState } from "react";
import { apiUrl } from "@/lib/api";
import { csrfHeaders } from "@/lib/csrf";
import { NewsApiError, newsRequest } from "@/lib/news";
import { NEWS_LANGUAGES, constrainNewsPin, newsText, type ManagedNews, type NewsImage, type NewsLanguage,
  type NewsPayload, type NewsPin, type NewsText } from "@/lib/news";
import type en from "@/messages/news/en.json";
import type guestbook from "@/messages/guestbook/en.json";
import NewsBodyEditor from "./NewsBodyEditor";
import { newsButton, newsInput } from "./NewsPagination";

export default function NewsForm({ article, locale, messages: m, editorMessages, busy, onSave, onCancel }: {
  article: ManagedNews | null; locale: string; messages: typeof en.news; editorMessages: typeof guestbook.guestbook;
  busy: boolean; onSave: (values: NewsPayload) => Promise<void>; onCancel: () => void;
}) {
  const id = useId();
  const [language, setLanguage] = useState<NewsLanguage>(locale as NewsLanguage);
  const [headlines, setHeadlines] = useState<NewsText>(article?.headline_translations ?? {});
  const [subheadlines, setSubheadlines] = useState<NewsText>(article?.subheadline_translations ?? {});
  const [bodies, setBodies] = useState<NewsText>(article?.body_translations ?? {});
  const [images, setImages] = useState<NewsImage[]>(article?.images ?? []);
  const [published, setPublished] = useState(article?.published ?? false);
  const [from, setFrom] = useState(article?.available_from ?? "");
  const [until, setUntil] = useState(article?.available_until ?? "");
  const [pin, setPin] = useState<NewsPin>({ enabled: Boolean(article?.pin_slot), slot: article?.pin_slot ?? null,
    starts_on: article?.pin_starts_on ?? "", ends_on: article?.pin_ends_on ?? "" });
  const [invalid, setInvalid] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const validPublication = !from || !until || from <= until;
  function updateImage(index: number, patch: Partial<NewsImage>) {
    setImages(values => values.map((image, number) => index === number ? { ...image, ...patch } : image));
  }
  async function uploadImage(index: number, file: File) {
    setUploadError(null);
    if (file.size > 5 * 1024 * 1024) { setUploadError(m.errors.image_size); return; }
    setUploading(true);
    try {
      const body = new FormData(); body.set("image", file);
      const result = await newsRequest<{ url: string }>(apiUrl("news/admin/image"), {
        method: "POST", headers: csrfHeaders(), body,
      });
      updateImage(index, { url: result.url });
    } catch (error) {
      setUploadError(error instanceof NewsApiError && Object.hasOwn(m.errors, error.code)
        ? m.errors[error.code as keyof typeof m.errors] : m.errors.image_storage);
    } finally { setUploading(false); }
  }
  function publication(start: string, end: string) {
    setFrom(start); setUntil(end);
    setPin(value => constrainNewsPin(start, end, value));
  }
  return <form className="space-y-5 rounded-xl border border-black/15 bg-[#f5f2eb] p-4" onSubmit={event => {
    event.preventDefault();
    if (busy || uploading) return;
    if (!Object.keys(newsText(headlines)).length) { setInvalid(true); return; }
    const dates = constrainNewsPin(from, until, pin);
    void onSave({ headline_translations: newsText(headlines), subheadline_translations: newsText(subheadlines),
      body_translations: newsText(bodies), images: images.map(({ url, alt_translations, position, alignment, collapsed }) => ({
        url, alt_translations: newsText(alt_translations), position, alignment, collapsed,
      })), published, available_from: from || null, available_until: until || null,
      pin: { enabled: published && pin.enabled, slot: pin.slot, starts_on: dates.starts_on || null, ends_on: dates.ends_on || null },
    });
  }}>
    <h3 className="text-lg font-semibold">{article ? m.edit : m.create}</h3>
    {uploading && <p role="status">{m.uploading}</p>}
    {uploadError && <p role="alert" className="text-red-700">{uploadError}</p>}
    <fieldset disabled={busy || uploading} className="min-w-0 space-y-5">
      <label className="block space-y-1">{m.language}<select className={newsInput} value={language} onChange={event => setLanguage(event.target.value as NewsLanguage)}>
        {NEWS_LANGUAGES.map(value => <option key={value} value={value}>{m.languages[value]}</option>)}
      </select></label>
      <p className="text-sm text-[#68645e]">{m.languageHelp}</p>
      {invalid && <p role="alert" className="text-red-700">{m.headlineRequired}</p>}
      <label className="block space-y-1">{m.headline}<input type="text" lang={language} className={newsInput} maxLength={500}
        value={headlines[language] ?? ""} onChange={event => { setHeadlines(values => ({ ...values, [language]: event.target.value })); setInvalid(false); }} /></label>
      <label className="block space-y-1">{m.subheadline}<textarea lang={language} className={newsInput} rows={3} maxLength={2000}
        value={subheadlines[language] ?? ""} onChange={event => setSubheadlines(values => ({ ...values, [language]: event.target.value }))} /></label>
      <div className="space-y-2"><label htmlFor={`${id}-body-${language}`} className="block font-semibold">{m.body} ({m.languages[language]})</label>
        <NewsBodyEditor key={language} id={`${id}-body-${language}`} value={bodies[language] ?? ""} disabled={busy || uploading}
          locale={locale} messages={editorMessages} newsMessages={m}
          onChange={value => setBodies(values => ({ ...values, [language]: value }))} />
      </div>
      <fieldset className="min-w-0 space-y-3 rounded-lg border border-black/15 p-3">
        <legend className="px-1 font-semibold">{m.images}</legend><p className="text-xs">{m.imagesHelp}</p>
        <label className="flex items-center gap-2 text-sm"><input type="radio" name={`${id}-collapsed`} checked={!images.some(image => image.collapsed)}
          onChange={() => setImages(values => values.map(image => ({ ...image, collapsed: false })))} />{m.noCollapsedImage}</label>
        {images.map((image, index) => <fieldset key={index} className="min-w-0 space-y-3 rounded border border-black/10 bg-white p-3">
          <legend className="px-1">{m.image} {index + 1}</legend>
          <label className="block space-y-1 text-sm">{m.imageUrl}<input type="url" required className={newsInput} value={image.url}
            onChange={event => updateImage(index, { url: event.target.value })} /></label>
          <label className="block space-y-1 text-sm">{m.uploadImage}<input type="file" accept="image/jpeg,image/png,image/webp"
            className={newsInput} onChange={event => {
              const file = event.currentTarget.files?.[0]; event.currentTarget.value = "";
              if (file) void uploadImage(index, file);
            }} /></label>
          <label className="block space-y-1 text-sm">{m.alt} ({m.languages[language]})<input type="text" lang={language} className={newsInput} maxLength={1000}
            value={image.alt_translations[language] ?? ""} onChange={event => updateImage(index, { alt_translations: { ...image.alt_translations, [language]: event.target.value } })} /></label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-sm">{m.position}<select className={newsInput} value={image.position}
              onChange={event => updateImage(index, { position: event.target.value as NewsImage["position"] })}>
              {(["top", "middle", "bottom"] as const).map(position => <option key={position} value={position}>{m.positions[position]}</option>)}
            </select></label>
            <label className="space-y-1 text-sm">{m.alignment}<select className={newsInput} value={image.alignment}
              onChange={event => updateImage(index, { alignment: event.target.value as NewsImage["alignment"] })}>
              <option value="left">{m.left}</option><option value="right">{m.right}</option>
            </select></label>
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="radio" name={`${id}-collapsed`} checked={image.collapsed}
            onChange={() => setImages(values => values.map((value, number) => ({ ...value, collapsed: number === index })))} />{m.collapsedImage}</label>
          <button type="button" className={newsButton} onClick={() => setImages(values => values.filter((_, number) => number !== index))}>{m.removeImage}</button>
        </fieldset>)}
        <button type="button" className={newsButton} disabled={images.length >= 3} onClick={() => setImages(values => [...values, {
          url: "", alt_translations: {}, position: "top", alignment: "left", collapsed: false,
        }])}>{m.addImage}</button>
      </fieldset>
      <fieldset className="space-y-3 rounded-lg border border-black/15 p-3">
        <legend className="px-1 font-semibold">{m.publication}</legend>
        <label className="flex items-center gap-2"><input type="checkbox" checked={published} onChange={event => {
          setPublished(event.target.checked); if (!event.target.checked) setPin(value => ({ ...value, enabled: false }));
        }} />{m.published}</label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-sm">{m.publicationFrom}<input type="date" className={newsInput} value={from} onChange={event => publication(event.target.value, until)} /></label>
          <label className="space-y-1 text-sm">{m.publicationUntil}<input type="date" className={newsInput} value={until} onChange={event => publication(from, event.target.value)} /></label>
        </div>
        <p className="text-xs text-[#68645e]">{m.publicationHelp}</p>
        {!validPublication && <p role="alert" className="text-red-700">{m.errors.invalid_period}</p>}
      </fieldset>
      <fieldset disabled={!published || !validPublication} className="space-y-3 rounded-lg border border-black/15 p-3 disabled:opacity-60">
        <legend className="px-1 font-semibold">{m.pinning}</legend>
        <label className="flex items-center gap-2"><input type="checkbox" checked={pin.enabled} onChange={event =>
          setPin(value => constrainNewsPin(from, until, { ...value, enabled: event.target.checked }))} />{m.pinEnabled}</label>
        <p className="text-xs text-[#68645e]">{m.pinHelp}</p>
        {pin.enabled && <div className="grid gap-3 sm:grid-cols-3">
          <label className="space-y-1 text-sm">{m.slot}<select className={newsInput} value={pin.slot ?? ""}
            onChange={event => setPin(value => ({ ...value, slot: event.target.value ? Number(event.target.value) : null }))}>
            <option value="">{m.automatic}</option>{[1, 2, 3].map(number => <option key={number} value={number}>{number}</option>)}
          </select></label>
          <label className="space-y-1 text-sm">{m.pinFrom}<input type="date" className={newsInput} value={pin.starts_on}
            min={from || undefined} max={until || undefined} required={Boolean(from)} onChange={event =>
              setPin(value => constrainNewsPin(from, until, { ...value, starts_on: event.target.value }))} /></label>
          <label className="space-y-1 text-sm">{m.pinUntil}<input type="date" className={newsInput} value={pin.ends_on}
            min={from || undefined} max={until || undefined} required={Boolean(until)} onChange={event =>
              setPin(value => constrainNewsPin(from, until, { ...value, ends_on: event.target.value }))} /></label>
        </div>}
        <p className="text-xs text-[#68645e]">{m.slotHelp}</p>
      </fieldset>
      <div className="flex flex-wrap gap-2"><button type="submit" className={newsButton} disabled={!validPublication}>{m.save}</button>
        <button type="button" className={newsButton} onClick={onCancel}>{m.cancel}</button></div>
      <p className="text-xs text-[#68645e]">{m.previewHelp}</p>
    </fieldset>
  </form>;
}
