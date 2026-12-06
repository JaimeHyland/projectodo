import assert from "node:assert/strict";
import { test } from "node:test";
import { Editor, type JSONContent } from "@tiptap/core";
import StarterKit from "@tiptap/starter-kit";
import { toggleGreetingList, type GreetingListType } from "../src/lib/guestbook-lists";

const paragraph = (text: string, marks?: JSONContent["marks"]): JSONContent => ({
  type: "paragraph", content: [{ type: "text", text, ...(marks ? { marks } : {}) }],
});
const list = (type: GreetingListType, ...items: JSONContent[]): JSONContent => ({
  type, ...(type === "orderedList" ? { attrs: Object.assign(Object.create(null), { start: 1, type: null }) } : {}),
  content: items.map(item => ({ type: "listItem", content: [item] })),
});
function editorWith(...content: JSONContent[]) {
  return new Editor({ element: null, extensions: [StarterKit.configure({
    heading: false, blockquote: false, code: false, codeBlock: false,
    horizontalRule: false, strike: false, trailingNode: false,
  })], content: { type: "doc", content } });
}
function position(editor: Editor, text: string, offset = 0): number {
  let result: number | undefined;
  editor.state.doc.descendants((node, pos) => {
    if (node.isText && node.text === text) result = pos + offset;
  });
  assert.notEqual(result, undefined, `Text not found: ${text}`);
  return result!;
}
function toggle(editor: Editor, type: GreetingListType) {
  assert.equal(editor.commands.command(toggleGreetingList(type)), true);
}

for (const type of ["bulletList", "orderedList"] as const) {
  test(`${type}: exact Hyland example leaves introduction outside four distinct list items`, t => {
    const introduction = paragraph("This is the Hyland family:");
    const names = ["Annett", "Jaime", "Lily", "Jim"].map(name => paragraph(name));
    const editor = editorWith(introduction, ...names);
    t.after(() => editor.destroy());
    const from = position(editor, "Annett");
    const to = position(editor, "Jim", "Jim".length);
    editor.commands.setTextSelection({ from, to });
    const selected = editor.state.doc.textBetween(from, to, "\n");
    assert.equal(selected, "Annett\nJaime\nLily\nJim");
    toggle(editor, type);
    assert.deepEqual(editor.getJSON().content, [introduction, list(type, ...names)]);
    assert.equal(editor.state.doc.child(1).childCount, 4);
    assert.deepEqual(Array.from({ length: 4 }, (_, index) => editor.state.doc.child(1).child(index).textContent),
      ["Annett", "Jaime", "Lily", "Jim"]);
    assert.equal(editor.state.doc.textBetween(0, editor.state.doc.content.size, "\n"),
      "This is the Hyland family:\nAnnett\nJaime\nLily\nJim");
  });

  test(`${type}: cursor converts only its paragraph, preserves formatting and toggles off`, t => {
    const before = paragraph("before"), middle = paragraph("middle", [{ type: "bold" }, { type: "italic" }]), after = paragraph("after");
    const editor = editorWith(before, middle, after);
    t.after(() => editor.destroy());
    const original = editor.getJSON();
    editor.commands.setTextSelection(position(editor, "middle", 2));
    toggle(editor, type);
    assert.deepEqual(editor.getJSON().content, [before, list(type, middle), after]);
    assert.equal(editor.state.selection.empty, true);
    assert.equal(editor.state.selection.$from.parentOffset, 2);
    toggle(editor, type);
    assert.deepEqual(editor.getJSON(), original);
    assert.equal(editor.state.selection.$from.parentOffset, 2);
  });

  test(`${type}: partial text selection converts only covered paragraphs and preserves selection`, t => {
    const before = paragraph("before"), second = paragraph("second", [{ type: "underline" }]), third = paragraph("third"), after = paragraph("after");
    const editor = editorWith(before, second, third, after);
    t.after(() => editor.destroy());
    // Backward selection spanning parts of two paragraphs.
    editor.commands.setTextSelection({ from: position(editor, "third", 3), to: position(editor, "second", 2) });
    const selected = editor.state.doc.textBetween(editor.state.selection.from, editor.state.selection.to, "\n");
    toggle(editor, type);
    assert.deepEqual(editor.getJSON().content, [before, list(type, second, third), after]);
    assert.equal(editor.state.doc.textBetween(editor.state.selection.from, editor.state.selection.to, "\n"), selected);
    assert.ok(editor.state.selection.anchor > editor.state.selection.head);
  });
}

test("switching list types changes only the selected items, in both directions", t => {
  for (const [source, target] of [["bulletList", "orderedList"], ["orderedList", "bulletList"]] as const) {
    const before = paragraph("before"), first = paragraph("first"), second = paragraph("second", [{ type: "bold" }]), third = paragraph("third"), last = paragraph("last"), after = paragraph("after");
    const editor = editorWith(before, list(source, first, second, third, last), after);
    t.after(() => editor.destroy());
    editor.commands.setTextSelection({ from: position(editor, "second", 1), to: position(editor, "third", 2) });
    toggle(editor, target);
    const suffix = list(source, last);
    if (source === "orderedList") suffix.attrs!.start = 4;
    assert.deepEqual(editor.getJSON().content, [before, list(source, first), list(target, second, third), suffix, after]);
    assert.equal(editor.state.selection.$from.parentOffset, 1);
    assert.equal(editor.state.selection.$to.parentOffset, 2);
  }
});

test("nested list switching preserves unselected items at their existing depth", t => {
  const first = paragraph("first"), middle = paragraph("middle"), last = paragraph("last");
  const outer: JSONContent = { type: "bulletList", content: [
    { type: "listItem", content: [paragraph("outer"), list("bulletList", first, middle, last)] },
    { type: "listItem", content: [paragraph("end")] },
  ] };
  const editor = editorWith(paragraph("before"), outer, paragraph("after"));
  t.after(() => editor.destroy());
  editor.commands.setTextSelection(position(editor, "middle", 2));
  toggle(editor, "orderedList");
  const result = editor.getJSON() as JSONContent;
  assert.deepEqual(result.content?.[1].content?.[0].content, [
    paragraph("outer"), list("bulletList", first), list("orderedList", middle), list("bulletList", last),
  ]);
  assert.equal(editor.state.doc.textContent, "beforeouterfirstmiddlelastendafter");
});

test("conversion leaves separated existing lists and surrounding paragraphs intact", t => {
  const existing = list("orderedList", paragraph("existing"));
  const separator = paragraph("separator"), affected = paragraph("affected"), after = paragraph("after");
  const editor = editorWith(existing, separator, affected, after);
  t.after(() => editor.destroy());
  editor.commands.setTextSelection(position(editor, "affected", 3));
  toggle(editor, "bulletList");
  assert.deepEqual(editor.getJSON().content, [existing, separator, list("bulletList", affected), after]);
});
