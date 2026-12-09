import { notFound, redirect } from "next/navigation";
import { serverApiFetch } from "@/lib/server-api";
import { ContentPanel, PageShell } from "@/components/PageShell";
import Calendar from "@/components/calendar/Calendar";
import { calendarMessages } from "@/lib/calendar";

export default async function CalendarPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const response = await serverApiFetch("/api/courses/calendar/access/");
  if (response.status === 401) redirect(`/${locale}?auth=login`);
  if (response.status === 403) notFound();
  if (!response.ok) throw new Error("Calendar access could not be checked");
  const access = await response.json();
  if (access.can_view !== true) notFound();
  const labels = calendarMessages(locale);
  return <PageShell title={labels.title} accent="blue" maxWidth="6xl">
    <ContentPanel>
      <details open>
        <summary className="cursor-pointer rounded text-xl font-semibold marker:text-[#c79a45] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-amber-600">
          {labels.title}
        </summary>
        <div className="mt-5 max-h-[70vh] overflow-auto rounded-xl border border-black/10 p-4" role="region" aria-label={labels.title} tabIndex={0}>
          <div className="min-w-[640px]">
            <Calendar locale={locale} isAdmin={access.is_admin === true} />
          </div>
        </div>
      </details>
    </ContentPanel>
  </PageShell>;
}
