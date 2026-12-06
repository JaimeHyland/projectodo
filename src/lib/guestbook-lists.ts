import type { Command } from "@tiptap/core";

export type GreetingListType = "bulletList" | "orderedList";

export function toggleGreetingList(type: GreetingListType): Command {
  return ({ tr, chain }) => {
    const { $from, $to } = tr.selection;
    // Native toggleList switches the whole parent list. Split only that list
    // around the selected items first, keeping their nesting and inline marks.
    for (let depth = $from.depth; depth > 0; depth--) {
      const list = $from.node(depth);
      if (!["bulletList", "orderedList"].includes(list.type.name)) continue;
      if (list.type.name !== type && $to.pos <= $from.end(depth)) {
        const range = $from.blockRange($to, node => node === list);
        if (range) {
          // Split the end first so the original start position stays valid.
          if (range.end < $from.end(depth)) {
            const suffix = list.type.name === "orderedList"
              ? [{ type: list.type, attrs: { ...list.attrs, start: list.attrs.start + range.endIndex } }]
              : undefined;
            tr.split(range.end, 1, suffix);
          }
          if (range.start > $from.start(depth)) tr.split(range.start);
        }
      }
      break;
    }
    // A fresh chain reads the mapped selection after the splits. Standard
    // Tiptap wrapping/lifting/toggling still handles that selection.
    return chain().toggleList(type, "listItem").run();
  };
}
