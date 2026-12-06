import { getMarkRange } from "@tiptap/core";
import type { Mark } from "@tiptap/pm/model";
import { TextSelection, type EditorState } from "@tiptap/pm/state";
import { isHttpLink } from "./guestbook-content";

export function normaliseGreetingUrl(value: string): string | null {
  const input = value.trim();
  if (!input || /\\/u.test(input)) return null;
  // Do not interpret HTML references in a possible scheme/hostname as a
  // schemeless website. References in paths and query strings stay untouched.
  const prefix = input.split(/[/?]/u, 1)[0];
  if (/&(?:#(?:x[\da-f]+|\d+);?|[a-z][a-z\d]*;)/iu.test(prefix)) return null;
  if (/\p{Default_Ignorable_Code_Point}/u.test(prefix)) return null;
  // Account for percent-encoded scheme letters/separators without decoding
  // actual URL paths (which could change the destination).
  const schemeProbe = prefix.replace(/%([\da-f]{2})/giu, (_, hex: string) => String.fromCharCode(parseInt(hex, 16)));
  if (schemeProbe !== prefix && /^[a-z][a-z\d+.-]*:/iu.test(schemeProbe)) return null;
  let href = input;
  if (!/^https?:\/\//i.test(input)) {
    // A hostname with a numeric port is not a URI scheme.
    const hostPort = /^(?:localhost|[^/?#:\s]+\.[^/?#:\s]+):\d+(?:[/?#]|$)/iu.test(input);
    if ((!hostPort && /^[a-z][a-z\d+.-]*:/i.test(input)) || /^[/?#]/u.test(input)) return null;
    href = `https://${input}`;
  }
  return isHttpLink(href) ? href : null;
}

export function greetingLinkDraft(state: EditorState) {
  const { from, to, $from } = state.selection;
  const link = state.schema.marks.link;
  const range = getMarkRange($from, link);
  const editing = Boolean(range && to <= range.to);
  const selection = editing && range ? range : { from, to };
  const href = editing ? state.doc.nodeAt(selection.from)?.marks.find(mark => mark.type === link)?.attrs.href : "";
  return { ...selection, editing, marker: state.doc.textBetween(selection.from, selection.to, "\n"), href: String(href ?? "") };
}

export type GreetingLinkDraft = ReturnType<typeof greetingLinkDraft>;

const markerSegmenter = new Intl.Segmenter(undefined, { granularity: "grapheme" });
function markerCharacters(text: string): string[] {
  return Array.from(markerSegmenter.segment(text), part => part.segment);
}

export function greetingLinkTransaction(state: EditorState, range: Pick<GreetingLinkDraft, "from" | "to">, marker: string, href: string) {
  if (!marker.trim() || !isHttpLink(href)) return null;
  const { from, to } = range;
  const tr = state.tr;
  const link = state.schema.marks.link.create({ href });
  let cursor = to;
  if (state.doc.textBetween(from, to, "\n") === marker) {
    // Keep existing inline formatting when only the destination changes.
    tr.addMark(from, to, link);
  } else {
    const runs: { length: number; marks: readonly Mark[] }[] = [];
    if (from < to) state.doc.nodesBetween(from, to, (node, position) => {
      if (!node.isText) return;
      const text = node.text!.slice(Math.max(0, from - position), Math.min(node.nodeSize, to - position));
      runs.push({ length: markerCharacters(text).length, marks: node.marks });
    });
    if (runs.length) {
      // Map original run boundaries proportionally onto replacement graphemes.
      // Longer/shorter markers keep the run order without splitting emoji.
      const characters = markerCharacters(marker);
      const total = runs.reduce((sum, run) => sum + run.length, 0);
      let consumed = 0;
      let start = 0;
      const nodes = runs.flatMap(run => {
        consumed += run.length;
        const end = Math.round(consumed / total * characters.length);
        const text = characters.slice(start, end).join("");
        start = end;
        return text ? [state.schema.text(text, link.addToSet(run.marks))] : [];
      });
      tr.replaceWith(from, to, nodes);
    } else {
      const marks = state.storedMarks ?? state.doc.nodeAt(from)?.marks ?? state.doc.resolve(from).marks();
      tr.replaceWith(from, to, state.schema.text(marker, link.addToSet(marks)));
    }
    cursor = from + marker.length;
  }
  return tr.setSelection(TextSelection.create(tr.doc, cursor)).setStoredMarks(null).scrollIntoView();
}
