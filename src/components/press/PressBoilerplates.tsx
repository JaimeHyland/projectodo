"use client";

import { useState } from "react";
import { csrfJsonHeaders } from "@/lib/csrf";
import { pressRequest, type PressLocale } from "@/lib/press";
import { pressMessages } from "@/lib/press-messages";
import PressEditor from "./PressEditor";
import usePress from "./usePress";
import { pressButton, pressError } from "./Press";

function BoilerplateForm({ language, initial, locale }: { language: PressLocale; initial: string; locale: string }) {
  const m = pressMessages(locale);
  const [value, setValue] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  return <form className="space-y-3 rounded border border-black/15 p-3" onSubmit={async event => {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      await pressRequest("/api/press/admin/boilerplates/", { method: "PUT", headers: csrfJsonHeaders(), body: JSON.stringify({ locale: language, body: value }) });
      setNotice(m.saved);
    } catch (error) { setError(pressError(error, m)); }
    finally { setBusy(false); }
  }}>
    <h4 className="font-bold">{language.toUpperCase()}</h4><PressEditor id={`press-boilerplate-${language}`} value={value} onChange={html => { setValue(html); setNotice(""); }} disabled={busy} locale={locale} />
    <button className={pressButton} disabled={busy}>{m.save}</button>
    {error && <p role="alert" className="text-red-800">{error}</p>}{notice && <p role="status">{notice}</p>}
  </form>;
}

export default function PressBoilerplates({ locale }: { locale: string }) {
  const m = pressMessages(locale);
  const [revision, setRevision] = useState(0);
  const { data, error, loading } = usePress<{ boilerplates: Partial<Record<PressLocale, string>> }>("/api/press/admin/boilerplates/", revision);
  return <section className="space-y-3"><h3 className="text-lg font-bold">{m.boilerplates}</h3><p className="text-sm">{m.boilerplateHelp}</p>
    {loading && <p role="status">{m.loading}</p>}
    {error ? <p role="alert">{pressError(error, m)} <button className={pressButton} onClick={() => setRevision(value => value + 1)}>{m.retry}</button></p> : null}
    {data && (["en", "de", "es"] as const).map(language => <BoilerplateForm key={language} language={language} initial={data.boilerplates[language] || ""} locale={locale} />)}
  </section>;
}
