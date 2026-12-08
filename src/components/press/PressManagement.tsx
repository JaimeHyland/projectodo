"use client";

import { useState } from "react";
import { CollapsibleSection } from "@/components/CollapsibleSection";
import { csrfHeaders } from "@/lib/csrf";
import { pressListUrl, pressRequest, type PressLocale, type PressPage, type PressRelease } from "@/lib/press";
import { pressMessages } from "@/lib/press-messages";
import PressBoilerplates from "./PressBoilerplates";
import PressForm from "./PressForm";
import { PressPagination, pressButton, pressError, pressInput } from "./Press";
import usePress from "./usePress";

export function PressSettings({ locale }: { locale: PressLocale }) {
  const m = pressMessages(locale);
  const [open, setOpen] = useState(false);
  return <section className="border-t border-black/10 pt-3">
    <button type="button" className="text-sm text-[#68645e] underline hover:text-black" aria-expanded={open}
      aria-controls="press-settings" onClick={() => setOpen(!open)}>{m.settings}</button>
    {open && <div id="press-settings" className="mt-3"><PressBoilerplates locale={locale} /></div>}
  </section>;
}

function PressManager({ locale }: { locale: PressLocale }) {
  const m = pressMessages(locale);
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [draftQuery, setDraftQuery] = useState("");
  const [category, setCategory] = useState("");
  const [language, setLanguage] = useState("");
  const [revision, setRevision] = useState(0);
  const [editing, setEditing] = useState<PressRelease | "new" | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { data, error: loadError, loading } = usePress<PressPage>(pressListUrl(language, page, query, category), revision);
  return <div className="space-y-4 p-4">
    <button className={pressButton} onClick={() => setEditing("new")}>{m.newRelease}</button>
    {editing && <PressForm key={editing === "new" ? "new" : editing.id} initial={editing === "new" ? undefined : editing} locale={locale}
      onCancel={() => setEditing(null)} onSaved={release => { setEditing(release); setPage(1); setRevision(value => value + 1); }} />}
    <form className="flex flex-wrap items-end gap-3" onSubmit={event => { event.preventDefault(); setQuery(draftQuery); setPage(1); }}>
      <label className="min-w-48 flex-1">{m.search}<input className={pressInput} maxLength={500} value={draftQuery} onChange={event => setDraftQuery(event.target.value)} /></label>
      <label>{m.documentLanguage}<select className={pressInput} value={language} onChange={event => { setLanguage(event.target.value); setPage(1); }}>
        <option value="">{m.allLanguages}</option>{["en", "de", "es"].map(item => <option key={item} value={item}>{item.toUpperCase()}</option>)}
      </select></label>
      <label>{m.category}<select className={pressInput} value={category} onChange={event => { setCategory(event.target.value); setPage(1); }}>
        <option value="">{m.allCategories}</option>{data?.categories.map(item => <option key={item}>{item}</option>)}
      </select></label><button className={pressButton}>{m.searchButton}</button>
    </form>
    {loading && <p role="status">{m.loading}</p>}
    {error || loadError ? <p role="alert" className="text-red-800">{error || pressError(loadError, m)} <button className={pressButton} onClick={() => { setError(""); setRevision(value => value + 1); }}>{m.retry}</button></p> : null}
    {data?.releases.length === 0 && <p>{m.empty}</p>}
    <ul className="space-y-3">{data?.releases.map(release => <li key={release.id} className="flex flex-wrap items-center gap-3 rounded border border-black/15 p-3">
      <span>{release.issue_date} · {release.locale.toUpperCase()} · {release.published ? m.published : m.draft}</span><strong className="flex-1">{release.headline}</strong>
      <button className={pressButton} onClick={() => setEditing(release)}>{m.edit}</button>
      <button className={pressButton} disabled={busy} onClick={async () => {
        if (!window.confirm(m.confirmDelete)) return;
        setBusy(true); setError("");
        try {
          await pressRequest(`/api/press/admin/${release.id}/`, { method: "DELETE", headers: csrfHeaders() });
          if (editing !== "new" && editing?.id === release.id) setEditing(null);
          setPage(1); setRevision(value => value + 1);
        } catch (error) { setError(pressError(error, m)); }
        finally { setBusy(false); }
      }}>{m.delete}</button>
    </li>)}</ul>
    {data && <PressPagination page={data.page} pages={data.pages} locale={locale} onChange={setPage} />}
    <PressSettings locale={locale} />
  </div>;
}

export default function PressManagement({ locale }: { locale: PressLocale }) {
  const m = pressMessages(locale);
  return <CollapsibleSection title={m.management} defaultOpen={false} variant="admin">
    <PressManager locale={locale} />
  </CollapsibleSection>;
}
