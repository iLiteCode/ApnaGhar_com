import React, { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import {
  Ban, Bell, CalendarCheck, CalendarClock, CalendarDays, CalendarPlus, CheckCircle2, CheckCheck, ChevronDown, ChevronUp, ChevronsUpDown, Clock3, Copy, Download, Eye,
  Hourglass, List, MoreVertical, Pencil, PlayCircle, RefreshCw, RotateCcw, Search, Settings2, Smartphone, Trash2, UserPlus, Video,
} from "lucide-react";
import { api, Btn, cx, fmtDate, fmtStamp, inputCls, Person, StatusPill, Tag, Thumb } from "./tourUi";
import { ACTION_LABEL, ActionDialog, AssignModal, DetailsModal, EditModal, propertyPath, RescheduleModal, ScheduleModal, SettingsModal } from "./TourModals";
import TourCalendar from "./TourCalendar";
import { useModuleCan } from "../../NavAccess";

const CARDS = [
  ["all", "Total Virtual Tours", Video, "bg-purple-50 text-[#8B2CF5]"], ["today", "Today's Tours", CalendarDays, "bg-indigo-50 text-indigo-600"],
  ["upcoming", "Upcoming Tours", CalendarClock, "bg-fuchsia-50 text-fuchsia-600"], ["pending", "Pending Requests", Hourglass, "bg-orange-50 text-orange-600"],
  ["confirmed", "Confirmed Tours", CalendarCheck, "bg-blue-50 text-blue-600"], ["completed", "Completed Tours", CheckCircle2, "bg-green-50 text-green-600"],
  ["cancelled", "Cancelled Tours", Ban, "bg-red-50 text-red-600"], ["rescheduled", "Rescheduled Tours", RotateCcw, "bg-amber-50 text-amber-600"],
];
const TABS = [["all", "All Tours"], ["mine", "My Schedules"], ["pending", "Pending"], ["confirmed", "Confirmed"], ["upcoming", "Upcoming"], ["in_progress", "In Progress"],
  ["completed", "Completed"], ["cancelled", "Cancelled"], ["rescheduled", "Rescheduled"], ["expired", "Expired"], ["deleted", "Deleted"]];
const ICONS = { view: Eye, edit: Pencil, confirm: CheckCircle2, assign: UserPlus, reschedule: CalendarClock, start: PlayCircle, join: Video, copy_link: Copy, remind: Bell,
  complete: CheckCheck, cancel: Ban, delete: Trash2, restore: RotateCcw };
const SORTS = [["created_desc", "Newest first"], ["created_asc", "Oldest first"], ["upcoming", "Upcoming schedule"], ["date_asc", "Tour date (earliest)"], ["date_desc", "Tour date (latest)"],
  ["property_asc", "Property A–Z"], ["property_desc", "Property Z–A"], ["customer_asc", "Customer A–Z"], ["customer_desc", "Customer Z–A"], ["status_asc", "Status A–Z"],
  ["status_desc", "Status Z–A"], ["code_asc", "Tour ID A–Z"], ["code_desc", "Tour ID Z–A"], ["admin_asc", "Admin A–Z"], ["admin_desc", "Admin Z–A"]];
const COLUMNS = [["Sr. No."], ["Tour ID", "code"], ["Property / Project", "property"], ["Scheduled By", "customer"], ["Scheduled With"], ["Assigned Admin", "admin"],
  ["Tour Date", "date"], ["Tour Time"], ["Meeting Platform"], ["Tour Status", "status"], ["Created Date", "created"], ["Actions"]];
const EMPTY = { search: "", city: "", property_type: "", status: "", platform: "", assigned_admin: "", date_from: "", date_to: "" };

const csvCell = (v) => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return `"${s.replace(/"/g, '""')}"`; };
const toCsv = (rows) => {
  const head = ["Tour ID", "Status", "Type", "Property / Project", "City", "Customer", "Customer Email", "Customer Mobile", "Owner / Builder", "Owner Email", "Owner Mobile", "Assigned Admin", "Tour Date", "Tour Time (IST)", "Duration (min)", "Platform", "Meeting Link", "Created"];
  const body = rows.map((r) => [r.code, r.state_label, r.tour_type, r.property.name, r.property.city, r.customer.name, r.customer.email, r.customer.mobile, r.owner.name, r.owner.email, r.owner.mobile,
    r.assigned_admin?.name || "Unassigned", r.schedule_date, r.time_text, r.duration, r.platform_label, r.meeting_link, fmtStamp(r.created_at)]);
  return `﻿${[head, ...body].map((l) => l.map(csvCell).join(",")).join("\r\n")}`;
};

