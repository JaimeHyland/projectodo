"use client";

import { useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import VideoCard from "./VideoCard";
import VideoPagination, { videoButton } from "./VideoPagination";
import useVideoList from "./useVideoList";
import type { Video } from "@/lib/videos";
import type en from "@/messages/videos/en.json";

export default function Videos({ locale, messages: m }: { locale: string; messages: typeof en }) {
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const session = useSearchParams().get("auth") ?? "";
  const { data, loading, error } = useVideoList<Video>({ page, revision, session });
  useEffect(() => {
    const refresh = () => { if (document.visibilityState === "visible") setRevision(value => value + 1); };
    document.addEventListener("visibilitychange", refresh);
    return () => document.removeEventListener("visibilitychange", refresh);
  }, []);
  return <div className="space-y-5">
    <p>{m.intro}</p>
    <div aria-live="polite">
      {loading && <p role="status">{m.loading}</p>}
      {error ? <p role="alert" className="text-red-700">{m.error} <button type="button" className="underline"
        onClick={() => { setPage(1); setRevision(value => value + 1); }}>{m.retry}</button></p> : null}
      {data && data.videos.length === 0 && <p>{m.empty}</p>}
    </div>
    {data?.videos.map(video => <article key={`${revision}:${session}:${video.id}`} className="rounded-xl border border-black/10 bg-white p-4 sm:p-5">
      <VideoCard video={video} locale={locale} messages={m} />
    </article>)}
    {data && <VideoPagination page={data.page} pages={data.pages} messages={m} onChange={setPage} />}
    {data && <button type="button" className={videoButton} onClick={() => { setPage(1); setRevision(value => value + 1); }}>{m.refresh}</button>}
  </div>;
}
