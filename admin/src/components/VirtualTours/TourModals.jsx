import React, { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Copy, ExternalLink, Plus, Trash2 } from "lucide-react";
import { api, Btn, Check, cx, ErrBox, Field, fmtDate, fmtStamp, inputCls, Modal, Note, Person, Spinner, StatusPill, Tag, Thumb, todayIST, useCall } from "./tourUi";

export const propertyPath = (p) => `/${p.kind === "Project" ? "project-details" : "property-details"}/${p.id}`;
export const ACTION_LABEL = {
  view: "View Tour Details", edit: "Edit Tour", confirm: "Confirm Tour", assign: "Assign Admin", reschedule: "Reschedule Tour", start: "Mark In Progress",
  join: "Join Virtual Tour", copy_link: "Copy Meeting Link", remind: "Send Reminder", complete: "Mark as Completed", cancel: "Cancel Tour",
  delete: "Delete Tour", restore: "Restore Deleted Tour",
};
const DURATIONS = [15, 30, 45, 60, 90, 120];

const urlProblem = (platform, link) => {
  if (!link) return platform === "custom" ? "Enter the meeting link." : "";
  try { if (new URL(link).protocol !== "https:") return "The link must start with https://"; } catch (e) { return "Enter a complete link, starting with https://"; }
  return "";
};

const TourSummary = ({ t }) => (
  <div className="flex items-center gap-3 p-3 mb-3 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
    <Thumb item={t.property} />
    <div className="min-w-0 text-sm">
      <div className="font-semibold truncate text-[#172033]">{t.property.name}</div>
      <div className="text-xs text-[#64748B]">{t.code} · {t.customer.name} · {fmtDate(t.schedule_date)} {t.time_text} IST</div>
    </div>
  </div>
);

const NotifyChecks = ({ v, set, cfg, emailConfigured }) => (
  <div className="p-3 mb-3 border rounded-xl border-[#E2E8F0]">
    <Check label="Send e-mail notification to the customer" checked={v.send_email} onChange={(x) => set("send_email", x)} disabled={!cfg.email_notifications || !emailConfigured}
      note={!emailConfigured ? "E-mail is not configured (Admin Settings › Email & Authentication)." : !cfg.email_notifications ? "Switched off in Virtual Tour Settings." : ""} />
    <Check label="Send SMS notification to the customer" checked={v.send_sms} onChange={(x) => set("send_sms", x)} disabled={!cfg.sms_notifications}
      note={!cfg.sms_notifications ? "SMS is switched off in Virtual Tour Settings." : ""} />
  </div>
);

// ------------------------------------------------------------------------------------------------ type-ahead picker
const Picker = ({ kind, value, onPick, placeholder, label }) => {
  const [q, setQ] = useState("");
  const [items, setItems] = useState(null);
  const [open, setOpen] = useState(false);
  const [err, setErr] = useState("");
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    const t = setTimeout(() => api("lookup", { kind, q }).then((d) => live && (setItems(d.items), setErr(""))).catch((e) => live && setErr(e.message)), 300);
    return () => { live = false; clearTimeout(t); };
  }, [q, kind, open]);
  if (value) {
    return (
      <span className="flex items-center gap-2 p-2 border rounded-lg border-[#E2E8F0] bg-[#F8FAFC]">
        {kind === "user" ? <span className="flex-1 min-w-0"><Person p={value} compact /></span> : (
          <><Thumb item={value} size={36} /><span className="flex-1 min-w-0"><span className="block text-sm font-semibold truncate">{value.name}</span><span className="block text-xs text-[#64748B] truncate">{value.location}</span></span></>)}
        <Btn tone="light" small onClick={(e) => { e.preventDefault(); onPick(null); setQ(""); setOpen(true); }}>Change</Btn>
      </span>
    );
  }
  return (
    <span className="relative block">
      <input className={inputCls} value={q} placeholder={placeholder} aria-label={label} onFocus={() => setOpen(true)} onBlur={() => setTimeout(() => setOpen(false), 200)} onChange={(e) => { setQ(e.target.value); setOpen(true); }} />
      {open && (
        <span role="listbox" className="absolute left-0 right-0 z-20 block mt-1 overflow-y-auto bg-white border rounded-lg shadow-xl max-h-56 border-[#E2E8F0]">
          {err && <span className="block px-3 py-2 text-sm text-red-600">{err}</span>}
          {!err && items === null && <span className="block px-3 py-2 text-sm text-[#64748B]">Searching…</span>}
          {!err && items?.length === 0 && <span className="block px-3 py-2 text-sm text-[#64748B]">No bookable match found.</span>}
          {!err && items?.map((it) => (
            <button key={it.id} type="button" role="option" aria-selected="false" onMouseDown={(e) => e.preventDefault()} onClick={(e) => { e.preventDefault(); onPick(it); setOpen(false); }}
              className="block w-full px-3 py-2 text-left border-b border-slate-50 hover:bg-purple-50 focus:bg-purple-50">
              <span className="block text-sm font-semibold text-[#172033]">{it.name}</span>
              <span className="block text-xs text-[#64748B]">{kind === "user" ? [it.email, it.mobile, it.user_type].filter(Boolean).join(" · ") : [it.type, it.location].filter(Boolean).join(" · ")}</span>
            </button>
          ))}
        </span>
      )}
    </span>
  );
};

