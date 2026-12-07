// Rich text editor (TipTap). Its schema only keeps supported formatting, so pasted markup is cleaned automatically; the server
// sanitises again on every save.
import React, { useEffect, useRef, useState } from "react";
import { EditorContent, useEditor } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import Underline from "@tiptap/extension-underline";
import LinkExt from "@tiptap/extension-link";
import TextAlign from "@tiptap/extension-text-align";
import Table from "@tiptap/extension-table";
import TableRow from "@tiptap/extension-table-row";
import TableCell from "@tiptap/extension-table-cell";
import TableHeader from "@tiptap/extension-table-header";
import Image from "@tiptap/extension-image";
import {
  AlignCenter, AlignJustify, AlignLeft, AlignRight, Bold, Image as ImageIcon, Italic, Link2, List, ListOrdered, Maximize2, Minimize2, Minus, Quote,
  Redo2, RemoveFormatting, Search, Table as TableIcon, Underline as UnderlineIcon, Undo2, Unlink,
} from "lucide-react";
import Swal from "sweetalert2";
import { cx } from "../VirtualTours/tourUi";
import "./legal.css";

const safeLink = (v) => /^(https?:\/\/|mailto:|tel:|#)/i.test(v) || /^\/(?![/\\])/.test(v);

const ask = async (title, placeholder, value = "") =>
  (await Swal.fire({ title, input: "text", inputValue: value, inputPlaceholder: placeholder, showCancelButton: true, confirmButtonColor: "#7C3AED" }));

const Tool = ({ label, on, disabled, onClick, children }) => (
  <button type="button" title={label} aria-label={label} aria-pressed={on === undefined ? undefined : !!on} disabled={disabled} onMouseDown={(e) => e.preventDefault()} onClick={onClick}
    className={cx("inline-flex items-center justify-center h-8 min-w-[32px] px-1.5 rounded-md text-xs font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500 disabled:opacity-40", on ? "bg-[#7C3AED] text-white" : "text-[#201D4D] hover:bg-purple-50")}>
    {children}
  </button>
);
const Sep = () => <span className="w-px h-5 mx-1 bg-[#E2E8F0]" aria-hidden="true" />;

const matchesOf = (editor, term) => {
  const out = [];
  const q = term.trim().toLowerCase();
  if (!q) return out;
  editor.state.doc.descendants((node, pos) => {
    if (!node.isText) return;
    const t = node.text.toLowerCase();
    for (let i = t.indexOf(q); i >= 0; i = t.indexOf(q, i + q.length)) out.push({ from: pos + i, to: pos + i + q.length });
  });
  return out;
};

/** `docKey` reloads the content; `onReady(html)` gives the editor's own form of it (the baseline for "unsaved changes"). */
const RichEditor = ({ docKey, content, onReady, onChange, readOnly = false, compact = false, label = "Document content" }) => {
  const [full, setFull] = useState(false);
  const [term, setTerm] = useState("");
  const [at, setAt] = useState(-1);
  const [, redraw] = useState(0);
  const cb = useRef({ onChange, onReady });
  cb.current = { onChange, onReady };

  const editor = useEditor({
    extensions: [
      StarterKit.configure({ heading: { levels: [1, 2, 3, 4] } }),
      Underline,
      LinkExt.configure({ openOnClick: false, autolink: true, validate: (v) => safeLink(v) }),
      TextAlign.configure({ types: ["heading", "paragraph"] }),
      Table.configure({ resizable: false }), TableRow, TableHeader, TableCell,
      Image,
    ],
    content,
    editable: !readOnly,
    editorProps: {
      attributes: { class: "legal-content legal-canvas", role: "textbox", "aria-multiline": "true", "aria-label": label },
      transformPastedHTML: (html) => html.replace(/<!--[\s\S]*?-->/g, "").replace(/<(style|script|meta|link)[\s\S]*?(<\/\1>|>)/gi, "").replace(/\s(class|id|lang)="[^"]*"/gi, ""),
    },
    onUpdate: ({ editor: e }) => cb.current.onChange?.(e.getHTML()),
    onSelectionUpdate: () => redraw((n) => n + 1),
    onTransaction: () => redraw((n) => n + 1),
  });

  useEffect(() => {
    if (!editor) return;
    editor.commands.setContent(content || "", false);
    cb.current.onReady?.(editor.getHTML());
  }, [editor, docKey]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { editor?.setEditable(!readOnly, false); }, [editor, readOnly]);
  useEffect(() => {
    if (!full) return undefined;
    const key = (e) => e.key === "Escape" && !document.querySelector(".swal2-container") && setFull(false);
    document.addEventListener("keydown", key);
    return () => document.removeEventListener("keydown", key);
  }, [full]);

  if (!editor) return null;
  const c = () => editor.chain().focus();
  const found = matchesOf(editor, term);
  const jump = (step) => {
    if (!found.length) return;
    const next = (at + step + found.length) % found.length;
    setAt(next);
    editor.chain().setTextSelection(found[next]).scrollIntoView().run();
    const dom = editor.view.domAtPos(found[next].from).node;
    (dom.nodeType === 1 ? dom : dom.parentElement)?.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  const link = async () => {
    const r = await ask("Link address", "https://…  or  /privacy-policy", editor.getAttributes("link").href || "");
    if (!r.isConfirmed) return;
    const v = String(r.value || "").trim();
    if (!v) c().extendMarkRange("link").unsetLink().run();
    else if (!safeLink(v)) Swal.fire({ icon: "error", title: "That link is not allowed", text: "Use https://, mailto:, tel: or a page on this website starting with /." });
    else if (editor.state.selection.empty && !editor.isActive("link")) c().insertContent({ type: "text", text: v, marks: [{ type: "link", attrs: { href: v } }] }).run();
    else c().extendMarkRange("link").setLink({ href: v }).run();
  };
  const image = async () => {
    const r = await ask("Image address", "https://…");
    const v = String(r.value || "").trim();
    if (!r.isConfirmed || !v) return;
    if (!/^(https:\/\/|\/media\/)[^\s"'<>]+$/i.test(v)) { Swal.fire({ icon: "error", title: "Use a secure https:// image address" }); return; }
    c().setImage({ src: v, alt: "" }).run();
  };
  const level = [1, 2, 3, 4].find((l) => editor.isActive("heading", { level: l })) || 0;
  const words = editor.getText().trim().split(/\s+/).filter(Boolean).length;
  const inTable = editor.isActive("table");

  return (
    <div className={cx("legal-editor bg-white border border-[#E2E8F0] rounded-2xl", full && "legal-editor-full")}>
      {!readOnly && (
        <div role="toolbar" aria-label="Formatting" className={cx("legal-toolbar flex flex-wrap items-center gap-0.5 px-2 py-1.5 border-b border-[#E2E8F0] bg-white rounded-t-2xl", !compact && "sticky z-20")}>
          <Tool label="Undo" disabled={!editor.can().undo()} onClick={() => c().undo().run()}><Undo2 size={15} /></Tool>
          <Tool label="Redo" disabled={!editor.can().redo()} onClick={() => c().redo().run()}><Redo2 size={15} /></Tool>
          <Sep />
          <select aria-label="Text style" className="h-8 px-1 text-xs border rounded-md border-[#E2E8F0] text-[#201D4D]" value={level}
            onChange={(e) => { const l = Number(e.target.value); if (l) c().setHeading({ level: l }).run(); else c().setParagraph().run(); }}>
            <option value={0}>Paragraph</option>{[1, 2, 3, 4].map((l) => <option key={l} value={l}>Heading {l}</option>)}
          </select>
          <Tool label="Bold" on={editor.isActive("bold")} onClick={() => c().toggleBold().run()}><Bold size={15} /></Tool>
          <Tool label="Italic" on={editor.isActive("italic")} onClick={() => c().toggleItalic().run()}><Italic size={15} /></Tool>
          <Tool label="Underline" on={editor.isActive("underline")} onClick={() => c().toggleUnderline().run()}><UnderlineIcon size={15} /></Tool>
          <Sep />
          <Tool label="Bulleted list" on={editor.isActive("bulletList")} onClick={() => c().toggleBulletList().run()}><List size={15} /></Tool>
          <Tool label="Numbered list" on={editor.isActive("orderedList")} onClick={() => c().toggleOrderedList().run()}><ListOrdered size={15} /></Tool>
          <Tool label="Quote" on={editor.isActive("blockquote")} onClick={() => c().toggleBlockquote().run()}><Quote size={15} /></Tool>
          {!compact && (
            <>
              <Sep />
              {[["left", AlignLeft], ["center", AlignCenter], ["right", AlignRight], ["justify", AlignJustify]].map(([a, I]) => (
                <Tool key={a} label={`Align ${a}`} on={editor.isActive({ textAlign: a })} onClick={() => c().setTextAlign(a).run()}><I size={15} /></Tool>
              ))}
            </>
          )}
          <Sep />
          <Tool label="Add or edit link" on={editor.isActive("link")} onClick={link}><Link2 size={15} /></Tool>
          <Tool label="Remove link" disabled={!editor.isActive("link")} onClick={() => c().unsetLink().run()}><Unlink size={15} /></Tool>
          {!compact && (
            <>
              <Tool label="Insert table" disabled={inTable} onClick={() => c().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}><TableIcon size={15} /></Tool>
              {inTable && (
                <>
                  <Tool label="Add row" onClick={() => c().addRowAfter().run()}>+Row</Tool>
                  <Tool label="Add column" onClick={() => c().addColumnAfter().run()}>+Col</Tool>
                  <Tool label="Delete row" onClick={() => c().deleteRow().run()}>−Row</Tool>
                  <Tool label="Delete column" onClick={() => c().deleteColumn().run()}>−Col</Tool>
                  <Tool label="Delete table" onClick={() => c().deleteTable().run()}>✕Table</Tool>
                </>
              )}
              <Tool label="Insert image" onClick={image}><ImageIcon size={15} /></Tool>
              <Tool label="Horizontal line" onClick={() => c().setHorizontalRule().run()}><Minus size={15} /></Tool>
            </>
          )}
          <Tool label="Clear formatting" onClick={() => c().unsetAllMarks().clearNodes().run()}><RemoveFormatting size={15} /></Tool>
          {!compact && <span className="ml-auto"><Tool label={full ? "Exit full screen" : "Full screen"} on={full} onClick={() => setFull((f) => !f)}>{full ? <Minimize2 size={15} /> : <Maximize2 size={15} />}</Tool></span>}
        </div>
      )}
      {!compact && (
        <div className="flex flex-wrap items-center gap-2 px-3 py-1.5 border-b border-[#F1F5F9] text-xs text-[#64748B]">
          <Search size={13} />
          <input type="search" aria-label="Search within document" placeholder="Search within document" className="w-48 px-2 py-1 border rounded-md border-[#E2E8F0]" value={term}
            onChange={(e) => { setTerm(e.target.value); setAt(-1); }} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); jump(e.shiftKey ? -1 : 1); } }} />
          {term && <><span aria-live="polite">{found.length ? `${at >= 0 ? at + 1 : 0} / ${found.length}` : "No matches"}</span><button type="button" className="font-semibold text-[#7C3AED]" onClick={() => jump(-1)}>Previous</button><button type="button" className="font-semibold text-[#7C3AED]" onClick={() => jump(1)}>Next</button></>}
          <span className="ml-auto" data-testid="word-count">{words} words</span>
        </div>
      )}
      <EditorContent editor={editor} className={cx("legal-editor-body", compact && "legal-editor-compact")} />
    </div>
  );
};

export default RichEditor;
