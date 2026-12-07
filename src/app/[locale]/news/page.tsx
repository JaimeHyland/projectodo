import News from "@/components/news/News";
import en from "@/messages/news/en.json";
import de from "@/messages/news/de.json";
import es from "@/messages/news/es.json";
import { ContentPanel, PageShell } from "@/components/PageShell";

interface NewsPageProps {
  params: Promise<{ locale: string }>;
}


export default async function NewsPage({ params }: NewsPageProps) {
  const { locale } = await params;

  const messages = locale === "de" ? de : locale === "es" ? es : en;

  return (
    <PageShell title={messages.titleNews} accent="blue" maxWidth="4xl">
      <ContentPanel className="bg-[#e8f2f6]"><News locale={locale} messages={messages.news} /></ContentPanel>
    </PageShell>
  );
}
