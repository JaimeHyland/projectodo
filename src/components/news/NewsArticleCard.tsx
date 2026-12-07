"use client";

import { useId, useReducer, useState } from "react";
import { newsExpansion, newsTeaser, type NewsArticle, type NewsImage, type NewsLanguage } from "@/lib/news";
import type en from "@/messages/news/en.json";

type Messages = typeof en.news;

function ArticleImage({ image, locale, messages: m }: { image: NewsImage; locale: string; messages: Messages }) {
  const [failed, setFailed] = useState(false);
  return <div className={`my-4 flex min-w-0 max-w-full ${image.alignment === "right" ? "justify-end" : "justify-start"}`}>
    <figure className="min-w-0 max-w-full sm:max-w-sm">
      {failed ? <p className="text-sm text-[#68645e]">{m.imageUnavailable}</p> :
        /* Native images preserve their aspect ratio without a proxy. */
        /* eslint-disable-next-line @next/next/no-img-element */
        <img src={image.url} alt={image.alt_translations[locale as NewsLanguage] ?? ""} loading="lazy"
          referrerPolicy="no-referrer" className="block h-auto w-auto max-w-full rounded-lg" onError={() => setFailed(true)} />}
    </figure>
  </div>;
}

export default function NewsArticleCard({ article, locale, messages: m, preview = false }: {
  article: NewsArticle; locale: string; messages: Messages; preview?: boolean;
}) {
  const id = useId();
  const [open, toggle] = useReducer(newsExpansion, { teaser: false, article: preview });
  const language = locale as NewsLanguage;
  const headline = article.headline_translations[language];
  const subheadline = article.subheadline_translations[language];
  const sections = article.body_sections[language] ?? ["", ""];
  const chosen = article.images.find(image => image.collapsed);
  const images = (position: NewsImage["position"]) => article.images.filter(image => image.position === position)
    .map((image, index) => <ArticleImage key={image.id ?? `${position}-${index}`} image={image} locale={locale} messages={m} />);
  const bodyClass = "break-words [overflow-wrap:anywhere] [&_p]:my-3 [&_h2]:my-4 [&_h2]:text-xl [&_h2]:font-bold [&_h3]:my-3 [&_h3]:text-lg [&_h3]:font-semibold [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-6 [&_ol]:pl-6 [&_blockquote]:border-l-4 [&_blockquote]:pl-4 [&_a]:text-blue-800 [&_a]:underline";
  return <article className="min-w-0 space-y-3 rounded-xl border border-black/10 bg-white p-4 sm:p-5" lang={locale}>
    <div className="flex flex-wrap gap-3 text-sm text-[#68645e]">
      <time dateTime={article.created_at}>{new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Europe/Berlin" }).format(new Date(article.created_at))}</time>
      {article.is_pinned && <span className="rounded bg-orange-100 px-2 py-0.5">{m.pinned}</span>}
    </div>
    {headline && <h2 className="break-words text-xl font-bold [overflow-wrap:anywhere]">{headline}</h2>}
    {!headline && !subheadline && !article.body_translations[language] && <p>{m.missingTranslation}</p>}
    {subheadline && <div className="space-y-2">
      <p id={`${id}-teaser`} className="whitespace-pre-wrap break-words font-bold italic [overflow-wrap:anywhere]">{open.teaser ? subheadline : newsTeaser(subheadline)}</p>
      <button type="button" className="text-sm underline" aria-expanded={open.teaser} aria-controls={`${id}-teaser`}
        onClick={() => toggle("teaser")}>{open.teaser ? m.closeTeaser : m.openTeaser}</button>
    </div>}
    {!open.article && chosen && <ArticleImage image={chosen} locale={locale} messages={m} />}
    <button type="button" className="rounded border border-black/20 bg-white px-3 py-2 text-sm" aria-expanded={open.article}
      aria-controls={`${id}-body`} onClick={() => toggle("article")}>{open.article ? m.closeArticle : m.openArticle}</button>
    <div id={`${id}-body`} hidden={!open.article}>
      {open.article && <>
        {images("top")}
        {/* Only News API sanitised, balanced HTML sections reach these renderers. */}
        <div className={bodyClass} dangerouslySetInnerHTML={{ __html: sections[0] }} />
        {images("middle")}
        <div className={bodyClass} dangerouslySetInnerHTML={{ __html: sections[1] }} />
        {images("bottom")}
        {article.images.length > 0 && <details className="mt-4 border-t border-black/10 pt-3 text-sm">
          <summary className="cursor-pointer font-semibold">{m.originalImages}</summary>
          <ul className="mt-2 space-y-2">{article.images.map((image, index) => <li key={image.id ?? index}>
            <a href={image.url} target="_blank" rel="noopener noreferrer" className="text-blue-800 underline">{m.image} {index + 1} ({m.newTab})</a>
          </li>)}</ul>
        </details>}
      </>}
    </div>
  </article>;
}
