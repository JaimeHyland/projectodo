"use client";

import { EditorContent, useEditor, useEditorState } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { useEffect, useRef, useState } from "react";
import { GREETING_LIMIT, greetingLength, isHttpLink } from "@/lib/guestbook-content";
import type en from "@/messages/guestbook/en.json";

type Messages = typeof en.guestbook;
const control = "rounded border border-black/20 bg-white px-2.5 py-2 text-sm aria-pressed:bg-amber-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-600 disabled:cursor-not-allowed disabled:opacity-40";

export default function GreetingEditor({ id, value, onChange, disabled, invalid, messages: m }: {
  id: string; value: string; onChange: (html: string) => void; disabled: boolean;
  invalid: boolean; messages: Messages;
}) {
  const [linkOpen, setLinkOpen] = useState(false);
  const [linkUrl, setLinkUrl] = useState("");
  const [linkError, setLinkError] = useState(false);
  const linkInput = useRef<HTMLInputElement>(null);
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
    bullet: editor.isActive("bulletList"), ordered: editor.isActive("orderedList"), link: editor.isActive("link"),
    undo: editor.can().undo(), redo: editor.can().redo(),
  } : null });

  useEffect(() => { editor?.setEditable(!disabled); }, [editor, disabled]);
  useEffect(() => { if (linkOpen) linkInput.current?.focus(); }, [linkOpen]);

  function applyLink() {
    const href = linkUrl.trim();
    if (!isHttpLink(href)) { setLinkError(true); return; }
    editor?.chain().focus().extendMarkRange("link").setLink({ href }).run();
    setLinkOpen(false); setLinkError(false);
  }

  return <div className="space-y-2">
    <div role="group" aria-label={m.editor.toolbar} className="flex flex-wrap gap-1">
      <button type="button" className={control} disabled={disabled || !editor} aria-pressed={state?.bold ?? false}
        onClick={() => editor?.chain().focus().toggleBold().run()}>{m.editor.bold}</button>
      <button type="button" className={control} disabled={disabled || !editor} aria-pressed={state?.italic ?? false}
        onClick={() => editor?.chain().focus().toggleItalic().run()}>{m.editor.italic}</button>
      <button type="button" className={control} disabled={disabled || !editor} aria-pressed={state?.underline ?? false}
        onClick={() => editor?.chain().focus().toggleUnderline().run()}>{m.editor.underline}</button>
      <button type="button" className={control} disabled={disabled || !editor} aria-pressed={state?.bullet ?? false}
        onClick={() => editor?.chain().focus().toggleBulletList().run()}>{m.editor.bulletList}</button>
      <button type="button" className={control} disabled={disabled || !editor} aria-pressed={state?.ordered ?? false}
        onClick={() => editor?.chain().focus().toggleOrderedList().run()}>{m.editor.orderedList}</button>
      <button type="button" className={control} disabled={disabled || !editor} aria-expanded={linkOpen} aria-controls={`${id}-link-controls`}
        onClick={() => { setLinkUrl(editor?.getAttributes("link").href ?? ""); setLinkError(false); setLinkOpen(!linkOpen); }}>{m.editor.link}</button>
      <button type="button" className={control} disabled={disabled || !state?.link}
        onClick={() => editor?.chain().focus().extendMarkRange("link").unsetLink().run()}>{m.editor.removeLink}</button>
      <button type="button" className={control} disabled={disabled || !state?.undo}
        onClick={() => editor?.chain().focus().undo().run()}>{m.editor.undo}</button>
      <button type="button" className={control} disabled={disabled || !state?.redo}
        onClick={() => editor?.chain().focus().redo().run()}>{m.editor.redo}</button>
    </div>
    {linkOpen && <fieldset id={`${id}-link-controls`} disabled={disabled} className="space-y-2 rounded border border-black/15 p-3">
      <label htmlFor={`${id}-link`} className="block text-sm">{m.editor.linkUrl}</label>
      <input ref={linkInput} id={`${id}-link`} type="url" inputMode="url" value={linkUrl}
        className="w-full rounded border border-black/25 px-3 py-2 focus:outline-amber-600"
        aria-invalid={linkError} aria-describedby={linkError ? `${id}-link-error` : undefined}
        onChange={event => { setLinkUrl(event.target.value); setLinkError(false); }}
        onKeyDown={event => {
          if (event.key === "Enter") { event.preventDefault(); applyLink(); }
          if (event.key === "Escape") { event.preventDefault(); setLinkOpen(false); editor?.commands.focus(); }
        }} />
      {linkError && <p id={`${id}-link-error`} role="alert" className="text-sm text-red-700">{m.editor.invalidLink}</p>}
      <div className="flex gap-2">
        <button type="button" className={control} onClick={applyLink}>{m.editor.applyLink}</button>
        <button type="button" className={control} onClick={() => { setLinkOpen(false); editor?.commands.focus(); }}>{m.editor.cancel}</button>
      </div>
    </fieldset>}
    <EditorContent editor={editor} />
    <p id={`${id}-counter`} aria-live="polite" className={count > GREETING_LIMIT ? "text-sm text-red-700" : "text-sm text-[#68645e]"}>
      {m.editor.counter.replace("{count}", String(count)).replace("{limit}", String(GREETING_LIMIT))}
      {count > GREETING_LIMIT && <span> {m.editor.tooLong}</span>}
    </p>
  </div>;
}
