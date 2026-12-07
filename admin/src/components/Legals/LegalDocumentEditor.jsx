// The one editor used by every legal page.
import React, { useCallback, useMemo, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Archive, ArchiveRestore, CheckCircle2, Eye, FilePlus2, FileText, History, MessageSquareWarning, Save, Send, Undo2, UploadCloud, X } from "lucide-react";
import { Empty, Panel, Pill, Tabs, when, useLoad } from "../shared/adminKit";
import { Btn, Check, ErrBox, Field, Modal, Note, Spinner, inputCls, useCall } from "../VirtualTours/tourUi";
import { Html, LANGS, LegalShell, Loaded, PAGES, ReviewPill, StatusPill, api, confirmAction, notify, useMe, useUnsavedGuard } from "./legalKit";
import RichEditor from "./RichEditor";
import { VersionViewer } from "./VersionHistory";

const FIELDS = ["title", "slug", "description", "effective_date", "review_date"];

const Editor = ({ doc, perms, onDoc, onReload }) => {
  const can = (p) => perms.includes(p);
  const archived = doc.status === "archived";
  const editable = can("legal.edit") && !archived;
  const [form, setForm] = useState(() => Object.fromEntries(FIELDS.map((f) => [f, doc[f] || ""])));
  const [content, setContent] = useState(doc.content);
  const [base, setBase] = useState(null);
  const [resetKey, setResetKey] = useState(0);
  const [dialog, setDialog] = useState(null);
  const call = useCall();

  const dirty = base !== null && (content !== base || FIELDS.some((f) => form[f] !== (doc[f] || "")));
  useUnsavedGuard(dirty);
  const ready = useCallback((html) => { setBase(html); setContent(html); }, []);
  const set = (f) => (e) => setForm((p) => ({ ...p, [f]: e.target.value }));

  const done = (r) => { notify.ok(r.message); setDialog(null); onDoc(r.document); };
  const failed = (e) => {
    notify.error(e.message);
    if (e.code === "stale") confirmAction("This document changed elsewhere", "Reload the latest copy? Your unsaved edits on this screen will be discarded.", "Reload").then((y) => y && onReload());
    throw e;
  };
  const act = (path, body = {}) => call.run(() => api(path, { id: doc.id, revision: doc.revision, ...body }).catch(failed), done);

  const save = async (extra = {}) => {
    call.run(
      () => api("save", { id: doc.id, revision: doc.revision, ...form, content, ...extra }).catch(async (e) => {
        if (e.code === "confirm_empty") {
          if (await confirmAction("Clear the whole draft?", "The content is empty. The published version is not affected.", "Clear draft", true)) return api("save", { id: doc.id, revision: doc.revision, ...form, content, confirm_empty: true }).catch(failed);
        }
        return failed(e);
      }),
      done,
    );
  };
  const cancel = async () => {
    if (!dirty) return;
    if (await confirmAction("Discard unsaved changes?", "The editor returns to the last saved draft.", "Discard", true)) {
      setForm(Object.fromEntries(FIELDS.map((f) => [f, doc[f] || ""])));
      setContent(doc.content);
      setResetKey((k) => k + 1);
    }
  };
  const preview = () => call.run(() => api("preview", { title: form.title, content }).catch(failed), (r) => setDialog({ kind: "preview", ...r.preview }));
  const unpublish = async () => { if (await confirmAction("Unpublish this document?", "It disappears from the website. Version history is kept.", "Unpublish", true)) act("unpublish"); };
  const archive = async () => { if (await confirmAction("Archive this document?", "It is hidden from daily lists until restored.", "Archive", true)) act("archive"); };

  const approved = doc.review_status === "approved";
  const blockers = [
    dirty && "Save the draft first.",
    doc.missing_inputs > 0 && `Fill in ${doc.missing_inputs} “[ADMIN INPUT REQUIRED]” item(s).`,
    !doc.effective_date && "Set an effective date.",
    !approved && "A recorded legal review approval is needed.",
    doc.status === "published" && !doc.has_unpublished_changes && "The saved text is already live.",
  ].filter(Boolean);

  return (
    <>
      <div className="flex flex-wrap items-center gap-2 mb-3">
        <StatusPill doc={doc} /><ReviewPill status={doc.review_status} />
        <Pill tone="purple">{doc.version ? `Published version ${doc.version}` : "Never published"}</Pill>
        {doc.has_unpublished_changes && <Pill tone="orange">Unpublished changes</Pill>}
        {dirty && <Pill tone="red">Unsaved edits</Pill>}
        <span className="text-xs text-[#64748B]">Last updated {when(doc.updated_at)} by <b>{doc.updated_by || "—"}</b></span>
      </div>

      {doc.origin === "generated" && !doc.version && <Note>This is a starting draft prepared for ApnaGhar. It is not legal advice and cannot be published until the missing business details are filled in and a qualified legal review is recorded.</Note>}
      {doc.origin === "legacy" && doc.version === 1 && !doc.review && <Note>This text was imported from the previous system. It stays live as it was, and has no recorded legal review.</Note>}
      {doc.placeholders.length > 0 && (
        <div className="px-3 py-2 mb-3 text-xs border rounded-lg text-amber-900 bg-amber-50 border-amber-300" data-testid="missing-inputs">
          <b>Information needed from the administrator:</b>
          <ul className="pl-5 mt-1 mb-0 list-disc">{doc.placeholders.map((p) => <li key={p}>{p.replace(/^\[ADMIN INPUT REQUIRED:?\s*|\]$/g, "") || "unspecified"}</li>)}</ul>
        </div>
      )}
      {doc.review && doc.review_status !== "not_reviewed" && (
        <div className="px-3 py-2 mb-3 text-xs bg-white border rounded-lg border-[#E2E8F0] text-[#475569]">
          {approved ? <>Legal review by <b>{doc.review.reviewer_name}</b>, recorded by {doc.review.by} on {when(doc.review.at)}.</> : <>Changes requested by {doc.review.by} on {when(doc.review.at)}.</>} {doc.review.note}
        </div>
      )}
      <ErrBox>{call.err}</ErrBox>

      <Panel className="mb-3" title="Document details">
        <div className="grid gap-x-4 md:grid-cols-2 xl:grid-cols-4">
          <Field label="Document title" required error={call.fieldErr.title} className="xl:col-span-2"><input className={inputCls} value={form.title} maxLength={150} disabled={!editable} onChange={set("title")} /></Field>
          <Field label="Slug (page address)" error={call.fieldErr.slug}><input className={inputCls} value={form.slug} disabled={!editable || !doc.is_custom || doc.version > 0} onChange={set("slug")} /></Field>
          <Field label="Language"><input className={inputCls} value={LANGS[doc.language]} disabled /></Field>
          <Field label="Short description" className="md:col-span-2 xl:col-span-4"><input className={inputCls} value={form.description} maxLength={400} disabled={!editable} onChange={set("description")} /></Field>
          <Field label="Effective date" error={call.fieldErr.effective_date}><input type="date" className={inputCls} value={form.effective_date} disabled={!editable} onChange={set("effective_date")} /></Field>
          <Field label="Next review date" error={call.fieldErr.review_date}><input type="date" className={inputCls} value={form.review_date} disabled={!editable} onChange={set("review_date")} /></Field>
          <Field label="Version number"><input className={inputCls} value={doc.version ? `${doc.version} (next: ${doc.version + 1})` : "Not published yet"} disabled /></Field>
          <Field label="Last updated"><input className={inputCls} value={when(doc.updated_at)} disabled /></Field>
        </div>
      </Panel>

      <RichEditor docKey={`${doc.id}:${doc.revision}:${resetKey}`} content={doc.content} onReady={ready} onChange={setContent} readOnly={!editable} />
      {call.fieldErr.content && <ErrBox>{call.fieldErr.content}</ErrBox>}

      <div className="legal-actionbar flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 mt-3 bg-white/95 border rounded-2xl shadow-lg border-[#E2E8F0]" role="toolbar" aria-label="Document actions">
        <div className="flex flex-wrap gap-2">
          {editable && <Btn onClick={() => save()} disabled={call.busy || !dirty}><Save size={15} />Save Draft</Btn>}
          <Btn tone="light" onClick={preview} disabled={call.busy}><Eye size={15} />Preview</Btn>
          {editable && <Btn tone="light" onClick={cancel} disabled={!dirty}><X size={15} />Cancel</Btn>}
          <Btn tone="light" onClick={() => setDialog({ kind: "versions" })} disabled={!doc.version}><History size={15} />Restore Previous Version</Btn>
        </div>
        <div className="flex flex-wrap gap-2">
          {editable && !["in_review", "approved"].includes(doc.review_status) && <Btn tone="soft" disabled={dirty || call.busy} onClick={() => act("review", { action: "submit" })}><Send size={15} />Submit for Review</Btn>}
          {can("legal.publish") && !archived && !approved && <Btn tone="soft" disabled={dirty || call.busy || doc.missing_inputs > 0} onClick={() => setDialog({ kind: "approve" })}><CheckCircle2 size={15} />Record Legal Approval</Btn>}
          {can("legal.publish") && doc.review_status === "in_review" && <Btn tone="light" disabled={dirty || call.busy} onClick={() => setDialog({ kind: "changes" })}><MessageSquareWarning size={15} />Request Changes</Btn>}
          {can("legal.publish") && !archived && <Btn tone="green" disabled={blockers.length > 0 || call.busy} title={blockers.join(" ")} onClick={() => setDialog({ kind: "publish" })}><UploadCloud size={15} />Publish</Btn>}
          {can("legal.publish") && doc.status === "published" && <Btn tone="light" disabled={dirty || call.busy} onClick={unpublish}><Undo2 size={15} />Unpublish</Btn>}
          {can("legal.archive") && doc.status === "draft" && <Btn tone="light" disabled={dirty || call.busy} onClick={archive}><Archive size={15} />Archive</Btn>}
          {can("legal.restore") && archived && <Btn onClick={() => act("unarchive")} disabled={call.busy}><ArchiveRestore size={15} />Restore from Archive</Btn>}
        </div>
        {can("legal.publish") && !archived && blockers.length > 0 && <div className="w-full text-xs text-[#64748B]" data-testid="publish-blockers">To publish: {blockers.join(" ")}</div>}
      </div>

      {dialog?.kind === "preview" && <Modal size="xl" title={`Preview: ${dialog.title}`} subtitle="As it will be shown after publishing. Not public yet." onClose={() => setDialog(null)}><Html html={dialog.content || "<p>This document is empty.</p>"} /></Modal>}
      {dialog?.kind === "publish" && <PublishDialog doc={doc} call={call} onClose={() => setDialog(null)} onSubmit={(b) => act("publish", b)} />}
      {dialog?.kind === "approve" && <ApproveDialog call={call} onClose={() => setDialog(null)} onSubmit={(b) => act("review", { action: "approve", ...b })} />}
      {dialog?.kind === "changes" && <ChangesDialog call={call} onClose={() => setDialog(null)} onSubmit={(note) => act("review", { action: "request_changes", note })} />}
      {dialog?.kind === "versions" && <VersionViewer doc={doc} canRestore={can("legal.restore") && !archived} onClose={() => setDialog(null)}
        onRestore={async (v) => { if (await confirmAction(`Restore version ${v.version}?`, `It replaces the current draft${dirty ? " and your unsaved edits" : ""}. The live version does not change.`, "Restore as draft")) act("restore", { version_id: v.id }); }} />}
    </>
  );
};

