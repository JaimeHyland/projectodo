"use client";

import en from "@/messages/guestbook/en.json";
import de from "@/messages/guestbook/de.json";
import es from "@/messages/guestbook/es.json";
import { pressMessages } from "@/lib/press-messages";
import PressBodyEditor from "./PressBodyEditor";

export default function PressEditor({ id, value, onChange, disabled, locale }: {
  id: string; value: string; onChange: (html: string) => void; disabled: boolean; locale: string;
}) {
  const messages = (locale === "de" ? de : locale === "es" ? es : en).guestbook;
  return <PressBodyEditor id={id} value={value} onChange={onChange} disabled={disabled} locale={locale}
    messages={messages} pressMessages={pressMessages(locale)} />;
}
