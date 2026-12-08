import { serverApiFetch } from "@/lib/server-api";
import NewsModeration from "./NewsModeration";
import en from "@/messages/news/en.json";
import de from "@/messages/news/de.json";
import es from "@/messages/news/es.json";
import guestbookEn from "@/messages/guestbook/en.json";
import guestbookDe from "@/messages/guestbook/de.json";
import guestbookEs from "@/messages/guestbook/es.json";

export default async function NewsManagement({ locale }: { locale: string }) {
  const messages = (locale === "de" ? de : locale === "es" ? es : en).news;
  const editorMessages = (locale === "de" ? guestbookDe : locale === "es" ? guestbookEs : guestbookEn).guestbook;
  let initialUnpublishedCount: number | null = null;
  try {
    const response = await serverApiFetch("/api/news/admin/unpublished-count/");
    if (response.ok) {
      const data = await response.json();
      if (Number.isInteger(data.unpublished_count) && data.unpublished_count >= 0) initialUnpublishedCount = data.unpublished_count;
    }
  } catch {
    // Unknown is not zero; opening the management list can recover the count.
  }
  return <NewsModeration locale={locale} messages={messages} editorMessages={editorMessages}
    initialUnpublishedCount={initialUnpublishedCount} />;
}
