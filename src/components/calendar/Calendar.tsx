"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import themePlugin from "@fullcalendar/react/themes/monarch";
import dayGridPlugin from "@fullcalendar/react/daygrid";
import timeGridPlugin from "@fullcalendar/react/timegrid";
import listPlugin from "@fullcalendar/react/list";
import deLocale from "@fullcalendar/react/locales/de";
import esLocale from "@fullcalendar/react/locales/es";
import { calendarEvents, calendarMessages, calendarRequest, type CalendarEntry, type CalendarFilters } from "@/lib/calendar";
import "@fullcalendar/react/skeleton.css";
import "@fullcalendar/react/themes/monarch/theme.css";
import "@fullcalendar/react/themes/monarch/palettes/blue.css";

const plugins = [themePlugin, dayGridPlugin, timeGridPlugin, listPlugin];
const locales = [deLocale, esLocale];
const filterKeys = ["teacher", "participant", "course", "location"] as const;

export default function Calendar({ locale, isAdmin }: { locale: string; isAdmin: boolean }) {
  const labels = calendarMessages(locale);
  const [range, setRange] = useState<{ start: string; end: string } | null>(null);
  const [entries, setEntries] = useState<CalendarEntry[]>([]);
  const [choices, setChoices] = useState<CalendarFilters | null>(null);
  const [filters, setFilters] = useState({ teacher: "", participant: "", course: "", location: "" });
  const [error, setError] = useState<string | null>(null);
  const [filterError, setFilterError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [selected, setSelected] = useState<CalendarEntry | null>(null);
  const details = useRef<HTMLElement>(null);
  const eventElement = useRef<HTMLElement | null>(null);
  const beginLoad = () => {
    setLoading(true); setError(null); setSelected(null); setEntries([]);
  };

  useEffect(() => {
    if (!isAdmin) return;
    const controller = new AbortController();
    calendarRequest<CalendarFilters>("filters", new URLSearchParams(), controller.signal)
      .then(data => { if (!controller.signal.aborted) setChoices(data); }).catch(err => {
        if (!controller.signal.aborted) { setChoices(null); setFilterError(err.message); }
      });
    return () => controller.abort();
  }, [isAdmin, attempt]);

  useEffect(() => {
    if (!range) return;
    const controller = new AbortController();
    const query = new URLSearchParams(range);
    if (isAdmin) for (const key of filterKeys) if (filters[key]) query.set(key, filters[key]);
    calendarRequest<{ entries: CalendarEntry[] }>("entries", query, controller.signal)
      .then(data => { if (!controller.signal.aborted) setEntries(data.entries); })
      .catch(err => { if (!controller.signal.aborted) setError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [range, filters, isAdmin, attempt]);

  useEffect(() => { if (selected) details.current?.focus(); }, [selected]);
  const events = useMemo(() => calendarEvents(entries, labels.cancelled), [entries, labels.cancelled]);
  const dateTime = (value: string) => new Intl.DateTimeFormat(locale, {
    dateStyle: "medium", timeStyle: "short", timeZone: "Europe/Berlin",
  }).format(new Date(value));

  const visibleError = error ?? filterError;
  if (visibleError === "denied") return <p role="alert">{labels.denied}</p>;
  return <div className="projectodo-calendar space-y-4">
    <p className="text-sm text-[#68645e]">{labels.timezone}</p>
    {isAdmin && choices && <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {filterKeys.map(key => <label key={key} className="text-sm font-semibold">
        {labels[key]}
        <select className="mt-1 block w-full rounded border border-gray-300 bg-white p-2 font-normal"
          value={filters[key]} onChange={event => {
            beginLoad(); setFilters(previous => ({ ...previous, [key]: event.target.value }));
          }}>
          <option value="">{labels.all}</option>
          {choices[key].map(choice => <option key={choice.id} value={choice.id}>{choice.name}</option>)}
        </select>
      </label>)}
    </div>}
    <div aria-live="polite" role="status">{loading ? labels.loading : !visibleError && !entries.length ? labels.empty : ""}</div>
    {visibleError && <div role="alert"><p>{labels.error}</p><button className="admin-button admin-button-secondary mt-2"
      onClick={() => { beginLoad(); setFilterError(null); setAttempt(value => value + 1); }}>{labels.retry}</button></div>}
    {selected && <section ref={details} tabIndex={-1} aria-label={labels.details}
      className="rounded-lg border border-black/15 bg-[#f5f2eb] p-4 outline-offset-2">
      <h2 className="text-lg font-semibold">{selected.title}</h2>
      {selected.cancelled && <p className="font-semibold">{labels.cancelled}</p>}
      <p><time dateTime={selected.start}>{dateTime(selected.start)}</time> – <time dateTime={selected.end}>{dateTime(selected.end)}</time></p>
      <p>{labels.teacher}: {selected.teacher?.name ?? labels.unassigned}</p>
      <p>{labels.location}: {selected.location.name}{selected.place ? ` / ${selected.place.name}` : ""}</p>
      {selected.my_participation && <p>{labels.myParticipation}</p>}
      {selected.participants && <><h3 className="mt-2 font-semibold">{labels.participants}</h3>
        <ul className="list-inside list-disc">{selected.participants.map(person => <li key={person.id}>{person.name}</li>)}</ul></>}
      <button className="admin-button admin-button-secondary mt-3" onClick={() => {
        setSelected(null); eventElement.current?.focus();
      }}>{labels.close}</button>
    </section>}
    <FullCalendar plugins={plugins} locales={locales} locale={locale} timeZone="Europe/Berlin"
      initialView="timeGridWeek" firstDay={1} height="auto" allDaySlot={false}
      toolbarClass="calendar-toolbar" toolbarTitleClass="calendar-toolbar-title"
      editable={false} selectable={false} eventInteractive={true} nowIndicator={true}
      headerToolbar={{ left: "prev,next today", center: "title", right: "dayGridMonth,timeGridWeek,timeGridDay,listWeek" }}
      todayText={labels.today} monthText={labels.month} weekTextLong={labels.week} dayText={labels.day} listText={labels.list}
      prevHint={labels.previous} nextHint={labels.next}
      events={events}
      datesSet={info => {
        const next = { start: info.startStr.slice(0, 10), end: info.endStr.slice(0, 10) };
        if (range?.start !== next.start || range.end !== next.end) {
          beginLoad(); setRange(next);
        }
      }}
      eventClick={info => {
        eventElement.current = info.el;
        setSelected(info.event.extendedProps.entry as CalendarEntry);
      }}
      eventContent={info => <span className="block overflow-hidden px-1 text-xs">
        <strong>{info.timeText} {info.event.title}</strong>
        <span className="block">{(info.event.extendedProps.entry as CalendarEntry).teacher?.name ?? labels.unassigned}</span>
      </span>}
    />
  </div>;
}
