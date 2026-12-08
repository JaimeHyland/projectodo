import { requirePressAccess } from '@/lib/server-authorization';
import Press from '@/components/press/Press';
import { pressMessages } from '@/lib/press-messages';
import { ContentPanel, PageShell } from "@/components/PageShell";


interface PressPageProps {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ release?: string }>;
}

export default async function PressPage({ params, searchParams }: PressPageProps) {
  const { locale } = await params;
  await requirePressAccess(locale);

  const messages = pressMessages(locale);
  const { release } = await searchParams;
  const releaseId = release && /^[0-9a-f-]{36}$/i.test(release) ? release : undefined;

  return (
  
    <PageShell title={messages.titlePress} accent="purple" maxWidth="4xl">
      <ContentPanel className="min-h-40 bg-[#eeeaf3]"><Press key={`${locale}:${releaseId ?? ''}`} locale={locale} releaseId={releaseId} /></ContentPanel>
    </PageShell>
  )
}
