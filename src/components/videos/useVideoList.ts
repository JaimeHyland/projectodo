"use client";

import { useEffect, useState } from "react";
import { apiUrl } from "@/lib/api";
import { videoRequest, type Video, type VideoPage } from "@/lib/videos";

export default function useVideoList<T extends Video>({ admin = false, page, filter = "all", revision, session = "" }: {
  admin?: boolean; page: number; filter?: string; revision: number; session?: string;
}) {
  const url = `${apiUrl(admin ? "videos/admin" : "videos")}?page=${page}&status=${filter}`;
  const key = `${url}:${revision}:${session}`;
  const [result, setResult] = useState<{ key: string; data?: VideoPage<T>; error?: unknown }>({ key: "" });
  useEffect(() => {
    const controller = new AbortController();
    videoRequest<VideoPage<T>>(url, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setResult({ key, data }); })
      .catch(error => { if (!controller.signal.aborted) setResult({ key, error }); });
    return () => controller.abort();
  }, [url, key]);
  return { data: result.key === key ? result.data : undefined,
    error: result.key === key ? result.error : undefined,
    loading: result.key !== key || (!result.data && !result.error) };
}
