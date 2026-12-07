import { ContentPanel, PageShell } from "@/components/PageShell";
import Videos from "@/components/videos/Videos";
import en from "@/messages/videos/en.json";
import de from "@/messages/videos/de.json";
import es from "@/messages/videos/es.json";
import { Suspense } from "react";

export default async function VideosPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const messages = locale === "de" ? de : locale === "es" ? es : en;
  return <PageShell title={messages.title} accent="blue" maxWidth="4xl">
    <ContentPanel><Suspense fallback={<p role="status">{messages.loading}</p>}><Videos locale={locale} messages={messages} /></Suspense></ContentPanel>
  </PageShell>;
}
