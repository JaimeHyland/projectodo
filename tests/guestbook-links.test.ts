import assert from "node:assert/strict";
import { test } from "node:test";
import { Schema } from "@tiptap/pm/model";
import { EditorState, TextSelection } from "@tiptap/pm/state";
import { greetingLinkDraft, greetingLinkTransaction, normaliseGreetingUrl } from "../src/lib/guestbook-links";
import en from "../src/messages/guestbook/en.json";
import de from "../src/messages/guestbook/de.json";
import es from "../src/messages/guestbook/es.json";

const schema = new Schema({
  nodes: { doc: { content: "paragraph+" }, paragraph: { content: "text*" }, text: {} },
  marks: { bold: {}, italic: {}, link: { attrs: { href: {} }, inclusive: false } },
});
function state(text = "before after", from = 8, to = from) {
  const doc = schema.node("doc", null, [schema.node("paragraph", null, text ? schema.text(text) : undefined)]);
  return EditorState.create({ doc, selection: TextSelection.create(doc, from, to) });
}

test("URL prefixing preserves explicit HTTP(S), including casing, paths and ports", () => {
  for (const [input, expected] of [
    ["example.com", "https://example.com"], [" example.com/path?q=1#part ", "https://example.com/path?q=1#part"],
    ["example.com:8080/path", "https://example.com:8080/path"],
    ["http://example.com", "http://example.com"], ["https://example.com", "https://example.com"],
    ["HTTP://example.com/path", "HTTP://example.com/path"], ["HtTpS://example.com", "HtTpS://example.com"],
  ]) assert.equal(normaliseGreetingUrl(input), expected);
});

test("missing, invalid and unsafe URLs are rejected before insertion", () => {
  for (const input of ["", " ", "not a website", "https://", "https://?q=x", "https://example.com:99999",
    "javascript:alert(1)", "javascript:123", "data:text/html,test", "vbscript:123", "mailto:a@example.com",
    "ftp://example.com", "https:example.com", "//example.com", "/relative", "https://example.com\\evil", "example.com/\npath",
  ]) assert.equal(normaliseGreetingUrl(input), null, input);
  assert.equal(greetingLinkTransaction(state(), { from: 8, to: 8 }, " ", "https://example.com"), null);
  assert.equal(greetingLinkTransaction(state(), { from: 8, to: 8 }, "Label", "javascript:alert(1)"), null);
});

test("HTML references and disguised non-HTTP schemes are rejected before HTTPS prefixing", () => {
  for (const input of [
    "javascript&#58;alert(1)", "javascript&#x3a;alert(1)", "JaVaScRiPt&#X003A;123",
    "javascript&#58alert(1)", "javascript&colon;alert(1)", "javascript&amp;#58;alert(1)",
    "&#106;avascript:123", "java&#x09;script:123", "data&#58;text/html,test", "vbscript&colon;123",
    "file&#x3a;///etc/test", "mailto&#58;test@example.com", "ftp&colon;//example.com",
    "%6aavascript:123", "java%73cript%3A123", "data%3atext/html,test", "java\u200bscript:123",
  ]) assert.equal(normaliseGreetingUrl(input), null, input);
  // Do not decode legitimate URL paths or query strings while inspecting schemes.
  for (const input of ["https://example.com/a%2Fb?x=1&amp;y=2", "http://example.com/path&#58;part"]) {
    assert.equal(normaliseGreetingUrl(input), input);
  }
});

for (const activeMark of ["bold", "italic"]) {
  test(`inserting at an empty cursor respects stored ${activeMark} marks`, () => {
    const base = state("", 1);
    const original = base.apply(base.tr.setStoredMarks([schema.marks[activeMark].create()]));
    const next = original.apply(greetingLinkTransaction(original, greetingLinkDraft(original), "New link", "https://example.com")!);
    assert.deepEqual(next.doc.nodeAt(1)?.marks.map(mark => mark.type.name), [activeMark, "link"]);
    assert.equal(next.selection.from, 9);
  });
}

test("explicitly empty stored marks override adjacent formatting; absent stored marks retain the fallback", () => {
  const base = state("bold", 1);
  const formatted = base.apply(base.tr.addMark(1, 5, schema.marks.bold.create()));
  const unformatted = formatted.apply(formatted.tr.setStoredMarks([]));
  for (const [original, expected] of [[formatted, ["bold", "link"]], [unformatted, ["link"]]] as const) {
    const next = original.apply(greetingLinkTransaction(original, { from: 1, to: 1 }, "New", "https://example.com")!);
    assert.deepEqual(next.doc.nodeAt(1)?.marks.map(mark => mark.type.name), expected);
  }
});

function mixedLink() {
  const link = schema.marks.link.create({ href: "http://old.example" });
  const doc = schema.node("doc", null, [schema.node("paragraph", null, [
    schema.text("before "), schema.text("two", [schema.marks.bold.create(), link]),
    schema.text(" words", [link]), schema.text(" after"),
  ])]);
  return EditorState.create({ doc, selection: TextSelection.create(doc, 12) });
}

