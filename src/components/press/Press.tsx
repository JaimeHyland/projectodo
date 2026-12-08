"use client";

import { useState } from "react";
import { PressApiError, pressListUrl, type PressPage, type PressRelease } from "@/lib/press";
import { pressMessages, type PressMessages } from "@/lib/press-messages";
import PressArticle from "./PressArticle";
import usePress from "./usePress";

export const pressButton = "rounded border border-black/25 bg-white px-3 py-2 hover:bg-purple-50 disabled:opacity-40";
export const pressInput = "w-full rounded border border-black/25 bg-white p-2 text-black";

export function pressError(error: unknown, m: PressMessages) {
  return error instanceof PressApiError ? m.errors[error.code as keyof typeof m.errors] ?? m.errors.load : m.errors.load;
}

export function PressPagination({ page, pages, onChange, locale }: { page: number; pages: number; onChange: (page: number) => void; locale: string }) {
  const m = pressMessages(locale);
  return <nav aria-label={`${m.page} ${page} ${m.of} ${pages}`} className="flex flex-wrap items-center gap-3">
    <button type="button" className={pressButton} disabled={page <= 1} onClick={() => onChange(page - 1)}>{m.previous}</button>
    <span>{m.page} {page} {m.of} {pages}</span>
    <button type="button" className={pressButton} disabled={page >= pages} onClick={() => onChange(page + 1)}>{m.next}</button>
  </nav>;
}

export default function Press({ locale, releaseId }: { locale: string; releaseId?: string }) {
  const m = pressMessages(locale);
  const [page, setPage] = useState(1);
  const [draftQuery, setDraftQuery] = useState("");
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("");
  const [revision, setRevision] = useState(0);
  const { data, error, loading } = usePress<PressPage | PressRelease>(releaseId ? `/api/press/${releaseId}/` : pressListUrl(locale, page, query, category), revision);
  const listing = data && "releases" in data ? data : undefined;
  return <div className="space-y-4">
    {releaseId ? <a href={`/${locale}/press`} className="underline">{m.titlePress}</a> : <form className="flex flex-wrap items-end gap-3" onSubmit={event => {
      event.preventDefault(); setQuery(draftQuery); setPage(1);
    }}>
      <label className="min-w-48 flex-1">{m.search}<input className={pressInput} maxLength={500} value={draftQuery} onChange={event => setDraftQuery(event.target.value)} /></label>
      <label>{m.category}<select className={pressInput} value={category} onChange={event => { setCategory(event.target.value); setPage(1); }}>
        <option value="">{m.allCategories}</option>{listing?.categories.map(item => <option key={item}>{item}</option>)}
      </select></label><button className={pressButton}>{m.searchButton}</button>
    </form>}
    {loading && <p role="status">{m.loading}</p>}
    {error ? <p role="alert" className="text-red-800">{pressError(error, m)} <button className={pressButton} onClick={() => setRevision(value => value + 1)}>{m.retry}</button></p> : null}
    {listing && <>
      {listing.releases.length === 0 && <p>{m.empty}</p>}
      {listing.releases.map(release => <PressArticle key={`${release.id}:${release.server_now}`} release={release} locale={locale} />)}
      <PressPagination page={listing.page} pages={listing.pages} onChange={setPage} locale={locale} />
    </>}
    {data && "id" in data && <PressArticle release={data} locale={locale} />}
  </div>;
}
