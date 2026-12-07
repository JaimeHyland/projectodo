"use client";

import dynamic from "next/dynamic";
import { Smile } from "lucide-react";
import { useRef, useState } from "react";
import type guestbook from "@/messages/guestbook/en.json";
import type en from "@/messages/videos/en.json";
import { videoInput } from "./VideoPagination";

const GreetingEmojiPicker = dynamic(() => import("@/components/GreetingEmojiPicker"), { ssr: false });

export default function VideoTextEntry({ id, label, value, onChange, multiline = false, limit, language, locale, messages: m, editorMessages }: {
  id: string; label: string; value: string; onChange: (value: string) => void; multiline?: boolean;
  limit: number; language: string; locale: string; messages: typeof en; editorMessages: typeof guestbook.guestbook.editor;
}) {
  const field = useRef<HTMLInputElement | HTMLTextAreaElement>(null);
  const anchor = useRef<HTMLButtonElement>(null);
  const selection = useRef({ from: 0, to: 0 });
  const [emojiOpen, setEmojiOpen] = useState(false);
  const count = Array.from(value).length;
  const props = { id, value, lang: language, "aria-describedby": `${id}-count`, "aria-invalid": count > limit,
    onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => onChange(event.target.value),
    className: `${videoInput} focus:ring-2 focus:ring-amber-600`,
  };
  return <div className="space-y-2">
    <label htmlFor={id} className="block text-sm font-semibold">{label}</label>
    {multiline ? <textarea {...props} ref={element => { field.current = element; }} rows={5} />
      : <input {...props} ref={element => { field.current = element; }} type="text" />}
    <div className="flex items-center justify-between gap-2">
      <button ref={anchor} type="button" title={editorMessages.emoji} aria-label={`${editorMessages.emoji}: ${label}`}
        aria-expanded={emojiOpen} aria-controls={emojiOpen ? `${id}-emoji` : undefined}
        className="inline-flex h-10 w-10 items-center justify-center rounded border border-black/20 bg-white focus-visible:outline-amber-600"
        onClick={() => {
          selection.current = { from: field.current?.selectionStart ?? value.length, to: field.current?.selectionEnd ?? value.length };
          setEmojiOpen(open => !open);
        }}><Smile aria-hidden="true" size={24} strokeWidth={1.75} /></button>
      <p id={`${id}-count`} className={`text-xs ${count > limit ? "text-red-700" : "text-[#68645e]"}`}>
        {m.characters.replace("{count}", String(count)).replace("{limit}", String(limit))}</p>
    </div>
    {emojiOpen && <GreetingEmojiPicker id={`${id}-emoji`} anchor={anchor} locale={locale} messages={editorMessages}
      onClose={() => { setEmojiOpen(false); anchor.current?.focus(); }} onSelect={emoji => {
        const { from, to } = selection.current;
        onChange(value.slice(0, from) + emoji + value.slice(to));
        setEmojiOpen(false);
        requestAnimationFrame(() => { field.current?.focus(); field.current?.setSelectionRange(from + emoji.length, from + emoji.length); });
      }} />}
  </div>;
}
