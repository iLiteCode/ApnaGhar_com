import React, { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { BarElement, CategoryScale, Chart as ChartJS, Legend, LinearScale, Tooltip } from "chart.js";
import { Bar } from "react-chartjs-2";
import {
  AlertTriangle, Archive, ArchiveRestore, BarChart3, Bell, CalendarClock, CheckCircle2, Copy, Eye, EyeOff, FileEdit, FileText, Layers, MailOpen, Pencil, Plus, RefreshCw, RotateCcw, Send,
  Settings2, Trash2, XCircle, Smartphone, FlaskConical,
} from "lucide-react";
import { Btn, Check, cx, ErrBox, Field, inputCls, Modal, Note, Spinner, useCall } from "../VirtualTours/tourUi";
import { Empty, Failed, makeApi, mediaUrl, Page, Pager, Panel, Pill, SearchBox, Skeleton, Stats, TableShell, Tabs, Td, useDebounced, useLoad, useMenu, when } from "../shared/adminKit";
import { useModuleCan } from "../../NavAccess";

ChartJS.register(BarElement, CategoryScale, Legend, LinearScale, Tooltip);
const api = makeApi("admin_notifications");
const users = makeApi("admin_users");
const CHANNELS = { in_app: "In-App", email: "Email", sms: "SMS", push: "Push", whatsapp: "WhatsApp" };
const STATE = { draft: ["slate", "Draft"], scheduled: ["blue", "Scheduled"], sending: ["cyan", "Sending"], sent: ["green", "Sent"], partial: ["amber", "Partly failed"], failed: ["red", "Failed"], cancelled: ["slate", "Cancelled"], historical: ["purple", "Sent (history)"], archived: ["slate", "Archived"] };
const StatePill = ({ v }) => <Pill tone={STATE[v]?.[0]}>{STATE[v]?.[1] || v}</Pill>;
const delivery = (n) => (n.historical ? "Delivery not tracked" : n.stats ? `${n.stats.sent} sent · ${n.stats.delivered} delivered · ${n.stats.failed} failed${n.stats.skipped ? ` · ${n.stats.skipped} skipped` : ""}${n.stats.pending ? ` · ${n.stats.pending} queued` : ""}` : "—");
const smsParts = (text) => { const unicode = /[^\x00-\x7f]/.test(text); const one = unicode ? 70 : 160, many = unicode ? 67 : 153; return { length: text.length, parts: text.length <= one ? 1 : Math.ceil(text.length / many), unicode }; };

// ------------------------------------------------------------------------------------------------ preview
const Preview = ({ v, image }) => {
  const [mode, setMode] = useState("website");
  const sample = (s) => (s || "").replace(/\{\{\s*([a-z_]+)\s*\}\}/g, (m, k) => v.variables?.[k] || { customer_name: "Asha Patil", city: "Pune", plan_name: "Basic Plan", expiry_date: "2027-01-31" }[k] || m);
  const title = sample(v.title) || "Notification title", message = sample(v.message) || "Your message appears here.";
  const sms = smsParts(`${title}: ${message}`);
  const button = v.action_text && <span className="inline-block mt-2 px-3 py-1 text-[12px] font-semibold text-white rounded-lg bg-[#D61F45]">{v.action_text}</span>;
  const img = image && <img src={mediaUrl(image)} alt="" className="object-cover w-full mt-2 rounded-lg max-h-32" />;
  return (
    <aside aria-label="Live notification preview">
      <div className="flex flex-wrap gap-1 mb-2">{[["website", "Website"], ["mobile", "Mobile"], ["email", "Email"], ["sms", "SMS"], ["push", "Push"]].map(([k, l]) => <button key={k} type="button" aria-pressed={mode === k} onClick={() => setMode(k)} className={cx("px-2.5 py-1 text-xs font-semibold rounded-lg", mode === k ? "bg-[#201D4D] text-white" : "bg-slate-100 text-[#64748B]")}>{l}</button>)}</div>
      {mode === "website" && <div className="p-3 bg-white border shadow rounded-2xl border-[#FDE8EC]"><div className="flex items-start gap-2"><span className="flex items-center justify-center flex-none w-9 h-9 rounded-full bg-[#FDE8EC] text-[#D61F45]"><Bell size={16} /></span><div className="min-w-0"><div className="text-[13px] font-bold break-words text-[#17253a]">{title}</div><div className="text-[12px] break-words text-gray-600">{message}</div>{img}{button}<div className="mt-1 text-[10px] text-gray-400">{v.category || "Category"} · just now</div></div></div></div>}
      {(mode === "mobile" || mode === "push") && <div className="p-3 mx-auto max-w-[260px] rounded-[28px] bg-[#0f172a]"><div className="p-3 mt-6 mb-10 text-white rounded-2xl bg-white/10 backdrop-blur"><div className="text-[10px] opacity-70">ApnaGhar · now</div><div className="text-[12px] font-bold break-words">{title}</div><div className={cx("text-[11px] break-words opacity-90", mode === "push" && "line-clamp-2")}>{message}</div>{mode === "mobile" && img}</div></div>}
      {mode === "email" && <div className="overflow-hidden bg-white border rounded-xl border-[#E2E8F0]"><div className="px-3 py-2 text-sm font-bold text-white bg-[#d71946]">ApnaGhar</div><div className="p-3"><div className="text-xs text-[#64748B]">Subject: ApnaGhar — {title}</div><div className="mt-2 font-bold">{title}</div><div className="text-sm break-words">Hello Asha Patil, {message}</div>{v.action_url && <div className="mt-2 text-xs break-all">{v.action_text}: {v.action_url}</div>}</div></div>}
      {mode === "sms" && <div className="p-3 border rounded-2xl bg-[#F8FAFC] border-[#E2E8F0]"><div className="p-2 text-sm break-words bg-white rounded-xl">{title}: {message}</div></div>}
      <div className="mt-2 text-xs text-[#64748B]">SMS: {sms.length} characters, {sms.parts} segment{sms.parts > 1 ? "s" : ""}{sms.unicode ? " (Unicode)" : ""}. Previewing never sends anything.</div>
    </aside>
  );
};

const CustomerPicker = ({ value, onChange, single }) => {
  const [q, setQ] = useState("");
  const [found, setFound] = useState([]);
  const [names, setNames] = useState({});
  const search = useDebounced(q, 300);
  useEffect(() => { if (search.trim().length < 2) { setFound([]); return; } users("list", { search: search.trim(), page_size: 10 }).then((d) => setFound(d.users)).catch(() => setFound([])); }, [search]);
  return (
    <div className="mb-2">
      <div className="flex flex-wrap gap-1 mb-1">{value.map((id) => <button key={id} type="button" onClick={() => onChange(value.filter((x) => x !== id))} className="px-2 py-0.5 text-xs rounded-full bg-purple-50 text-[#6d1fc9]">{names[id] || `User …${id.slice(-6)}`} ✕</button>)}</div>
      <input className={inputCls} aria-label="Search customers" placeholder="Search customer name, e-mail or mobile" value={q} onChange={(e) => setQ(e.target.value)} />
      {found.length > 0 && <div className="mt-1 overflow-y-auto border rounded-lg max-h-32 border-[#E2E8F0]">{found.map((u) => <button key={u._id} type="button" onClick={() => { onChange(single ? [u._id] : [...new Set([...value, u._id])]); setNames((n) => ({ ...n, [u._id]: u.full_name })); setQ(""); }} className="block w-full px-3 py-1.5 text-sm text-left hover:bg-purple-50">{u.full_name || "Unnamed"} <span className="text-xs text-[#64748B]">{u.email}</span></button>)}</div>}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ composer
const BLANK = { all: false, user_types: [], segment: "", cities: [], plan_ids: [], user_ids: [] };
const Composer = ({ meta, initial, onClose, onDone }) => {
  const editing = initial?._id;
  const o = meta.options;
  const [v, setV] = useState(() => ({ title: initial?.title || "", message: initial?.message || "", category: initial?.category || "General Announcement", priority: initial?.priority || meta.settings.default_priority,
    channels: initial?.channels?.length ? initial.channels : ["in_app"], audience: { ...BLANK, ...(initial?.audience || {}) }, action_text: initial?.action_text || "", action_url: initial?.action_url || "", variables: initial?.variables || {}, promotional: initial?.promotional || false, scheduled_at: initial?.scheduled_local || "" }));
  const [file, setFile] = useState(null);
  const [removeImage, setRemoveImage] = useState(false);
  const [testUser, setTestUser] = useState([]);
  const [repeat, setRepeat] = useState(false);
  const [estimate, setEstimate] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const { busy, err, fieldErr, run, setErr } = useCall();
  const set = (k, x) => { setV((p) => ({ ...p, [k]: x })); setConfirm(false); };
  const aud = (k, x) => set("audience", { ...v.audience, [k]: x });
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : removeImage ? "" : initial?.image || ""), [file, removeImage, initial]);
  const needed = [...new Set([...(v.title + " " + v.message).matchAll(/\{\{\s*([a-z_]+)\s*\}\}/g)].map((m) => m[1]))].filter((k) => !o.personal.includes(k));
  const promo = o.promotional.includes(v.category) || (v.promotional && !o.mandatory.includes(v.category));
  const audienceKey = useDebounced(JSON.stringify([v.audience, v.category, promo]), 400);
  useEffect(() => { api("estimate", { audience: v.audience, category: v.category, promotional: promo }).then(setEstimate).catch(() => setEstimate(null)); }, [audienceKey]);
  const form = (mode, extra = {}) => {
    const fd = new FormData();
    Object.entries({ ...v, mode, ...extra, ...(editing ? { notification_id: editing } : {}), ...(repeat ? { allow_repeat: "true" } : {}), ...(removeImage ? { remove_image: "true" } : {}) }).forEach(([k, x]) => fd.append(k, typeof x === "object" ? JSON.stringify(x) : String(x)));
    if (file) fd.append("image", file);
    return fd;
  };
  const submit = (mode) => {
    if (v.title.trim().length < 3 || v.message.trim().length < 3) return setErr("Enter a title and a message.");
    if (mode === "schedule" && !v.scheduled_at) return setErr("Choose the date and time to send.");
    if (mode === "send" && !confirm) { setErr(""); return setConfirm(true); }
    return run(() => api("save", {}, form(mode)), onDone);
  };
  const test = () => (testUser.length ? run(() => api("test", { ...v, user_id: testUser[0] }), (r) => { toast.info(r.message, { autoClose: 9000 }); }) : setErr("Choose the account that should receive the test."));
  const ticks = (list, values, onChange) => <div className="flex flex-wrap gap-x-4">{list.map(([k, l]) => <Check key={k} label={l} checked={values.includes(k)} onChange={(on) => onChange(on ? [...values, k] : values.filter((x) => x !== k))} />)}</div>;
  const Head = ({ children }) => <h4 className="pb-1 mt-3 mb-2 text-sm font-bold border-b text-[#201D4D] border-[#E2E8F0]">{children}</h4>;
  const canSchedule = meta.settings.scheduled_enabled;
  return (
    <Modal size="xl" title={editing ? "Edit Notification" : "Send Notification"} subtitle="Times are India Standard Time. Nothing is sent until you confirm." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Close</Btn><Btn tone="light" disabled={busy} onClick={() => submit("draft")}><FileEdit size={14} />Save as Draft</Btn><Btn tone="navy" disabled={busy || !canSchedule} onClick={() => submit("schedule")}><CalendarClock size={14} />Schedule for Later</Btn><Btn disabled={busy} onClick={() => submit("send")}><Send size={14} />{busy ? "Working…" : confirm ? `Confirm: send to ${estimate?.recipients ?? 0}` : "Send Now"}</Btn></>}>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0">
          <Head>Content</Head>
          <Field label="Notification Title" required error={fieldErr.title}><input className={inputCls} maxLength={120} value={v.title} onChange={(e) => set("title", e.target.value)} /></Field>
          <Field label="Notification Message" required error={fieldErr.message} help={`Placeholders: ${o.placeholders.map((p) => `{{${p}}}`).join(" ")}`}><textarea className={inputCls} rows={3} maxLength={1000} value={v.message} onChange={(e) => set("message", e.target.value)} /></Field>
          {needed.length > 0 && <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">{needed.map((k) => <Field key={k} label={`Value for {{${k}}}`} required><input className={inputCls} maxLength={120} value={v.variables[k] || ""} onChange={(e) => set("variables", { ...v.variables, [k]: e.target.value })} /></Field>)}</div>}
          {fieldErr.variables && <div role="alert" className="mb-2 text-xs text-red-600">{fieldErr.variables}</div>}
          <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
            <Field label="Category" required error={fieldErr.category}><select className={inputCls} value={v.category} onChange={(e) => set("category", e.target.value)}>{o.categories.map((c) => <option key={c}>{c}</option>)}</select></Field>
            <Field label="Priority"><select className={inputCls} value={v.priority} onChange={(e) => set("priority", e.target.value)}><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option></select></Field>
            <Field label="Action Button Text (optional)"><input className={inputCls} maxLength={40} value={v.action_text} onChange={(e) => set("action_text", e.target.value)} /></Field>
            <Field label="Destination" error={fieldErr.action_url} help="A website page or an https:// address"><input className={inputCls} list="note-paths" value={v.action_url} onChange={(e) => set("action_url", e.target.value)} /><datalist id="note-paths">{o.paths.map((p) => <option key={p} value={p} />)}</datalist></Field>
          </div>
          <Field label="Image (optional)" error={fieldErr.image}><input type="file" accept="image/png,image/jpeg,image/webp" className="block text-sm" onChange={(e) => { setFile(e.target.files[0] || null); setRemoveImage(false); }} />{preview && <button type="button" className="mt-1 text-xs underline" onClick={(e) => { e.preventDefault(); setFile(null); setRemoveImage(Boolean(initial?.image)); }}>Remove image</button>}</Field>
          {o.mandatory.includes(v.category) ? <Note>Security alerts are mandatory: they ignore marketing preferences and quiet hours.</Note> : <Check label="This is a promotional message" checked={promo} disabled={o.promotional.includes(v.category)} onChange={(x) => set("promotional", x)} note="Promotions respect each customer's preferences; e-mail, SMS and push go only to customers who opted in." />}
          <Head>Channels</Head>
          {Object.entries(CHANNELS).map(([k, l]) => <Check key={k} label={l} checked={v.channels.includes(k)} disabled={!meta.channels[k].available && !v.channels.includes(k)} note={meta.channels[k].reason} onChange={(on) => set("channels", on ? [...v.channels, k] : v.channels.filter((x) => x !== k))} />)}
          {fieldErr.channels && <div role="alert" className="text-xs text-red-600">{fieldErr.channels}</div>}
          <Head>Target audience</Head>
          <Check label="All Customers" checked={v.audience.all} onChange={(x) => set("audience", x ? { ...BLANK, all: true } : { ...v.audience, all: false })} />
          <div className="text-xs text-[#64748B]">Customer types (buyers and tenants register as Owners; developers as Builders)</div>
          {ticks(Object.entries(o.user_types), v.audience.user_types, (x) => set("audience", { ...v.audience, all: false, user_types: x }))}
          <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
            <Field label="Customer segment"><select className={inputCls} value={v.audience.segment} onChange={(e) => aud("segment", e.target.value)}><option value="">Any</option>{Object.entries(o.segments).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
            <Field label="Selected Cities"><select multiple className={cx(inputCls, "h-20")} value={v.audience.cities} onChange={(e) => aud("cities", [...e.target.selectedOptions].map((x) => x.value))}>{o.cities.map((c) => <option key={c}>{c}</option>)}</select></Field>
          </div>
          <div className="text-xs text-[#64748B]">Active subscribers of these plans</div>{ticks(o.plans.map((p) => [p._id, p.name]), v.audience.plan_ids, (x) => aud("plan_ids", x))}
          <div className="text-xs text-[#64748B]">Specific customers (overrides the filters above)</div><CustomerPicker value={v.audience.user_ids} onChange={(x) => set("audience", { ...v.audience, all: false, user_ids: x })} />
          {fieldErr.audience && <div role="alert" className="text-xs text-red-600">{fieldErr.audience}</div>}
          <div className="p-3 text-sm rounded-xl bg-purple-50" data-testid="estimate">{estimate ? <>Estimated recipients: <b>{estimate.recipients}</b><span className="text-xs text-[#64748B]"> — reachable: in-app {estimate.by_channel.in_app}, e-mail {estimate.by_channel.email}, SMS {estimate.by_channel.sms}, push {estimate.by_channel.push}</span></> : "Estimating…"}<div className="text-xs text-[#64748B]">Blocked and deleted accounts are always excluded.</div></div>
          <Head>Delivery</Head>
          <Field label="Schedule date and time (IST)" error={fieldErr.scheduled_at} help={canSchedule ? "Used by “Schedule for Later”." : "Scheduling is switched off in Notification Settings."}><input type="datetime-local" className={inputCls} disabled={!canSchedule} value={v.scheduled_at} onChange={(e) => set("scheduled_at", e.target.value)} /></Field>
          <div className="p-3 border rounded-xl border-[#E2E8F0]"><div className="mb-1 text-sm font-medium">Send Test Notification (to one account only)</div><CustomerPicker single value={testUser} onChange={setTestUser} /><Btn tone="light" small disabled={busy} onClick={test}><FlaskConical size={13} />Send test</Btn></div>
          {confirm && <Note>This sends immediately to {estimate?.recipients ?? 0} customer(s). Press the confirm button to proceed.</Note>}
          <ErrBox>{err}</ErrBox>
          {/same message/i.test(err) && <Check label="Send again anyway" checked={repeat} onChange={setRepeat} />}
        </div>
        <div className="lg:sticky lg:top-0 lg:self-start"><Preview v={v} image={preview} /></div>
      </div>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ report, dialogs, templates, analytics, settings
const Report = ({ id, version, onClose }) => {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const { data: d, error, reload } = useLoad(() => api("report", { notification_id: id, page, status }), `${id}${page}${status}${version}`);
  const n = d?.notification;
  return (
    <Modal size="xl" title="Notification Details & Delivery Report" subtitle={n && <StatePill v={n.state} />} onClose={onClose}>
      {error && <Failed error={error} onRetry={reload} />}{!d && !error && <Spinner />}
      {n && (<>
        <div className="font-bold text-[#201D4D]">{n.title}</div><p className="text-sm break-words whitespace-pre-wrap">{n.message}</p>
        {n.image && <img src={mediaUrl(n.image)} alt="" className="mb-2 rounded-lg max-h-40" />}
        <div className="mb-3 text-xs text-[#64748B]">{n.category || "No category recorded"} · {n.channels.map((c) => CHANNELS[c]).join(", ") || "channel not recorded"} · {n.audience_label} · created {when(n.created_at)} by {n.created_by}{n.scheduled_at && ` · scheduled ${when(n.scheduled_at)}`}{n.sent_at && ` · sent ${when(n.sent_at)}`}{n.action_url && ` · button “${n.action_text}” → ${n.action_url}`}</div>
        {n.historical ? <Note>This record predates delivery tracking: who received or read it was never recorded, and it is not re-sent.</Note> : (<>
          {n.stats && <div className="grid grid-cols-2 gap-2 mb-3 sm:grid-cols-4">{[["Recipient rows", n.stats.total], ["Sent", n.stats.sent], ["Delivered", n.stats.delivered], ["Failed", n.stats.failed], ["Pending", n.stats.pending], ["Skipped", n.stats.skipped], ["Read", n.stats.read], ["Clicked", n.stats.clicked]].map(([l, x]) => <div key={l} className="p-2 border rounded-xl border-[#E2E8F0]"><div className="text-lg font-bold">{x}</div><div className="text-xs text-[#64748B]">{l}</div></div>)}</div>}
          <select aria-label="Delivery status filter" className={cx(inputCls, "!w-48 mb-2")} value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}><option value="">All statuses</option>{["sent", "pending", "failed", "skipped"].map((x) => <option key={x}>{x}</option>)}</select>
          <TableShell minWidth={850} columns={["Recipient", "Channel", "Delivery Status", "Attempts", "Sent Time", "Delivery Time", "Read", "Failure Reason"]}>
            {d.recipients.length === 0 && <tr><Td className="py-6 text-center" ><span>No delivery rows.</span></Td></tr>}
            {d.recipients.map((r, i) => <tr key={i}><Td>{r.recipient}<div className="text-xs text-[#64748B]">{r.contact}</div></Td><Td>{CHANNELS[r.channel]}</Td><Td><Pill tone={{ sent: "green", failed: "red", pending: "blue", skipped: "slate" }[r.status]}>{r.status}</Pill></Td><Td>{r.attempts}</Td><Td>{r.sent_at ? when(r.sent_at) : "—"}</Td><Td>{r.delivered_at ? when(r.delivered_at) : "Not confirmed"}</Td><Td>{r.read_at ? when(r.read_at) : "—"}</Td><Td className="max-w-[200px] break-words">{r.error || "—"}</Td></tr>)}
          </TableShell>
          <Pager meta={d} onPage={setPage} />
        </>)}
        {d.history.length > 0 && <><h4 className="mt-3 mb-1 text-sm font-bold text-[#201D4D]">Admin activity</h4>{d.history.map((h, i) => <div key={i} className="text-xs text-[#64748B]">{when(h.at)} · {h.actor} · {h.action.replace("notification_", "")} — {h.detail}</div>)}</>}
      </>)}
    </Modal>
  );
};

const Confirm = ({ kind, n, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [at, setAt] = useState(n.scheduled_local || "");
  const [title, text, tone] = { cancel: ["Cancel Scheduled Notification", "It will not be sent. You can reschedule it later.", "red"], reschedule: ["Reschedule Notification", "Choose the new time (IST).", "primary"], retry: ["Retry Failed Delivery", "Only recipients whose delivery failed are tried again.", "primary"], duplicate: ["Duplicate Notification", "Creates a new draft. Nothing is sent.", "primary"], archive: ["Archive Notification", "It leaves the active lists. Delivery records are kept.", "red"], restore: ["Restore Notification", "It returns to the active lists.", "green"], delete: ["Delete Draft", "This draft is removed permanently.", "red"] }[kind];
  return (
    <Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn><Btn tone={tone} disabled={busy} onClick={() => run(() => api("action", { notification_id: n._id, action: kind, scheduled_at: at }), onDone)}>{busy ? "Please wait…" : title}</Btn></>}>
      <div className="p-2 mb-3 text-sm rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]"><b>{n.title}</b></div><p className="mb-3 text-sm text-[#64748B]">{text}</p>
      {kind === "reschedule" && <Field label="New date and time (IST)" required error={fieldErr.scheduled_at}><input type="datetime-local" className={inputCls} value={at} onChange={(e) => setAt(e.target.value)} /></Field>}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const TemplateForm = ({ t, meta, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [v, setV] = useState({ name: t?.name || "", category: t?.category || "General Announcement", title: t?.title || "", message: t?.message || "", channels: t?.channels || ["in_app"] });
  return (
    <Modal size="xl" title={t ? "Edit Template" : "Create Template"} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={() => run(() => api("templates/save", { ...v, template_id: t?._id }), onDone)}>{busy ? "Saving…" : "Save Template"}</Btn></>}>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_300px]"><div>
        <Field label="Template name" required error={fieldErr.name}><input className={inputCls} value={v.name} maxLength={80} onChange={(e) => setV({ ...v, name: e.target.value })} /></Field>
        <Field label="Category" error={fieldErr.category}><select className={inputCls} value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })}>{meta.options.categories.map((c) => <option key={c}>{c}</option>)}</select></Field>
        <Field label="Title" required error={fieldErr.title}><input className={inputCls} value={v.title} maxLength={120} onChange={(e) => setV({ ...v, title: e.target.value })} /></Field>
        <Field label="Message" required error={fieldErr.message} help={`Placeholders: ${meta.options.placeholders.map((p) => `{{${p}}}`).join(" ")}`}><textarea className={inputCls} rows={4} value={v.message} maxLength={1000} onChange={(e) => setV({ ...v, message: e.target.value })} /></Field>
        <ErrBox>{err}</ErrBox></div><Preview v={v} /></div>
    </Modal>
  );
};

const Templates = ({ meta, version, onUse, onChanged }) => {
  const [archived, setArchived] = useState(false);
  const [edit, setEdit] = useState(null);
  const { data: d, loading, error, reload } = useLoad(() => api("templates", { archived }), `${archived}${version}`);
  const may = useModuleCan("notifications");
  const act = (t, action) => (action !== "archive" || window.confirm(`Archive the template “${t.name}”?`)) && api("templates/save", { template_id: t._id, action }).then((r) => { toast.success(r.message); reload(); onChanged(); }).catch((e) => toast.error(e.message));
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-3"><Check label="Show archived templates" checked={archived} onChange={setArchived} />{may.create && <Btn onClick={() => setEdit({ t: null })}><Plus size={15} />Create Template</Btn>}</div>
      {loading && <Skeleton rows={3} />}{error && <Failed error={error} onRetry={reload} />}
      {!loading && d?.templates.length === 0 && <Empty icon={FileText} title="No templates here" text="Create a reusable message." />}
      {!loading && <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">{d?.templates.map((t) => (
        <article key={t._id} className="flex flex-col p-4 bg-white border shadow-sm rounded-2xl border-[#E2E8F0]">
          <div className="flex items-start justify-between gap-2"><h4 className="m-0 text-sm font-bold text-[#201D4D]">{t.name}</h4>{t.builtin && <Pill tone="purple">Starter</Pill>}</div>
          <div className="text-xs text-[#64748B]">{t.category}</div><div className="mt-2 text-sm font-semibold">{t.title}</div><p className="flex-1 text-sm break-words text-[#475569]">{t.message}</p>
          <div className="flex flex-wrap gap-1.5">{!t.archived && <>{may.create && <Btn small onClick={() => onUse(t)}>Use Template</Btn>}{may.edit && <Btn small tone="light" onClick={() => setEdit({ t })}>Edit / Preview</Btn>}{may.create && <Btn small tone="light" onClick={() => act(t, "duplicate")}>Duplicate</Btn>}{may.delete && <Btn small tone="light" onClick={() => act(t, "archive")}>Archive</Btn>}</>}{may.edit && t.archived && <Btn small tone="light" onClick={() => act(t, "restore")}>Restore</Btn>}</div>
        </article>))}</div>}
      {edit && <TemplateForm t={edit.t} meta={meta} onClose={() => setEdit(null)} onDone={(r) => { toast.success(r.message); setEdit(null); reload(); onChanged(); }} />}
    </div>
  );
};

