import React, { useEffect, useState } from "react";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { ArcElement, BarElement, CategoryScale, Chart as ChartJS, Legend, LinearScale, LineElement, PointElement, Tooltip } from "chart.js";
import { Bar, Doughnut, Line } from "react-chartjs-2";
import {
  Archive, ArchiveRestore, BarChart3, CheckCircle2, Clock3, Download, Eye, Flag, Frown, Inbox, LayoutGrid, List, Meh, MessageSquare, Paperclip, PlayCircle, RefreshCw, RotateCcw,
  Send, Settings2, Smile, Star, StickyNote, Trash2, UserPlus, AlertCircle, CornerUpLeft,
} from "lucide-react";
import { Btn, Check, cx, ErrBox, Field, inputCls, Modal, Note, Spinner, useCall } from "../VirtualTours/tourUi";
import { csv, Empty, Failed, makeApi, mediaUrl, Page, Pager, Panel, Pill, SearchBox, Skeleton, Stats, TableShell, Tabs, Td, useDebounced, useLoad, useMenu, when } from "../shared/adminKit";

ChartJS.register(ArcElement, BarElement, CategoryScale, Legend, LinearScale, LineElement, PointElement, Tooltip);
const api = makeApi("admin_feedback");
const STATUS = { new: ["purple", "New"], pending: ["orange", "Pending"], in_progress: ["cyan", "In Progress"], replied: ["blue", "Replied"], resolved: ["green", "Resolved"], archived: ["slate", "Archived"] };
const PRIORITY = { low: ["slate", "Low"], normal: ["blue", "Normal"], high: ["orange", "High"], urgent: ["red", "Urgent"] };
const StatusPill = ({ v }) => <Pill tone={STATUS[v]?.[0]}>{STATUS[v]?.[1] || v}</Pill>;
const PriorityPill = ({ v }) => <Pill tone={PRIORITY[v]?.[0]}>{PRIORITY[v]?.[1] || v}</Pill>;
export const Stars = ({ n, size = 14 }) => (n ? <span className="inline-flex" role="img" aria-label={`${n} out of 5 stars`}>{[1, 2, 3, 4, 5].map((i) => <Star key={i} size={size} className={i <= n ? "text-[#F59E0B] fill-[#F59E0B]" : "text-slate-300"} />)}</span> : <span className="text-xs text-slate-400">Not rated</span>);
const Face = ({ f, size = 36 }) => (f.image ? <img src={mediaUrl(f.image)} alt="" className="object-cover rounded-full" style={{ width: size, height: size }} />
  : <span aria-hidden="true" className="flex items-center justify-center flex-none rounded-full bg-purple-100 text-[#6d1fc9] text-xs font-bold" style={{ width: size, height: size }}>{(f.name || "?").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase()}</span>);
const EMPTY = { search: "", rating: "", category: "", user_type: "", priority: "", assigned_admin: "", date_from: "", date_to: "", sentiment: "", awaiting: false, unresolved: false };
const SORTS = [["newest", "Newest first"], ["oldest", "Oldest first"], ["rating_high", "Highest rating"], ["rating_low", "Lowest rating"]];

