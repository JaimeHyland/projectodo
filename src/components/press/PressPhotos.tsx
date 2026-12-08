"use client";

import { useState } from "react";
import { csrfHeaders, csrfJsonHeaders } from "@/lib/csrf";
import { pressRequest, type PressPhoto, type PressRelease } from "@/lib/press";
import { pressMessages } from "@/lib/press-messages";
import { pressButton, pressError, pressInput } from "./Press";

export default function PressPhotos({ release, locale, onChange }: { release: PressRelease; locale: string; onChange: (release: PressRelease) => void }) {
  const m = pressMessages(locale);
  const [label, setLabel] = useState("");
  const [url, setUrl] = useState("");
  const [replacing, setReplacing] = useState<PressPhoto | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function mutate(file?: File, remove?: PressPhoto) {
    setBusy(true); setError("");
    try {
      const target = remove ?? replacing;
      const endpoint = `/api/press/admin/${release.id}/photos/${target ? `${target.id}/` : ""}`;
      if (remove) await pressRequest(endpoint, { method: "DELETE", headers: csrfHeaders() });
      else if (file) {
        const form = new FormData(); form.set("image", file); form.set("label", label);
        await pressRequest(endpoint, { method: "POST", headers: csrfHeaders(), body: form });
      } else {
        await pressRequest(endpoint, { method: "POST", headers: csrfJsonHeaders(), body: JSON.stringify({ label, external_url: url }) });
      }
      onChange(await pressRequest<PressRelease>(`/api/press/${release.id}/`));
      setReplacing(null); setLabel(""); setUrl("");
    } catch (error) { setError(pressError(error, m)); }
    finally { setBusy(false); }
  }
  return <section className="space-y-3 rounded-lg border border-black/15 p-3"><h3 className="font-bold">{m.photos}</h3>
    <p className="text-sm">{m.photoHelp}</p><p className="text-sm">{m.externalHelp}</p>
    <ul className="space-y-2">{release.photographs.map(photo => <li key={photo.id} className="flex flex-wrap items-center gap-3">
      <a className="underline" href={photo.view_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{photo.label || photo.original_name || m.photoOriginal}</a>
      <button type="button" className={pressButton} disabled={busy} onClick={() => { setReplacing(photo); setLabel(photo.label); setUrl(photo.external_url); }}>{m.replace}</button>
      <button type="button" className={pressButton} disabled={busy} onClick={() => void mutate(undefined, photo)}>{m.remove}</button>
    </li>)}</ul>
    <fieldset disabled={busy} className="space-y-3">
      {replacing && <p>{m.replace}: {replacing.label || replacing.original_name} <button type="button" className={pressButton} onClick={() => { setReplacing(null); setLabel(""); setUrl(""); }}>{m.cancel}</button></p>}
      <label className="block">{m.photoLabel}<input className={pressInput} maxLength={250} value={label} onChange={event => setLabel(event.target.value)} /></label>
      <label className="block">{m.upload}<input className={`${pressInput} block`} type="file" accept="image/jpeg,image/png,image/webp" onChange={event => {
        const file = event.target.files?.[0]; event.target.value = ""; if (file) void mutate(file);
      }} /></label>
      <label className="block">{m.externalUrl}<input className={pressInput} type="url" maxLength={2000} value={url} onChange={event => setUrl(event.target.value)} /></label>
      <button type="button" className={pressButton} disabled={!url} onClick={() => void mutate()}>{replacing ? m.replace : m.addExternal}</button>
    </fieldset>
    {error && <p role="alert" className="text-red-800">{error}</p>}
  </section>;
}
