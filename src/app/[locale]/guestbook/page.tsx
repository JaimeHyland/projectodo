import { getCurrentUser } from "@/lib/server-authorization";
import en from "@/messages/guestbook/en.json";
import de from "@/messages/guestbook/de.json";
import es from "@/messages/guestbook/es.json";
import { ContentPanel, PageShell } from "@/components/PageShell";
import Guestbook from "@/components/Guestbook";

export default async function GuestbookPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const messages = locale === "de" ? de : locale === "es" ? es : en;
  const user = await getCurrentUser();
  return <PageShell title={messages.titleGuestbook} accent="orange" maxWidth="4xl">
    <ContentPanel><Guestbook locale={locale} messages={messages.guestbook} canSubmit={!!user} /></ContentPanel>
  </PageShell>;
}
