import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Archive, CheckCircle2, Clock, FilePlus2, FileText, Layers, PencilLine, Scale, UserCheck } from "lucide-react";
import { Empty, Pager, Panel, SearchBox, Skeleton, Stats, TableShell, Td, when, useDebounced, useLoad } from "../shared/adminKit";
import { Btn, ErrBox, Field, Modal, inputCls, useCall } from "../VirtualTours/tourUi";
import { LANGS, LegalShell, Loaded, PAGES, ReviewPill, StatusPill, api, notify, pathOf, useMe } from "./legalKit";

const Row = ({ d, extra }) => (
  <li className="flex items-center justify-between gap-3 py-2 border-b border-slate-100 last:border-0">
    <div className="min-w-0">
      <Link to={pathOf(d)} className="block text-sm font-semibold truncate text-[#201D4D] no-underline hover:text-[#7C3AED]">{d.title}</Link>
      <span className="text-xs text-[#64748B]">{LANGS[d.language]} · {d.version ? `v${d.version}` : "no version"} · {extra}</span>
    </div>
    <Link to={pathOf(d)} className="flex-none text-xs font-semibold text-[#7C3AED] no-underline">Quick Edit</Link>
  </li>
);

const CreateDialog = ({ onClose }) => {
  const navigate = useNavigate();
  const call = useCall();
  const [f, setF] = useState({ document_type: "custom", language: "en", title: "", slug: "" });
  const set = (k) => (e) => setF((p) => ({ ...p, [k]: e.target.value }));
  const submit = () => call.run(() => api("create", { ...f, copy_english: f.language !== "en" }), (r) => { notify.ok(r.message); navigate(pathOf(r.document)); });
  return (
    <Modal title="Create policy" subtitle="A private draft is created. Nothing is published." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn onClick={submit} disabled={call.busy}><FilePlus2 size={15} />Create draft</Btn></>}>
      <ErrBox>{call.err}</ErrBox>
      <Field label="Document type" error={call.fieldErr.document_type}><select className={inputCls} value={f.document_type} onChange={set("document_type")}><option value="custom">New custom policy</option>{PAGES.map((p) => <option key={p.type} value={p.type}>{p.title}</option>)}</select></Field>
      <Field label="Language" error={call.fieldErr.language}><select className={inputCls} value={f.language} onChange={set("language")}>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
      {f.document_type === "custom" && (
        <>
          <Field label="Title" required error={call.fieldErr.title}><input className={inputCls} value={f.title} maxLength={150} onChange={set("title")} /></Field>
          <Field label="Slug" help="Page address on the website: /legal/your-slug. Left blank, it is made from the title." error={call.fieldErr.slug}><input className={inputCls} value={f.slug} onChange={set("slug")} /></Field>
        </>
      )}
    </Modal>
  );
};