const PublishDialog = ({ doc, call, onClose, onSubmit }) => {
  const [summary, setSummary] = useState(doc.version ? "" : "First publication");
  const [material, setMaterial] = useState(false);
  const [again, setAgain] = useState(false);
  return (
    <Modal title={`Publish version ${doc.version + 1}`} subtitle={`${doc.title} · ${LANGS[doc.language]} · effective ${doc.effective_date}`} onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone="green" disabled={call.busy || summary.trim().length < 3} onClick={() => onSubmit({ change_summary: summary, material_change: material, require_reacceptance: again })}><UploadCloud size={15} />Publish now</Btn></>}>
      <ErrBox>{call.err}</ErrBox>
      <Note>Publishing makes this text visible on the public website immediately and creates a permanent version record.</Note>
      <Field label="Change summary" required error={call.fieldErr.change_summary}><textarea className={inputCls} rows={3} maxLength={600} value={summary} onChange={(e) => setSummary(e.target.value)} /></Field>
      <Check label="This is a material change" checked={material} onChange={(v) => { setMaterial(v); if (!v) setAgain(false); }} />
      {["terms", "privacy"].includes(doc.document_type) && <Check label="Ask existing users to accept this version again" note="Use only where legally appropriate. Users are asked at their next visit; nobody is marked as accepted automatically." checked={again} disabled={!material} onChange={setAgain} />}
    </Modal>
  );
};

