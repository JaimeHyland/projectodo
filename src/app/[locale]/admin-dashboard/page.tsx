import { requireAdminDashboardAccess } from '@/lib/server-authorization';
import { serverApiFetch } from '@/lib/server-api';
import { CollapsibleSection } from '@/components/CollapsibleSection';
import { PageShell } from '@/components/PageShell';

import type {
  AdminUser,
  AdminBand,
  LessonLocation,
} from "@/types/admin";

import AdminUsersTable from "./AdminUsersTable";
import AdminLocationsTable, { type AppLocale } from "./AdminLocationsTable";
import AdminBandsTable from "./AdminBandsTable";
import PageContentEditor from "./PageContentEditor";
import GuestbookModeration from "@/components/GuestbookModeration";
import VideoManagement from "@/components/videos/VideoManagement";
import NewsManagement from "@/components/news/NewsManagement";
import PressManagement from "@/components/press/PressManagement";
import guestbookEn from "@/messages/guestbook/en.json";
import guestbookDe from "@/messages/guestbook/de.json";
import guestbookEs from "@/messages/guestbook/es.json";

import en from "@/messages/admin-dashboard/en.json";
import de from "@/messages/admin-dashboard/de.json";
import es from "@/messages/admin-dashboard/es.json";

interface AdminDashboardPageProps {
  params: Promise<{ locale: string }>;
}

type UserGroupCounts = {
  total: number;
  ordinary: number;
  superusers: number;
  webmasters: number;
  teachers: number;
  students: number;
  band_leaders: number;
  press: number;
};

type AdminUserListResponse = {
  users: AdminUser[];
};

type LocationsResponse = {
  locations: LessonLocation[];
};

type BandsResponse = {
  bands: AdminBand[];
};


async function getUserGroupCounts(): Promise<UserGroupCounts | null> {
  const response = await serverApiFetch("/api/auth/user-group-counts/");

  if (!response.ok) {
    const errorText = await response.text();
    console.error("user-group-counts failed", {
      status: response.status,
      statusText: response.statusText,
      body: errorText,
    });

    return null;
  }

  return response.json();
}

async function getAdminUsers(): Promise<AdminUser[] | null> {
  const response = await serverApiFetch("/api/auth/users/");

  if (!response.ok) {
    const errorText = await response.text();
    console.error("admin users failed", {
      status: response.status,
      statusText: response.statusText,
      body: errorText,
    });
    return null;
  }

  const data: AdminUserListResponse = await response.json();
  return data.users;
}

async function getGuestbookPendingCount(): Promise<number | null> {
  try {
    const response = await serverApiFetch("/api/guestbook/admin/pending-count/");
    if (!response.ok) return null;
    const data = await response.json();
    return Number.isInteger(data.pending_count) && data.pending_count >= 0 ? data.pending_count : null;
  } catch {
    // Unknown is not zero; the moderation listing can recover the count when opened.
    return null;
  }
}

export default async function AdminDashboardPage({ params }: AdminDashboardPageProps) {
  const { locale } = await params;
  const messages = locale === "de" ? de : locale === "es" ? es : en;

  await requireAdminDashboardAccess(locale);
  const guestbookMessages = (locale === "de" ? guestbookDe : locale === "es" ? guestbookEs : guestbookEn).guestbook;

  const counts = await getUserGroupCounts();
  const adminUsers = await getAdminUsers();
  const locations = await getLocations();
  const bands = await getAdminBands();
  const guestbookPendingCount = await getGuestbookPendingCount();

  const appLocale: AppLocale =
  locale === "de" || locale === "es" || locale === "en" ? locale : "en";

  return (
    <PageShell
      title={messages.titleAdminDashboard}
      meta={messages.descriptionAdminDashboard}
      metaClassName="hidden sm:block"
      metaInline
      accent="gray"
      maxWidth="6xl"
      density="compact"
      headerExtra={
        <CollapsibleSection
          title={messages.sectionUserStats}
          defaultOpen={false}
          variant="subbar"
        >
          {counts ? (
            <dl className="flex overflow-x-auto">
            {[
              [messages.totalUsers, counts.total],
              [messages.ordinary, counts.ordinary],
              [messages.superusers, counts.superusers],
              [messages.webmasters, counts.webmasters],
              [messages.teachers, counts.teachers],
              [messages.students, counts.students],
              [messages.bandLeaders, counts.band_leaders],
              [messages.press, counts.press],
            ].map(([label, value]) => (
              <div
                key={label}
                className="min-w-28 flex-1 border-r border-black/10 px-3 text-center first:pl-0 last:border-r-0 last:pr-0 sm:min-w-0 sm:px-2"
              >
                <dt className="flex min-h-6 items-center justify-center text-[0.68rem] font-semibold uppercase leading-tight tracking-wide text-[#68645e] sm:min-h-5 sm:text-[0.6rem]">
                  {label}
                </dt>
                <dd className="mt-0.5 text-lg font-bold leading-none text-[#292826] sm:text-base">
                  {value}
                </dd>
              </div>
            ))}
            </dl>
          ) : (
            <p className="text-sm text-red-700">{messages.couldNotLoadUserStats}</p>
          )}
        </CollapsibleSection>
      }
    >
      <div className="space-y-3">
      <GuestbookModeration locale={appLocale} messages={guestbookMessages} initialPendingCount={guestbookPendingCount} />
      <VideoManagement locale={appLocale} />
      <NewsManagement locale={appLocale} />
      <PressManagement locale={appLocale} />
      <CollapsibleSection title={messages.cms.title} defaultOpen={false} variant="admin">
        <PageContentEditor locale={appLocale} messages={messages.cms} />
      </CollapsibleSection>
      <CollapsibleSection title={messages.sectionUsers} defaultOpen={false} variant="admin">
        {adminUsers ? (
          <AdminUsersTable
          users={adminUsers}
          messages={messages}
        />
        ) : (
          <p>{messages.couldNotLoadUsers}</p>
        )}
      </CollapsibleSection>
      <CollapsibleSection title={messages.sectionLocations} defaultOpen={false} variant="admin">
        {locations ? (
          <AdminLocationsTable
            locations={locations}
            messages={messages}
            locale={appLocale}
          />
        ) : (
          <p>{messages.couldNotLoadLocations}</p>
        )}
      </CollapsibleSection>
      
      <CollapsibleSection title={messages.sectionBands} defaultOpen={false} variant="admin">
        {bands ? (
          <AdminBandsTable
          bands={bands}
          users={adminUsers ?? []}
          messages={messages}
          locale={locale}
          />
        ) : (
          <p>{messages.couldNotLoadBands}</p>
        )}
      </CollapsibleSection>
      </div>
    </PageShell>
  );
}

async function getLocations(): Promise<LessonLocation[] | null> {
  const response = await serverApiFetch("/api/courses/locations/");

  if (!response.ok) {
    return null;
  }

  const data: LocationsResponse = await response.json();
  return data.locations;
}

async function getAdminBands(): Promise<AdminBand[] | null> {
  const response = await serverApiFetch("/api/bands/admin/bands/");

  if (!response.ok) {
    const errorText = await response.text();
    console.error("admin bands failed", {
      status: response.status,
      statusText: response.statusText,
      body: errorText,
    });

    return null;
  }

  const data: BandsResponse = await response.json();
  return data.bands;
}