const Analytics = ({ version }) => {
  const [range, setRange] = useState({ date_from: "", date_to: "" });
  const { data: d, error, reload } = useLoad(() => api("analytics", range), JSON.stringify(range) + version);
  const options = { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } } };
  const counts = { y: { beginAtZero: true, ticks: { precision: 0 } } };
  return (
    <div>
      <div className="flex flex-wrap items-end gap-2 mb-3">
        <label className="text-xs text-[#64748B]">From<input type="date" aria-label="Analytics from" className={inputCls} value={range.date_from} onChange={(e) => setRange({ ...range, date_from: e.target.value })} /></label>
        <label className="text-xs text-[#64748B]">To<input type="date" aria-label="Analytics to" className={inputCls} value={range.date_to} onChange={(e) => setRange({ ...range, date_to: e.target.value })} /></label>
        <Btn tone="light" onClick={() => setRange({ date_from: "", date_to: "" })}>All time</Btn>
      </div>
      {error && <Failed error={error} onRetry={reload} />}
      {!d && !error && <Spinner />}
      {d && d.stats.total === 0 && <Empty icon={BarChart3} title="No feedback in this period" text="Analytics appear as soon as customers send feedback. Nothing is estimated." />}
      {d && d.stats.total > 0 && (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          <Panel title="Customer satisfaction">
            <div className="flex flex-wrap items-center gap-6 mb-3">
              <div><div className="text-4xl font-extrabold text-[#172033]">{d.stats.average ?? "—"}<span className="text-lg text-[#64748B]"> / 5</span></div><Stars n={Math.round(d.stats.average || 0)} size={18} /></div>
              <div><div className="text-3xl font-extrabold text-[#16A34A]">{d.satisfaction === null ? "—" : `${d.satisfaction}%`}</div><div className="text-xs text-[#64748B]">satisfied (4–5 stars) of {d.stats.rated} rated</div></div>
            </div>
            {d.distribution.map((x) => { const p = d.stats.rated ? (100 * x.count) / d.stats.rated : 0; return <div key={x.stars} className="flex items-center gap-2 mb-1.5 text-sm"><span className="w-12 text-[#64748B]">{x.stars} star</span><span className="flex-1 h-2.5 overflow-hidden rounded-full bg-slate-100"><span className="block h-full bg-[#F59E0B]" style={{ width: `${p}%` }} /></span><span className="w-8 text-right font-semibold">{x.count}</span></div>; })}
          </Panel>
          <Panel title="Resolved vs unresolved"><div className="h-60"><Doughnut options={options} data={{ labels: ["Resolved", "Unresolved"], datasets: [{ data: [d.stats.resolved, d.stats.unresolved], backgroundColor: ["#16A34A", "#F59E0B"] }] }} /></div></Panel>
          <Panel title="Monthly feedback"><div className="h-60"><Line options={{ ...options, scales: counts }} data={{ labels: d.monthly.map((m) => m.month), datasets: [{ label: "Feedback", data: d.monthly.map((m) => m.count), borderColor: "#8B2CF5", backgroundColor: "#8B2CF5" }] }} /></div></Panel>
          <Panel title="Categories"><div className="h-60"><Bar options={{ ...options, indexAxis: "y", plugins: { legend: { display: false } }, scales: { x: { beginAtZero: true, ticks: { precision: 0 } } } }} data={{ labels: d.categories.map((c) => c.category), datasets: [{ data: d.categories.map((c) => c.count), backgroundColor: "#201D4D" }] }} /></div></Panel>
        </div>
      )}
    </div>
  );
};

