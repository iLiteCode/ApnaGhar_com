import React, { useState } from "react";
import { Archive, ArchiveRestore, ArrowDown, ArrowUp, Eye, EyeOff, HelpCircle, Pencil, Plus, Trash2 } from "lucide-react";
import { Empty, Pill, SearchBox, Skeleton, useDebounced, useLoad } from "../shared/adminKit";
import { Btn, ErrBox, Field, Modal, Note, inputCls, useCall } from "../VirtualTours/tourUi";
import { Html, LANGS, LegalShell, Loaded, api, confirmAction, notify, useMe } from "./legalKit";
import RichEditor from "./RichEditor";

const FaqDialog = ({ item, categories, language, onClose, onSaved }) => {
  const call = useCall();
  const [f, setF] = useState({ question: item?.question || "", category: item?.category || categories[0], language: item?.language || language || "en" });
  const [answer, setAnswer] = useState(item?.answer || "");
  const set = (k) => (e) => setF((p) => ({ ...p, [k]: e.target.value }));
  const submit = () => call.run(() => api("faq/save", { ...f, answer, id: item?.id }), (r) => { notify.ok(r.message); onSaved(); });
  return (
    <Modal size="lg" title={item ? "Edit question" : "Add question"} subtitle={item ? "" : "New questions start inactive until reviewed."} onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn onClick={submit} disabled={call.busy}>Save question</Btn></>}>
      <ErrBox>{call.err}</ErrBox>
      {item?.status === "active" && <Note>This question is live. Saved changes are visible on the website immediately.</Note>}
      <Field label="Question" required error={call.fieldErr.question}><input className={inputCls} value={f.question} maxLength={300} onChange={set("question")} /></Field>
      <div className="grid gap-x-3 sm:grid-cols-2">
        <Field label="Category" error={call.fieldErr.category}><select className={inputCls} value={f.category} onChange={set("category")}>{categories.map((c) => <option key={c}>{c}</option>)}</select></Field>
        <Field label="Language" error={call.fieldErr.language}><select className={inputCls} value={f.language} onChange={set("language")}>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
      </div>
      <div className="mb-1 text-sm font-medium text-[#172033]">Answer<span className="ml-0.5 text-red-600">*</span></div>
      <RichEditor compact label="Answer" docKey={item?.id || "new"} content={item?.answer || ""} onChange={setAnswer} />
      {call.fieldErr.answer && <ErrBox>{call.fieldErr.answer}</ErrBox>}
    </Modal>
  );
};

