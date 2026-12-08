"use client";

import { useEffect, useState } from "react";
import { pressRequest } from "@/lib/press";

export default function usePress<T>(url: string, revision = 0) {
  const key = `${url}:${revision}`;
  const [result, setResult] = useState<{ key: string; data?: T; error?: unknown }>({ key: "" });
  useEffect(() => {
    const controller = new AbortController();
    pressRequest<T>(url, { signal: controller.signal })
      .then(data => { if (!controller.signal.aborted) setResult({ key, data }); })
      .catch(error => { if (!controller.signal.aborted) setResult({ key, error }); });
    return () => controller.abort();
  }, [url, key]);
  return { data: result.key === key ? result.data : undefined, error: result.key === key ? result.error : undefined,
    loading: result.key !== key || (!result.data && !result.error) };
}