const Details = ({ id, meta, focus, onClose, onChanged, onAct }) => {
  const [version, setVersion] = useState(0);
  const { data: d, error, reload } = useLoad(() => api("detail", { feedback_id: id }), id + version + meta.version);
  const f = d?.feedback;
  const { busy, err, run } = useCall();
  const [reply, setReply] = useState("");
  const [email, setEmail] = useState(true);
  const [note, setNote] = useState("");
  const can = meta.viewer.can_manage;
  const after = (r) => { toast.success(r.message); if (r.warning) toast.warn(r.warning, { autoClose: 9000 }); setVersion((n) => n + 1); onChanged(); };
  useEffect(() => { if (f && focus) document.getElementById(focus)?.focus(); }, [Boolean(f), focus]);
  const download = () => api("attachment", { feedback_id: id }).then((a) => { const el = document.createElement("a"); el.href = `data:${a.mime};base64,${a.data}`; el.download = a.name; el.click(); }).catch((e) => toast.error(e.message));
  return (
    <Modal size="xl" title="Feedback Details" subtitle={f && <span className="inline-flex flex-wrap gap-2"><StatusPill v={f.state} /><PriorityPill v={f.priority} /></span>} onClose={onClose}
      footer={<>{f && can && (f.state === "archived" ? <Btn small tone="light" onClick={() => onAct("restore", f)}>Restore</Btn> : <>
        {f.status !== "in_progress" && f.status !== "resolved" && <Btn small tone="light" onClick={() => onAct("in_progress", f)}>Mark In Progress</Btn>}
        {f.status !== "resolved" ? <Btn small tone="green" onClick={() => onAct("resolve", f)}>Mark Resolved</Btn> : <Btn small tone="light" onClick={() => onAct("reopen", f)}>Reopen</Btn>}
        {meta.viewer.is_superuser && <Btn small tone="light" onClick={() => onAct("assign", f)}>Assign</Btn>}<Btn small tone="light" onClick={() => onAct("priority", f)}>Priority</Btn><Btn small tone="light" onClick={() => onAct("archive", f)}>Archive</Btn></>)}<Btn small tone="light" onClick={onClose}>Close</Btn></>}>
      {error && <Failed error={error} onRetry={reload} />}
      {!d && !error && <Spinner />}
      {f && (<>
        <div className="flex flex-wrap items-center gap-3 p-3 mb-3 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
          <Face f={f} size={52} />
          <div className="flex-1 min-w-0"><div className="font-bold text-[#201D4D]">{f.name}</div><div className="text-sm break-all text-[#64748B]">{f.email || "No e-mail"} · {f.mobile || "No mobile"}</div>
            <div className="text-xs text-[#64748B]">{f.account === "registered" ? `Registered customer${f.user_type ? ` (${f.user_type})` : ""}` : f.account === "deleted" ? "Account deleted" : f.anonymous ? "Anonymous" : "Website visitor"}</div></div>
          <div className="text-right"><Stars n={f.rating} size={18} /><div className="text-xs text-[#64748B]">{when(f.created_at)}</div></div>
        </div>
        <div className="grid grid-cols-2 gap-2 mb-2 text-sm md:grid-cols-3">
          <div><div className="text-xs text-[#64748B]">Category</div><b>{f.category}</b></div><div><div className="text-xs text-[#64748B]">Assigned Admin</div><b>{f.assigned_admin?.name || "Unassigned"}</b></div><div><div className="text-xs text-[#64748B]">Property / reference</div><b>{f.property_name || "—"}</b></div>
        </div>
        {f.subject && <div className="font-semibold text-[#172033]">{f.subject}</div>}
        <p className="p-3 mt-1 mb-3 text-sm break-words whitespace-pre-wrap border rounded-xl border-[#E2E8F0]">{f.message}</p>
        {f.attachment && <Btn tone="soft" small className="mb-3" onClick={download}><Paperclip size={13} />{f.attachment.name} ({Math.round(f.attachment.size / 1024)} KB)</Btn>}
        <h4 className="mt-2 mb-1 text-sm font-bold text-[#201D4D]">Replies</h4>
        {f.replies.length === 0 && <p className="text-sm text-[#64748B]">No reply yet.</p>}
        {f.replies.map((r, i) => <div key={i} className="p-3 mb-2 text-sm rounded-xl bg-purple-50"><div className="break-words whitespace-pre-wrap">{r.message}</div><div className="mt-1 text-xs text-[#64748B]">{r.by} · {when(r.at)}</div><div className="flex flex-wrap gap-1 mt-1">{r.deliveries.map((x, j) => <Pill key={j} tone={x.ok ? "green" : "red"}>{x.channel}: {x.ok ? "sent" : `not sent — ${x.detail}`}</Pill>)}</div></div>)}
        {can && f.state !== "archived" && (
          <div className="p-3 mb-3 border rounded-xl border-[#E2E8F0]">
            <Field label="Reply to customer" help={f.account === "registered" ? "The customer also sees it under “My feedback” on the Contact page." : "This sender has no account: only e-mail can reach them."}><textarea id="fb-reply" className={inputCls} rows={3} maxLength={2000} value={reply} onChange={(e) => setReply(e.target.value)} /></Field>
            <Check label="Also send by e-mail" checked={email} onChange={setEmail} disabled={!d.email_configured || !f.email} note={!d.email_configured ? "E-mail is not configured." : !f.email ? "No e-mail address." : ""} />
            <Btn disabled={busy || reply.trim().length < 3} onClick={() => run(() => api("reply", { feedback_id: id, message: reply.trim(), send_email: email && d.email_configured && Boolean(f.email), send_in_app: true }), (r) => { setReply(""); after(r); })}><Send size={14} />{busy ? "Sending…" : "Send Reply"}</Btn>
          </div>
        )}
        <h4 className="mt-2 mb-1 text-sm font-bold text-[#201D4D]">Internal notes <span className="font-normal text-[#64748B]">(never shown to the customer)</span></h4>
        {f.notes.map((n, i) => <div key={i} className="p-2 mb-1 text-sm rounded-lg bg-amber-50"><div className="break-words">{n.text}</div><div className="text-xs text-[#64748B]">{n.by} · {when(n.at)}</div></div>)}
        {can && f.state !== "archived" && <div className="flex gap-2 mb-3"><input id="fb-note" aria-label="Internal note" className={inputCls} maxLength={1000} placeholder="Add an internal note" value={note} onChange={(e) => setNote(e.target.value)} /><Btn tone="light" disabled={busy || note.trim().length < 2} onClick={() => run(() => api("action", { feedback_id: id, action: "note", text: note.trim() }), (r) => { setNote(""); after(r); })}>Add</Btn></div>}
        <ErrBox>{err}</ErrBox>
        <h4 className="mt-2 mb-1 text-sm font-bold text-[#201D4D]">Activity timeline</h4>
        <ol className="pl-4 m-0 ml-1 list-none border-l-2 border-purple-100">{f.activity.map((a, i) => <li key={i} className="relative py-1 text-sm"><span className="absolute w-2 h-2 rounded-full -left-[21px] top-2.5 bg-[#8B2CF5]" /><b className="capitalize">{a.action}</b> <span className="text-[#64748B]">by {a.by} · {when(a.at)}</span>{a.detail && <div className="text-xs break-words text-[#64748B]">{a.detail}</div>}</li>)}</ol>
      </>)}
    </Modal>
  );
};

