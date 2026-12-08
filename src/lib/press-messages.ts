import en from "@/messages/press/en.json";
import de from "@/messages/press/de.json";
import es from "@/messages/press/es.json";

export type PressMessages = typeof en;
export function pressMessages(locale: string): PressMessages {
  return locale === "de" ? de : locale === "es" ? es : en;
}