const Analytics = ({ version }) => {
  const [range, setRange] = useState({ date_from: "", date_to: "" });
  const { data: d, error, reload } = useLoad(() => api("analytics", range), JSON.stringify(range) + version);
  const t = d?.totals;
  return (
    <div>
      <div className="flex flex-wrap items-end gap-2 mb-3"><label className="text-xs text-[#64748B]">From<input type="date" aria-label="Analytics from" className={inputCls} value={range.date_from || d?.date_from || ""} onChange={(e) => setRange({ date_to: range.date_to || d?.date_to || "", date_from: e.target.value })} /></label><label className="text-xs text-[#64748B]">To<input type="date" aria-label="Analytics to" className={inputCls} value={range.date_to || d?.date_to || ""} onChange={(e) => setRange({ date_from: range.date_from || d?.date_from || "", date_to: e.target.value })} /></label><Btn tone="light" onClick={() => setRange({ date_from: "", date_to: "" })}>Last 30 days</Btn></div>
      {error && <Failed error={error} onRetry={reload} />}{!d && !error && <Spinner />}
      {d && t.total === 0 && <Empty icon={BarChart3} title="No tracked deliveries in this period" text="Only notifications sent from this module are tracked. Older records have no delivery data and nothing is estimated." />}
      {d && t.total > 0 && (<>
        <div className="grid grid-cols-2 gap-3 mb-3 md:grid-cols-4">{[["Total Recipients", t.total], ["Successfully Sent", t.sent], ["Delivered (confirmed)", t.delivered], ["Failed", t.failed], ["Pending Delivery", t.pending], ["Read", t.read], ["Unread (in-app)", t.unread], ["Clicks", t.clicked], ["Success Rate", t.success_rate === null ? "—" : `${t.success_rate}%`], ["Delivery Rate", t.delivery_rate === null ? "—" : `${t.delivery_rate}%`], ["Read Rate", t.read_rate === null ? "—" : `${t.read_rate}%`], ["Skipped", t.skipped]].map(([l, x]) => <div key={l} className="p-3 bg-white border rounded-2xl border-[#E2E8F0]"><div className="text-xl font-bold">{x}</div><div className="text-xs text-[#64748B]">{l}</div></div>)}</div>
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          <Panel title="Channel-wise performance"><div className="h-64"><Bar options={{ responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }} data={{ labels: d.channels.map((c) => CHANNELS[c.channel]), datasets: [["Sent", "sent", "#16A34A"], ["Failed", "failed", "#DC2626"], ["Skipped", "skipped", "#94a3b8"], ["Read", "read", "#8B2CF5"]].map(([label, k, color]) => ({ label, data: d.channels.map((c) => c[k]), backgroundColor: color })) }} /></div></Panel>
          <Panel title="Sent per day"><div className="h-64"><Bar options={{ responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } }} data={{ labels: d.daily.map((x) => x.day), datasets: [{ data: d.daily.map((x) => x.sent), backgroundColor: "#201D4D" }] }} /></div></Panel>
        </div>
        <p className="mt-2 text-xs text-[#64748B]">“Delivered” is confirmed only when the customer's browser receives an in-app message. E-mail, SMS and push report provider acceptance (“sent”).</p>
      </>)}
    </div>
  );
};

