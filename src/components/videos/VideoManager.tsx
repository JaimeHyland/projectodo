"use client";

import { useEffect, useState } from "react";
import { apiUrl } from "@/lib/api";
import { csrfJsonHeaders } from "@/lib/csrf";
import { VideoApiError, videoRequest, type ManagedVideo, type VideoAudience, type VideoPayload } from "@/lib/videos";
import type en from "@/messages/videos/en.json";
import type guestbook from "@/messages/guestbook/en.json";
import VideoCard from "./VideoCard";
import VideoEditor from "./VideoEditor";
import VideoPinControls from "./VideoPinControls";
import VideoPagination, { videoButton, videoInput } from "./VideoPagination";
import useVideoList from "./useVideoList";

export default function VideoManager({ locale, messages: m, editorMessages }: {
  locale: string; messages: typeof en; editorMessages: typeof guestbook.guestbook.editor;
}) {
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState("all");
  const [revision, setRevision] = useState(0);
  const [optionsRevision, setOptionsRevision] = useState(0);
  const [audience, setAudience] = useState<VideoAudience | null>(null);
  const [optionsError, setOptionsError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState<ManagedVideo | "new" | null>(null);
  const [notice, setNotice] = useState<{ error: boolean; text: string } | null>(null);
  const { data, error, loading } = useVideoList<ManagedVideo>({ admin: true, page, filter, revision });

  useEffect(() => {
    const controller = new AbortController();
    videoRequest<VideoAudience>(apiUrl("videos/admin/audience-options"), { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) { setAudience(value); setOptionsError(false); } })
      .catch(() => { if (!controller.signal.aborted) setOptionsError(true); });
    return () => controller.abort();
  }, [optionsRevision]);

  function errorText(error: unknown) {
    const code = error instanceof VideoApiError ? error.code : "load";
    return Object.hasOwn(m.errors, code) ? m.errors[code as keyof typeof m.errors] : m.error;
  }

  async function save(payload: VideoPayload) {
    setBusy(true); setNotice(null);
    try {
      const current = edit && edit !== "new" ? edit : null;
      await videoRequest(apiUrl(current ? `videos/admin/${current.id}` : "videos/admin"), {
        method: current ? "PATCH" : "POST", headers: csrfJsonHeaders(), body: JSON.stringify(payload),
      });
      setEdit(null); setPage(1); setFilter("all"); setRevision(value => value + 1);
      setNotice({ error: false, text: m.saved });
    } catch (error) { setNotice({ error: true, text: errorText(error) }); }
    finally { setBusy(false); }
  }

  async function act(video: ManagedVideo, action: string, extra: Record<string, unknown> = {}) {
    if (action === "delete" && !window.confirm(m.deleteConfirm)) return;
    setBusy(true); setNotice(null);
    try {
      await videoRequest(apiUrl(`videos/admin/${video.id}${action === "delete" ? "" : "/actions"}`), {
        method: action === "delete" ? "DELETE" : "POST", headers: csrfJsonHeaders(),
        ...(action === "delete" ? {} : { body: JSON.stringify({ action, ...extra }) }),
      });
      if (action === "delete" && data?.videos.length === 1 && page > 1) setPage(value => value - 1);
      setRevision(value => value + 1); setNotice({ error: false, text: m.saved });
    } catch (error) { setNotice({ error: true, text: errorText(error) }); }
    finally { setBusy(false); }
  }

  const disabled = busy || loading || Boolean(error);
  return <div className="space-y-5">
    <p className="text-sm text-[#68645e]">{m.managementHelp}</p>
    <div aria-live="polite">
      {loading && <p role="status">{m.loading}</p>}
      {busy && <p role="status">{m.working}</p>}
      {notice && <p role={notice.error ? "alert" : "status"} className={notice.error ? "text-red-700" : "text-green-800"}>{notice.text}</p>}
      {error ? <p role="alert" className="text-red-700">{errorText(error)} <button type="button" className="underline"
        onClick={() => { setPage(1); setRevision(value => value + 1); }}>{m.retry}</button></p> : null}
      {optionsError && <p role="alert" className="text-red-700">{m.optionsError} <button type="button" className="underline"
        onClick={() => setOptionsRevision(value => value + 1)}>{m.retry}</button></p>}
    </div>
    <div className="flex flex-wrap items-end gap-3">
      <label className="space-y-1 text-sm">{m.filter}<select className={videoInput} value={filter} disabled={busy || edit !== null}
        onChange={event => { setFilter(event.target.value); setPage(1); setNotice(null); }}>
        <option value="all">{m.all}</option><option value="draft">{m.draft}</option><option value="published">{m.published}</option>
      </select></label>
      <button type="button" className={videoButton} disabled={disabled || !audience || edit !== null}
        onClick={() => { setEdit("new"); setNotice(null); }}>{m.newVideo}</button>
    </div>
    {edit !== null && audience && <VideoEditor key={edit === "new" ? "new" : edit.id} video={edit === "new" ? null : edit}
      audience={audience} locale={locale} messages={m} editorMessages={editorMessages} busy={disabled}
      onSave={save} onCancel={() => { setEdit(null); setNotice(null); }} />}
    {data?.videos.length === 0 && <p>{m.emptyAdmin}</p>}
    {data?.videos.map(video => <article key={`${revision}:${video.id}`} className="space-y-4 rounded-xl border border-black/10 bg-white p-4">
      <div className="flex flex-wrap gap-3 text-sm font-semibold">
        <span>{video.published ? m.published : m.draft}</span><span>{video.visibility_rules.length ? m.restricted : m.publicAudience}</span>
      </div>
      <VideoCard video={video} locale={locale} messages={m} />
      <details className="rounded border border-black/10 p-3 text-sm">
        <summary className="cursor-pointer font-semibold">{m.inspect}</summary>
        <dl className="mt-3 space-y-2">
          <div><dt className="font-semibold">{m.availableFrom}</dt><dd>{video.available_from ?? m.noBoundary}</dd></div>
          <div><dt className="font-semibold">{m.availableUntil}</dt><dd>{video.available_until ?? m.noBoundary}</dd></div>
          <div><dt className="font-semibold">{m.publishedAt}</dt><dd>{video.published_at ? new Intl.DateTimeFormat(locale, {
            dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Berlin",
          }).format(new Date(video.published_at)) : m.draft}</dd></div>
        </dl>
        {video.visibility_rules.length > 0 && <ul className="mt-3 list-disc space-y-2 pl-5">{video.visibility_rules.map(rule => <li key={rule.id}>
          {rule.user_id !== null ? `${m.user}: ${audience?.users.find(user => user.id === rule.user_id)?.username ?? rule.user_id}`
            : `${m.group}: ${audience?.groups.find(group => group.id === rule.group_id)?.name ?? rule.group_id}`}
          <span className="block">{m.ruleFrom}: {rule.starts_on ?? m.noBoundary} · {m.ruleUntil}: {rule.ends_on ?? m.noBoundary}</span>
        </li>)}</ul>}
      </details>
      <fieldset disabled={disabled || edit !== null} className="flex flex-wrap gap-2 border-t border-black/10 pt-3">
        <button type="button" className={videoButton} disabled={!audience} onClick={() => { setEdit(video); setNotice(null); }}>{m.edit}</button>
        <button type="button" className={videoButton} onClick={() => void act(video, video.published ? "unpublish" : "publish")}>
          {video.published ? m.unpublish : m.publish}</button>
        <button type="button" className={`${videoButton} text-red-700`} onClick={() => void act(video, "delete")}>{m.delete}</button>
      </fieldset>
      <VideoPinControls video={video} messages={m} busy={disabled || edit !== null} onAction={(action, extra) => void act(video, action, extra)} />
    </article>)}
    {data && <VideoPagination page={data.page} pages={data.pages} messages={m} disabled={busy || edit !== null} onChange={setPage} />}
  </div>;
}