const ActionDialog = ({ kind, f, meta, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  const [v, setV] = useState({ priority: f.priority, assigned_admin_id: f.assigned_admin?.id || "", reason: "" });
  const [title, text, tone] = { in_progress: ["Mark as In Progress", "Shows that someone is working on it.", "primary"], resolve: ["Mark as Resolved", "The feedback is closed. It can be reopened.", "green"], reopen: ["Reopen Feedback", "It returns to Pending.", "primary"], archive: ["Archive Feedback", "It leaves the active lists and can be restored.", "red"], restore: ["Restore Feedback", "It returns to the active lists.", "green"], delete: ["Delete Feedback", "It disappears from every list. The record is kept for audit.", "red"], assign: ["Assign to Admin", "", "primary"], priority: ["Change Priority", "", "primary"] }[kind];
  return (
    <Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={() => run(() => api("action", { feedback_id: f._id, action: kind, ...v }), onDone)}>{busy ? "Please wait…" : title}</Btn></>}>
      <div className="p-2 mb-3 text-sm rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]"><b>{f.name}</b><div className="truncate text-[#64748B]">{f.message}</div></div>
      {text && <p className="mb-3 text-sm text-[#64748B]">{text}</p>}
      {kind === "assign" && <Field label="Admin"><select className={inputCls} value={v.assigned_admin_id} onChange={(e) => setV({ ...v, assigned_admin_id: e.target.value })}><option value="">Unassigned</option>{meta.options.admins.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select></Field>}
      {kind === "priority" && <Field label="Priority"><select className={inputCls} value={v.priority} onChange={(e) => setV({ ...v, priority: e.target.value })}>{meta.options.priorities.map((p) => <option key={p} value={p}>{PRIORITY[p][1]}</option>)}</select></Field>}
      {kind === "delete" && <Field label="Reason"><input className={inputCls} maxLength={200} value={v.reason} onChange={(e) => setV({ ...v, reason: e.target.value })} /></Field>}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const SettingsModal = ({ onClose, onSaved }) => {
  const { data: d, error } = useLoad(() => api("settings"), "s");
  const [s, setS] = useState(null);
  const { busy, err, fieldErr, run } = useCall();
  useEffect(() => { if (d) setS(d.settings); }, [d]);
  const edit = d?.viewer.is_superuser;
  const tog = (k, label, note) => <Check label={label} note={note} checked={s[k]} disabled={!edit} onChange={(x) => setS({ ...s, [k]: x })} />;
  return (
    <Modal size="lg" title="Feedback Settings" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{edit && s && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), onSaved)}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
      {error && <ErrBox>{error.message}</ErrBox>}{!s && !error && <Spinner />}
      {s && (<>
        {!edit && <Note>Only a Super Admin can change these settings.</Note>}
        {tog("enabled", "Customer feedback enabled", "When off, the website form refuses submissions.")}{tog("rating_enabled", "Star rating required")}{tog("attachments_enabled", "Allow attachments", "PNG, JPG, WebP or PDF up to 4 MB, visible only to admins.")}
        {tog("allow_anonymous", "Allow anonymous feedback")}{tog("reply_notifications", "Allow reply e-mails to customers", d.email_configured ? "" : "E-mail is not configured yet.")}
        {tog("admin_email_alerts", "E-mail admins about new feedback")}
        <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
          <Field label="Alert e-mail address" help="Blank = active Super Admins" error={fieldErr.alert_email}><input className={inputCls} disabled={!edit} value={s.alert_email} onChange={(e) => setS({ ...s, alert_email: e.target.value })} /></Field>
          <Field label="Maximum message length" error={fieldErr.max_length}><input type="number" className={inputCls} disabled={!edit} value={s.max_length} onChange={(e) => setS({ ...s, max_length: e.target.value })} /></Field>
          <Field label="Default priority"><select className={inputCls} disabled={!edit} value={s.default_priority} onChange={(e) => setS({ ...s, default_priority: e.target.value })}>{Object.entries(PRIORITY).map(([k, x]) => <option key={k} value={k}>{x[1]}</option>)}</select></Field>
          <Field label="Auto-assignment"><select className={inputCls} disabled={!edit} value={s.auto_assign} onChange={(e) => setS({ ...s, auto_assign: e.target.value })}><option value="none">Off</option><option value="least_loaded">Least busy admin</option></select></Field>
        </div>
        {tog("staff_can_manage", "Staff Admins may reply to and manage feedback", "Assigning, deleting and these settings stay Super Admin only.")}
        <ErrBox>{err}</ErrBox>
      </>)}
    </Modal>
  );
};

const FeedbackManagement = () => {
  const [tab, setTab] = useState("all");
  const [f, setF] = useState(EMPTY);
  const [sort, setSort] = useState("newest");
  const [paging, setPaging] = useState({ page: 1, page_size: 10 });
  const [view, setView] = useState("table");
  const [version, setVersion] = useState(0);
  const [modal, setModal] = useState(null);
  const [details, setDetails] = useState(null);
  const search = useDebounced(f.search);
  const query = { ...f, search, sort, tab: tab === "analytics" ? "all" : tab };
  const { data: d, loading, error, reload } = useLoad(() => api("list", { ...query, ...paging }), JSON.stringify({ query, paging, version }));
  const { dots, node } = useMenu();
  const refresh = () => setVersion((n) => n + 1);
  const set = (k, v) => { setF((p) => ({ ...p, [k]: v })); setPaging((p) => ({ ...p, page: 1 })); };
  const pickTab = (t) => { setTab(t); setPaging((p) => ({ ...p, page: 1 })); };
  const clear = () => { setF(EMPTY); setSort("newest"); pickTab("all"); };
  const meta = d && { viewer: d.viewer, options: d.options, version };
  const done = (r) => { toast.success(r.message); if (modal?.kind === "delete") setDetails(null); setModal(null); refresh(); };
  const act = (kind, x) => setModal({ kind, f: x });
  const items = (x) => {
    const can = d.viewer.can_manage, sup = d.viewer.is_superuser, list = [["View Feedback", Eye, () => setDetails({ id: x._id })]];
    if (can && x.state !== "archived") {
      list.push(["Reply to Customer", CornerUpLeft, () => setDetails({ id: x._id, focus: "fb-reply" })], ["Add Internal Note", StickyNote, () => setDetails({ id: x._id, focus: "fb-note" })]);
      if (sup) list.push(["Assign to Admin", UserPlus, () => act("assign", x)]);
      list.push(["Change Priority", Flag, () => act("priority", x)]);
      if (!["in_progress", "resolved"].includes(x.status)) list.push(["Mark as In Progress", PlayCircle, () => act("in_progress", x)]);
      list.push(x.status === "resolved" ? ["Reopen Feedback", RotateCcw, () => act("reopen", x)] : ["Mark as Resolved", CheckCircle2, () => act("resolve", x)], ["Archive Feedback", Archive, () => act("archive", x), true]);
    }
    if (can && x.state === "archived") list.push(["Restore Feedback", ArchiveRestore, () => act("restore", x)]);
    if (sup) list.push(["Delete Feedback", Trash2, () => act("delete", x), true]);
    return list;
  };
  const exportReport = () => api("list", { ...query, page: 1, page_size: 1000 }).then((r) => {
    if (!r.total) return toast.info("There is no feedback to export for these filters.");
    csv("feedback", ["Name", "Email", "Mobile", "User type", "Rating", "Category", "Subject", "Message", "Submitted", "Priority", "Assigned", "Status", "Replied"], r.feedback.map((x) => [x.name, x.email, x.mobile, x.user_type, x.rating || "", x.category, x.subject, x.message, when(x.created_at), x.priority, x.assigned_admin?.name || "", x.state, x.replied ? "yes" : "no"]));
    return toast.success(`Exported ${r.total} record(s).`);
  }).catch((e) => toast.error(e.message));
  const s = d?.stats;
  const card = (key) => { setF(EMPTY); if (["positive", "neutral", "negative"].includes(key)) { pickTab("all"); setF({ ...EMPTY, sentiment: key }); } else if (key === "awaiting") { pickTab("all"); setF({ ...EMPTY, awaiting: true }); } else if (key === "unresolved") { pickTab("all"); setF({ ...EMPTY, unresolved: true }); } else if (key === "analytics") pickTab("analytics"); else pickTab(key); };
  const cards = [["all", "Total Feedback", s?.total, MessageSquare, "bg-purple-50 text-[#8B2CF5]"], ["analytics", "Average Rating", s && (s.average === null ? "No ratings" : `${s.average} / 5`), Star, "bg-amber-50 text-amber-600"],
    ["positive", "Positive Feedback", s?.positive, Smile, "bg-green-50 text-green-600"], ["neutral", "Neutral Feedback", s?.neutral, Meh, "bg-slate-100 text-slate-600"], ["negative", "Negative Feedback", s?.negative, Frown, "bg-red-50 text-red-600"],
    ["awaiting", "Pending Response", s?.pending_response, Clock3, "bg-orange-50 text-orange-600"], ["resolved", "Resolved Feedback", s?.resolved, CheckCircle2, "bg-emerald-50 text-emerald-600"], ["unresolved", "Unresolved Feedback", s?.unresolved, AlertCircle, "bg-blue-50 text-blue-600"]];
  const tabs = [["all", "All Feedback", s?.all], ["new", "New Feedback", s?.new], ["pending", "Pending", s?.pending], ["in_progress", "In Progress", s?.in_progress], ["replied", "Replied", s?.replied], ["resolved", "Resolved", s?.resolved], ["archived", "Archived", s?.archived], ["analytics", "Analytics"]];
  const rows = d?.feedback || [];
  const sel = (k, label, options) => <select aria-label={label} className={inputCls} value={f[k]} onChange={(e) => set(k, e.target.value)}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>;
  const filtered = Object.values(f).some(Boolean) || tab !== "all";

  return (
    <Page title="Customer Feedback Management" subtitle="Monitor customer satisfaction, manage feedback and improve the ApnaGhar experience."
      actions={<><Btn tone="light" onClick={refresh}><RefreshCw size={15} className={loading ? "animate-spin" : ""} />Refresh</Btn><Btn tone="light" onClick={() => pickTab("analytics")}><BarChart3 size={15} />Feedback Analytics</Btn><Btn tone="light" onClick={exportReport}><Download size={15} />Export Report</Btn><Btn tone="navy" onClick={() => setModal({ kind: "settings" })}><Settings2 size={15} />Feedback Settings</Btn></>}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      {d && !d.settings.enabled && <Note>Feedback collection is switched off: the website refuses new submissions.</Note>}
      {d && !d.viewer.can_manage && <div className="mb-3 text-xs text-[#64748B]">Your account can read feedback but not change it.</div>}
      <Stats cards={cards} onPick={card} />
      <Tabs label="Feedback status" tabs={tabs} value={tab} onChange={pickTab} />
      {tab === "analytics" ? <Analytics version={version} /> : (<>
        <section aria-label="Filters" className="p-3 mb-3 bg-white border shadow-sm rounded-2xl border-[#E2E8F0]">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5">
            <SearchBox value={f.search} onChange={(v) => set("search", v)} label="Search feedback" placeholder="Name, e-mail, mobile or feedback text" />
            {sel("rating", "Rating", [["", "Any rating"], ...[5, 4, 3, 2, 1].map((n) => [String(n), `${n} star${n > 1 ? "s" : ""}`])])}
            {sel("category", "Category", [["", "All categories"], ...(d?.options.categories || []).map((c) => [c, c])])}
            {sel("user_type", "User type", [["", "Any user type"], ...(d?.options.user_types || []).map((c) => [c, c])])}
            {sel("priority", "Priority", [["", "Any priority"], ...Object.entries(PRIORITY).map(([k, x]) => [k, x[1]])])}
            {sel("assigned_admin", "Assigned admin", [["", "Any admin"], ["unassigned", "Unassigned"], ...(d?.options.admins || []).map((a) => [a.id, a.name])])}
            <label className="flex items-center gap-2 text-xs text-[#64748B]">From<input type="date" aria-label="From date" className={inputCls} value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></label>
            <label className="flex items-center gap-2 text-xs text-[#64748B]">To<input type="date" aria-label="To date" className={inputCls} value={f.date_to} onChange={(e) => set("date_to", e.target.value)} /></label>
            <select aria-label="Sort" className={inputCls} value={sort} onChange={(e) => { setSort(e.target.value); setPaging((p) => ({ ...p, page: 1 })); }}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            <Btn tone="light" onClick={clear}>Clear Filters</Btn>
          </div>
          {(f.sentiment || f.awaiting || f.unresolved) && <div className="mt-2 text-xs text-[#6d1fc9]">Showing {f.sentiment ? `${f.sentiment} feedback` : f.awaiting ? "feedback awaiting a response" : "unresolved feedback"} (from the statistic card).</div>}
        </section>
        <div className="flex justify-end gap-1 mb-3" role="group" aria-label="View">{[["table", List, "Table View"], ["cards", LayoutGrid, "Card View"]].map(([k, Icon, label]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)} className={cx("flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg", view === k ? "bg-[#201D4D] text-white" : "bg-white border border-[#E2E8F0] text-[#64748B]")}><Icon size={14} />{label}</button>)}</div>
        {loading && <Skeleton />}
        {!loading && error && <Failed error={error} onRetry={reload} />}
        {!loading && !error && rows.length === 0 && <Empty icon={Inbox} title={filtered ? "No feedback matches this view" : "No feedback yet"} text={filtered ? "Try another tab or clear the filters." : "Feedback sent from the website's Contact page will appear here."}>{filtered && <Btn tone="soft" small onClick={clear}>Clear Filters</Btn>}</Empty>}
        {!loading && !error && rows.length > 0 && view === "table" && (
          <TableShell minWidth={1350} columns={["Sr. No.", "Customer", "Customer Name", "Email Address", "User Type", "Rating", "Category", "Feedback Message", "Submitted", "Priority", "Assigned Admin", "Status", "Actions"]}>
            {rows.map((x, i) => (
              <tr key={x._id} className="group hover:bg-purple-50/50">
                <Td>{(d.page - 1) * d.page_size + i + 1}</Td><Td><Face f={x} /></Td><Td><button type="button" onClick={() => setDetails({ id: x._id })} className="font-semibold text-left text-[#201D4D] hover:underline">{x.name}</button></Td>
                <Td className="break-all max-w-[180px]">{x.email || "—"}</Td><Td>{x.user_type || (x.account === "visitor" ? "Visitor" : "—")}</Td><Td><Stars n={x.rating} /></Td><Td>{x.category}</Td>
                <Td><div className="w-[220px] break-words line-clamp-3">{x.subject && <b>{x.subject}: </b>}{x.message}</div>{x.has_attachment && <span className="inline-flex items-center gap-1 text-xs text-[#64748B]"><Paperclip size={11} />attachment</span>}</Td>
                <Td className="whitespace-nowrap">{when(x.created_at, false)}</Td><Td><PriorityPill v={x.priority} /></Td><Td>{x.assigned_admin?.name || <span className="text-slate-400">Unassigned</span>}</Td><Td><StatusPill v={x.state} /></Td>
                <Td actions>{dots(x.name, items(x))}</Td>
              </tr>))}
          </TableShell>
        )}
        {!loading && !error && rows.length > 0 && view === "cards" && (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">{rows.map((x) => (
            <article key={x._id} className="flex flex-col p-4 bg-white border shadow-sm rounded-2xl border-[#E2E8F0] hover:shadow-md">
              <div className="flex items-start gap-3"><Face f={x} /><div className="flex-1 min-w-0"><div className="font-semibold truncate">{x.name}</div><div className="text-xs truncate text-[#64748B]">{x.email}</div></div>{dots(x.name, items(x))}</div>
              <div className="flex items-center justify-between mt-2"><Stars n={x.rating} /><span className="text-xs text-[#64748B]">{when(x.created_at, false)}</span></div>
              <div className="mt-2 text-xs font-semibold text-[#64748B]">{x.category}</div>{x.subject && <div className="font-semibold">{x.subject}</div>}
              <p className="flex-1 mt-1 mb-3 text-sm break-words whitespace-pre-wrap">{x.message}</p>
              <div className="flex flex-wrap items-center gap-1.5"><StatusPill v={x.state} /><PriorityPill v={x.priority} /><Btn tone="soft" small className="ml-auto" onClick={() => setDetails({ id: x._id })}>Open</Btn></div>
            </article>))}</div>
        )}
        {!loading && !error && d?.total > 0 && <Pager meta={d} onPage={(page) => setPaging((p) => ({ ...p, page }))} onSize={(page_size) => setPaging({ page: 1, page_size })} />}
      </>)}
      {node}
      {details && meta && <Details id={details.id} focus={details.focus} meta={meta} onClose={() => !modal && setDetails(null)} onChanged={refresh} onAct={act} />}
      {meta && modal && modal.kind !== "settings" && <ActionDialog kind={modal.kind} f={modal.f} meta={meta} onClose={() => setModal(null)} onDone={done} />}
      {modal?.kind === "settings" && <SettingsModal onClose={() => setModal(null)} onSaved={done} />}
    </Page>
  );
};

export default FeedbackManagement;