const SettingsModal = ({ onClose, onSaved }) => {
  const { data: d, error } = useLoad(() => api("settings"), "s");
  const [s, setS] = useState(null);
  const { busy, err, fieldErr, run } = useCall();
  useEffect(() => { if (d) setS(d.settings); }, [d]);
  const edit = d?.viewer.is_superuser;
  const tog = (k, l, note) => <Check label={l} note={note} checked={s[k]} disabled={!edit} onChange={(x) => setS({ ...s, [k]: x })} />;
  const field = (k, l, type = "text", help) => <Field label={l} help={help} error={fieldErr[k]}><input type={type} className={inputCls} disabled={!edit} value={s[k]} onChange={(e) => setS({ ...s, [k]: e.target.value })} /></Field>;
  return (
    <Modal size="lg" title="Notification Settings" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{edit && s && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), onSaved)}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
      {error && <ErrBox>{error.message}</ErrBox>}{!s && !error && <Spinner />}
      {s && (<>
        {!edit && <Note>Only a Super Admin can change these settings.</Note>}
        {[["in_app_enabled", "In-App Notifications", "in_app"], ["email_enabled", "Email Notifications", "email"], ["sms_enabled", "SMS Notifications", "sms"], ["push_enabled", "Push Notifications", "push"]].map(([k, l, c]) => <div key={k}>{tog(k, `Enable ${l}`, d.channels[c].reason)}</div>)}
        <Check label="WhatsApp Notifications" checked={false} disabled note="No WhatsApp provider is integrated." onChange={() => {}} />
        {tog("scheduled_enabled", "Enable Scheduled Notifications", "When off, due notifications wait until switched on.")}{tog("promotional_enabled", "Enable Promotional Notifications")}
        <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
          {field("max_retries", "Maximum Retry Attempts", "number")}{field("retry_interval_minutes", "Retry Interval (minutes)", "number")}
          <Field label="Default Priority"><select className={inputCls} disabled={!edit} value={s.default_priority} onChange={(e) => setS({ ...s, default_priority: e.target.value })}><option value="low">Low</option><option value="normal">Normal</option><option value="high">High</option></select></Field>
          {field("retention_days", "Customer inbox retention (days)", "number", "0 = keep. Older messages are hidden, records are kept.")}
          {field("quiet_start", "Promotional quiet hours from", "time")}{field("quiet_end", "Promotional quiet hours until", "time")}
          {field("sms_template_id", "SMS flow template ID (MSG91)", "text", "Variables: title, message.")}
        </div>
        <p className="text-xs text-[#64748B]">The sender name and address come from Admin Settings › Email & Authentication; provider keys are never repeated here.</p>
        <ErrBox>{err}</ErrBox>
      </>)}
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ page
const EMPTY = { search: "", category: "", channel: "", audience: "", status: "", created_by: "", date_from: "", date_to: "" };
const NotificationManagement = () => {
  const may = useModuleCan("notifications");
  const location = useLocation();
  const navigate = useNavigate();
  const [tab, setTab] = useState("all");
  const [f, setF] = useState(EMPTY);
  const [sort, setSort] = useState("newest");
  const [paging, setPaging] = useState({ page: 1, page_size: 10 });
  const [version, setVersion] = useState(0);
  const [modal, setModal] = useState(null);
  const search = useDebounced(f.search);
  const listTab = ["templates", "analytics"].includes(tab) ? "all" : tab;
  const { data: d, loading, error, reload } = useLoad(() => api("list", { ...f, search, sort, tab: listTab, ...paging }), JSON.stringify([f.category, f.channel, f.audience, f.status, f.created_by, f.date_from, f.date_to, search, sort, listTab, paging, version]));
  const { dots, node } = useMenu();
  const opened = useRef(false);
  useEffect(() => { if (d && location.pathname.endsWith("/notification") && !opened.current) { opened.current = true; if (may.create) setModal({ kind: "compose", initial: null }); } if (!location.pathname.endsWith("/notification")) opened.current = false; }, [d, location.pathname]);
  const refresh = () => setVersion((n) => n + 1);
  const set = (k, v) => { setF((p) => ({ ...p, [k]: v })); setPaging((p) => ({ ...p, page: 1 })); };
  const pickTab = (t) => { setTab(t); setPaging((p) => ({ ...p, page: 1 })); };
  const clear = () => { setF(EMPTY); setSort("newest"); setPaging({ page: 1, page_size: paging.page_size }); };
  const close = () => { setModal(null); if (location.pathname.endsWith("/notification")) navigate("/notificationsList", { replace: true }); };
  const done = (r) => { toast.success(r.message); close(); refresh(); };
  const act = (kind, n) => setModal({ kind, n });
  const items = (n) => {
    const list = [["View Details", Eye, () => act("report", n)]];
    if (n.state !== "archived") {
      if (n.state === "draft" && may.edit) list.push(["Edit Draft", Pencil, () => setModal({ kind: "compose", initial: n })]);
      if (n.state === "draft" && may.create) list.push(["Send Draft", Send, () => setModal({ kind: "compose", initial: n })]);
      if (n.state === "scheduled" && may.create) list.push(["Edit Scheduled Notification", Pencil, () => setModal({ kind: "compose", initial: n })]);
      if (n.state === "scheduled" && may.edit) list.push(["Reschedule", CalendarClock, () => act("reschedule", n)], ["Cancel Scheduled Notification", XCircle, () => act("cancel", n), true]);
      if (n.state === "cancelled" && may.edit) list.push(["Reschedule", CalendarClock, () => act("reschedule", n)]);
      if (may.create) list.push(["Duplicate Notification", Copy, () => act("duplicate", n)]);
      if (["failed", "partial"].includes(n.state) && may.edit) list.push(["Retry Failed Delivery", RotateCcw, () => act("retry", n)]);
    }
    if (!n.historical) list.push(["View Delivery Report", BarChart3, () => act("report", n)]);
    if (n.state === "archived" && may.edit) list.push(["Restore Notification", ArchiveRestore, () => act("restore", n)]);
    if (n.state !== "archived" && may.delete) list.push(["Archive Notification", Archive, () => act("archive", n), true]);
    if (may.delete && ["draft", "cancelled"].includes(n.state) && !n.stats) list.push(["Delete Draft", Trash2, () => act("delete", n), true]);
    return list;
  };
  const s = d?.stats;
  const cards = [["all", "Total Notifications", s?.total, Bell, "bg-purple-50 text-[#8B2CF5]"], ["sent", "Sent Notifications", s?.sent, CheckCircle2, "bg-green-50 text-green-600"], ["scheduled", "Scheduled", s?.scheduled, CalendarClock, "bg-blue-50 text-blue-600"], ["drafts", "Draft Notifications", s?.drafts, FileEdit, "bg-slate-100 text-slate-600"],
    ["analytics", "Delivered Messages", s?.delivered, Smartphone, "bg-cyan-50 text-cyan-600"], ["failed", "Failed Deliveries", s?.failed, AlertTriangle, "bg-red-50 text-red-600"], ["analytics2", "Read", s?.read, MailOpen, "bg-emerald-50 text-emerald-600"], ["analytics3", "Unread", s?.unread, EyeOff, "bg-orange-50 text-orange-600"]];
  const tabs = [["all", "All Notifications", s?.total], ["sent", "Sent", s?.sent], ["scheduled", "Scheduled", s?.scheduled], ["drafts", "Drafts", s?.drafts], ["failed", "Failed", s?.failed_notifications], ["archived", "Archived", s?.archived], ["templates", "Templates", s?.templates || undefined], ["analytics", "Analytics"]];
  const rows = d?.notifications || [];
  const sel = (k, label, options) => <select aria-label={label} className={inputCls} value={f[k]} onChange={(e) => set(k, e.target.value)}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>;
  const filtered = Object.values(f).some(Boolean) || tab !== "all";

  return (
    <Page title="Notification Management" subtitle="Create, schedule, manage and monitor customer communications across ApnaGhar."
      actions={<><Btn tone="light" onClick={refresh}><RefreshCw size={15} className={loading ? "animate-spin" : ""} />Refresh</Btn><Btn tone="light" onClick={() => pickTab("analytics")}><BarChart3 size={15} />Notification Analytics</Btn><Btn tone="light" onClick={() => pickTab("templates")}><Layers size={15} />Templates</Btn>{may.isSuper && <Btn tone="navy" onClick={() => setModal({ kind: "settings" })}><Settings2 size={15} />Notification Settings</Btn>}{may.create && <Btn disabled={!d} onClick={() => setModal({ kind: "compose", initial: null })}><Plus size={16} />Send Notification</Btn>}</>}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      {d && !may.create && !may.edit && !may.delete && <div className="mb-3 text-xs text-[#64748B]">Your account can view notifications but not change or send them.</div>}
      <Stats cards={cards} onPick={(k) => pickTab(k.startsWith("analytics") ? "analytics" : k)} />
      {s?.historical > 0 && <p className="mb-3 text-xs text-[#64748B]">{s.historical} older record(s) are counted as sent, but their delivery and reading were never tracked.</p>}
      <Tabs label="Notification status" tabs={tabs} value={tab} onChange={pickTab} />
      {tab === "templates" && d && <Templates meta={d} version={version} onChanged={refresh} onUse={(t) => setModal({ kind: "compose", initial: { title: t.title, message: t.message, category: t.category, channels: t.channels } })} />}
      {tab === "analytics" && <Analytics version={version} />}
      {!["templates", "analytics"].includes(tab) && (<>
        <section aria-label="Filters" className="p-3 mb-3 bg-white border shadow-sm rounded-2xl border-[#E2E8F0]">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5">
            <SearchBox value={f.search} onChange={(v) => set("search", v)} label="Search notifications" placeholder="Search title or message" />
            {sel("category", "Category", [["", "All categories"], ...(d?.options.categories || []).map((c) => [c, c])])}
            {sel("channel", "Channel", [["", "Any channel"], ...Object.entries(CHANNELS)])}
            {sel("audience", "Target audience", [["", "Any audience"], ...Object.values(d?.options.user_types || {}).map((x) => [x, x]), ["All customers", "All customers"], ["selected customer", "Specific customers"]])}
            {sel("status", "Delivery status", [["", "Any status"], ...Object.entries(STATE).filter(([k]) => k !== "archived").map(([k, x]) => [k, x[1]])])}
            {sel("created_by", "Created by", [["", "Any creator"], ...(d?.options.creators || []).map((c) => [c, c])])}
            <label className="flex items-center gap-2 text-xs text-[#64748B]">From<input type="date" aria-label="From date" className={inputCls} value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></label>
            <label className="flex items-center gap-2 text-xs text-[#64748B]">To<input type="date" aria-label="To date" className={inputCls} value={f.date_to} onChange={(e) => set("date_to", e.target.value)} /></label>
            <select aria-label="Sort" className={inputCls} value={sort} onChange={(e) => setSort(e.target.value)}><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select>
            <Btn tone="light" onClick={clear}>Clear Filters</Btn>
          </div>
        </section>
        {loading && <Skeleton />}
        {!loading && error && <Failed error={error} onRetry={reload} />}
        {!loading && !error && rows.length === 0 && <Empty icon={Bell} title={filtered ? "No notifications match this view" : "No notifications yet"} text={filtered ? "Try another tab or clear the filters." : "Create your first notification."}>{filtered && <Btn tone="soft" small onClick={() => { clear(); pickTab("all"); }}>Clear Filters</Btn>}</Empty>}
        {!loading && !error && rows.length > 0 && (
          <TableShell minWidth={1350} columns={["Sr. No.", "Notification Title", "Message Preview", "Category", "Channel", "Target Audience", "Recipients", "Delivery Status", "Scheduled", "Sent", "Created By", "Actions"]}>
            {rows.map((n, i) => (
              <tr key={n._id} className="group hover:bg-purple-50/50">
                <Td>{(d.page - 1) * d.page_size + i + 1}</Td>
                <Td><div className="w-[190px]"><button type="button" onClick={() => act("report", n)} className="font-semibold text-left break-words text-[#201D4D] hover:underline">{n.title}</button><div className="flex flex-wrap gap-1 mt-1">{n.test && <Pill tone="cyan">Test</Pill>}{n.possible_duplicate && <span title="Same title and message as another record created within a minute"><Pill tone="amber">Possible duplicate</Pill></span>}</div></div></Td>
                <Td><div className="w-[240px] break-words line-clamp-2">{n.message}</div><button type="button" onClick={() => act("report", n)} className="text-xs underline text-[#8B2CF5]">View Details</button></Td>
                <Td>{n.category || <span className="text-slate-400">Not recorded</span>}</Td><Td>{n.channels.map((c) => CHANNELS[c]).join(", ") || <span className="text-slate-400">Not recorded</span>}</Td><Td>{n.audience_label}</Td><Td>{n.recipient_count ?? "—"}</Td>
                <Td><StatePill v={n.state} /><div className="mt-1 text-xs text-[#64748B] w-[150px]">{delivery(n)}</div></Td><Td>{n.scheduled_at ? when(n.scheduled_at) : "—"}</Td><Td>{n.sent_at ? when(n.sent_at) : "—"}</Td><Td>{n.created_by}</Td>
                <Td actions>{dots(n.title, items(n))}</Td>
              </tr>))}
          </TableShell>
        )}
        {!loading && !error && d?.total > 0 && <Pager meta={d} onPage={(page) => setPaging((p) => ({ ...p, page }))} onSize={(page_size) => setPaging({ page: 1, page_size })} />}
      </>)}
      {node}
      {d && modal?.kind === "compose" && <Composer meta={d} initial={modal.initial} onClose={() => { close(); refresh(); }} onDone={done} />}
      {modal?.kind === "report" && <Report id={modal.n._id} version={version} onClose={close} />}
      {["cancel", "reschedule", "retry", "duplicate", "archive", "restore", "delete"].includes(modal?.kind) && <Confirm kind={modal.kind} n={modal.n} onClose={close} onDone={done} />}
      {modal?.kind === "settings" && <SettingsModal onClose={close} onSaved={done} />}
    </Page>
  );
};

export default NotificationManagement;
