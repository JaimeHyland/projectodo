"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { normaliseGreetingUrl, type GreetingLinkDraft } from "@/lib/guestbook-links";
import type en from "@/messages/guestbook/en.json";

export default function GreetingLinkModal({ id, draft, messages: m, onSave, onCancel }: {
  id: string; draft: GreetingLinkDraft; messages: typeof en.guestbook.editor;
  onSave: (marker: string, href: string) => void; onCancel: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const markerInput = useRef<HTMLInputElement>(null);
  const urlInput = useRef<HTMLInputElement>(null);
  const [marker, setMarker] = useState(draft.marker);
  const [url, setUrl] = useState(draft.href);
  const [errors, setErrors] = useState({ marker: "", url: "" });

  useEffect(() => {
    const element = dialog.current;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    element?.showModal();
    markerInput.current?.focus();
    return () => { element?.close(); document.body.style.overflow = overflow; };
  }, []);

  function submit() {
    const href = normaliseGreetingUrl(url);
    const next = { marker: marker.trim() ? "" : m.markerRequired, url: !url.trim() ? m.urlRequired : !href ? m.invalidLink : "" };
    setErrors(next);
    if (next.marker) markerInput.current?.focus();
    else if (next.url) urlInput.current?.focus();
    else if (href) onSave(marker, href);
  }

  return createPortal(<dialog ref={dialog} id={id} aria-labelledby={`${id}-title`}
    className="m-auto max-h-[calc(100dvh_-_2rem)] w-[calc(100%_-_2rem)] max-w-lg overflow-y-auto rounded-lg bg-white p-6 text-gray-900 shadow-xl backdrop:bg-black/60"
    onCancel={event => { event.preventDefault(); onCancel(); }}>
    <h2 id={`${id}-title`} className="text-xl font-bold">{draft.editing ? m.editLink : m.link}</h2>
    <form noValidate className="mt-5 space-y-4" onSubmit={event => { event.preventDefault(); event.stopPropagation(); submit(); }}>
      <div>
        <label htmlFor={`${id}-marker`} className="mb-1 block text-sm font-medium">{m.markerText}</label>
        <input ref={markerInput} id={`${id}-marker`} required value={marker} aria-invalid={Boolean(errors.marker)}
          aria-describedby={errors.marker ? `${id}-marker-error` : undefined}
          className="w-full rounded border border-black/25 px-3 py-2 focus:outline-amber-600"
          onChange={event => { setMarker(event.target.value); setErrors(previous => ({ ...previous, marker: "" })); }} />
        {errors.marker && <p id={`${id}-marker-error`} role="alert" className="mt-1 text-sm text-red-700">{errors.marker}</p>}
      </div>
      <div>
        <label htmlFor={`${id}-url`} className="mb-1 block text-sm font-medium">{m.linkUrl}</label>
        <input ref={urlInput} id={`${id}-url`} type="text" inputMode="url" autoCapitalize="none" autoCorrect="off" required
          value={url} placeholder="https://example.com" aria-invalid={Boolean(errors.url)}
          aria-describedby={errors.url ? `${id}-url-error` : undefined}
          className="w-full rounded border border-black/25 px-3 py-2 focus:outline-amber-600"
          onChange={event => { setUrl(event.target.value); setErrors(previous => ({ ...previous, url: "" })); }} />
        {errors.url && <p id={`${id}-url-error`} role="alert" className="mt-1 text-sm text-red-700">{errors.url}</p>}
      </div>
      <div className="flex flex-wrap justify-end gap-2 pt-2">
        <button type="button" className="rounded border border-black/20 px-4 py-2 hover:bg-gray-50 focus-visible:outline-amber-600" onClick={onCancel}>{m.cancel}</button>
        <button type="submit" className="rounded bg-gray-800 px-4 py-2 font-medium text-white hover:bg-gray-700 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-600">
          {draft.editing ? m.saveLink : m.applyLink}
        </button>
      </div>
    </form>
  </dialog>, document.body);
}