const ApproveDialog = ({ call, onClose, onSubmit }) => {
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [ok, setOk] = useState(false);
  return (
    <Modal title="Record legal review approval" onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={call.busy || !ok || name.trim().length < 3} onClick={() => onSubmit({ reviewer_name: name, note, confirmed: ok })}><CheckCircle2 size={15} />Record approval</Btn></>}>
      <ErrBox>{call.err}</ErrBox>
      <Field label="Qualified legal reviewer (name)" required error={call.fieldErr.reviewer_name}><input className={inputCls} value={name} maxLength={120} onChange={(e) => setName(e.target.value)} /></Field>
      <Field label="Reference or note"><textarea className={inputCls} rows={2} maxLength={600} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
      <Check label="I confirm that this exact text has been reviewed by a qualified legal professional." checked={ok} onChange={setOk} />
      <p className="text-xs text-[#64748B]">Any later edit cancels this approval. Recording it does not by itself make the platform legally compliant.</p>
    </Modal>
  );
};

const ChangesDialog = ({ call, onClose, onSubmit }) => {
  const [note, setNote] = useState("");
  return (
    <Modal title="Request changes" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={call.busy || !note.trim()} onClick={() => onSubmit(note)}>Send back</Btn></>}>
      <ErrBox>{call.err}</ErrBox>
      <Field label="What needs to change?" required><textarea className={inputCls} rows={4} maxLength={600} value={note} onChange={(e) => setNote(e.target.value)} /></Field>
    </Modal>
  );
};

