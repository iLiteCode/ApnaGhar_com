import React, { useState } from "react";
import { Btn, Check, cx, ErrBox, Field, inputCls, Modal, Note, Spinner, useCall } from "../VirtualTours/tourUi";
import { useDebounced, useLoad, when } from "../shared/adminKit";
import { api, istInput, KIND, PRIORITY, STATUS } from "./enquiryShared";

const Summary = ({ r }) => (
  <div className="p-3 mb-3 text-sm rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
    <b className="text-[#201D4D]">{r.name}</b> <span className="text-[#64748B]">· {r.ref}</span>
    <div className="truncate text-[#64748B]">{r.listing_title || "Property unavailable"}</div>
  </div>
);

const SOURCES = ["Website", "Phone call", "Walk-in", "WhatsApp", "E-mail", "Referral", "Other"];

// status, priority, close, convert, contacted, delete, schedule / reschedule, edit
export const ActionDialog = ({ dialog, admins, onClose, onDone }) => {
  const { kind, r, followup } = dialog;
  const { busy, err, fieldErr, run } = useCall();
  const [v, setV] = useState(() => ({
    status: r.status, priority: r.priority, reason: "", note: "",
    at: istInput(followup ? Math.max(new Date(followup.at).getTime(), Date.now() + 3600000) : Date.now() + 86400000),
    assigned_admin_id: followup?.assigned_admin_id || r.assigned_admin_id || "",
    name: r.name, mobile: r.mobile, email: r.email, message: r.message, source: r.source,
  }));
  const set = (k) => (e) => setV((x) => ({ ...x, [k]: e.target.value }));

  const spec = {
    status: ["Update Status", "primary", () => ({ action: "status", status: v.status, reason: v.reason })],
    contacted: ["Mark as Contacted", "primary", () => ({ action: "status", status: "contacted", reason: v.reason })],
    convert: ["Mark as Converted", "green", () => ({ action: "status", status: "converted", reason: v.reason })],
    close: ["Close Enquiry", "red", () => ({ action: "status", status: "closed", reason: v.reason })],
    delete: ["Delete Enquiry", "red", () => ({ action: "delete", reason: v.reason })],
    priority: ["Change Priority", "primary", () => ({ action: "priority", priority: v.priority })],
    schedule: [followup ? "Reschedule Follow-up" : "Schedule Follow-up", "primary", () => ({ action: "schedule", at: v.at, note: v.note, assigned_admin_id: v.assigned_admin_id, followup_id: followup?.id || "" })],
    edit: ["Save Changes", "primary", () => {
      const changed = {};
      ["name", "mobile", "email", "message", "source"].forEach((k) => { if (v[k] !== r[k]) changed[k] = v[k]; });
      return { action: "edit", ...changed };
    }],
  }[kind];
  const [label, tone, body] = spec;
  const text = {
    contacted: "Records that the customer has been contacted. No message or call is sent by this button.",
    convert: "Marks this lead as a successful deal. The status can be changed again later.",
    close: "The enquiry moves to Closed. It is kept and can be reopened by changing its status.",
    delete: "The enquiry disappears from the admin panel and from customer lead lists. The database record is kept for audit.",
  }[kind];

  return (
    <Modal title={kind === "edit" ? "Edit Enquiry" : label} onClose={onClose} size={kind === "edit" ? "lg" : "md"}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={() => run(() => api("action", { kind: r.kind, enquiry_id: r._id, ...body() }), onDone)}>{busy ? "Please wait…" : label}</Btn></>}>
      <Summary r={r} />
      {text && <p className="mb-3 text-sm text-[#64748B]">{text}</p>}
      {kind === "status" && <Field label="Status"><select className={inputCls} value={v.status} onChange={set("status")}>{Object.entries(STATUS).map(([k, s]) => <option key={k} value={k}>{s[1]}</option>)}</select></Field>}
      {["status", "contacted", "convert", "close", "delete"].includes(kind) && <Field label={kind === "delete" ? "Reason" : "Remark (optional)"}><input className={inputCls} maxLength={200} value={v.reason} onChange={set("reason")} /></Field>}
      {kind === "priority" && <Field label="Priority"><select className={inputCls} value={v.priority} onChange={set("priority")}>{Object.entries(PRIORITY).map(([k, p]) => <option key={k} value={k}>{p[1]}</option>)}</select></Field>}
      {kind === "schedule" && (<>
        {followup && <Note>Currently due {when(followup.at)}.</Note>}
        <Field label="Follow-up date and time (IST)" required error={fieldErr.at}><input type="datetime-local" className={inputCls} min={istInput(Date.now())} value={v.at} onChange={set("at")} /></Field>
        <Field label="Assigned admin" error={fieldErr.assigned_admin_id}><select className={inputCls} value={v.assigned_admin_id} onChange={set("assigned_admin_id")}><option value="">Unassigned</option>{admins.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>
        <Field label="Internal note" help="Visible to administrators only."><textarea className={inputCls} rows={3} maxLength={1000} value={v.note} onChange={set("note")} /></Field>
      </>)}
      {kind === "edit" && (<div className="grid grid-cols-1 sm:grid-cols-2 sm:gap-x-3">
        <Field label="Customer name" error={fieldErr.name}><input className={inputCls} maxLength={100} value={v.name} onChange={set("name")} /></Field>
        <Field label="Mobile number" error={fieldErr.mobile}><input className={inputCls} maxLength={15} value={v.mobile} onChange={set("mobile")} /></Field>
        <Field label="E-mail" error={fieldErr["crm.email"] || fieldErr.email}><input type="email" className={inputCls} maxLength={254} value={v.email} onChange={set("email")} /></Field>
        <Field label="Source" error={fieldErr["crm.source"] || fieldErr.source}><select className={inputCls} value={v.source} onChange={set("source")}><option value="">Not recorded</option>{SOURCES.map((s) => <option key={s}>{s}</option>)}</select></Field>
        <Field label="Message" className="sm:col-span-2" error={fieldErr.message}><textarea className={inputCls} rows={4} maxLength={255} value={v.message} onChange={set("message")} /></Field>
      </div>)}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

export const AddEnquiry = ({ onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [v, setV] = useState({ kind: "property", listing_id: "", name: "", mobile: "", email: "", message: "", priority: "medium", source: "Phone call" });
  const [q, setQ] = useState("");
  const [picked, setPicked] = useState(null);
  const search = useDebounced(q);
  const found = useLoad(() => api("listings", { kind: v.kind, search }), `${v.kind}|${search}`);
  const set = (k) => (e) => setV((x) => ({ ...x, [k]: e.target.value }));
  return (
    <Modal size="lg" title="Add Enquiry" subtitle="Record an enquiry received by phone, in person or elsewhere." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={() => run(() => api("create", v), onDone)}>{busy ? "Saving…" : "Add Enquiry"}</Btn></>}>
      <div className="grid grid-cols-1 sm:grid-cols-2 sm:gap-x-3">
        <Field label="Enquiry type"><select className={inputCls} value={v.kind} onChange={(e) => { setV({ ...v, kind: e.target.value, listing_id: "" }); setPicked(null); setQ(""); }}>{Object.entries(KIND).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Field>
        <Field label={`Find ${v.kind}`}><input className={inputCls} placeholder="Type a name or paste an ID" value={q} onChange={(e) => setQ(e.target.value)} /></Field>
        <div className="mb-3 sm:col-span-2">
          <div className="text-sm font-medium text-[#172033]">{KIND[v.kind]}<span className="ml-0.5 text-red-600">*</span></div>
          {picked && <div className="mt-1 text-xs text-[#6d1fc9]">Selected: <b>{picked.title}</b>{picked.city ? ` · ${picked.city}` : ""}</div>}
          <div role="listbox" aria-label={`${KIND[v.kind]} results`} className="mt-1 overflow-y-auto border rounded-lg max-h-36 border-[#E2E8F0]">
            {found.loading && !found.data && <Spinner />}
            {found.error && <div className="p-2 text-sm text-red-600">{found.error.message}</div>}
            {found.data?.listings.length === 0 && <div className="p-2 text-sm text-[#64748B]">No matching {v.kind}.</div>}
            {found.data?.listings.map((l) => <button key={l.id} type="button" role="option" aria-selected={v.listing_id === l.id} onClick={() => { setV({ ...v, listing_id: l.id }); setPicked(l); }} className={cx("flex justify-between w-full gap-2 px-3 py-1.5 text-sm text-left hover:bg-purple-50", v.listing_id === l.id && "bg-purple-100")}><span className="truncate">{l.title}</span><span className="flex-none text-xs text-[#64748B]">{l.city} · …{l.id.slice(-6)}</span></button>)}
          </div>
          {fieldErr.listing_id && <div role="alert" className="mt-1 text-xs text-red-600">{fieldErr.listing_id}</div>}
        </div>
        <Field label="Customer name" required error={fieldErr.name}><input className={inputCls} maxLength={100} value={v.name} onChange={set("name")} /></Field>
        <Field label="Mobile number" required error={fieldErr.mobile}><input className={inputCls} maxLength={15} value={v.mobile} onChange={set("mobile")} /></Field>
        <Field label="E-mail" error={fieldErr["crm.email"] || fieldErr.email}><input type="email" className={inputCls} maxLength={254} value={v.email} onChange={set("email")} /></Field>
        <Field label="Source"><select className={inputCls} value={v.source} onChange={set("source")}>{SOURCES.map((s) => <option key={s}>{s}</option>)}</select></Field>
        <Field label="Priority"><select className={inputCls} value={v.priority} onChange={set("priority")}>{Object.entries(PRIORITY).map(([k, p]) => <option key={k} value={k}>{p[1]}</option>)}</select></Field>
        <Field label="Message" required className="sm:col-span-2" error={fieldErr.message}><textarea className={inputCls} rows={3} maxLength={255} value={v.message} onChange={set("message")} /></Field>
      </div>
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

export const PermissionsDialog = ({ onClose, onDone }) => {
  const { data: d, error } = useLoad(() => api("settings"), "settings");
  const [edit, setEdit] = useState({});
  const { busy, err, run } = useCall();
  const s = d && { ...d.settings, ...edit };
  return (
    <Modal title="Enquiry Permissions" subtitle="What staff administrators may do. A Super Admin can always do everything." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy || !s} onClick={() => run(() => api("settings/save", s), onDone)}>{busy ? "Saving…" : "Save"}</Btn></>}>
      {error && <ErrBox>{error.message}</ErrBox>}{!s && !error && <Spinner />}
      {s && (<>
        <Check label="Staff may add and update enquiries" note="Status, priority, follow-ups, notes and edits. When off, staff can only view and export." checked={s.staff_can_manage} onChange={(x) => setEdit({ ...edit, staff_can_manage: x })} />
        <Check label="Staff may delete enquiries" checked={s.staff_can_delete} onChange={(x) => setEdit({ ...edit, staff_can_delete: x })} />
      </>)}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};
