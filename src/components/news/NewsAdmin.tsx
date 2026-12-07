"use client";

import { useState } from "react";
import { apiUrl } from "@/lib/api";
import { csrfJsonHeaders } from "@/lib/csrf";
import { NewsApiError, newsRequest, type ManagedNews, type NewsPayload } from "@/lib/news";
import type en from "@/messages/news/en.json";
import type guestbook from "@/messages/guestbook/en.json";
import NewsArticleCard from "./NewsArticleCard";
import NewsForm from "./NewsForm";
import NewsPagination, { newsButton, newsInput } from "./NewsPagination";
import useNews from "./useNews";

export default function NewsAdmin({ locale, messages: m, editorMessages, onUnpublishedCountChange }: {
  locale: string; messages: typeof en.news; editorMessages: typeof guestbook.guestbook;
  onUnpublishedCountChange?: (count: number) => void;
}) {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("all");
  const [revision, setRevision] = useState(0);
  const [edit, setEdit] = useState<ManagedNews | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ error: boolean; text: string } | null>(null);
  const { data, error, loading } = useNews<ManagedNews>(true, page, status, revision, onUnpublishedCountChange);
  const errorText = (error: unknown) => error instanceof NewsApiError && Object.hasOwn(m.errors, error.code)
    ? m.errors[error.code as keyof typeof m.errors] : m.error;
  async function save(values: NewsPayload) {
    setBusy(true); setNotice(null);
    try {
      const current = edit && edit !== "new" ? edit : null;
      const result = await newsRequest<{ unpublished_count: number }>(apiUrl(current ? `news/admin/${current.id}` : "news/admin"), {
        method: current ? "PATCH" : "POST", headers: csrfJsonHeaders(), body: JSON.stringify(values),
      });
      onUnpublishedCountChange?.(result.unpublished_count);
      setEdit(null); setPage(1); setStatus("all"); setRevision(value => value + 1);
      setNotice({ error: false, text: m.saved });
    } catch (error) { setNotice({ error: true, text: errorText(error) }); }
    finally { setBusy(false); }
  }
  async function action(article: ManagedNews, action: string) {
    if (action === "delete" && !window.confirm(m.deleteConfirm)) return;
    setBusy(true); setNotice(null);
    try {
      const result = await newsRequest<{ unpublished_count: number }>(apiUrl(`news/admin/${article.id}${action === "delete" ? "" : "/actions"}`), {
        method: action === "delete" ? "DELETE" : "POST", headers: csrfJsonHeaders(),
        ...(action === "delete" ? {} : { body: JSON.stringify({ action }) }),
      });
      onUnpublishedCountChange?.(result.unpublished_count);
      if (action === "delete" && page > 1 && data?.articles.length === 1) setPage(value => value - 1);
      setRevision(value => value + 1); setNotice({ error: false, text: m.saved });
    } catch (error) { setNotice({ error: true, text: errorText(error) }); }
    finally { setBusy(false); }
  }
  const disabled = busy || loading || Boolean(error);
  return <div className="space-y-5">
    <p className="text-sm">{m.adminHelp}</p>
    <div aria-live="polite">
      {(loading || busy) && <p role="status">{busy ? m.saving : m.loading}</p>}
      {notice && <p role={notice.error ? "alert" : "status"} className={notice.error ? "text-red-700" : "text-green-800"}>{notice.text}</p>}
      {error ? <p role="alert" className="text-red-700">{errorText(error)} <button type="button" className="underline"
        onClick={() => { setPage(1); setRevision(value => value + 1); }}>{m.retry}</button></p> : null}
    </div>
    <div className="flex flex-wrap items-end gap-3">
      <label className="space-y-1 text-sm">{m.filter}<select className={newsInput} value={status} disabled={busy || edit !== null}
        onChange={event => { setStatus(event.target.value); setPage(1); }}>
        <option value="all">{m.all}</option><option value="draft">{m.draft}</option><option value="published">{m.published}</option>
      </select></label>
      <button type="button" className={newsButton} disabled={disabled || edit !== null} onClick={() => { setEdit("new"); setNotice(null); }}>{m.create}</button>
    </div>
    {edit !== null && <NewsForm key={edit === "new" ? "new" : edit.id} article={edit === "new" ? null : edit} locale={locale}
      messages={m} editorMessages={editorMessages} busy={disabled} onSave={save} onCancel={() => setEdit(null)} />}
    {data?.articles.length === 0 && <p>{m.empty}</p>}
    {data?.articles.map(article => <div key={`${revision}:${article.id}`} className="space-y-3 rounded-xl border border-black/15 p-3">
      <p className="text-sm font-semibold">{article.published ? m.published : m.draft} · {m.publicationFrom}: {article.available_from ?? m.unbounded}
        {" · "}{m.publicationUntil}: {article.available_until ?? m.unbounded}</p>
      {article.pin_slot && <p className="text-sm">{m.slot} {article.pin_slot} · {m.pinFrom}: {article.pin_starts_on ?? m.unbounded}
        {" · "}{m.pinUntil}: {article.pin_ends_on ?? m.unbounded}</p>}
      <NewsArticleCard article={article} locale={locale} messages={m} preview />
      <fieldset disabled={disabled || edit !== null} className="flex flex-wrap gap-2">
        <button type="button" className={newsButton} onClick={() => { setEdit(article); setNotice(null); }}>{m.edit}</button>
        <button type="button" className={newsButton} onClick={() => void action(article, article.published ? "unpublish" : "publish")}>
          {article.published ? m.unpublish : m.publish}</button>
        {article.pin_slot && <button type="button" className={newsButton} onClick={() => void action(article, "unpin")}>{m.unpin}</button>}
        <button type="button" className={`${newsButton} text-red-700`} onClick={() => void action(article, "delete")}>{m.delete}</button>
      </fieldset>
    </div>)}
    {data && <NewsPagination page={data.page} pages={data.pages} messages={m} disabled={busy || edit !== null} onChange={setPage} />}
  </div>;
}
