import { CollapsibleSection } from "@/components/CollapsibleSection";
import VideoManager from "./VideoManager";
import en from "@/messages/videos/en.json";
import de from "@/messages/videos/de.json";
import es from "@/messages/videos/es.json";
import guestbookEn from "@/messages/guestbook/en.json";
import guestbookDe from "@/messages/guestbook/de.json";
import guestbookEs from "@/messages/guestbook/es.json";

export default function VideoManagement({ locale }: { locale: string }) {
  const messages = locale === "de" ? de : locale === "es" ? es : en;
  const editorMessages = (locale === "de" ? guestbookDe : locale === "es" ? guestbookEs : guestbookEn).guestbook.editor;
  return <CollapsibleSection title={messages.management} defaultOpen={false} variant="admin">
    <VideoManager locale={locale} messages={messages} editorMessages={editorMessages} />
  </CollapsibleSection>;
}