test("multi-word link URL-only edits preserve every original text run and mark", () => {
  const original = mixedLink();
  const draft = greetingLinkDraft(original);
  assert.equal(draft.marker, "two words");
  assert.deepEqual({ from: draft.from, to: draft.to }, { from: 8, to: 17 });
  const expected = original.doc.toJSON();
  for (const node of expected.content[0].content) {
    for (const mark of node.marks ?? []) if (mark.type === "link") mark.attrs.href = "https://new.example";
  }
  const next = original.apply(greetingLinkTransaction(original, draft, draft.marker, "https://new.example")!);
  assert.deepEqual(next.doc.toJSON(), expected);
  assert.equal(next.selection.from, 17);
});

for (const [marker, boldPart, plainPart] of [
  ["new words", "new", " words"], // Same grapheme count, different text.
  ["abcdefghijklmnopqr", "abcdef", "ghijklmnopqr"], // Longer: preserve the 1:2 run ratio.
  ["abcdef", "ab", "cdef"], // Shorter: preserve the same ratio.
  ["\u{1f44d}\u{1f3fd}\u{1f468}\u200d\u{1f469}\u200d\u{1f467}\u200d\u{1f466}x", "\u{1f44d}\u{1f3fd}", "\u{1f468}\u200d\u{1f469}\u200d\u{1f467}\u200d\u{1f466}x"],
]) {
  test(`mixed marker replacement preserves proportional formatting for ${JSON.stringify(marker)}`, () => {
    const original = mixedLink();
    const next = original.apply(greetingLinkTransaction(original, greetingLinkDraft(original), marker, "https://new.example")!);
    const paragraph = next.doc.firstChild!;
    assert.equal(paragraph.child(0).text, "before ");
    assert.equal(paragraph.child(1).text, boldPart);
    assert.deepEqual(paragraph.child(1).marks.map(mark => mark.type.name), ["bold", "link"]);
    assert.equal(paragraph.child(2).text, plainPart);
    assert.deepEqual(paragraph.child(2).marks.map(mark => mark.type.name), ["link"]);
    assert.equal(paragraph.child(3).text, " after");
    assert.equal(next.selection.from, 8 + marker.length);
    assert.equal(next.selection.empty, true);
  });
}

test("empty selection inserts marker at the saved cursor; typing continues after the link", () => {
  const original = state();
  const draft = greetingLinkDraft(original);
  assert.equal(draft.marker, "");
  assert.equal(draft.editing, false);
  const next = original.apply(greetingLinkTransaction(original, draft, "Website", "https://example.com")!);
  assert.equal(next.doc.textContent, "before Websiteafter");
  assert.equal(next.doc.nodeAt(8)?.marks[0].attrs.href, "https://example.com");
  assert.equal(next.selection.from, 15);
  assert.equal(next.selection.empty, true);
  assert.equal(next.apply(next.tr.insertText("!")).doc.textContent, "before Website!after");
});

test("selected text prepopulates the marker and keeps its formatting when linked", () => {
  const base = state("before after", 8, 13);
  const original = base.apply(base.tr.addMark(8, 13, schema.marks.bold.create()));
  const draft = greetingLinkDraft(original);
  assert.equal(draft.marker, "after");
  const next = original.apply(greetingLinkTransaction(original, draft, draft.marker, "http://example.com")!);
  assert.equal(next.doc.textContent, "before after");
  assert.deepEqual(next.doc.nodeAt(8)?.marks.map(mark => mark.type.name), ["bold", "link"]);
  assert.equal(next.selection.from, 13);
});

test("editing inside a link expands to the full marker and updates marker plus URL", () => {
  const base = state("before hello after");
  const tr = base.tr.addMark(8, 13, schema.marks.link.create({ href: "http://old.example" }))
    .addMark(8, 13, schema.marks.bold.create());
  const linked = base.apply(tr.setSelection(TextSelection.create(tr.doc, 10)));
  const draft = greetingLinkDraft(linked);
  assert.deepEqual(draft, { from: 8, to: 13, marker: "hello", href: "http://old.example", editing: true });
  const next = linked.apply(greetingLinkTransaction(linked, draft, "New \u{1f600}", "https://new.example")!);
  assert.equal(next.doc.textContent, "before New \u{1f600} after");
  assert.equal(next.doc.nodeAt(8)?.marks.find(mark => mark.type.name === "link")?.attrs.href, "https://new.example");
  assert.equal(next.doc.nodeAt(8)?.marks.some(mark => mark.type.name === "bold"), true);
  assert.equal(next.selection.from, 14); // ProseMirror positions use UTF-16 offsets.
});

test("opening/cancelling does not mutate document or selection; repeated insertions preserve surrounding text", () => {
  const original = state("before after", 8, 13);
  const snapshot = original.toJSON();
  greetingLinkDraft(original);
  assert.deepEqual(original.toJSON(), snapshot);
  const first = original.apply(greetingLinkTransaction(original, greetingLinkDraft(original), "one", "https://one.example")!);
  const second = first.apply(greetingLinkTransaction(first, { from: first.selection.from, to: first.selection.to }, "two", "https://two.example")!);
  assert.equal(second.doc.textContent, "before onetwo");
  assert.equal(second.selection.from, 14);
});

for (const [locale, messages] of Object.entries({ en, de, es })) {
  test(`${locale}: modal labels, validation and emoji accessible label are present`, () => {
    for (const key of ["link", "editLink", "markerText", "linkUrl", "applyLink", "saveLink", "cancel", "markerRequired", "urlRequired", "invalidLink", "emoji"] as const) {
      assert.ok(messages.guestbook.editor[key].trim(), key);
    }
  });
}
