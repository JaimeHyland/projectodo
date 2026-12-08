"use client";

import { useCallback, useState, type ComponentProps } from "react";
import { CollapsibleSection } from "@/components/CollapsibleSection";
import NewsAdmin from "./NewsAdmin";

export default function NewsModeration({ initialUnpublishedCount, ...props }: Omit<ComponentProps<typeof NewsAdmin>, "onUnpublishedCountChange"> & {
  initialUnpublishedCount: number | null;
}) {
  const [count, setCount] = useState({ initial: initialUnpublishedCount, value: initialUnpublishedCount });
  if (count.initial !== initialUnpublishedCount) setCount({ initial: initialUnpublishedCount, value: initialUnpublishedCount });
  const updateCount = useCallback((value: number) => {
    setCount(current => current.value === value ? current : { ...current, value });
  }, []);
  const title = count.value === null ? props.messages.management : `${props.messages.management} (${count.value})`;
  return <CollapsibleSection title={title} defaultOpen={false} variant="admin">
    <NewsAdmin {...props} onUnpublishedCountChange={updateCount} />
  </CollapsibleSection>;
}