const ActionMenu = ({ tour, anchor, onAct, onClose }) => {
  const ref = useRef(null);
  const noWebJoin = tour.platform === "apnaghar" && ["pending", "rescheduled", "confirmed", "in_progress"].includes(tour.state);
  const height = (tour.actions.length + (noWebJoin ? 1 : 0)) * 36 + 12;
  useEffect(() => {
    ref.current?.querySelector("button")?.focus();
    const out = (e) => ref.current && !ref.current.contains(e.target) && onClose();
    const key = (e) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const items = [...ref.current.querySelectorAll("button:not(:disabled)")];
        const i = items.indexOf(document.activeElement);
        items[(i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length]?.focus();
      }
    };
    const scroll = (e) => !ref.current?.contains(e.target) && onClose();
    document.addEventListener("mousedown", out);
    document.addEventListener("keydown", key);
    window.addEventListener("scroll", scroll, true);
    return () => { document.removeEventListener("mousedown", out); document.removeEventListener("keydown", key); window.removeEventListener("scroll", scroll, true); };
  }, [onClose]);
  const top = Math.max(8, Math.min(anchor.bottom + 4, window.innerHeight - height - 8));
  return (
    <div ref={ref} role="menu" style={{ position: "fixed", top, left: Math.max(8, anchor.right - 232), width: 232, maxHeight: "calc(100vh - 16px)" }} className="z-[1040] py-1.5 overflow-y-auto bg-white border border-[#E2E8F0] rounded-xl shadow-xl">
      {tour.actions.map((a) => { const Icon = ICONS[a]; return (
        <button key={a} role="menuitem" type="button" onClick={() => { onClose(); onAct(a, tour); }}
          className={cx("flex items-center w-full gap-3 px-4 py-2 text-sm text-left hover:bg-purple-50 focus:bg-purple-50 focus:outline-none", a === "cancel" || a === "delete" ? "text-[#DC2626]" : "text-[#172033]")}>
          <Icon size={15} />{ACTION_LABEL[a]}
        </button>); })}
      {noWebJoin && <button role="menuitem" type="button" disabled className="flex items-center w-full gap-3 px-4 py-2 text-xs text-left text-slate-400"><Smartphone size={15} />Join from the ApnaGhar app</button>}
    </div>
  );
};