// ------------------------------------------------------------------------------------------------ schedule / edit
export const ScheduleModal = ({ meta, date, onClose, onDone }) => {
  const { settings: cfg, viewer, options } = meta;
  const { busy, err, fieldErr, run } = useCall();
  const [local, setLocal] = useState({});
  const [listing, setListing] = useState(null);
  const [customer, setCustomer] = useState(null);
  const [owner, setOwner] = useState(null);
  const [v, setV] = useState({ tour_type: "Property", date: date || "", time: "", duration: cfg.default_duration, platform: cfg.default_platform, meeting_link: "", customer_message: "", admin_notes: "",
    assigned_admin_id: viewer.is_superuser ? "" : viewer.id, send_email: cfg.email_notifications && meta.email_configured, send_sms: false });
  const set = (k, x) => setV((p) => ({ ...p, [k]: x }));
  const submit = () => {
    const e = {};
    if (!listing) e.listing_id = "Select a property or project.";
    if (!customer) e.customer_id = "Select the customer.";
    if (!owner) e.owner_id = "Select the owner or builder.";
    if (!v.date) e.date = "Select the tour date.";
    else if (v.date < todayIST()) e.date = "The date cannot be in the past.";
    if (!v.time) e.time = "Select the tour time.";
    else if (v.date && new Date(`${v.date}T${v.time}:00+05:30`) <= new Date()) e.time = "This time has already passed.";
    const u = urlProblem(v.platform, v.meeting_link.trim());
    if (u) e.meeting_link = u;
    if (customer && owner && customer.id === owner.id) e.customer_id = "The customer and the owner must be different people.";
    setLocal(e);
    if (Object.keys(e).length) return;
    run(() => api("create", { ...v, meeting_link: v.platform === "apnaghar" ? "" : v.meeting_link.trim(), listing_id: listing.id, customer_id: customer.id, owner_id: owner.id }), onDone);
  };
  const E = { ...fieldErr, ...local };
  return (
    <Modal size="lg" title="Schedule New Tour" subtitle="All times are India Standard Time (Asia/Kolkata)." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Close</Btn><Btn disabled={busy} onClick={submit}>{busy ? "Scheduling…" : "Schedule Tour"}</Btn></>}>
      <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
        <Field label="Listing Type" required><select className={inputCls} value={v.tour_type} onChange={(e) => { set("tour_type", e.target.value); setListing(null); setOwner(null); }}><option>Property</option><option>Project</option></select></Field>
        <Field label={`Select ${v.tour_type}`} required error={E.listing_id}>
          <Picker key={v.tour_type} kind={v.tour_type.toLowerCase()} label={`Search ${v.tour_type}`} placeholder="Search by name or city" value={listing} onPick={(x) => { setListing(x); setOwner(x?.owner?.available ? x.owner : null); }} />
        </Field>
        <Field label="Select Customer" required error={E.customer_id}><Picker kind="user" label="Search customer" placeholder="Search name, e-mail or mobile" value={customer} onPick={setCustomer} /></Field>
        <Field label="Owner / Builder" required error={E.owner_id} help="Filled from the selected listing."><Picker kind="user" label="Search owner or builder" placeholder="Search owner or builder" value={owner} onPick={setOwner} /></Field>
        <Field label="Assign Admin" error={E.assigned_admin_id}>
          <select className={inputCls} disabled={!viewer.is_superuser} value={v.assigned_admin_id} onChange={(e) => set("assigned_admin_id", e.target.value)}>
            {viewer.is_superuser && <option value="">{cfg.auto_assign === "least_loaded" ? "Automatic (least busy)" : "Unassigned"}</option>}
            {options.admins.map((a) => <option key={a.id} value={a.id}>{a.name}{a.is_superuser ? " (Super Admin)" : ""}</option>)}
          </select>
        </Field>
        <Field label="Duration" required error={E.duration}><select className={inputCls} value={v.duration} onChange={(e) => set("duration", Number(e.target.value))}>{[...new Set([...DURATIONS, cfg.default_duration])].sort((a, b) => a - b).map((n) => <option key={n} value={n}>{n} minutes</option>)}</select></Field>
        <Field label="Tour Date" required error={E.date}><input type="date" min={todayIST()} className={inputCls} value={v.date} onChange={(e) => set("date", e.target.value)} /></Field>
        <Field label="Tour Time (IST)" required error={E.time} help={cfg.time_slots.length ? `Available: ${cfg.time_slots.map((w) => `${w.start}–${w.end}`).join(", ")}` : ""}><input type="time" className={inputCls} value={v.time} onChange={(e) => set("time", e.target.value)} /></Field>
        <Field label="Meeting Platform" required error={E.platform}><select className={inputCls} value={v.platform} onChange={(e) => set("platform", e.target.value)}>{options.platforms.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}</select></Field>
        {v.platform === "apnaghar"
          ? <div className="self-center mb-3 text-xs text-[#64748B]">The in-app call is created automatically. Participants join from the ApnaGhar mobile app.</div>
          : <Field label="Meeting Link" required={v.platform === "custom"} error={E.meeting_link} help="Create the meeting in your provider and paste its link. It is required before the tour can be confirmed.">
              <input className={inputCls} value={v.meeting_link} onChange={(e) => set("meeting_link", e.target.value)} placeholder="https://…" /></Field>}
      </div>
      <Field label="Customer Message"><textarea className={inputCls} rows={2} maxLength={1000} value={v.customer_message} onChange={(e) => set("customer_message", e.target.value)} /></Field>
      <Field label="Admin Notes" help="Internal. Never sent to the customer."><textarea className={inputCls} rows={2} maxLength={2000} value={v.admin_notes} onChange={(e) => set("admin_notes", e.target.value)} /></Field>
      <NotifyChecks v={v} set={set} cfg={cfg} emailConfigured={meta.email_configured} />
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

export const EditModal = ({ tour, meta, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [local, setLocal] = useState({});
  const [owner, setOwner] = useState(tour.owner.available ? tour.owner : null);
  const [v, setV] = useState(null);
  const [loadErr, setLoadErr] = useState("");
  useEffect(() => { api("detail", { tour_id: tour._id }).then((d) => setV({ platform: d.tour.platform, meeting_link: d.tour.meeting_link, duration: d.tour.duration, customer_message: d.tour.customer_message, admin_notes: d.tour.admin_notes })).catch((e) => setLoadErr(e.message)); }, [tour._id]);
  const set = (k, x) => setV((p) => ({ ...p, [k]: x }));
  const canLookup = meta.viewer.is_superuser || meta.settings.staff_can_create;
  const submit = () => {
    const u = v.platform === "apnaghar" ? "" : urlProblem(v.platform, v.meeting_link.trim());
    setLocal(u ? { meeting_link: u } : {});
    if (u) return;
    run(() => api("update", { tour_id: tour._id, ...v, meeting_link: v.platform === "apnaghar" ? "" : v.meeting_link.trim(), ...(owner && owner.id !== tour.owner.id ? { owner_id: owner.id } : {}) }), onDone);
  };
  const E = { ...fieldErr, ...local };
  return (
    <Modal size="lg" title="Edit Tour" subtitle="To change the date or time use Reschedule." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Close</Btn><Btn disabled={busy || !v} onClick={submit}>{busy ? "Saving…" : "Save Changes"}</Btn></>}>
      <TourSummary t={tour} />
      {!v && !loadErr && <Spinner />}
      <ErrBox>{loadErr}</ErrBox>
      {v && (<>
        <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
          <Field label="Meeting Platform" error={E.platform}><select className={inputCls} value={v.platform} onChange={(e) => set("platform", e.target.value)}>{meta.options.platforms.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}</select></Field>
          <Field label="Duration" error={E.duration}><select className={inputCls} value={v.duration} onChange={(e) => set("duration", Number(e.target.value))}>{[...new Set([...DURATIONS, v.duration])].sort((a, b) => a - b).map((n) => <option key={n} value={n}>{n} minutes</option>)}</select></Field>
        </div>
        {v.platform !== "apnaghar" && <Field label="Meeting Link" error={E.meeting_link}><input className={inputCls} value={v.meeting_link} onChange={(e) => set("meeting_link", e.target.value)} placeholder="https://…" /></Field>}
        {canLookup && <Field label="Owner / Builder" error={E.owner_id}><Picker kind="user" label="Search owner or builder" placeholder="Search owner or builder" value={owner} onPick={setOwner} /></Field>}
        <Field label="Customer Message"><textarea className={inputCls} rows={2} maxLength={1000} value={v.customer_message} onChange={(e) => set("customer_message", e.target.value)} /></Field>
        <Field label="Admin Notes"><textarea className={inputCls} rows={3} maxLength={2000} value={v.admin_notes} onChange={(e) => set("admin_notes", e.target.value)} /></Field>
      </>)}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ single-action dialogs
export const RescheduleModal = ({ tour, meta, date, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [v, setV] = useState({ date: date || (tour.schedule_date >= todayIST() ? tour.schedule_date : ""), time: tour.time_24, reason: "", send_email: meta.settings.email_notifications && meta.email_configured, send_sms: false });
  const set = (k, x) => setV((p) => ({ ...p, [k]: x }));
  const [local, setLocal] = useState("");
  const submit = () => {
    if (!v.date || !v.time) return setLocal("Choose the new date and time.");
    if (new Date(`${v.date}T${v.time}:00+05:30`) <= new Date()) return setLocal("The new time must be in the future.");
    setLocal("");
    return run(() => api("reschedule", { tour_id: tour._id, ...v }), onDone);
  };
  return (
    <Modal title="Reschedule Tour" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Keep current time</Btn><Btn disabled={busy} onClick={submit}>{busy ? "Saving…" : "Confirm Reschedule"}</Btn></>}>
      <TourSummary t={tour} />
      <div className="grid grid-cols-2 gap-x-3">
        <Field label="New Date" required error={fieldErr.date}><input type="date" min={todayIST()} className={inputCls} value={v.date} onChange={(e) => set("date", e.target.value)} /></Field>
        <Field label="New Time (IST)" required error={fieldErr.time}><input type="time" className={inputCls} value={v.time} onChange={(e) => set("time", e.target.value)} /></Field>
      </div>
      <Field label="Reason"><input className={inputCls} maxLength={300} value={v.reason} onChange={(e) => set("reason", e.target.value)} /></Field>
      <NotifyChecks v={v} set={set} cfg={meta.settings} emailConfigured={meta.email_configured} />
      <ErrBox>{local || err}</ErrBox>
    </Modal>
  );
};

// confirm / complete / cancel / delete / restore / start / remind
const DIALOG = {
  confirm: ["Confirm Tour", "The tour is marked as confirmed.", "Confirm Tour", "primary", true],
  start: ["Mark In Progress", "Marks that this tour is happening now.", "Mark In Progress", "primary", false],
  complete: ["Mark as Completed", "The tour is recorded as completed.", "Mark Completed", "green", true],
  cancel: ["Cancel Tour", "The tour is cancelled. The record and its history are kept.", "Cancel Tour", "red", true],
  delete: ["Delete Tour", "The tour is moved to the Deleted tab and hidden from the customer. It can be restored.", "Delete Tour", "red", false],
  restore: ["Restore Deleted Tour", "The tour returns with the status it had before deletion.", "Restore Tour", "green", false],
  remind: ["Send Reminder", "Sends a reminder to the customer now. The result shown is the provider's real answer.", "Send Reminder", "primary", true],
};
export const ActionDialog = ({ kind, tour, meta, onClose, onDone }) => {
  const [title, text, label, tone, notifies] = DIALOG[kind];
  const { busy, err, fieldErr, run } = useCall();
  const cfg = meta.settings;
  const needsLink = kind === "confirm" && tour.platform !== "apnaghar" && !tour.meeting_link;
  const needReason = (kind === "cancel" && cfg.require_cancel_reason) || (kind === "delete" && cfg.require_delete_reason);
  const [v, setV] = useState({ reason: "", meeting_link: "", send_email: notifies && cfg.email_notifications && meta.email_configured, send_sms: false });
  const set = (k, x) => setV((p) => ({ ...p, [k]: x }));
  const [local, setLocal] = useState("");
  const submit = () => {
    if (needReason && v.reason.trim().length < 3) return setLocal("Please give a reason (at least 3 characters).");
    if (needsLink && (!v.meeting_link.trim() || urlProblem(tour.platform, v.meeting_link.trim()))) return setLocal("Paste the https:// meeting link first.");
    if (kind === "remind" && !v.send_email && !v.send_sms) return setLocal("Choose e-mail and/or SMS.");
    setLocal("");
    return run(() => api(kind, { tour_id: tour._id, ...v, reason: v.reason.trim(), meeting_link: v.meeting_link.trim() }), onDone);
  };
  return (
    <Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>{kind === "cancel" ? "Keep Tour" : "Close"}</Btn><Btn tone={tone} disabled={busy} onClick={submit}>{busy ? "Please wait…" : label}</Btn></>}>
      <TourSummary t={tour} />
      <p className="mb-3 text-sm text-[#64748B]">{text}</p>
      {needsLink && <Field label={`${tour.platform_label} link`} required error={fieldErr.meeting_link}><input className={inputCls} value={v.meeting_link} onChange={(e) => set("meeting_link", e.target.value)} placeholder="https://…" /></Field>}
      {(kind === "cancel" || kind === "delete") && <Field label={kind === "cancel" ? "Cancellation Reason" : "Delete Reason"} required={needReason} error={fieldErr.reason}><textarea className={inputCls} rows={3} maxLength={500} value={v.reason} onChange={(e) => set("reason", e.target.value)} /></Field>}
      {notifies && <NotifyChecks v={v} set={set} cfg={cfg} emailConfigured={meta.email_configured} />}
      <ErrBox>{local || err}</ErrBox>
    </Modal>
  );
};

export const AssignModal = ({ tour, meta, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [aid, setAid] = useState(tour.assigned_admin?.id || "");
  return (
    <Modal title="Assign Admin" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn><Btn disabled={busy} onClick={() => run(() => api("assign", { tour_id: tour._id, assigned_admin_id: aid }), onDone)}>{busy ? "Saving…" : "Save Assignment"}</Btn></>}>
      <TourSummary t={tour} />
      <Field label="Assigned Admin" error={fieldErr.assigned_admin_id}>
        <select className={inputCls} value={aid} onChange={(e) => setAid(e.target.value)}>
          <option value="">Unassigned</option>
          {meta.options.admins.map((a) => <option key={a.id} value={a.id}>{a.name}{a.is_superuser ? " (Super Admin)" : ""}</option>)}
        </select>
      </Field>
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ details
const Row = ({ k, children }) => <div className="py-2 border-b border-slate-100"><dt className="text-xs text-[#64748B]">{k}</dt><dd className="m-0 text-sm font-medium break-words text-[#172033]">{children || "—"}</dd></div>;
const Panel = ({ title, children }) => <section className="p-3 border rounded-xl border-[#E2E8F0]"><h4 className="mt-0 mb-2 text-xs font-bold tracking-wide uppercase text-[#64748B]">{title}</h4>{children}</section>;

export const DetailsModal = ({ id, version, onClose, onAct }) => {
  const [t, setT] = useState(null);
  const [err, setErr] = useState("");
  const navigate = useNavigate();
  const load = useCallback(() => { setErr(""); api("detail", { tour_id: id }).then((d) => setT(d.tour)).catch((e) => setErr(e.message)); }, [id]);
  useEffect(() => { load(); }, [load, version]);
  const buttons = t ? t.actions.filter((a) => a !== "view") : [];
  return (
    <Modal size="xl" title={t ? `Tour ${t.code}` : "Tour Details"} subtitle={t && <span className="inline-flex flex-wrap items-center gap-2"><StatusPill s={t.state} />{t.upcoming && <StatusPill s="upcoming" />}<span>Booked via {t.source === "admin" ? "Admin panel" : "customer website / app"}</span></span>} onClose={onClose}
      footer={<>{buttons.map((a) => <Btn key={a} small tone={a === "cancel" || a === "delete" ? "red" : a === "confirm" || a === "join" ? "primary" : "light"} onClick={() => onAct(a, t)}>{ACTION_LABEL[a]}</Btn>)}<Btn tone="light" small onClick={onClose}>Close</Btn></>}>
      {err && <><ErrBox>{err}</ErrBox><Btn tone="light" small onClick={load}>Retry</Btn></>}
      {!t && !err && <Spinner />}
      {t && (<>
        <div className="flex flex-wrap items-center gap-3 p-3 mb-3 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
          <Thumb item={t.property} size={64} />
          <div className="flex-1 min-w-0">
            <div className="font-bold text-[#201D4D]">{t.property.name} {t.property.removed && t.property.available && <Tag>Listing removed</Tag>}</div>
            <div className="text-sm text-[#64748B]">{[t.property.kind, t.property.type, t.property.location].filter(Boolean).join(" · ")}</div>
            <div className="font-mono text-xs text-slate-400">ID {t.property.id}</div>
          </div>
          {t.property.available && <Btn tone="soft" small onClick={() => navigate(propertyPath(t.property))}><ExternalLink size={13} />View {t.property.kind}</Btn>}
        </div>
        <div className="grid grid-cols-1 gap-3 mb-3 md:grid-cols-3">
          <Panel title="Customer (scheduled by)"><Person p={t.customer} /></Panel>
          <Panel title="Owner / Builder (scheduled with)"><Person p={t.owner} /></Panel>
          <Panel title="Assigned Admin"><div className="text-sm font-semibold">{t.assigned_admin?.name || "Unassigned"}</div>{t.created_by && <div className="text-xs text-[#64748B]">Created by {t.created_by}</div>}</Panel>
        </div>
        <dl className="grid grid-cols-1 m-0 gap-x-6 sm:grid-cols-2">
          <Row k="Scheduled Date">{fmtDate(t.schedule_date)}</Row>
          <Row k="Scheduled Time">{t.time_text} IST · {t.duration} min</Row>
          <Row k="Meeting Platform">{t.platform_label}</Row>
          <Row k="Meeting Link">{t.meeting_link ? <span className="flex items-start gap-2"><a href={t.meeting_link} target="_blank" rel="noopener noreferrer" className="break-all">{t.meeting_link}</a><button type="button" aria-label="Copy meeting link" onClick={() => onAct("copy_link", t)} className="text-[#8B2CF5]"><Copy size={15} /></button></span>
            : t.platform === "apnaghar" ? "In-app call — join from the ApnaGhar mobile app" : "Not added yet"}</Row>
          <Row k="Customer Message">{t.customer_message}</Row>
          <Row k="Admin Notes">{t.admin_notes}</Row>
          {t.cancellation_reason && <Row k="Cancellation Reason">{t.cancellation_reason}</Row>}
          {t.delete_reason && <Row k="Delete Reason">{t.delete_reason}</Row>}
          <Row k="Created">{fmtStamp(t.created_at)}</Row>
          <Row k="Last Updated">{fmtStamp(t.updated_at)}</Row>
          <Row k="Times Rescheduled">{String(t.reschedule_count)}</Row>
          <Row k="Internal Reference"><span className="font-mono text-xs">{t._id}</span></Row>
        </dl>
        {t.notifications.length > 0 && (<>
          <h4 className="mt-4 mb-1 text-sm font-bold text-[#201D4D]">Notification delivery</h4>
          <ul className="pl-0 m-0 list-none">{t.notifications.map((n, i) => <li key={i} className="flex flex-wrap items-center gap-2 py-1.5 text-sm border-b border-slate-100"><Tag tone={n.ok ? "bg-green-50 text-green-700" : "bg-red-50 text-red-700"}>{n.ok ? "Accepted" : "Failed"}</Tag><span className="capitalize">{n.channel} · {n.event}</span><span className="text-xs text-[#64748B]">{n.recipient} {fmtStamp(n.at)}{n.message ? ` — ${n.message}` : ""}</span></li>)}</ul>
        </>)}
        <h4 className="mt-4 mb-1 text-sm font-bold text-[#201D4D]">Activity history</h4>
        <ol className="pl-4 m-0 ml-1 list-none border-l-2 border-purple-100">{t.history.map((h, i) => <li key={i} className="relative py-1.5 text-sm"><span className="absolute w-2 h-2 rounded-full -left-[21px] top-3 bg-[#8B2CF5]" /><b className="capitalize">{h.action}</b> <span className="text-[#64748B]">by {h.actor || "system"} · {fmtStamp(h.at)}</span>{h.detail && <div className="text-xs text-[#64748B]">{h.detail}</div>}</li>)}</ol>
      </>)}
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ settings
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const SettingsModal = ({ meta, onClose, onSaved }) => {
  const canEdit = meta.viewer.is_superuser;
  const { busy, err, fieldErr, run } = useCall();
  const [s, setS] = useState(meta.settings);
  const set = (k, x) => setS((p) => ({ ...p, [k]: x }));
  const box = useRef(null);
  const num = (k, label, help, min = 0) => <Field label={label} help={help} error={fieldErr[k]}><input type="number" min={min} className={inputCls} disabled={!canEdit} value={s[k]} onChange={(e) => set(k, e.target.value === "" ? "" : Number(e.target.value))} /></Field>;
  const tog = (k, label, note) => <Check label={label} note={note} checked={s[k]} disabled={!canEdit} onChange={(x) => set(k, x)} />;
  const H = ({ children }) => <h4 className="pb-1 mt-4 mb-2 text-sm font-bold border-b text-[#201D4D] border-[#E2E8F0]">{children}</h4>;
  const slot = (i, k, x) => set("time_slots", s.time_slots.map((w, j) => (j === i ? { ...w, [k]: x } : w)));
  return (
    <Modal size="lg" title="Virtual Tour Settings" subtitle="Applied to bookings from both the customer site and the Admin panel." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{canEdit && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), (d) => onSaved(d))}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
      <div ref={box}>
        {!canEdit && <Note>Only a Super Admin account can change these settings.</Note>}
        {tog("enabled", "Virtual Tour service enabled", "When off, no new tour can be booked.")}
        <H>Scheduling</H>
        <Field label="Available Scheduling Days" error={fieldErr.scheduling_days}>
          <span className="flex flex-wrap gap-1.5">{DAYS.map((d, i) => { const on = s.scheduling_days.includes(i); return <button key={d} type="button" disabled={!canEdit} aria-pressed={on} onClick={(e) => { e.preventDefault(); set("scheduling_days", on ? s.scheduling_days.filter((x) => x !== i) : [...s.scheduling_days, i].sort()); }} className={cx("px-3 py-1.5 text-xs font-semibold rounded-full border", on ? "bg-[#8B2CF5] border-[#8B2CF5] text-white" : "bg-white border-[#E2E8F0] text-[#64748B]")}>{d}</button>; })}</span>
        </Field>
        <div className="mb-3">
          <div className="mb-1 text-sm font-medium">Available Time Slots (IST)</div>
          {s.time_slots.length === 0 && <div className="mb-1 text-xs text-[#64748B]">No restriction: any time of day can be booked.</div>}
          {s.time_slots.map((w, i) => <div key={i} className="flex items-center gap-2 mb-1.5"><input type="time" aria-label="Slot start" className={inputCls} disabled={!canEdit} value={w.start} onChange={(e) => slot(i, "start", e.target.value)} /><span>to</span><input type="time" aria-label="Slot end" className={inputCls} disabled={!canEdit} value={w.end} onChange={(e) => slot(i, "end", e.target.value)} />{canEdit && <button type="button" aria-label="Remove slot" className="p-1 text-red-600" onClick={() => set("time_slots", s.time_slots.filter((_, j) => j !== i))}><Trash2 size={15} /></button>}</div>)}
          {canEdit && <Btn tone="soft" small onClick={() => set("time_slots", [...s.time_slots, { start: "09:00", end: "18:00" }])}><Plus size={13} />Add time slot</Btn>}
          {fieldErr.time_slots && <div role="alert" className="mt-1 text-xs text-red-600">{fieldErr.time_slots}</div>}
        </div>
        <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
          {num("default_duration", "Default Tour Duration (minutes)", "", 15)}
          {num("min_advance_minutes", "Minimum Advance Booking (minutes)", "0 = no minimum")}
          {num("max_daily_tours", "Maximum Tours per Day", "0 = unlimited")}
          <Field label="Default Meeting Platform" error={fieldErr.default_platform}><select className={inputCls} disabled={!canEdit} value={s.default_platform} onChange={(e) => set("default_platform", e.target.value)}>{meta.options.platforms.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}</select></Field>
        </div>
        {tog("auto_confirm", "Confirm new tours automatically", "External platforms are auto-confirmed only when a meeting link is present.")}
        <H>Notifications</H>
        {tog("email_notifications", "E-mail notifications", meta.email_configured ? "" : "E-mail is not configured yet (Admin Settings › Email & Authentication).")}
        {tog("sms_notifications", "SMS notifications", "Uses the SMS provider from Admin Settings › Mobile OTP and the flow template below.")}
        <Field label="SMS flow template ID (MSG91)" error={fieldErr.sms_template_id} help="A DLT-approved flow with variables name, property, date, time."><input className={inputCls} disabled={!canEdit} value={s.sms_template_id} onChange={(e) => set("sms_template_id", e.target.value)} /></Field>
        {tog("notify_customer_bookings", "Notify customers automatically when they book from the website / app")}
        {num("reminder_hours_before", "Automatic reminder (hours before a confirmed tour)", "0 = no automatic reminders")}
        <H>Rescheduling and cancellation</H>
        {tog("allow_reschedule", "Allow rescheduling")}
        <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
          {num("max_reschedules", "Maximum reschedules per tour", "0 = unlimited")}
          {num("reschedule_min_notice_minutes", "Reschedule notice (minutes)", "0 = any time")}
          {num("cancel_min_notice_minutes", "Cancellation notice (minutes)", "0 = any time")}
        </div>
        {tog("require_cancel_reason", "Cancellation reason is mandatory")}
        {tog("require_delete_reason", "Delete reason is mandatory")}
        <H>Admin assignment</H>
        <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
          <Field label="Automatic assignment" error={fieldErr.auto_assign}><select className={inputCls} disabled={!canEdit} value={s.auto_assign} onChange={(e) => set("auto_assign", e.target.value)}><option value="none">Off</option><option value="least_loaded">Least busy admin</option></select></Field>
          <Field label="Staff Admins can access" error={fieldErr.staff_visibility}><select className={inputCls} disabled={!canEdit} value={s.staff_visibility} onChange={(e) => set("staff_visibility", e.target.value)}><option value="assigned">Only tours assigned to them</option><option value="all">All tours</option></select></Field>
        </div>
        {tog("staff_can_create", "Staff Admins may schedule new tours")}
        <ErrBox>{err}</ErrBox>
      </div>
    </Modal>
  );
};