/** Page: /terms, /privacy, … (by type + language) and /legal/document/:id (custom documents). */
const LegalDocumentEditor = ({ type }) => {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const language = LANGS[params.get("lang")] ? params.get("lang") : "en";
  const page = PAGES.find((p) => p.type === type);
  const me = useMe();
  const key = id || `${type}:${language}`;
  const state = useLoad(() => api("detail", id ? { id } : { document_type: type, language }).then((r) => ({ ...r, key })), key);
  const [override, setOverride] = useState(null);
  const create = useCall();
  const current = state.data && state.data.key === key ? state.data : null;
  const doc = useMemo(() => (override && override.key === key ? override.doc : current?.document), [override, current, key]);
  const reload = () => { setOverride(null); state.reload(); };
  const title = doc?.title || page?.title || "Legal document";

  const switchLanguage = async (l) => {
    if (l === (doc?.language || language)) return;
    const other = current?.languages.find((x) => x.language === l);
    if (id) {
      if (other) navigate(`/legal/document/${other.id}`);
      else if (me.data?.permissions.includes("legal.create") && (await confirmAction(`Create the ${LANGS[l]} version?`, "A private draft is created.", "Create"))) make(l, doc.document_type);
    } else setParams({ lang: l });
  };
  const make = (l = language, documentType = type) => create.run(() => api("create", { document_type: documentType, language: l, copy_english: l !== "en" }), (r) => {
    notify.ok(r.message);
    if (id) navigate(`/legal/document/${r.document.id}`); else reload();
  });
  const loading = !current && !state.error;

  return (
    <LegalShell title={title} icon={page?.icon || FileText} subtitle={doc?.description || "Draft, review and publish. Only published versions are visible on the website."}>
      {(!id || doc) && <Tabs label="Language" value={doc?.language || language} onChange={switchLanguage} tabs={Object.entries(LANGS).map(([k, v]) => {
        const s = current?.languages.find((x) => x.language === k);
        return [k, `${v}${s ? ` · ${s.status}` : " · none"}`];
      })} />}
      <Loaded state={{ ...state, data: me.data && !loading ? current : null, error: state.error || me.error, reload: () => { me.reload(); reload(); } }} rows={8}>
        {() => (doc
          ? <Editor key={`${doc.id}:${doc.revision}`} doc={doc} perms={me.data.permissions} onDoc={(d) => setOverride({ key, doc: d })} onReload={reload} />
          : (
            <Empty icon={FilePlus2} title={`No ${page?.title || "document"} in ${LANGS[language]} yet`} text={language === "en" ? "Create a private draft to start writing. Nothing is shown on the website until it is reviewed and published." : "Create a private draft starting from the English text. It must be translated and legally reviewed before publishing; nothing is translated automatically."}>
              <ErrBox>{create.err}</ErrBox>
              {me.data.permissions.includes("legal.create") ? <Btn onClick={() => make()} disabled={create.busy}><FilePlus2 size={15} />Create Document</Btn> : <p className="text-xs text-[#64748B]">You need the “legal.create” permission to create it.</p>}
              {create.busy && <Spinner text="Creating…" />}
            </Empty>
          ))}
      </Loaded>
    </LegalShell>
  );
};

export default LegalDocumentEditor;
