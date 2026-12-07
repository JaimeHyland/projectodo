"use client";

import { useState } from "react";
import type en from "@/messages/news/en.json";
import NewsArticleCard from "./NewsArticleCard";
import NewsPagination, { newsButton } from "./NewsPagination";
import useNews from "./useNews";

export default function News({ locale, messages: m }: { locale: string; messages: typeof en.news }) {
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const { data, error, loading } = useNews(false, page, "all", revision);
  const refresh = () => { setPage(1); setRevision(value => value + 1); };
  return <div className="space-y-5">
    {loading && <p role="status">{m.loading}</p>}
    {error ? <p role="alert" className="text-red-700">{m.error} <button type="button" className="underline" onClick={refresh}>{m.retry}</button></p> : null}
    {data?.articles.length === 0 && <p>{m.empty}</p>}
    {data?.articles.map(article => <NewsArticleCard key={article.id} article={article} locale={locale} messages={m} />)}
    {data && <NewsPagination page={data.page} pages={data.pages} messages={m} onChange={setPage} />}
    {data && <button type="button" className={newsButton} onClick={refresh}>{m.refresh}</button>}
  </div>;
}