const VirtualTourManagement = () => {
  const may = useModuleCan("virtual_tours");
  const location = useLocation();
  const navigate = useNavigate();
  const [scope, setScope] = useState(location.pathname.endsWith("-my") ? "mine" : "all");
  const [f, setF] = useState(EMPTY);
  const [sort, setSort] = useState("created_desc");
  const [paging, setPaging] = useState({ page: 1, page_size: 10 });
  const [search, setSearch] = useState("");
  const [view, setView] = useState("table");
  const [meta, setMeta] = useState(null);
  const [metaErr, setMetaErr] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [version, setVersion] = useState(0);
  const [menu, setMenu] = useState(null);
  const [modal, setModal] = useState(null);
  const [details, setDetails] = useState(null);
  const [exporting, setExporting] = useState(false);
  const seq = useRef(0);

  useEffect(() => { const t = setTimeout(() => setSearch(f.search.trim()), 350); return () => clearTimeout(t); }, [f.search]);
  useEffect(() => {                                   // the two sidebar links: All Virtual Tours / My Schedules
    const mine = location.pathname.endsWith("-my");
    setScope((s) => (mine ? "mine" : s === "mine" ? "all" : s));
    setPaging((p) => ({ ...p, page: 1 }));
  }, [location.pathname]);

  const query = { ...f, search, scope, sort };
  const key = JSON.stringify(query);

  const loadMeta = useCallback(() => api("stats").then((d) => { setMeta(d); setMetaErr(""); }).catch((e) => setMetaErr(e.message)), []);
  useEffect(() => { loadMeta(); }, [loadMeta, version]);

  useEffect(() => {
    const my = ++seq.current;
    setLoading(true); setError(null);
    api("list", { ...JSON.parse(key), ...paging })
      .then((d) => my === seq.current && setData(d))
      .catch((e) => my === seq.current && setError(e))
      .finally(() => my === seq.current && setLoading(false));
  }, [key, paging, version]);

  const refresh = () => setVersion((n) => n + 1);
  const resetPage = () => setPaging((p) => ({ ...p, page: 1 }));
  const set = (k, v) => { setF((p) => ({ ...p, [k]: v })); resetPage(); };
  const pickScope = (s) => {
    setScope(s); resetPage(); setF((p) => ({ ...p, status: "" }));
    const path = s === "mine" ? "/virtual-tour-my" : "/virtual-tour-all";
    if (location.pathname !== path) navigate(path, { replace: true });
  };
  const toggleSort = (field) => { setSort((s) => (s === `${field}_asc` ? `${field}_desc` : `${field}_asc`)); resetPage(); };
  const clear = () => { setF(EMPTY); setSort("created_desc"); pickScope("all"); };
  const relogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };
  const closeMenu = useCallback(() => setMenu(null), []);

  const copy = async (text) => {
    try { await navigator.clipboard.writeText(text); toast.success("Meeting link copied."); }
    catch (e) { window.prompt("Copy the meeting link:", text); }
  };
  const act = (kind, tour, date) => {
    if (kind === "view") return setDetails(tour._id);
    if (kind === "copy_link") return copy(tour.meeting_link);
    if (kind === "join") return window.open(tour.meeting_link, "_blank", "noopener,noreferrer");
    return setModal({ kind, tour, date });
  };
  const done = (d) => {
    toast.success(d.message);
    if (d.warning) toast.warn(d.warning, { autoClose: 9000 });
    setModal(null); refresh();
  };
  const exportCsv = async () => {
    setExporting(true);
    try {
      const d = await api("export", query);
      if (!d.total) { toast.info("There are no tours to export for the current filters."); return; }
      const url = URL.createObjectURL(new Blob([toCsv(d.tours)], { type: "text/csv;charset=utf-8" }));
      const a = document.createElement("a");
      a.href = url; a.download = `virtual-tours-${new Date().toISOString().slice(0, 10)}.csv`; a.click();
      URL.revokeObjectURL(url);
      toast.success(`Exported ${d.total} tour(s).`);
    } catch (e) { toast.error(e.message); } finally { setExporting(false); }
  };

  const rows = data?.tours || [];
  const start = data ? (data.page - 1) * data.page_size : 0;
  const opt = meta?.options;
  const filtering = Object.values(f).some(Boolean) || scope !== "all";
  const SortHead = ({ label, field }) => {
    if (!field) return label;
    const dir = sort === `${field}_asc` ? "asc" : sort === `${field}_desc` ? "desc" : "";
    const Icon = dir === "asc" ? ChevronUp : dir === "desc" ? ChevronDown : ChevronsUpDown;
    return <button type="button" onClick={() => toggleSort(field)} className="inline-flex items-center gap-1 font-bold uppercase hover:text-[#8B2CF5]">{label}<Icon size={13} /></button>;
  };

  return (
    <div className="w-full max-w-full min-w-0 bg-[#F8FAFC] min-h-screen" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(12px, 1.8vw, 24px) 24px" }}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      <header className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h2 className="m-0 text-2xl font-bold text-[#201D4D]">Virtual Tour Management</h2>
          <p className="m-0 mt-1 text-sm text-[#64748B]">Manage, monitor and schedule virtual property tours across ApnaGhar.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Btn tone="light" onClick={refresh}><RefreshCw size={15} className={loading ? "animate-spin" : ""} />Refresh</Btn>
          <Btn tone="light" aria-pressed={view === "calendar"} onClick={() => setView((v) => (v === "table" ? "calendar" : "table"))}>{view === "table" ? <><CalendarDays size={15} />Calendar View</> : <><List size={15} />Table View</>}</Btn>
          {may.export && <Btn tone="light" onClick={exportCsv} disabled={exporting}><Download size={15} />{exporting ? "Exporting…" : "Export Report"}</Btn>}
          {may.isSuper && <Btn tone="navy" disabled={!meta} onClick={() => setModal({ kind: "settings" })}><Settings2 size={15} />Virtual Tour Settings</Btn>}
          <Btn disabled={!meta?.viewer.can_create} title={meta && !meta.viewer.can_create ? "Scheduling is disabled for your account or in settings" : undefined} onClick={() => setModal({ kind: "schedule" })}><CalendarPlus size={15} />Schedule New Tour</Btn>
        </div>
      </header>

      {metaErr && <div role="alert" className="px-3 py-2 mb-3 text-sm text-red-700 border border-red-200 rounded-lg bg-red-50">Statistics could not be loaded: {metaErr} <button type="button" className="ml-2 underline" onClick={loadMeta}>Retry</button></div>}
      {meta && !meta.settings.enabled && <div className="px-3 py-2 mb-3 text-sm border rounded-lg text-amber-800 bg-amber-50 border-amber-200">The Virtual Tour service is currently disabled: no new tours can be booked.</div>}
      {meta && !meta.viewer.sees_all && <div className="mb-3 text-xs text-[#64748B]">Signed in as a Staff Admin: you see the tours assigned to you.</div>}

      <div className="grid grid-cols-2 gap-3 mb-4 lg:grid-cols-4">
        {CARDS.map(([k, label, Icon, tone]) => (
          <button key={k} type="button" aria-pressed={scope === k} onClick={() => pickScope(k)}
            className={cx("flex items-center gap-3 p-3 text-left bg-white border rounded-2xl shadow-sm transition hover:-translate-y-0.5 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500", scope === k ? "border-[#8B2CF5] ring-1 ring-[#8B2CF5]" : "border-[#E2E8F0]")}>
            <span className={cx("flex items-center justify-center flex-none w-10 h-10 rounded-xl", tone)}><Icon size={19} /></span>
            <span className="min-w-0"><span className="block text-2xl font-bold leading-tight text-[#172033]">{meta ? meta.stats[k] : metaErr ? "—" : "…"}</span><span className="block text-xs leading-tight text-[#64748B]">{label}</span></span>
          </button>
        ))}
      </div>

      <div className="flex gap-1.5 pb-1 mb-3 overflow-x-auto md:flex-wrap md:overflow-visible" role="tablist" aria-label="Tour status">
        {TABS.map(([k, label]) => (
          <button key={k} type="button" role="tab" aria-selected={scope === k} onClick={() => pickScope(k)}
            className={cx("flex-none px-3.5 py-1.5 text-sm font-semibold rounded-full border transition-colors", scope === k ? "bg-[#201D4D] border-[#201D4D] text-white" : "bg-white border-[#E2E8F0] text-[#64748B] hover:text-[#172033] hover:border-purple-300")}>
            {label}{meta && <span className={cx("ml-1.5 text-xs", scope === k ? "text-purple-200" : "text-slate-400")}>{meta.stats[k]}</span>}
          </button>
        ))}
      </div>

      <section aria-label="Filters" className="p-3 mb-4 bg-white border rounded-2xl border-[#E2E8F0] shadow-sm">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-6">
          <label className="flex items-center gap-2 px-3 bg-white border rounded-lg sm:col-span-2 border-[#E2E8F0] focus-within:ring-2 focus-within:ring-purple-300 focus-within:border-[#8B2CF5]">
            <Search size={15} className="flex-none text-slate-400" />
            <input className="flex-1 min-w-0 py-2 text-sm bg-transparent border-0 outline-none text-[#172033]" aria-label="Search tours" placeholder="Customer, e-mail, mobile, property, project or Tour ID" value={f.search} onChange={(e) => set("search", e.target.value)} />
          </label>
          <select className={inputCls} aria-label="City" value={f.city} onChange={(e) => set("city", e.target.value)}><option value="">All cities</option>{opt?.cities.map((c) => <option key={c}>{c}</option>)}</select>
          <select className={inputCls} aria-label="Property type" value={f.property_type} onChange={(e) => set("property_type", e.target.value)}><option value="">All property types</option>{opt?.property_types.map((c) => <option key={c}>{c}</option>)}</select>
          <select className={inputCls} aria-label="Tour status" value={f.status} onChange={(e) => { const v = e.target.value; if (scope !== "all" && scope !== "mine") pickScope("all"); set("status", v); }}><option value="">Any status</option>{["pending", "confirmed", "upcoming", "in_progress", "completed", "cancelled", "rescheduled", "expired"].map((s) => <option key={s} value={s}>{s.replace("_", " ").replace(/\b\w/g, (m) => m.toUpperCase())}</option>)}</select>
          <select className={inputCls} aria-label="Meeting platform" value={f.platform} onChange={(e) => set("platform", e.target.value)}><option value="">All platforms</option>{opt?.platforms.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}</select>
          <select className={inputCls} aria-label="Assigned admin" value={f.assigned_admin} onChange={(e) => set("assigned_admin", e.target.value)}><option value="">Any assigned admin</option><option value="unassigned">Unassigned</option>{opt?.admins.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}</select>
          <label className="flex items-center gap-2 text-xs text-[#64748B]">From<input type="date" aria-label="Scheduled from date" className={inputCls} value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></label>
          <label className="flex items-center gap-2 text-xs text-[#64748B]">To<input type="date" aria-label="Scheduled to date" className={inputCls} min={f.date_from} value={f.date_to} onChange={(e) => set("date_to", e.target.value)} /></label>
          <select className={cx(inputCls, "xl:col-span-2")} aria-label="Sort" value={sort} onChange={(e) => { setSort(e.target.value); resetPage(); }}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <Btn tone="light" onClick={clear}>Clear Filters</Btn>
        </div>
      </section>

      {view === "calendar" ? (
        <TourCalendar filters={query} version={version} canCreate={!!meta?.viewer.can_create} onOpen={(t) => setDetails(t._id)}
          onSchedule={(date) => meta && setModal({ kind: "schedule", date })} onReschedule={(t, date) => meta && setModal({ kind: "reschedule", tour: t, date })} />
      ) : (
        <div className="overflow-hidden bg-white border rounded-2xl border-[#E2E8F0] shadow-sm">
          <div className="overflow-auto max-h-[72vh]">
            <table className="w-full text-[13px] text-left border-separate min-w-[1180px]" style={{ borderSpacing: 0 }}>
              <thead>
                <tr>{COLUMNS.map(([label, field]) => <th key={label} scope="col" aria-sort={field && sort === `${field}_asc` ? "ascending" : field && sort === `${field}_desc` ? "descending" : undefined}
                  className={cx("sticky top-0 z-10 px-2 py-3 text-[11px] font-bold uppercase align-bottom bg-[#F1F3F9] text-[#475569] border-b border-[#E2E8F0]", label === "Actions" && "right-0 z-20 text-center")}><SortHead label={label} field={field} /></th>)}</tr>
              </thead>
              <tbody>
                {loading && [0, 1, 2, 3, 4].map((i) => <tr key={i} aria-hidden="true">{COLUMNS.map(([c]) => <td key={c} className="px-3 py-4 border-b border-slate-100"><div className="h-3.5 rounded bg-slate-100 animate-pulse" /></td>)}</tr>)}
                {!loading && error && <tr><td colSpan={COLUMNS.length} className="py-12 text-center"><div role="alert" className="mb-3 text-[#DC2626]">{error.message}</div>{error.code === "session" ? <Btn onClick={relogin}>Log in again</Btn> : <Btn tone="light" onClick={refresh}><RefreshCw size={14} />Retry</Btn>}</td></tr>}
                {!loading && !error && rows.length === 0 && <tr><td colSpan={COLUMNS.length} className="py-14 text-center text-[#64748B]"><Video size={30} className="mx-auto mb-2 text-slate-300" /><div className="font-semibold text-[#172033]">{filtering ? "No tours match this view" : "No virtual tours yet"}</div><div className="mb-3 text-sm">{filtering ? "Try another tab or clear the filters." : "Tours booked by customers will appear here."}</div>{filtering && <Btn tone="soft" small onClick={clear}>Clear Filters</Btn>}</td></tr>}
                {!loading && !error && rows.map((t, i) => (
                  <tr key={t._id} className="align-top transition-colors group hover:bg-purple-50/50">
                    <td className="px-2 py-3 border-b border-slate-100 text-[#64748B]">{start + i + 1}</td>
                    <td className="px-2 py-3 border-b border-slate-100"><button type="button" onClick={() => setDetails(t._id)} className="font-mono text-xs font-bold text-[#8B2CF5] hover:underline whitespace-nowrap">{t.code}</button></td>
                    <td className="px-2 py-3 border-b border-slate-100 w-[210px]">
                      <div className="flex gap-2.5">
                        <Thumb item={t.property} />
                        <div className="min-w-0 w-[140px] leading-snug">
                          <div className={cx("font-semibold truncate", t.property.available ? "text-[#172033]" : "italic text-slate-500")} title={t.property.name}>{t.property.name}</div>
                          <div className="text-xs text-[#64748B] truncate">{[t.property.type || t.tour_type, t.property.location].filter(Boolean).join(" · ")}</div>
                          <div className="font-mono text-[10px] text-slate-400" title={t.property.id}>ID …{t.property.id.slice(-8)}</div>
                          {t.property.available && <div className="flex items-center gap-1 mt-1"><Btn tone="soft" small className="!py-0.5" onClick={() => navigate(propertyPath(t.property))}>View {t.property.kind}</Btn>{t.property.removed && <Tag>Removed</Tag>}</div>}
                        </div>
                      </div>
                    </td>
                    <td className="px-2 py-3 border-b border-slate-100"><div className="w-[168px]"><Person p={t.customer} /></div></td>
                    <td className="px-2 py-3 border-b border-slate-100"><div className="w-[168px]"><Person p={t.owner} /></div></td>
                    <td className="px-2 py-3 border-b border-slate-100">{t.assigned_admin ? <span className="font-medium text-[#172033]">{t.assigned_admin.name}</span> : <span className="text-slate-400">Unassigned</span>}</td>
                    <td className="px-2 py-3 border-b border-slate-100 whitespace-nowrap text-[#172033]">{fmtDate(t.schedule_date)}</td>
                    <td className="px-2 py-3 border-b border-slate-100 whitespace-nowrap"><span className="flex items-center gap-1 text-[#172033]"><Clock3 size={13} className="text-slate-400" />{t.time_text}</span><span className="text-xs text-[#64748B]">{t.duration} min</span></td>
                    <td className="px-2 py-3 border-b border-slate-100 text-[#172033]">{t.platform_label}{t.platform !== "apnaghar" && !t.meeting_link && <div className="mt-0.5"><Tag tone="bg-orange-50 text-orange-700">Link missing</Tag></div>}</td>
                    <td className="px-2 py-3 border-b border-slate-100"><div className="flex flex-col items-start gap-1"><StatusPill s={t.state} />{t.upcoming && <StatusPill s="upcoming" />}</div></td>
                    <td className="px-2 py-3 border-b border-slate-100 text-xs text-[#64748B] min-w-[84px]">{fmtStamp(t.created_at)}</td>
                    <td className="sticky right-0 px-3 py-3 text-center bg-white border-b border-l border-slate-100 group-hover:bg-[#faf6ff]">
                      <button type="button" aria-label={`Actions for tour ${t.code}`} aria-haspopup="menu" className="p-1.5 rounded-lg text-[#64748B] hover:bg-purple-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500"
                        onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ tour: t, anchor: { bottom: r.bottom, right: r.right } }); }}><MoreVertical size={18} /></button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm text-[#64748B]">
            <div>{error ? "Tours could not be loaded" : loading ? "Loading…" : data?.total ? `Showing ${start + 1}–${Math.min(start + data.page_size, data.total)} of ${data.total}` : "0 tours"}</div>
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-1">Rows per page
                <select className="px-2 py-1 border rounded border-[#E2E8F0]" value={paging.page_size} onChange={(e) => setPaging({ page: 1, page_size: Number(e.target.value) })}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select>
              </label>
              <Btn tone="light" small disabled={loading || !data || data.page <= 1} onClick={() => setPaging((p) => ({ ...p, page: data.page - 1 }))}>Previous</Btn>
              <span>Page {data?.page || 1} / {data?.pages || 1}</span>
              <Btn tone="light" small disabled={loading || !data || data.page >= data.pages} onClick={() => setPaging((p) => ({ ...p, page: data.page + 1 }))}>Next</Btn>
            </div>
          </div>
        </div>
      )}

      {menu && <ActionMenu tour={menu.tour} anchor={menu.anchor} onAct={act} onClose={closeMenu} />}
      {details && <DetailsModal id={details} version={version} onClose={() => !modal && setDetails(null)} onAct={act} />}
      {meta && modal?.kind === "schedule" && <ScheduleModal meta={meta} date={modal.date} onClose={() => setModal(null)} onDone={done} />}
      {meta && modal?.kind === "edit" && <EditModal tour={modal.tour} meta={meta} onClose={() => setModal(null)} onDone={done} />}
      {meta && modal?.kind === "reschedule" && <RescheduleModal tour={modal.tour} meta={meta} date={modal.date} onClose={() => setModal(null)} onDone={done} />}
      {meta && modal?.kind === "assign" && <AssignModal tour={modal.tour} meta={meta} onClose={() => setModal(null)} onDone={done} />}
      {meta && ["confirm", "start", "complete", "cancel", "delete", "restore", "remind"].includes(modal?.kind) && <ActionDialog kind={modal.kind} tour={modal.tour} meta={meta} onClose={() => setModal(null)} onDone={done} />}
      {meta && modal?.kind === "settings" && <SettingsModal meta={meta} onClose={() => setModal(null)} onSaved={(d) => { toast.success(d.message); setModal(null); refresh(); }} />}
    </div>
  );
};

export default VirtualTourManagement;
