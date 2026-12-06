"use client";

import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import dynamic from "next/dynamic";
import { Bold, Italic, Underline, List, ListOrdered, Link as LinkIcon, Undo2, Redo2, Smile } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { GREETING_LIMIT, greetingLength, isHttpLink } from "@/lib/guestbook-content";
import { greetingLinkDraft, greetingLinkTransaction, type GreetingLinkDraft } from "@/lib/guestbook-links";
import { toggleGreetingList } from "@/lib/guestbook-lists";
import GreetingLinkModal from "./GreetingLinkModal";
import type en from "@/messages/guestbook/en.json";

type Messages = typeof en.guestbook;
const control = "inline-flex h-10 w-10 items-center justify-center rounded border border-black/20 bg-white hover:bg-gray-50 aria-pressed:bg-amber-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-600 disabled:cursor-not-allowed disabled:opacity-40";
const GreetingEmojiPicker = dynamic(() => import("./GreetingEmojiPicker"), { ssr: false });

export default function GreetingEditor({ id, value, onChange, disabled, invalid, locale, messages: m }: {
  id: string; value: string; onChange: (html: string) => void; disabled: boolean;
  invalid: boolean; locale: string; messages: Messages;
}) {
  const [emojiOpen, setEmojiOpen] = useState(false);
  const emojiButton = useRef<HTMLButtonElement>(null);
  const emojiSelection = useRef({ from: 1, to: 1 });
  const [linkDraft, setLinkDraft] = useState<GreetingLinkDraft | null>(null);
  const linkSelection = useRef({ from: 1, to: 1 });
  const count = greetingLength(value);
  const editor = useEditor({
    immediatelyRender: false,
    shouldRerenderOnTransaction: false,
    content: value,
    extensions: [StarterKit.configure({
      heading: false, blockquote: false, code: false, codeBlock: false,
      horizontalRule: false, strike: false, trailingNode: false,
      link: {
        openOnClick: false, autolink: false, linkOnPaste: false,
        protocols: ["http", "https"],
        isAllowedUri: isHttpLink,
        HTMLAttributes: { target: null, rel: "noopener noreferrer nofollow" },
      },
    })],
    editorProps: { attributes: {
      id, role: "textbox", "aria-multiline": "true", "aria-label": m.text,
      "aria-describedby": `${id}-counter`, "aria-invalid": String(invalid || count > GREETING_LIMIT),
      class: "min-h-36 rounded-lg border border-black/25 bg-white p-3 outline-none focus:ring-2 focus:ring-amber-600 [&_ul]:list-disc [&_ol]:list-decimal [&_ul]:pl-6 [&_ol]:pl-6 [&_a]:text-blue-800 [&_a]:underline [&_p]:my-2",
    } },
    onUpdate: ({ editor }) => onChange(editor.getHTML()),
  });
  const state = useEditorState({ editor, selector: ({ editor }) => editor ? {
    bold: editor.isActive("bold"), italic: editor.isActive("italic"), underline: editor.isActive("underline"),
    bullet: editor.isActive("bulletList"), ordered: editor.isActive("orderedList"),
    undo: editor.can().undo(), redo: editor.can().redo(),
  } : null });

  useEffect(() => { editor?.setEditable(!disabled); }, [editor, disabled]);

  function closeLink() {
    setLinkDraft(null);
    if (editor && linkDraft) editor.chain().focus().setTextSelection(linkSelection.current).run();
  }

  function applyLink(marker: string, href: string) {
    if (!editor || !linkDraft || disabled) return;
    const transaction = greetingLinkTransaction(editor.state, linkDraft, marker, href);
    if (!transaction) return;
    editor.view.dispatch(transaction);
    setLinkDraft(null);
    editor.commands.focus();
  }

  return <div className="space-y-2">
    <div role="group" aria-label={m.editor.toolbar} className="flex flex-wrap gap-1">
      <button type="button" className={control} aria-label={m.editor.bold} title={m.editor.bold} disabled={disabled || !editor} aria-pressed={state?.bold ?? false}
        onClick={() => editor?.chain().focus().toggleBold().run()}><Bold aria-hidden="true" size={18} /></button>
      <button type="button" className={control} aria-label={m.editor.italic} title={m.editor.italic} disabled={disabled || !editor} aria-pressed={state?.italic ?? false}
        onClick={() => editor?.chain().focus().toggleItalic().run()}><Italic aria-hidden="true" size={18} /></button>
      <button type="button" className={control} aria-label={m.editor.underline} title={m.editor.underline} disabled={disabled || !editor} aria-pressed={state?.underline ?? false}
        onClick={() => editor?.chain().focus().toggleUnderline().run()}><Underline aria-hidden="true" size={18} /></button>
      <button type="button" className={control} aria-label={m.editor.bulletList} title={m.editor.bulletList} disabled={disabled || !editor} aria-pressed={state?.bullet ?? false}
        onPointerDown={event => { if (event.button === 0) event.preventDefault(); }}
        onClick={() => editor?.chain().focus().command(toggleGreetingList("bulletList")).run()}><List aria-hidden="true" size={18} /></button>
      <button type="button" className={control} aria-label={m.editor.orderedList} title={m.editor.orderedList} disabled={disabled || !editor} aria-pressed={state?.ordered ?? false}
        onPointerDown={event => { if (event.button === 0) event.preventDefault(); }}
        onClick={() => editor?.chain().focus().command(toggleGreetingList("orderedList")).run()}><ListOrdered aria-hidden="true" size={18} /></button>
      <button type="button" className={control} aria-label={m.editor.link} title={m.editor.link} disabled={disabled || !editor} aria-haspopup="dialog"
        aria-expanded={Boolean(linkDraft)} aria-controls={linkDraft ? `${id}-link-modal` : undefined}
        onClick={() => {
          if (!editor) return;
          linkSelection.current = { from: editor.state.selection.from, to: editor.state.selection.to };
          setLinkDraft(greetingLinkDraft(editor.state));
        }}><LinkIcon aria-hidden="true" size={18} /></button>
      <button type="button" className={control} aria-label={m.editor.undo} title={m.editor.undo} disabled={disabled || !state?.undo}
        onClick={() => editor?.chain().focus().undo().run()}><Undo2 aria-hidden="true" size={18} /></button>
      <button type="button" className={control} aria-label={m.editor.redo} title={m.editor.redo} disabled={disabled || !state?.redo}
        onClick={() => editor?.chain().focus().redo().run()}><Redo2 aria-hidden="true" size={18} /></button>
      <button ref={emojiButton} type="button" disabled={disabled || !editor}
        className="ml-1 inline-flex h-11 w-11 shrink-0 items-center justify-center self-center rounded-full border border-amber-200 bg-amber-50 text-amber-900 transition-colors hover:bg-amber-100 aria-expanded:border-amber-500 aria-expanded:bg-amber-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-600 disabled:cursor-not-allowed disabled:opacity-40"
        title={m.editor.emoji} aria-label={m.editor.emoji} aria-haspopup="dialog" aria-expanded={emojiOpen && !disabled}
        aria-controls={emojiOpen && !disabled ? `${id}-emoji-picker` : undefined}
        onClick={() => {
          if (!editor) return;
          emojiSelection.current = { from: editor.state.selection.from, to: editor.state.selection.to };
          setEmojiOpen(!emojiOpen);
        }}><Smile aria-hidden="true" size={24} strokeWidth={1.75} /></button>
    </div>
    {emojiOpen && !disabled && <GreetingEmojiPicker id={`${id}-emoji-picker`} anchor={emojiButton} locale={locale} messages={m.editor}
      onClose={() => { setEmojiOpen(false); emojiButton.current?.focus(); }}
      onSelect={emoji => {
        setEmojiOpen(false);
        editor?.chain().focus().setTextSelection(emojiSelection.current).insertContent({ type: "text", text: emoji }).run();
      }} />}
    {linkDraft && <GreetingLinkModal id={`${id}-link-modal`} draft={linkDraft} messages={m.editor} onSave={applyLink} onCancel={closeLink} />}
    <EditorContent editor={editor} />
    <p id={`${id}-counter`} aria-live="polite" className={count > GREETING_LIMIT ? "text-sm text-red-700" : "text-sm text-[#68645e]"}>
      {m.editor.counter.replace("{count}", String(count)).replace("{limit}", String(GREETING_LIMIT))}
      {count > GREETING_LIMIT && <span> {m.editor.tooLong}</span>}
    </p>
  </div>;
}
