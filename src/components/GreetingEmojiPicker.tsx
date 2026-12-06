"use client";

import EmojiPicker from "emoji-picker-react";
import { useLayoutEffect, useRef, type RefObject } from "react";
import { createPortal } from "react-dom";
import type en from "@/messages/guestbook/en.json";

// Stable loaders use the package's supported asynchronous dataset API.
const datasets = {
  en: () => import("emoji-picker-react/data/emojis-en"),
  de: () => import("emoji-picker-react/data/emojis-de"),
  es: () => import("emoji-picker-react/data/emojis-es"),
};

export default function GreetingEmojiPicker({ id, anchor, locale, messages: m, onSelect, onClose }: {
  id: string; anchor: RefObject<HTMLButtonElement | null>; locale: string;
  messages: typeof en.guestbook.editor; onSelect: (emoji: string) => void; onClose: () => void;
}) {
  const popup = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  useLayoutEffect(() => { close.current = onClose; }, [onClose]);

  useLayoutEffect(() => {
    function position() {
      const element = popup.current;
      const button = anchor.current;
      if (!element || !button) return;
      const viewport = window.visualViewport;
      const width = viewport?.width ?? window.innerWidth;
      const height = viewport?.height ?? window.innerHeight;
      const offsetTop = viewport?.offsetTop ?? 0;
      const offsetLeft = viewport?.offsetLeft ?? 0;
      const rect = button.getBoundingClientRect();
      const below = height + offsetTop - rect.bottom - 16;
      const above = rect.top - offsetTop - 16;
      const down = below >= Math.min(420, above);
      const popupHeight = Math.min(420, Math.max(160, down ? below : above));
      const popupWidth = Math.min(350, width - 16);
      Object.assign(element.style, {
        width: `${popupWidth}px`, height: `${popupHeight}px`,
        left: `${Math.max(offsetLeft + 8, Math.min(rect.left, offsetLeft + width - popupWidth - 8))}px`,
        top: `${Math.max(offsetTop + 8, down ? rect.bottom + 8 : rect.top - popupHeight - 8)}px`,
      });
    }
    function outside(event: PointerEvent) {
      if (event.target instanceof Node && !popup.current?.contains(event.target) && !anchor.current?.contains(event.target)) {
        // Keep the outside click's normal focus behaviour.
        close.current();
      }
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") { event.preventDefault(); event.stopPropagation(); close.current(); }
    }
    position();
    window.addEventListener("resize", position);
    window.addEventListener("scroll", position, true);
    window.visualViewport?.addEventListener("resize", position);
    window.visualViewport?.addEventListener("scroll", position);
    document.addEventListener("pointerdown", outside);
    document.addEventListener("keydown", escape, true);
    return () => {
      window.removeEventListener("resize", position);
      window.removeEventListener("scroll", position, true);
      window.visualViewport?.removeEventListener("resize", position);
      window.visualViewport?.removeEventListener("scroll", position);
      document.removeEventListener("pointerdown", outside);
      document.removeEventListener("keydown", escape, true);
    };
  }, [anchor]);

  // A body portal escapes the Guestbook's collapsible/overflow containers.
  return createPortal(<div ref={popup} id={id} role="dialog" aria-label={m.emojiPicker} lang={locale}
    className="fixed z-50 flex flex-col overflow-hidden rounded-lg border border-black/20 bg-white shadow-xl">
    <div className="flex shrink-0 items-center justify-between gap-2 px-3 py-1 text-sm">
      <span>{m.emojiPicker}</span>
      <button type="button" aria-label={m.cancel} className="rounded px-2 py-1 focus-visible:outline-amber-600" onClick={onClose}>×</button>
    </div>
    <div className="min-h-0 flex-1">
      <EmojiPicker emojiData={datasets[locale as keyof typeof datasets] ?? datasets.en}
        labels={m.emojiLabels} emojiStyle="native" theme="light" suggestedEmojisMode="recent"
        autoFocusSearch width="100%" height="100%" previewConfig={{ showPreview: false }}
        onEmojiClick={data => onSelect(data.emoji)} />
    </div>
  </div>, document.body);
}