const FaqManager = () => {
  const me = useMe();
  const [q, setQ] = useState({ language: "en", category: "", status: "", search: "" });
  const search = useDebounced(q.search);
  const body = { ...q, search };
  const state = useLoad(() => api("faq/list", body), JSON.stringify(body));
  const [dialog, setDialog] = useState(null);
  const call = useCall();
  const can = (p) => me.data?.permissions.includes(p);
  const set = (k) => (e) => setQ((p) => ({ ...p, [k]: e.target ? e.target.value : e }));
  const run = (path, payload) => call.run(() => api(path, payload).catch((e) => { notify.error(e.message); throw e; }), (r) => { notify.ok(r.message); state.reload(); });

  const activate = async (f) => { if (await confirmAction("Show this answer on the website?", "Confirm that it has been reviewed and is accurate.", "Reviewed — activate")) run("faq/status", { id: f.id, status: "active", confirmed: true }); };
  const archive = async (f) => { if (await confirmAction("Archive this question?", "It is removed from the website and can be restored.", "Archive", true)) run("faq/status", { id: f.id, status: "archived" }); };
  const remove = async (f) => { if (await confirmAction("Delete permanently?", f.question, "Delete", true)) run("faq/delete", { id: f.id }); };
  const canReorder = can("legal.edit") && !search && !q.status && q.language;
  const move = (group, i, step) => {
    const ids = group.map((x) => x.id);
    [ids[i], ids[i + step]] = [ids[i + step], ids[i]];
    run("faq/reorder", { ids });
  };

  return (
    <LegalShell title="FAQ" icon={HelpCircle} subtitle="Categorised questions. Active ones appear on the website in an accordion."
      actions={can("legal.create") && state.data && <Btn onClick={() => setDialog({ item: null })}><Plus size={15} />Add question</Btn>}>
      <div className="grid gap-2 mb-3 sm:grid-cols-2 lg:grid-cols-5">
        <SearchBox value={q.search} onChange={set("search")} placeholder="Search questions…" />
        <select aria-label="Language" className={inputCls} value={q.language} onChange={set("language")}>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select aria-label="Category" className={inputCls} value={q.category} onChange={set("category")}><option value="">All categories</option>{(state.data?.categories || []).map((c) => <option key={c}>{c}</option>)}</select>
        <select aria-label="Status" className={inputCls} value={q.status} onChange={set("status")}><option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option><option value="archived">Archived</option></select>
      </div>
      <Loaded state={state}>
        {({ faqs, categories }) => (state.loading && !faqs.length ? <Skeleton /> : faqs.length === 0 ? (
          <Empty icon={HelpCircle} title="No questions found" text={q.language === "en" ? "Add a question or change the filters." : `There are no ${LANGS[q.language]} questions yet. The website shows the English ones and says so.`}>
            {can("legal.create") && <Btn onClick={() => setDialog({ item: null })}><Plus size={15} />Add question</Btn>}
          </Empty>
        ) : categories.filter((c) => faqs.some((f) => f.category === c)).map((category) => {
          const group = faqs.filter((f) => f.category === category);
          return (
            <section key={category} className="mb-3 bg-white border shadow-sm rounded-2xl border-[#E2E8F0]" aria-label={category}>
              <h2 className="px-4 py-2.5 m-0 text-sm font-bold border-b text-[#201D4D] border-[#E2E8F0]">{category} <span className="text-[#64748B] font-normal">({group.length})</span></h2>
              <ul className="p-0 m-0 list-none">
                {group.map((f, i) => (
                  <li key={f.id} className="flex flex-wrap items-start gap-3 px-4 py-3 border-b border-slate-100 last:border-0">
                    {canReorder && (
                      <span className="flex flex-col">
                        <button type="button" aria-label={`Move up: ${f.question}`} disabled={i === 0 || call.busy} onClick={() => move(group, i, -1)} className="p-0.5 text-[#64748B] disabled:opacity-30"><ArrowUp size={14} /></button>
                        <button type="button" aria-label={`Move down: ${f.question}`} disabled={i === group.length - 1 || call.busy} onClick={() => move(group, i, 1)} className="p-0.5 text-[#64748B] disabled:opacity-30"><ArrowDown size={14} /></button>
                      </span>
                    )}
                    <div className="flex-1 min-w-[220px]">
                      <div className="text-sm font-semibold text-[#0F172A]">{f.question}</div>
                      <Html html={f.answer} className="!text-[13px] text-[#475569]" />
                      <div className="flex flex-wrap items-center gap-2 mt-1">
                        <Pill tone={{ active: "green", inactive: "amber", archived: "slate" }[f.status]}>{f.status}</Pill>
                        {f.missing_inputs > 0 && <Pill tone="orange">input required</Pill>}
                        <span className="text-xs text-[#64748B]">order {f.order} · {f.updated_by}</span>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {can("legal.edit") && f.status !== "archived" && <Btn small tone="light" onClick={() => setDialog({ item: f })}><Pencil size={13} />Edit</Btn>}
                      {can("legal.publish") && f.status === "inactive" && <Btn small tone="green" disabled={f.missing_inputs > 0} onClick={() => activate(f)}><Eye size={13} />Activate</Btn>}
                      {can("legal.publish") && f.status === "active" && <Btn small tone="light" onClick={() => run("faq/status", { id: f.id, status: "inactive" })}><EyeOff size={13} />Deactivate</Btn>}
                      {can("legal.archive") && f.status !== "archived" && <Btn small tone="light" onClick={() => archive(f)}><Archive size={13} />Archive</Btn>}
                      {can("legal.restore") && f.status === "archived" && <Btn small tone="soft" onClick={() => run("faq/status", { id: f.id, status: "inactive" })}><ArchiveRestore size={13} />Restore</Btn>}
                      {can("legal.archive") && f.status === "archived" && <Btn small tone="red" onClick={() => remove(f)}><Trash2 size={13} />Delete</Btn>}
                    </div>
                  </li>
                ))}
              </ul>
            </section>
          );
        }))}
      </Loaded>
      {dialog && state.data && <FaqDialog item={dialog.item} categories={state.data.categories} language={q.language} onClose={() => setDialog(null)} onSaved={() => { setDialog(null); state.reload(); }} />}
    </LegalShell>
  );
};

export default FaqManager;
