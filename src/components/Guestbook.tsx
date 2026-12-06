"use client";

import Link from "next/link";
import { useEffect, useId, useState } from "react";
import { apiUrl } from "@/lib/api";
import { csrfJsonHeaders } from "@/lib/csrf";
import type en from "@/messages/guestbook/en.json";
import GreetingEditor from "@/components/GreetingEditor";
import { GREETING_LIMIT, greetingLength, greetingText } from "@/lib/guestbook-content";

type Messages = typeof en.guestbook;
type Entry = {
  id: string; username: string; text: string; created_at: string; is_pinned: boolean;
  status?: "PENDING" | "PUBLISHED";
  pin_slot?: number | null; pin_expires_on?: string | null;

};
type Notice = { error: boolean; text: string } | null;
const button = "rounded border border-black/20 bg-white px-3 py-2 text-sm disabled:opacity-50";
const input = "rounded border border-black/20 bg-white px-3 py-2 text-sm";

export default function Guestbook({ locale, messages: m, canSubmit = false, moderate = false, onPendingCountChange }: {
  locale: string; messages: Messages; canSubmit?: boolean; moderate?: boolean;
  onPendingCountChange?: (count: number) => void;
}) {
  const id = useId();
  const [entries, setEntries] = useState<Entry[]>([]);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [filter, setFilter] = useState("ALL");
  const [reload, setReload] = useState(0);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice>(null);
  const [draft, setDraft] = useState("");
  const [editorInvalid, setEditorInvalid] = useState(false);
  const [editorVersion, setEditorVersion] = useState(0);

  function errorMessage(code: unknown) {
    return typeof code === "string" && Object.hasOwn(m.errors, code)
      ? m.errors[code as keyof typeof m.errors] : m.error;
  }

  useEffect(() => {
    const controller = new AbortController();
    const url = `${apiUrl(`guestbook/${moderate ? "admin" : "entries"}`)}?page=${page}&status=${filter}`;
    fetch(url, { credentials: "include", cache: "no-store", signal: controller.signal })
      .then(async response => {
        if (!response.ok) throw new Error("load");
        const data = await response.json();
        setEntries(data.entries); setPages(data.pages); setLoaded(true);
        if (moderate && Number.isInteger(data.pending_count) && data.pending_count >= 0) onPendingCountChange?.(data.pending_count);
      })
      .catch(() => {
        if (!controller.signal.aborted) { setLoaded(false); setNotice({ error: true, text: m.error }); }
      });
    return () => controller.abort();
  }, [page, filter, reload, moderate, m.error, onPendingCountChange]);

  function refresh() { setReload(value => value + 1); }
  function go(next: number) { setLoaded(false); setNotice(null); setPage(next); }

  async function submit(event: React.SyntheticEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!greetingText(draft).replace(/\p{Default_Ignorable_Code_Point}/gu, "").trim() || greetingLength(draft) > GREETING_LIMIT) {
      setEditorInvalid(true); setNotice({ error: true, text: m.errors.invalid_text });
      document.getElementById(`${id}-text`)?.focus(); return;
    }
    const body = JSON.stringify({ text: draft });
    setBusy(true); setNotice(null);
    try {
      const response = await fetch(apiUrl("guestbook/entries"), {
        method: "POST", credentials: "include", headers: csrfJsonHeaders(), body,
      });
      const data = await response.json();
      if (!response.ok) { setNotice({ error: true, text: errorMessage(data.error) }); return; }
      setDraft(""); setEditorVersion(version => version + 1);
      setEditorInvalid(false); setNotice({ error: false, text: m.submitted });
    } catch { setNotice({ error: true, text: m.error }); }
    finally { setBusy(false); }
  }

  async function act(entry: Entry, action: string, extra: Record<string, unknown> = {}) {
    if (action === "delete" && !window.confirm(m.deleteConfirm)) return;
    setBusy(true); setNotice(null);
    try {
      const response = await fetch(apiUrl(`guestbook/admin/${entry.id}`), {
        method: "POST", credentials: "include", headers: csrfJsonHeaders(),
        body: JSON.stringify({ action, ...extra }),
      });
      const data = await response.json();
      if (!response.ok) { setNotice({ error: true, text: errorMessage(data.error) }); return; }
      if (Number.isInteger(data.pending_count) && data.pending_count >= 0) onPendingCountChange?.(data.pending_count);
      setNotice({ error: false, text: m.saved });
      // A deletion can remove the last item on the last page.
      if (action === "delete" && entries.length === 1 && page > 1) setPage(value => value - 1);
      else refresh();
    } catch { setNotice({ error: true, text: m.error }); }
    finally { setBusy(false); }
  }

  return <div className="space-y-5">
    {!moderate && <p>{m.intro}</p>}
    <div aria-live="polite">
      {!loaded && !notice && <p role="status">{m.loading}</p>}
      {busy && <p role="status">{m.working}</p>}
      {notice && <p role={notice.error ? "alert" : "status"} className={notice.error ? "text-red-700" : "text-green-800"}>
        {notice.text} {!loaded && <button className="underline" onClick={() => { setNotice(null); refresh(); }}>{m.retry}</button>}
      </p>}
    </div>
    {!moderate && (canSubmit ? <details>
      <summary className="cursor-pointer rounded text-xl font-semibold marker:text-[#c79a45] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-amber-600">
        {m.text}
      </summary>
      <form onSubmit={submit} className="mt-5 space-y-3 rounded-xl border border-black/10 p-4">
        <fieldset disabled={busy || !loaded} className="space-y-3">
          <label htmlFor={`${id}-text`} className="block">{m.text}</label>
          <GreetingEditor key={editorVersion} id={`${id}-text`} value={draft} messages={m} locale={locale} disabled={busy || !loaded} invalid={editorInvalid}
            onChange={html => { setDraft(html); setEditorInvalid(false); }} />
          <button type="submit" className={button} disabled={greetingLength(draft) > GREETING_LIMIT}>{m.submit}</button>
        </fieldset>
      </form>
    </details> : <p>{m.loginPrompt} <Link href={`/${locale}/guestbook?auth=login`} className="underline">{m.login}</Link></p>)}
    {moderate && <div className="flex items-center gap-2">
      <label htmlFor={`${id}-filter`}>{m.filter}</label>
      <select id={`${id}-filter`} value={filter} disabled={busy} className={input}
        onChange={event => { setFilter(event.target.value); setPage(1); setLoaded(false); setNotice(null); }}>
        <option value="ALL">{m.all}</option>
        <option value="PENDING">{m.statuses.PENDING}</option>
        <option value="PUBLISHED">{m.statuses.PUBLISHED}</option>
      </select>
    </div>}
    {loaded && entries.length === 0 && <p>{moderate ? m.emptyAdmin : m.empty}</p>}
    {loaded && entries.map(entry => <article key={entry.id} className="space-y-3 rounded-xl border border-black/10 bg-white p-4">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <strong className="break-all">{entry.username}</strong>
        <time dateTime={entry.created_at}>{new Date(entry.created_at).toLocaleDateString(locale)}</time>
        {entry.is_pinned && <span className="rounded bg-orange-100 px-2 py-1">{m.pinned}</span>}
        {moderate && entry.status && <span>{m.statuses[entry.status]}</span>}
      </div>
      {/* Both public and admin API responses escape legacy text and sanitise HTML in Django. */}
      <div className="whitespace-pre-wrap break-words [overflow-wrap:anywhere] [&_p]:my-2 [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-6 [&_ol]:pl-6 [&_a]:text-blue-800 [&_a]:underline"
        ref={element => {
          element?.querySelectorAll<HTMLAnchorElement>("a[href]").forEach(link => {
            link.target = "_blank";
            link.rel = "noopener noreferrer nofollow";
          });
        }}
        dangerouslySetInnerHTML={{ __html: entry.text }} />
      {moderate && <fieldset disabled={busy} className="space-y-3 border-t border-black/10 pt-3">
        <div className="flex flex-wrap gap-2">
          {entry.status === "PENDING" ? <>
            <button type="button" className={button} onClick={() => void act(entry, "publish")}>{m.publish}</button>
            <button type="button" className={button} onClick={() => void act(entry, "pending")}>{m.pending}</button>
          </> : <button type="button" className={button} onClick={() => void act(entry, "unpublish")}>{m.unpublish}</button>}
          <button type="button" className={`${button} text-red-700`} onClick={() => void act(entry, "delete")}>{m.delete}</button>
          {entry.pin_slot && <button type="button" className={button} onClick={() => void act(entry, "unpin")}>{m.unpin}</button>}
        </div>
        {entry.status === "PUBLISHED" && <form key={`${entry.id}-${entry.pin_slot}-${entry.pin_expires_on}`} className="space-y-2"
          onSubmit={event => {
            event.preventDefault(); const data = new FormData(event.currentTarget);
            void act(entry, "pin", { expires_on: data.get("expires_on") || null, slot: data.get("slot") ? Number(data.get("slot")) : null });
          }}>
          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1 text-sm">{m.slot}
              <select name="slot" className={`${input} block`} defaultValue={entry.pin_slot ?? ""}>
                <option value="">{m.automatic}</option>
                {[1, 2, 3].map(slot => <option key={slot} value={slot}>{slot}</option>)}
              </select>
            </label>
            <label className="space-y-1 text-sm">{m.expires}
              <input name="expires_on" type="date" className={`${input} block`} defaultValue={entry.pin_expires_on ?? ""} />
            </label>
            <button type="submit" className={button}>{m.pin}</button>
          </div>
          <p className="text-xs text-[#68645e]">{m.permanent}</p>
        </form>}
      </fieldset>}
    </article>)}
    {loaded && pages > 1 && <nav aria-label={m.page} className="flex items-center gap-3">
      <button className={button} disabled={busy || page <= 1} onClick={() => go(page - 1)}>{m.previous}</button>
      <span>{m.page} {page} / {pages}</span>
      <button className={button} disabled={busy || page >= pages} onClick={() => go(page + 1)}>{m.next}</button>
    </nav>}
  </div>;
}
