import type en from "@/messages/news/en.json";

export const newsButton = "rounded border border-black/20 bg-white px-3 py-2 text-sm disabled:opacity-50";
export const newsInput = "w-full min-w-0 rounded border border-black/20 bg-white px-3 py-2 text-sm";

export default function NewsPagination({ page, pages, disabled = false, onChange, messages: m }: {
  page: number; pages: number; disabled?: boolean; onChange: (page: number) => void; messages: typeof en.news;
}) {
  if (pages <= 1) return null;
  return <nav aria-label={m.pagination} className="flex flex-wrap items-center gap-3">
    <button type="button" className={newsButton} disabled={disabled || page <= 1} onClick={() => onChange(page - 1)}>{m.previous}</button>
    <span>{m.page} {page} / {pages}</span>
    <button type="button" className={newsButton} disabled={disabled || page >= pages} onClick={() => onChange(page + 1)}>{m.next}</button>
  </nav>;
}