const AllDocuments = () => {
  const [q, setQ] = useState({ search: "", status: "", review_status: "", language: "", page: 1 });
  const search = useDebounced(q.search);
  const body = { ...q, search };
  const state = useLoad(() => api("list", body), JSON.stringify(body));
  const set = (k) => (e) => setQ((p) => ({ ...p, [k]: e.target ? e.target.value : e, page: 1 }));
  return (
    <section aria-label="All legal documents">
      <h2 className="mt-5 mb-2 text-base font-bold text-[#201D4D]">All documents</h2>
      <div className="grid gap-2 mb-3 sm:grid-cols-2 lg:grid-cols-5">
        <SearchBox value={q.search} onChange={set("search")} placeholder="Search title or text…" />
        <select aria-label="Status" className={inputCls} value={q.status} onChange={set("status")}><option value="">All statuses</option><option value="draft">Draft</option><option value="published">Published</option><option value="archived">Archived</option></select>
        <select aria-label="Review status" className={inputCls} value={q.review_status} onChange={set("review_status")}><option value="">Any review status</option><option value="not_reviewed">Not reviewed</option><option value="in_review">In legal review</option><option value="changes_requested">Changes requested</option><option value="approved">Approved</option></select>
        <select aria-label="Language" className={inputCls} value={q.language} onChange={set("language")}><option value="">All languages</option>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div>
      <Loaded state={state}>
        {({ documents, meta }) => (state.loading ? <Skeleton /> : documents.length === 0 ? <Empty icon={FileText} title="No documents match" text="Change the search or filters, or create a policy." /> : (
          <>
            <TableShell minWidth={900} columns={["Document", "Language", "Status", "Legal review", "Version", "Review date", "Updated", "Actions"]}>
              {documents.map((d) => (
                <tr key={d.id} className="group">
                  <Td><b className="text-[#201D4D]">{d.title}</b><div className="text-xs text-[#64748B]">/{d.slug}{d.missing_inputs > 0 && <span className="text-amber-700"> · {d.missing_inputs} input(s) required</span>}</div></Td>
                  <Td>{LANGS[d.language]}</Td><Td><StatusPill doc={d} />{d.has_unpublished_changes && <div className="text-xs text-orange-700">changes pending</div>}</Td>
                  <Td><ReviewPill status={d.review_status} /></Td><Td>{d.version ? `v${d.version}` : "—"}</Td><Td>{d.review_date || "—"}</Td>
                  <Td>{when(d.updated_at)}<div className="text-xs text-[#64748B]">{d.updated_by}</div></Td>
                  <Td actions><Link to={pathOf(d)} className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold rounded-lg text-[#6d1fc9] bg-purple-50 no-underline"><PencilLine size={13} />Quick Edit</Link></Td>
                </tr>
              ))}
            </TableShell>
            <Pager meta={meta} onPage={(page) => setQ((p) => ({ ...p, page }))} />
          </>
        ))}
      </Loaded>
    </section>
  );
};

const LegalOverview = () => {
  const me = useMe();
  const state = useLoad(() => api("dashboard"), "dashboard");
  const [creating, setCreating] = useState(false);
  return (
    <LegalShell title="Legal Overview" icon={Scale} subtitle="Policies, review status and publications across the platform."
      actions={me.data?.permissions.includes("legal.create") && <Btn onClick={() => setCreating(true)}><FilePlus2 size={15} />Create Policy</Btn>}>
      <Loaded state={state}>
        {(d) => (
          <>
            <div className="legal-stats"><Stats cards={[
              ["total", "Total Legal Documents", d.stats.total, Layers, "bg-purple-50 text-[#7C3AED]"],
              ["published", "Published Policies", d.stats.published, CheckCircle2, "bg-green-50 text-[#16A34A]"],
              ["draft", "Draft Policies", d.stats.draft, PencilLine, "bg-amber-50 text-[#D97706]"],
              ["archived", "Archived Policies", d.stats.archived, Archive, "bg-slate-100 text-slate-600"],
              ["pending", "Policies Pending Review", d.stats.pending_review, Clock, "bg-blue-50 text-blue-600"],
              ["acceptances", "User Policy Acceptances", d.stats.acceptances, UserCheck, "bg-pink-50 text-pink-600"],
            ]} /></div>
            <p className="mt-0 mb-3 text-xs text-[#64748B]">
              {d.stats.versions} published version record(s) · {d.stats.faqs_active} of {d.stats.faqs_total} FAQ items active.
              {d.last_editor && <> Last updated by <b>{d.last_editor.name}</b> ({d.last_editor.title}, {when(d.last_editor.at)}).</>}
            </p>
            <div className="grid gap-3 lg:grid-cols-3">
              <Panel title="Recent policy updates"><ul className="p-0 m-0 list-none">{d.recent.map((x) => <Row key={x.id} d={x} extra={`${when(x.updated_at)} by ${x.updated_by}`} />)}</ul>{!d.recent.length && <p className="text-sm text-[#64748B]">No documents yet.</p>}</Panel>
              <Panel title="Recently published"><ul className="p-0 m-0 list-none">{d.recently_published.map((x) => <Row key={x.id} d={x} extra={`${when(x.published_at)} by ${x.published_by}`} />)}</ul>{!d.recently_published.length && <p className="text-sm text-[#64748B]">Nothing is published yet.</p>}</Panel>
              <Panel title="Documents requiring review"><ul className="p-0 m-0 list-none">{d.needs_review.slice(0, 6).map((x) => <Row key={x.id} d={x} extra={x.reason} />)}</ul>{!d.needs_review.length && <p className="text-sm text-[#64748B]">Nothing is waiting.</p>}</Panel>
            </div>
            <AllDocuments />
          </>
        )}
      </Loaded>
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
    </LegalShell>
  );
};

export default LegalOverview;
