"use client";

import { useCallback, useState } from "react";
import { CollapsibleSection } from "@/components/CollapsibleSection";
import Guestbook from "@/components/Guestbook";
import type en from "@/messages/guestbook/en.json";

export default function GuestbookModeration({ locale, messages, initialPendingCount }: {
  locale: string; messages: typeof en.guestbook; initialPendingCount: number | null;
}) {
  const [count, setCount] = useState({ initial: initialPendingCount, value: initialPendingCount });
  // Accept a fresh server count on dashboard refresh without losing live action updates.
  if (count.initial !== initialPendingCount) {
    setCount({ initial: initialPendingCount, value: initialPendingCount });
  }
  const updateCount = useCallback((value: number) => {
    setCount(current => current.value === value ? current : { ...current, value });
  }, []);
  const title = count.value === null ? messages.moderation : `${messages.moderation} (${count.value})`;

  return <CollapsibleSection title={title} defaultOpen={false} variant="admin">
    <Guestbook locale={locale} messages={messages} moderate onPendingCountChange={updateCount} />
  </CollapsibleSection>;
}
