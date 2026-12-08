"use client";

import { useEffect, useState } from "react";
import { apiUrl } from "@/lib/api";
import { newsRequest, type NewsArticle, type NewsPage } from "@/lib/news";

export default function useNews<T extends NewsArticle>(admin: boolean, page: number, status: string, revision: number,
  onUnpublishedCountChange?: (count: number) => void) {
  const url = `${apiUrl(admin ? "news/admin" : "news")}?page=${page}&status=${status}`;
  const key = `${url}:${revision}`;
  const [result, setResult] = useState<{ key: string; data?: NewsPage<T>; error?: unknown }>({ key: "" });
  useEffect(() => {
    const controller = new AbortController();
    newsRequest<NewsPage<T>>(url, { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return;
        setResult({ key, data });
        if (admin && typeof data.unpublished_count === "number") onUnpublishedCountChange?.(data.unpublished_count);
      })
      .catch(error => { if (!controller.signal.aborted) setResult({ key, error }); });
    return () => controller.abort();
  }, [url, key, admin, onUnpublishedCountChange]);
  return { data: result.key === key ? result.data : undefined, error: result.key === key ? result.error : undefined,
    loading: result.key !== key || (!result.data && !result.error) };
}
