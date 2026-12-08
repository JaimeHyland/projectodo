"use client";

import { useEffect, useState } from "react";
import { embargoRemaining, embargoText, type PressRelease } from "@/lib/press";
import { pressMessages } from "@/lib/press-messages";

export const pressBodyClass = "break-words [overflow-wrap:anywhere] [&_p]:my-3 [&_h2]:my-4 [&_h2]:text-xl [&_h2]:font-bold [&_h3]:my-3 [&_h3]:text-lg [&_h3]:font-semibold [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-6 [&_ol]:pl-6 [&_blockquote]:border-l-4 [&_blockquote]:pl-4 [&_a]:text-blue-800 [&_a]:underline";

export function EmbargoNotice({ release, locale }: { release: PressRelease; locale: string }) {
  const m = pressMessages(locale);
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    // Measure against server time rather than the reader's potentially incorrect clock.
    const started = performance.now();
    let timer: ReturnType<typeof setTimeout>;
    const tick = () => {
      const remaining = embargoRemaining(release, performance.now() - started);
      if (remaining <= 0) setExpired(true);
      else timer = setTimeout(tick, Math.min(remaining, 60000));
    };
    timer = setTimeout(tick, Math.min(embargoRemaining(release), 60000));
    return () => clearTimeout(timer);
  }, [release]);
  if (expired || embargoRemaining(release) === 0) return null;
  return <aside role="note" className="rounded-lg border-2 border-amber-700 bg-amber-100 p-4 font-bold text-amber-950">
    {m.embargoNotice} <time dateTime={release.embargo_at}>{embargoText(release.embargo_at, locale)}</time> ({m.berlin})
  </aside>;
}

export default function PressArticle({ release, locale }: { release: PressRelease; locale: string }) {
  const m = pressMessages(locale);
  return <article lang={release.locale} className="min-w-0 space-y-4 rounded-xl border border-black/10 bg-white p-4 sm:p-6">
    <EmbargoNotice key={`${release.id}:${release.embargo_at}:${release.server_now}`} release={release} locale={locale} />
    <div className="flex flex-wrap gap-3 text-sm text-[#68645e]">
      <span>{release.locale.toUpperCase()}</span><time dateTime={release.issue_date}>{release.issue_date}</time>
      {release.category && <span>{release.category}</span>}{!release.published && <span>{m.draft}</span>}
    </div>
    <h2 className="break-words text-2xl font-bold">{release.headline}</h2>
    {release.subheadline && <p className="text-lg font-semibold">{release.subheadline}</p>}
    {release.dateline && <p className="font-semibold">{release.dateline}</p>}
    <div className={pressBodyClass} dangerouslySetInnerHTML={{ __html: release.body }} />
    {release.boilerplate && <section><h3 className="font-bold">{m.about}</h3>
      <div className={pressBodyClass} dangerouslySetInnerHTML={{ __html: release.boilerplate }} /></section>}
    {release.contact && <section><h3 className="font-bold">{m.pressContact}</h3><p className="whitespace-pre-wrap break-words">{release.contact}</p></section>}
    <a className="inline-block rounded border border-purple-800 bg-purple-50 px-3 py-2 font-semibold text-purple-950" href={release.pdf_url}>{m.pdf}</a>
    {release.photographs.length > 0 && <section className="space-y-2"><h3 className="font-bold">{m.photos}</h3>
      <ul className="space-y-2">{release.photographs.map(photo => <li key={photo.id} className="flex flex-wrap items-center gap-3">
        <span>{photo.label || photo.original_name || m.photoOriginal}</span>
        <a className="underline" href={photo.view_url} target="_blank" rel="noopener noreferrer" referrerPolicy="no-referrer">{m.view}</a>
        <a className="underline" href={photo.download_url} target={photo.external_url ? "_blank" : undefined} rel="noopener noreferrer" referrerPolicy="no-referrer">{m.download}</a>
        {photo.external_url && <span className="text-sm">({m.photoExternal})</span>}
      </li>)}</ul></section>}
    {release.equivalents.length > 0 && <nav aria-label={m.equivalents} className="flex gap-3"><span>{m.equivalents}</span>
      {release.equivalents.map(item => <a className="underline" key={item.id} href={`/${item.locale}/press?release=${item.id}`} hrefLang={item.locale}>{item.locale.toUpperCase()}</a>)}
    </nav>}
  </article>;
}
