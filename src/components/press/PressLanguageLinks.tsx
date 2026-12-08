"use client";

import { useState } from "react";
import { pressListUrl, type PressPage } from "@/lib/press";
import { pressMessages } from "@/lib/press-messages";
import { PressPagination, pressButton, pressError, pressInput } from "./Press";
import usePress from "./usePress";

export default function PressLanguageLinks({ locale, releaseId, group, onChange }: {
  locale: string; releaseId?: string; group: string; onChange: (group: string) => void;
}) {
  const m = pressMessages(locale);
  const [open, setOpen] = useState(false);
  const [selection, setSelection] = useState("");
  return <section className="space-y-2 text-sm">
    <button type="button" className="text-[#68645e] underline" aria-expanded={open} onClick={() => setOpen(!open)}>{m.release_group}</button>
    {open && <><p>{m.groupHelp}</p>{selection && <p role="status">{selection}</p>}
      <button type="button" className={pressButton} onClick={() => { onChange(crypto.randomUUID()); setSelection(m.separateRelease); }}>{m.separateRelease}</button>
      <ReleasePicker locale={locale} releaseId={releaseId} group={group} onChoose={(next, headline) => { onChange(next); setSelection(headline); }} />
    </>}
  </section>;
}

function ReleasePicker({ locale, releaseId, group, onChoose }: {
  locale: string; releaseId?: string; group: string; onChoose: (group: string, headline: string) => void;
}) {
  const m = pressMessages(locale);
  const [query, setQuery] = useState("");
  const [draftQuery, setDraftQuery] = useState("");
  const [page, setPage] = useState(1);
  const { data, error, loading } = usePress<PressPage>(pressListUrl("", page, query));
  return <div className="space-y-2">
    <label className="block">{m.search}<input className={pressInput} maxLength={500} value={draftQuery} onChange={event => setDraftQuery(event.target.value)}
      onKeyDown={event => { if (event.key === "Enter") { event.preventDefault(); setQuery(draftQuery); setPage(1); } }} /></label>
    <button type="button" className={pressButton} onClick={() => { setQuery(draftQuery); setPage(1); }}>{m.searchButton}</button>
    {loading && <p role="status">{m.loading}</p>}
    {error ? <p role="alert">{pressError(error, m)}</p> : null}
    {data && <><ul className="space-y-1">{data.releases.filter(item => item.id !== releaseId).map(item => <li key={item.id}>
      <button type="button" className={pressButton} aria-pressed={item.release_group === group}
        onClick={() => onChoose(item.release_group, `${item.headline} (${item.locale.toUpperCase()})`)}>
        {item.headline} ({item.locale.toUpperCase()})</button>
    </li>)}</ul><PressPagination page={data.page} pages={data.pages} locale={locale} onChange={setPage} /></>}
  </div>;
}
