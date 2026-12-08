"use client";

import { useState } from "react";
import { csrfJsonHeaders } from "@/lib/csrf";
import { berlinInput, newRelease, pressRequest, releasePayload, type PressLocale, type PressPayload, type PressRelease } from "@/lib/press";
import { pressMessages } from "@/lib/press-messages";
import PressArticle from "./PressArticle";
import PressEditor from "./PressEditor";
import PressPhotos from "./PressPhotos";
import PressLanguageLinks from "./PressLanguageLinks";
import { pressButton, pressError, pressInput } from "./Press";

export default function PressForm({ initial, locale, onSaved, onCancel }: {
  initial?: PressRelease; locale: PressLocale; onSaved: (release: PressRelease) => void; onCancel: () => void;
}) {
  const m = pressMessages(locale);
  const [value, setValue] = useState<PressPayload>(initial ? releasePayload(initial) : newRelease(locale));
  const [saved, setSaved] = useState(initial);
  const [preview, setPreview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const update = <K extends keyof PressPayload>(field: K, next: PressPayload[K]) => { setValue(current => ({ ...current, [field]: next })); setNotice(""); };
  const textFields = [["headline", 500], ["subheadline", 2000], ["dateline", 250], ["category", 150]] as const;
  async function submit(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const payload = { ...releasePayload(value), release_group: value.release_group || crypto.randomUUID() };
      const result = await pressRequest<PressRelease>(saved ? `/api/press/admin/${saved.id}/` : "/api/press/admin/", {
        method: saved ? "PATCH" : "POST", headers: csrfJsonHeaders(), body: JSON.stringify(payload),
      });
      setSaved(result); setValue(releasePayload(result)); setNotice(m.saved); onSaved(result);
    } catch (error) { setError(pressError(error, m)); }
    finally { setBusy(false); }
  }
  return <section className="space-y-4 rounded-lg border border-black/15 bg-[#eeeaf3] p-4">
    <h3 className="text-lg font-bold">{initial ? m.edit : m.newRelease}</h3>
    <form onSubmit={submit} className="space-y-4">
      <fieldset disabled={busy} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-2">
          <label>{m.documentLanguage}<select className={pressInput} value={value.locale} disabled={saved?.boilerplate_frozen} onChange={event => update("locale", event.target.value as PressLocale)}>
            {["en", "de", "es"].map(language => <option value={language} key={language}>{language.toUpperCase()}</option>)}
          </select></label>
        </div>
        <PressLanguageLinks locale={locale} releaseId={saved?.id} group={value.release_group} onChange={group => update("release_group", group)} />
        {textFields.map(([field, maximum]) => <label key={field} className="block">{m[field]}<input className={pressInput} maxLength={maximum} required={field === "headline"} value={value[field]} onChange={event => update(field, event.target.value)} /></label>)}
        <div className="grid gap-3 sm:grid-cols-2">
          <label>{m.issue_date}<input className={pressInput} required type="date" value={value.issue_date} onChange={event => update("issue_date", event.target.value)} /></label>
          <label>{m.embargo_at}<input className={pressInput} required type="datetime-local" step="1" value={berlinInput(value.embargo_at)} onChange={event => update("embargo_at", event.target.value)} /></label>
        </div><p className="text-sm">{m.embargoHelp}</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <label>{m.available_from}<input className={pressInput} type="date" max={value.available_until || undefined} value={value.available_from || ""} onChange={event => update("available_from", event.target.value || null)} /></label>
          <label>{m.available_until}<input className={pressInput} type="date" min={value.available_from || undefined} value={value.available_until || ""} onChange={event => update("available_until", event.target.value || null)} /></label>
        </div><p className="text-sm">{m.periodHelp}</p>
        <label className="flex items-center gap-2"><input type="checkbox" checked={value.published} onChange={event => update("published", event.target.checked)} />{m.published}</label>
        <div><p className="mb-1 font-semibold">{m.body}</p><PressEditor id={`press-body-${saved?.id ?? "new"}`} value={value.body} onChange={html => update("body", html)} disabled={busy} locale={locale} /></div>
        <label className="block">{m.contact}<textarea className={pressInput} rows={4} maxLength={10000} value={value.contact} onChange={event => update("contact", event.target.value)} /></label>
        <details className="text-sm text-[#68645e]">
          <summary className="cursor-pointer">{m.releaseOptions}</summary>
          <label className="mt-2 flex items-center gap-2"><input type="checkbox" checked={value.include_boilerplate} onChange={event => update("include_boilerplate", event.target.checked)} />{m.include_boilerplate}</label>
          <p className="mt-2">{m.snapshotHelp}</p>
        </details>
      </fieldset>
      <div className="flex flex-wrap gap-3"><button className={pressButton} disabled={busy}>{m.save}</button>
        <button type="button" className={pressButton} disabled={busy} onClick={onCancel}>{m.cancel}</button></div>
      {error && <p role="alert" className="text-red-800">{error}</p>}{notice && <p role="status">{notice}</p>}
    </form>
    <p className="text-sm">{m.previewHelp} {m.savedOnly}</p>
    {saved && <><button type="button" className={pressButton} onClick={() => setPreview(!preview)} aria-expanded={preview}>{m.preview}</button>
      {preview && <PressArticle key={`${saved.id}:${saved.server_now}`} release={saved} locale={locale} />}
      <PressPhotos release={saved} locale={locale} onChange={setSaved} /></>}
    {!saved && <p className="text-sm">{m.photoHelp}</p>}
  </section>;
}
