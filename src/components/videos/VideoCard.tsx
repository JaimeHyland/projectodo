"use client";

import { useState } from "react";
import { videoEmbedUrl, videoWatchUrl, type Video, type VideoLanguage } from "@/lib/videos";
import type en from "@/messages/videos/en.json";

export default function VideoCard({ video, locale, messages: m }: { video: Video; locale: string; messages: typeof en }) {
  const [failed, setFailed] = useState(false);
  const title = video.title_translations[locale as VideoLanguage];
  const description = video.description_translations[locale as VideoLanguage];
  const playerTitle = title ? `${m.player}: ${title}` : m.player;
  return <div className="space-y-4">
    {video.is_pinned && <span className="inline-block rounded bg-orange-100 px-2 py-1 text-sm">{m.pinned}</span>}
    <iframe src={videoEmbedUrl(video.youtube_id)} title={playerTitle}
      className="aspect-video w-full rounded-lg border-0" allow="encrypted-media; picture-in-picture; fullscreen"
      referrerPolicy="strict-origin-when-cross-origin" allowFullScreen onError={() => setFailed(true)} />
    {failed && <p role="alert" className="text-red-700">{m.playerError}</p>}
    {(title || description) && <div lang={locale} className="space-y-2">
      {title && <h3 className="whitespace-pre-wrap break-words text-xl font-semibold [overflow-wrap:anywhere]">{title}</h3>}
      {description && <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{description}</p>}
    </div>}
    <a href={videoWatchUrl(video.youtube_id)} target="_blank" rel="noopener noreferrer" className="inline-block text-sm text-blue-800 underline">
      {m.watchYoutube}</a>
  </div>;
}
