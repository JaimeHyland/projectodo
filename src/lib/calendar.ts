import en from "@/messages/calendar/en.json";
import de from "@/messages/calendar/de.json";
import es from "@/messages/calendar/es.json";
import { apiUrl } from "@/lib/api";

export const calendarMessages = (locale: string): typeof en => locale === "de" ? de : locale === "es" ? es : en;
export type CalendarPerson = { id: number; name: string };
export type CalendarEntry = {
  id: number; title: string; course_id: number; course_status: string;
  start: string; end: string; cancelled: boolean;
  teacher: CalendarPerson | null; location: CalendarPerson; place: { name: string } | null;
  my_participation: boolean; participants?: CalendarPerson[];
};
export type CalendarFilters = Record<"teacher" | "participant" | "course" | "location", CalendarPerson[]>;

export async function calendarRequest<T>(path: string, query: URLSearchParams, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${apiUrl(`courses/calendar/${path}`)}?${query}`, {
    credentials: "include", cache: "no-store", signal,
  });
  if (!response.ok) throw new Error(response.status === 401 || response.status === 403 ? "denied" : "error");
  return response.json();
}

export function calendarEvents(entries: CalendarEntry[], cancelledLabel: string) {
  return entries.map(entry => ({
    id: String(entry.id), title: `${entry.cancelled ? `${cancelledLabel}: ` : ""}${entry.title}`,
    start: entry.start, end: entry.end,
    backgroundColor: entry.cancelled ? "#68645e" : entry.my_participation ? "#55732d" : "#38647a",
    borderColor: "transparent", extendedProps: { entry },
  }));
}
