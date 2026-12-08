import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faBuilding, faCheckCircle, faHourglassHalf, faTimesCircle, faHardHat, faKey, faStar, faEyeSlash, faEllipsisV, faEye, faEdit, faCheck, faBan,
  faGlobe, faUndo, faTrashAlt, faSearch, faSlidersH, faThLarge, faList, faSyncAlt, faFileCsv, faCog, faPlus, faChartBar, faHistory, faUser,
  faEnvelope, faExternalLinkAlt, faTimes, faMapMarkerAlt, faImages, faSmile, faRedo,
} from "@fortawesome/free-solid-svg-icons";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";

import { useListingActions } from "./listingAccess";

const BASE = process.env.REACT_APP_API_BASE_URL;
const CUSTOMER_SITE = `${window.location.protocol}//${window.location.hostname}:4000`;
const SORTS = [["created_desc", "Newest first"], ["created_asc", "Oldest first"], ["name_asc", "Name A-Z"], ["name_desc", "Name Z-A"], ["price_asc", "Price low to high"], ["price_desc", "Price high to low"], ["views_desc", "Most viewed"], ["enquiries_desc", "Most enquiries"]];
const EMPTY_FILTERS = { project_name: "", builder_name: "", city: "", locality: "", building_type: "", configuration: "", min_price: "", max_price: "", rera_status: "", approval_status: "", publication_status: "", construction_status: "", featured: "", date_from: "", date_to: "", possession_from: "", possession_to: "" };
const PLACEHOLDER = "data:image/svg+xml;utf8," + encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' width='600' height='360'><defs><linearGradient id='g' x1='0' x2='1' y1='0' y2='1'><stop offset='0' stop-color='#ede9fe'/><stop offset='1' stop-color='#dbeafe'/></linearGradient></defs><rect width='600' height='360' fill='url(#g)'/><g fill='#a78bfa' opacity='.9'><rect x='230' y='120' width='140' height='150' rx='6'/><rect x='250' y='140' width='24' height='24' fill='#fff'/><rect x='296' y='140' width='24' height='24' fill='#fff'/><rect x='342' y='140' width='16' height='24' fill='#fff'/><rect x='250' y='184' width='24' height='24' fill='#fff'/><rect x='296' y='184' width='24' height='24' fill='#fff'/><rect x='342' y='184' width='16' height='24' fill='#fff'/></g></svg>");

const fmt = (v) => (v ? new Date(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");
const fmtDay = (v) => (v ? new Date(v).toLocaleDateString([], { dateStyle: "medium" }) : "—");
const inr = (n) => (n === null || n === undefined ? "" : n >= 1e7 ? `₹${(n / 1e7).toFixed(2).replace(/\.?0+$/, "")} Cr` : n >= 1e5 ? `₹${(n / 1e5).toFixed(2).replace(/\.?0+$/, "")} L` : `₹${Math.round(n).toLocaleString("en-IN")}`);
const priceText = (p) => (p.price_min === null || p.price_min === undefined ? "Price on request" : p.price_max && p.price_max !== p.price_min ? `${inr(p.price_min)} – ${inr(p.price_max)}` : inr(p.price_min));
const img = (u) => (u ? `${BASE}${u}` : PLACEHOLDER);
const cls = (...a) => a.filter(Boolean).join(" ");

// ------------------------------------------------------------------------------------------------ API
async function api(path, body = {}) {
  const token = sessionStorage.getItem("token"); // the admin login stores its token here (LoginForm.jsx)
  if (!token) throw { message: "Your admin session has expired. Please log in again.", code: "session", http: 401 };
  let res;
  try {
    res = await fetch(`${BASE}/cust_api/admin_projects/${path}`, { method: "POST", headers: { Authorization: `Token ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch (e) {
    throw { message: "Cannot reach the server. Check your connection and try again.", code: "network" };
  }
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON */ }
  if (!res.ok || data.status === 0) {
    const msg = res.status === 401 ? "Your admin session has expired. Please log in again."
      : res.status === 403 ? (data.message || "You do not have permission for this action.")
      : res.status >= 500 ? "The server had a problem handling this request. Please try again in a moment."
      : data.message || `Request failed (${res.status}).`;
    throw { message: msg, code: res.status === 401 ? "session" : data.code, errors: data.errors, http: res.status };
  }
  return data;
}

// ------------------------------------------------------------------------------------------------ UI pieces
const TONES = { green: "bg-green-100 text-green-700", orange: "bg-orange-100 text-orange-700", red: "bg-red-100 text-red-700", gray: "bg-gray-200 text-gray-600", blue: "bg-blue-100 text-blue-700", purple: "bg-purple-100 text-purple-700", amber: "bg-amber-100 text-amber-700" };
const Chip = ({ tone = "gray", children }) => <span className={cls("inline-block px-2 py-0.5 text-xs font-semibold rounded-full whitespace-nowrap", TONES[tone])}>{children}</span>;
const approvalTone = { Approved: "green", "Pending Review": "orange", Rejected: "red" };
const pubTone = { Published: "green", Unpublished: "gray", Draft: "amber" };
const inputCls = "w-full px-3 py-2 text-sm bg-white border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-400 disabled:bg-gray-100";
const Btn = ({ tone = "purple", className = "", ...p }) => (
  <button type="button" {...p} className={cls("px-4 py-2 text-sm font-semibold rounded-lg transition-colors disabled:opacity-60 disabled:cursor-not-allowed",
    { purple: "text-white shadow-sm bg-purple-600 hover:bg-purple-700", red: "text-white shadow-sm bg-red-600 hover:bg-red-700", green: "text-white shadow-sm bg-green-600 hover:bg-green-700", light: "text-gray-700 bg-gray-100 hover:bg-gray-200 border border-gray-200" }[tone], className)} />
);
const Field = ({ label, required, error, children }) => (
  <label className="block mb-3 text-sm font-medium text-gray-700">{label}{required && <span className="ml-0.5 text-red-500">*</span>}<div className="mt-1">{children}</div>{error && <span role="alert" className="block mt-1 text-xs text-red-600">{error}</span>}</label>
);
const ErrBox = ({ children }) => (children ? <div role="alert" className="px-3 py-2 mb-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg">{children}</div> : null);
const Modal = ({ title, onClose, children, wide, footer, side }) => {
  useEffect(() => { const k = (e) => e.key === "Escape" && onClose(); document.addEventListener("keydown", k); return () => document.removeEventListener("keydown", k); }, [onClose]);
  return (
    <div className={cls("fixed inset-0 z-[1050] flex p-3 bg-black/50", side ? "justify-end" : "items-center justify-center")} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className={cls("flex flex-col w-full bg-white shadow-2xl", side ? "max-w-3xl h-full rounded-xl" : "rounded-xl max-h-[92vh]", !side && (wide ? "max-w-2xl" : "max-w-md"))}>
        <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200"><h3 className="m-0 text-lg font-bold text-gray-800">{title}</h3>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1 text-gray-500 hover:text-gray-800"><FontAwesomeIcon icon={faTimes} /></button></div>
        <div className="flex-1 px-5 py-4 overflow-y-auto">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 px-5 py-3 border-t border-gray-200">{footer}</div>}
      </div>
    </div>
  );
};
const useCall = () => {
  const [busy, setBusy] = useState(false); const [err, setErr] = useState(""); const [fieldErr, setFieldErr] = useState({});
  const run = async (fn, ok) => { if (busy) return; setBusy(true); setErr(""); setFieldErr({}); try { ok(await fn()); } catch (e) { setErr(e.message); setFieldErr(e.errors || {}); } finally { setBusy(false); } };
  return { busy, err, fieldErr, run };
};
const Who = ({ p }) => (
  <div className="flex items-center gap-3 p-3 mb-4 rounded-lg bg-purple-50"><img src={img(p.cover_image)} alt="" className="object-cover w-12 h-12 rounded-lg" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} />
    <div className="min-w-0"><div className="font-semibold text-gray-800 truncate">{p.project_name}</div><div className="text-sm text-gray-600 truncate">{p.builder_name || "Unknown builder"} · {p.city_name || "—"}</div></div></div>
);
const Bars = ({ items, unit = "" }) => {
  if (!items || !items.length) return <p className="text-sm text-gray-500">Not available</p>;
  const max = Math.max(...items.map((i) => i.value), 1);
  return <div>{items.map((i) => (<div key={i.label + (i._id || "")} className="flex items-center gap-2 mb-1.5 text-xs"><span className="w-28 truncate text-gray-600" title={i.label}>{i.label}</span>
    <div className="flex-1 h-3 overflow-hidden bg-gray-100 rounded-full"><div className="h-3 rounded-full bg-gradient-to-r from-purple-500 to-blue-500" style={{ width: `${Math.max(4, (i.value / max) * 100)}%` }} /></div><span className="w-8 font-semibold text-right text-gray-700">{i.value}{unit}</span></div>))}</div>;
};

// ------------------------------------------------------------------------------------------------ action menu
const ActionMenu = ({ p, onAct, onClose, anchor }) => {
  const { may } = useListingActions("projects");
  const ref = useRef(null);
  useEffect(() => {
    const h = (e) => ref.current && !ref.current.contains(e.target) && onClose();
    document.addEventListener("mousedown", h); window.addEventListener("scroll", onClose, true);
    return () => { document.removeEventListener("mousedown", h); window.removeEventListener("scroll", onClose, true); };
  }, [onClose]);
  const st = p.state;
  const items = [["view", faEye, "View Project Details"], ["preview", faExternalLinkAlt, "Preview Customer Page"]];
  if (st !== "deleted") {
    items.push(["edit", faEdit, "Edit Project"], ["quick", faEdit, "Update Project (quick)"]);
    if (st === "pending") items.push(["approve", faCheck, "Approve Project"], ["reject", faBan, "Reject Project"]);
    if (st === "rejected") items.push(["reopen", faRedo, "Send Back to Review"], ["approve", faCheck, "Approve Project"]);
    if (st === "unpublished") items.push(["publish", faGlobe, "Publish Project"], ["reject", faBan, "Reject Project"]);
    if (st === "published") items.push(["unpublish", faEyeSlash, "Unpublish Project"], ["reject", faBan, "Reject Project"]);
    items.push(p.featured ? ["unfeature", faStar, "Remove Featured Status"] : ["feature", faStar, "Feature Project"]);
    items.push(["media", faImages, "Manage Photos and Videos"], ["amenities", faSmile, "Manage Amenities"]);
  }
  items.push(["builder", faUser, "View Builder Details"], ["enquiries", faEnvelope, "View Project Enquiries"], ["activity", faHistory, "View Activity History"]);
  items.push(st === "deleted" ? ["restore", faUndo, "Restore Project"] : ["delete", faTrashAlt, "Delete Project", true]);
  const h = items.length * 38 + 12;
  const top = anchor.bottom + 4 + h > window.innerHeight ? Math.max(8, anchor.top - h - 4) : anchor.bottom + 4;
  return (
    <div ref={ref} role="menu" aria-label="Project actions" style={{ position: "fixed", top, left: Math.max(8, anchor.right - 240), width: 240, maxHeight: "80vh", overflowY: "auto" }} className="z-[1040] py-1 bg-white border border-gray-200 rounded-lg shadow-xl">
      {items.filter(([k]) => may(k)).map(([k, icon, label, danger]) => (
        <button key={k} role="menuitem" type="button" onClick={() => { onClose(); onAct(k, p); }} className={cls("flex items-center w-full gap-3 px-4 py-2 text-sm text-left hover:bg-purple-50", danger ? "text-red-600" : "text-gray-700")}>
          <FontAwesomeIcon icon={icon} className="w-4" />{label}</button>
      ))}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ page
const Projects = () => {
  const access = useListingActions("projects");
  const navigate = useNavigate();
  const location = useLocation();
  const [stats, setStats] = useState(null);
  const [statsError, setStatsError] = useState("");
  const [data, setData] = useState({ projects: [], total: 0, page: 1, pages: 1, page_size: 10, database_empty: false });
  const [cfg, setCfg] = useState(null);
  const [viewer, setViewer] = useState(null);
  const VALID_SCOPES = ["all", "published", "pending", "rejected", "unpublished", "featured", "deleted", "under_construction", "ready"];
  const [scope, setScope] = useState(() => { const s = new URLSearchParams(window.location.search).get("scope"); return VALID_SCOPES.includes(s) ? s : "all"; });
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [applied, setApplied] = useState(EMPTY_FILTERS);
  const [showFilters, setShowFilters] = useState(false);
  const [sort, setSort] = useState("");
  const [pageSize, setPageSize] = useState(0);
  const [page, setPage] = useState(1);
  const [view, setView] = useState(localStorage.getItem("admin_projects_view") || "");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [errorCode, setErrorCode] = useState("");
  const [menu, setMenu] = useState(null);
  const [modal, setModal] = useState(null);
  const seq = useRef(0);

  useEffect(() => { const t = setTimeout(() => setDebounced(search), 350); return () => clearTimeout(t); }, [search]);
  const loadStats = useCallback(() => api("stats").then((d) => { setStats(d.stats); setStatsError(""); }).catch((e) => setStatsError(e.message)), []);
  const loadSettings = useCallback(() => api("settings").then((d) => { setCfg(d.settings); setViewer({ ...d.viewer, can_edit: !!d.can_edit }); }).catch(() => {}), []);
  useEffect(() => { loadStats(); loadSettings(); }, [loadStats, loadSettings]);
  const effView = view || cfg?.default_view || "grid";
  const setViewPref = (v) => { setView(v); localStorage.setItem("admin_projects_view", v); };

  const body = useMemo(() => {
    const b = { scope, search: debounced, sort: sort || undefined, page, page_size: pageSize || undefined, ...applied };
    Object.keys(b).forEach((k) => (b[k] === "" || b[k] === undefined) && delete b[k]);
    return b;
  }, [scope, debounced, sort, page, pageSize, applied]);

  const load = useCallback(async () => {
    const my = ++seq.current;
    setLoading(true); setError(""); setErrorCode("");
    try { const d = await api("list", body); if (my === seq.current) setData(d); }
    catch (e) { if (my === seq.current) { setError(e.message || "Could not load projects."); setErrorCode(e.code || ""); } }
    finally { if (my === seq.current) setLoading(false); }
  }, [body]);
  useEffect(() => { load(); }, [load]);

  const refresh = () => { load(); loadStats(); loadSettings(); };
  const relogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };
  const act = (kind, project) => {
    if (kind === "edit" || kind === "media" || kind === "amenities") return navigate(`/update-project/${project._id}`);
    if (kind === "preview") return window.open(`${CUSTOMER_SITE}/projectdetail/${project._id}`, "_blank", "noopener");
    setModal({ kind, project });
  };
  const closeModal = () => setModal(null);
  // sidebar links: /projects?scope=pending, ?settings=1 ...
  useEffect(() => {
    const q = new URLSearchParams(location.search);
    const s = q.get("scope");
    setScope(VALID_SCOPES.includes(s) ? s : "all"); setPage(1);
    if (q.get("settings") === "1") setModal({ kind: "settings" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search]);
  const done = (msg) => { toast.success(msg); closeModal(); refresh(); };
  const pickScope = (s) => { navigate(s === "all" ? "/projects" : `/projects?scope=${s}`, { replace: true }); };
  const applyFilters = () => { setApplied(filters); setPage(1); };
  const clearAll = () => { setFilters(EMPTY_FILTERS); setApplied(EMPTY_FILTERS); setSearch(""); if (access.seesAll) setScope("all"); setSort(""); setPage(1); };
  const activeFilters = Object.values(applied).filter(Boolean).length + (scope !== "all" ? 1 : 0) + (debounced ? 1 : 0);

  const exportCsv = async () => {
    try {
      const d = await api("list", { ...body, export: true, page: 1 });
      const head = ["Project ID", "Project Name", "Builder", "Company", "City", "Locality", "Price", "Configuration", "RERA Number", "Construction Status", "Approval", "Publication", "Featured", "Views", "Enquiries", "Created"];
      const safe = (v) => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return `"${s.replace(/"/g, '""')}"`; };
      const lines = [head.map(safe).join(","), ...d.projects.map((p) => [p._id, p.project_name, p.builder_name, p.company_name, p.city_name, p.address_area, p.average_project_price, p.congfigurations, p.rera_id, p.construction_status, p.approval_status, p.publication_status, p.featured ? "Yes" : "No", p.views, p.enquiries, p.created_at].map(safe).join(","))];
      const url = URL.createObjectURL(new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" }));
      const a = document.createElement("a"); a.href = url; a.download = `projects-${new Date().toISOString().slice(0, 10)}.csv`; a.click(); URL.revokeObjectURL(url);
      toast.success(`Exported ${d.projects.length} project(s).`);
    } catch (e) { toast.error(e.message); }
  };

  const cards = [
    ["Total Projects", stats?.total, faBuilding, "bg-purple-100 text-purple-600", "all"], ["Published", stats?.published, faCheckCircle, "bg-green-100 text-green-600", "published"],
    ["Pending Approval", stats?.pending, faHourglassHalf, "bg-orange-100 text-orange-600", "pending"], ["Rejected", stats?.rejected, faTimesCircle, "bg-red-100 text-red-600", "rejected"],
    ["Under Construction", stats?.under_construction, faHardHat, "bg-amber-100 text-amber-600", "under_construction"], ["Ready to Move", stats?.ready, faKey, "bg-blue-100 text-blue-600", "ready"],
    ["Featured", stats?.featured, faStar, "bg-indigo-100 text-indigo-600", "featured"], ["Unpublished", stats?.unpublished, faEyeSlash, "bg-gray-200 text-gray-600", "unpublished"],
  ];
  const tabs = [["all", "All Projects"], ["published", "Published"], ["pending", "Pending"], ["rejected", "Rejected"], ["unpublished", "Unpublished"], ["featured", "Featured"], ["deleted", `Deleted${stats ? ` (${stats.deleted})` : ""}`]];
  const startIdx = (data.page - 1) * data.page_size;
  const openMenu = (e, p) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ p, anchor: { top: r.top, bottom: r.bottom, right: r.right } }); };

  const Empty = () => {
    if (loading) return null;
    if (error) return (<div className="px-4 py-12 text-center text-red-600">{error}{" "}{errorCode === "session" ? <Btn className="ml-2" onClick={relogin}>Log in again</Btn> : <Btn tone="light" className="ml-2" onClick={refresh}>Retry</Btn>}</div>);
    if (data.projects.length) return null;
    if (data.database_empty) return (<div className="px-4 py-14 text-center"><FontAwesomeIcon icon={faBuilding} className="mb-3 text-5xl text-purple-300" /><h4 className="m-0 mb-1 text-lg font-bold text-gray-800">No projects yet</h4><p className="mb-4 text-sm text-gray-500">Projects submitted by builders, or added here, will appear in this dashboard.</p><Link to="/add-project" className="inline-block px-4 py-2 text-sm font-semibold text-white no-underline bg-purple-600 rounded-lg hover:bg-purple-700"><FontAwesomeIcon icon={faPlus} className="mr-2" />Add New Project</Link></div>);
    return (<div className="px-4 py-12 text-center text-gray-500">No projects match the current filters. <button type="button" className="ml-2 text-purple-600 underline" onClick={clearAll}>Clear all filters</button></div>);
  };
  const Skeleton = () => (view === "table" || effView === "table"
    ? <div className="p-4">{[...Array(5)].map((_, i) => <div key={i} className="h-10 mb-2 bg-gray-100 rounded animate-pulse" />)}</div>
    : <div className="grid grid-cols-1 gap-4 p-4 md:grid-cols-2 xl:grid-cols-3">{[...Array(6)].map((_, i) => <div key={i} className="overflow-hidden border border-gray-100 rounded-xl"><div className="h-40 bg-gray-100 animate-pulse" /><div className="p-3"><div className="w-2/3 h-4 mb-2 bg-gray-100 rounded animate-pulse" /><div className="w-1/2 h-3 bg-gray-100 rounded animate-pulse" /></div></div>)}</div>);

  return (
    <div className="w-full max-w-full min-w-0" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(14px, 2vw, 24px) 24px" }}>
      <ToastContainer position="top-right" autoClose={4000} />
      <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
        <div><h2 className="m-0 text-2xl font-bold text-gray-800">Project Management</h2><p className="m-0 mt-1 text-sm text-gray-500">Manage, review, approve and monitor all real estate projects.</p></div>
        <div className="flex flex-wrap gap-2">
          <Btn tone="light" onClick={refresh}><FontAwesomeIcon icon={faSyncAlt} className="mr-2" />Refresh</Btn>
          {access.canExport && <Btn tone="light" onClick={exportCsv}><FontAwesomeIcon icon={faFileCsv} className="mr-2" />Export CSV</Btn>}
          <Btn tone="light" onClick={() => setModal({ kind: "analytics" })}><FontAwesomeIcon icon={faChartBar} className="mr-2" />Analytics</Btn>
          {access.amenities && <Link to="/amenities" className="px-4 py-2 text-sm font-semibold text-gray-700 no-underline bg-gray-100 border border-gray-200 rounded-lg hover:bg-gray-200"><FontAwesomeIcon icon={faSmile} className="mr-2" />Amenities</Link>}
          {access.isSuper && <Btn tone="light" onClick={() => setModal({ kind: "settings" })}><FontAwesomeIcon icon={faCog} className="mr-2" />Project Settings</Btn>}
          {access.canCreate && <Link to="/add-project" className="px-4 py-2 text-sm font-semibold text-white no-underline bg-purple-600 rounded-lg shadow-sm hover:bg-purple-700"><FontAwesomeIcon icon={faPlus} className="mr-2" />Add New Project</Link>}
        </div>
      </div>

      {statsError && !error && <ErrBox>Statistics could not be loaded: {statsError} <button type="button" className="ml-2 underline" onClick={loadStats}>Retry</button></ErrBox>}
      <div className="grid grid-cols-2 gap-3 mb-5 md:grid-cols-4">
        {cards.filter(([, , , , sc]) => access.seesAll || ["pending", "rejected"].includes(sc)).map(([label, n, icon, tone, sc]) => (
          <button key={label} type="button" onClick={() => pickScope(sc)} aria-pressed={scope === sc} className={cls("flex items-center gap-3 p-3 text-left transition bg-white border shadow-sm rounded-xl hover:shadow-md hover:-translate-y-0.5", scope === sc ? "border-purple-500 ring-2 ring-purple-200" : "border-gray-100")}>
            <span className={cls("flex items-center justify-center w-10 h-10 rounded-lg shrink-0", tone)}><FontAwesomeIcon icon={icon} /></span>
            <span><span className="block text-2xl font-bold leading-tight text-gray-800">{n === undefined ? (statsError ? "—" : "…") : n}</span><span className="block text-xs text-gray-500">{label}</span></span>
          </button>
        ))}
      </div>

      <div className="p-4 mb-4 bg-white border border-gray-100 shadow-sm rounded-xl">
        <div className="flex flex-wrap gap-2 mb-3">{tabs.filter(([k]) => access.seesAll || ["pending", "rejected"].includes(k)).map(([k, l]) => <button key={k} type="button" onClick={() => pickScope(k)} className={cls("px-4 py-1.5 text-sm font-semibold rounded-full", scope === k ? "bg-purple-600 text-white" : "bg-gray-100 text-gray-700 hover:bg-gray-200")}>{l}</button>)}</div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative flex-1 min-w-[220px]"><FontAwesomeIcon icon={faSearch} className="absolute text-gray-400 left-3 top-3" /><input style={{ paddingLeft: 38 }} className={inputCls} placeholder="Search project, builder, city, locality, RERA or project ID" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} aria-label="Search projects" /></div>
          <select style={{ width: "auto" }} className={inputCls} value={sort || cfg?.default_sort || "created_desc"} onChange={(e) => { setSort(e.target.value); setPage(1); }} aria-label="Sort">{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <Btn tone={showFilters ? "purple" : "light"} onClick={() => setShowFilters((s) => !s)}><FontAwesomeIcon icon={faSlidersH} className="mr-2" />Filters{activeFilters ? ` (${activeFilters})` : ""}</Btn>
          <div className="flex overflow-hidden border border-gray-200 rounded-lg" role="group" aria-label="View mode">
            <button type="button" onClick={() => setViewPref("grid")} aria-pressed={effView === "grid"} className={cls("px-3 py-2 text-sm", effView === "grid" ? "bg-purple-600 text-white" : "bg-white text-gray-600")}><FontAwesomeIcon icon={faThLarge} /> Grid</button>
            <button type="button" onClick={() => setViewPref("table")} aria-pressed={effView === "table"} className={cls("px-3 py-2 text-sm", effView === "table" ? "bg-purple-600 text-white" : "bg-white text-gray-600")}><FontAwesomeIcon icon={faList} /> Table</button>
          </div>
        </div>
        {showFilters && (
          <div className="pt-4 mt-4 border-t border-gray-100">
            <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2 lg:grid-cols-4">
              {[["project_name", "Project name"], ["builder_name", "Builder name"], ["city", "City"], ["locality", "Locality"]].map(([k, l]) => <Field key={k} label={l}><input className={inputCls} value={filters[k]} onChange={(e) => setFilters({ ...filters, [k]: e.target.value })} /></Field>)}
              <Field label="Project type"><select className={inputCls} value={filters.building_type} onChange={(e) => setFilters({ ...filters, building_type: e.target.value })}><option value="">Any</option><option value="Residential">Residential</option><option value="Commercial">Commercial</option></select></Field>
              <Field label="Configuration"><select className={inputCls} value={filters.configuration} onChange={(e) => setFilters({ ...filters, configuration: e.target.value })}><option value="">Any</option>{["1", "2", "3", "4", "5+"].map((n) => <option key={n} value={n}>{n} BHK</option>)}</select></Field>
              <Field label="Minimum price (₹)"><input className={inputCls} inputMode="numeric" value={filters.min_price} onChange={(e) => /^\d*$/.test(e.target.value) && setFilters({ ...filters, min_price: e.target.value })} /></Field>
              <Field label="Maximum price (₹)"><input className={inputCls} inputMode="numeric" value={filters.max_price} onChange={(e) => /^\d*$/.test(e.target.value) && setFilters({ ...filters, max_price: e.target.value })} /></Field>
              <Field label="RERA registration"><select className={inputCls} value={filters.rera_status} onChange={(e) => setFilters({ ...filters, rera_status: e.target.value })}><option value="">Any</option><option value="provided">Number provided</option><option value="not_provided">Not provided</option></select></Field>
              <Field label="Approval status"><select className={inputCls} value={filters.approval_status} onChange={(e) => setFilters({ ...filters, approval_status: e.target.value })}><option value="">Any</option><option>Pending Review</option><option>Approved</option><option>Rejected</option></select></Field>
              <Field label="Publication status"><select className={inputCls} value={filters.publication_status} onChange={(e) => setFilters({ ...filters, publication_status: e.target.value })}><option value="">Any</option><option>Draft</option><option>Published</option><option>Unpublished</option></select></Field>
              <Field label="Construction status"><select className={inputCls} value={filters.construction_status} onChange={(e) => setFilters({ ...filters, construction_status: e.target.value })}><option value="">Any</option><option value="under">Under construction</option><option value="ready">Ready to move</option><option value="new">New launch</option></select></Field>
              <Field label="Featured"><select className={inputCls} value={filters.featured} onChange={(e) => setFilters({ ...filters, featured: e.target.value })}><option value="">Any</option><option value="true">Featured</option><option value="false">Not featured</option></select></Field>
              <Field label="Registered from"><input type="date" className={inputCls} value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} /></Field>
              <Field label="Registered to"><input type="date" className={inputCls} value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} /></Field>
              <Field label="Possession from"><input type="date" className={inputCls} value={filters.possession_from} onChange={(e) => setFilters({ ...filters, possession_from: e.target.value })} /></Field>
              <Field label="Possession to"><input type="date" className={inputCls} value={filters.possession_to} onChange={(e) => setFilters({ ...filters, possession_to: e.target.value })} /></Field>
            </div>
            <div className="flex gap-2"><Btn onClick={applyFilters}>Apply Filters</Btn><Btn tone="light" onClick={clearAll}>Clear All</Btn></div>
          </div>
        )}
      </div>

      <div className="overflow-hidden bg-white border border-gray-100 shadow-sm rounded-xl">
        {loading && <Skeleton />}
        {!loading && !error && data.projects.length > 0 && effView === "grid" && (
          <div className="grid grid-cols-1 gap-4 p-4 md:grid-cols-2 xl:grid-cols-3">
            {data.projects.map((p) => (
              <div key={p._id} className="flex flex-col overflow-hidden transition bg-white border border-gray-100 shadow-sm rounded-xl hover:shadow-lg hover:-translate-y-0.5">
                <div className="relative"><img src={img(p.cover_image)} alt={p.project_name} className="object-cover w-full h-44" loading="lazy" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} />
                  <div className="absolute flex flex-wrap gap-1 top-2 left-2">{p.state === "deleted" ? <Chip tone="gray">Deleted</Chip> : <><Chip tone={approvalTone[p.approval_status]}>{p.approval_status}</Chip><Chip tone={pubTone[p.publication_status]}>{p.publication_status}</Chip></>}{p.featured && <Chip tone="purple">★ Featured</Chip>}</div>
                  <button type="button" aria-label={`Actions for ${p.project_name}`} aria-haspopup="menu" onClick={(e) => openMenu(e, p)} className="absolute px-2.5 py-1.5 text-gray-700 bg-white rounded-lg shadow top-2 right-2 hover:bg-purple-50"><FontAwesomeIcon icon={faEllipsisV} /></button></div>
                <div className="flex flex-col flex-1 p-4">
                  <h4 className="m-0 text-base font-bold text-gray-800 truncate" title={p.project_name}>{p.project_name}</h4>
                  <div className="text-xs text-gray-500 truncate">by {p.builder_name || "Unknown builder"}{p.company_name ? ` · ${p.company_name}` : ""}</div>
                  <div className="mt-1 text-sm text-gray-600"><FontAwesomeIcon icon={faMapMarkerAlt} className="mr-1 text-purple-400" />{[p.address_area, p.city_name].filter(Boolean).join(", ") || "Location not set"}</div>
                  <div className="mt-2 text-lg font-bold text-purple-700">{priceText(p)}</div>
                  <dl className="grid grid-cols-2 gap-x-3 gap-y-1 mt-2 text-xs text-gray-600">
                    <div><dt className="text-gray-400">Configurations</dt><dd className="m-0 font-medium">{p.congfigurations || "—"}</dd></div>
                    <div><dt className="text-gray-400">Carpet area</dt><dd className="m-0 font-medium">{p.carpet_area ? `${p.carpet_area} ${p.carpet_area_unit || ""}` : "—"}</dd></div>
                    <div><dt className="text-gray-400">RERA</dt><dd className="m-0 font-medium truncate">{p.rera_id || "Not provided"}</dd></div>
                    <div><dt className="text-gray-400">Construction</dt><dd className="m-0 font-medium">{p.construction_status || "—"}</dd></div>
                    <div><dt className="text-gray-400">Possession</dt><dd className="m-0 font-medium">{p.possession_date ? fmtDay(p.possession_date) === "Invalid Date" ? p.possession_date : fmtDay(p.possession_date) : "—"}</dd></div>
                    <div><dt className="text-gray-400">Created</dt><dd className="m-0 font-medium">{fmtDay(p.created_at)}</dd></div>
                  </dl>
                  {p.state === "rejected" && p.rejection_reason && <div className="px-2 py-1 mt-2 text-xs text-red-700 rounded bg-red-50">Rejected: {p.rejection_reason}</div>}
                  <div className="flex gap-4 pt-3 mt-auto text-xs text-gray-500"><span><FontAwesomeIcon icon={faEye} className="mr-1" />{p.views} views</span><span><FontAwesomeIcon icon={faEnvelope} className="mr-1" />{p.enquiries} enquiries</span>
                    <button type="button" className="ml-auto font-semibold text-purple-600 hover:underline" onClick={() => act("view", p)}>View details</button></div>
                </div>
              </div>))}
          </div>)}
        {!loading && !error && data.projects.length > 0 && effView === "table" && (
          <div className="overflow-x-auto"><table className="w-full text-sm text-left">
            <thead className="text-xs tracking-wide text-gray-600 uppercase bg-gray-50"><tr>{["Sr. No.", "Image", "Project", "Builder", "Location", "Price Range", "Configuration", "RERA No.", "Construction", "Approval", "Publication", "Featured", "Created", "Actions"].map((h) => <th key={h} className="px-3 py-3 whitespace-nowrap">{h}</th>)}</tr></thead>
            <tbody>{data.projects.map((p, i) => (
              <tr key={p._id} className="border-t border-gray-100 hover:bg-purple-50/40">
                <td className="px-3 py-3">{startIdx + i + 1}</td>
                <td className="px-3 py-3"><img src={img(p.cover_image)} alt="" className="object-cover w-14 h-10 rounded" loading="lazy" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} /></td>
                <td className="px-3 py-3 font-semibold text-gray-800 whitespace-nowrap">{p.project_name}</td>
                <td className="px-3 py-3 whitespace-nowrap">{p.builder_name || "—"}</td>
                <td className="px-3 py-3">{[p.address_area, p.city_name].filter(Boolean).join(", ") || "—"}</td>
                <td className="px-3 py-3 whitespace-nowrap">{priceText(p)}</td>
                <td className="px-3 py-3">{p.congfigurations || "—"}</td>
                <td className="px-3 py-3">{p.rera_id || <span className="text-gray-400">Not provided</span>}</td>
                <td className="px-3 py-3 whitespace-nowrap">{p.construction_status || "—"}</td>
                <td className="px-3 py-3">{p.state === "deleted" ? <Chip tone="gray">Deleted</Chip> : <Chip tone={approvalTone[p.approval_status]}>{p.approval_status}</Chip>}</td>
                <td className="px-3 py-3"><Chip tone={pubTone[p.publication_status]}>{p.publication_status}</Chip></td>
                <td className="px-3 py-3">{p.featured ? <Chip tone="purple">★ Yes</Chip> : <span className="text-gray-400">No</span>}</td>
                <td className="px-3 py-3 whitespace-nowrap">{fmtDay(p.created_at)}</td>
                <td className="px-3 py-3"><button type="button" aria-label={`Actions for ${p.project_name}`} aria-haspopup="menu" onClick={(e) => openMenu(e, p)} className="px-2 py-1 text-gray-600 rounded hover:bg-gray-100"><FontAwesomeIcon icon={faEllipsisV} /></button></td>
              </tr>))}</tbody></table></div>)}
        <Empty />
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm text-gray-600 border-t border-gray-100">
          <div>{error ? "Projects could not be loaded" : loading ? "Loading…" : data.total ? `Showing ${startIdx + 1}–${Math.min(startIdx + data.page_size, data.total)} of ${data.total}` : "0 projects"}</div>
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1">Rows<select className="px-2 py-1 border border-gray-300 rounded" value={pageSize || data.page_size} onChange={(e) => { setPageSize(Number(e.target.value)); setPage(1); }}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select></label>
            <Btn tone="light" disabled={data.page <= 1} onClick={() => setPage(data.page - 1)}>Prev</Btn><span>Page {data.page} / {data.pages}</span><Btn tone="light" disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)}>Next</Btn>
          </div>
        </div>
      </div>

      {menu && <ActionMenu p={menu.p} anchor={menu.anchor} onAct={act} onClose={() => setMenu(null)} />}
      {modal?.kind === "view" && <DetailsModal id={modal.project._id} onClose={closeModal} onAct={act} />}
      {modal?.kind === "builder" && <BuilderModal id={modal.project._id} onClose={closeModal} />}
      {modal?.kind === "enquiries" && <EnquiriesModal p={modal.project} onClose={closeModal} />}
      {modal?.kind === "activity" && <ActivityModal p={modal.project} onClose={closeModal} />}
      {modal?.kind === "analytics" && <AnalyticsModal onClose={closeModal} />}
      {modal?.kind === "quick" && <QuickModal p={modal.project} onClose={closeModal} onDone={done} />}
      {modal?.kind === "reject" && <ReasonModal p={modal.project} title="Reject Project" action="Confirm Reject" tone="red" need={cfg ? cfg.require_reject_reason : true} label="Rejection reason" text="The builder can see this reason in their project list and can correct and resubmit. The project is hidden from the customer website." call={(r) => api("reject", { project_id: modal.project._id, reason: r })} onClose={closeModal} onDone={done} />}
      {modal?.kind === "unpublish" && <ReasonModal p={modal.project} title="Unpublish Project" action="Confirm Unpublish" tone="red" need={false} label="Reason (optional)" text="The project stays approved but is hidden from the customer website until you publish it again." call={(r) => api("unpublish", { project_id: modal.project._id, reason: r })} onClose={closeModal} onDone={done} />}
      {modal?.kind === "approve" && <ConfirmModal p={modal.project} title="Approve Project" action="Approve" tone="green" text={cfg && !cfg.auto_publish_on_approval ? "The project is approved but stays hidden until you publish it." : "The project is approved and published, so it becomes visible on the customer website."} call={() => api("approve", { project_id: modal.project._id })} onClose={closeModal} onDone={done} />}
      {modal?.kind === "publish" && <ConfirmModal p={modal.project} title="Publish Project" action="Publish" tone="green" text="The project becomes visible on the customer website." call={() => api("publish", { project_id: modal.project._id })} onClose={closeModal} onDone={done} />}
      {modal?.kind === "reopen" && <ConfirmModal p={modal.project} title="Send Back to Review" action="Send to Review" tone="purple" text="Moves the rejected project back to Pending Review (for example after the builder corrected it)." call={() => api("reopen", { project_id: modal.project._id })} onClose={closeModal} onDone={done} />}
      {modal?.kind === "unfeature" && <ConfirmModal p={modal.project} title="Remove Featured Status" action="Remove Featured" tone="purple" text="The project stops appearing in featured positions. Payments and subscriptions are not touched." call={() => api("unfeature", { project_id: modal.project._id })} onClose={closeModal} onDone={done} />}
      {modal?.kind === "restore" && <ConfirmModal p={modal.project} title="Restore Project" action="Restore" tone="green" text="The project is restored as Unpublished. It does not become public until you publish it." call={() => api("restore", { project_id: modal.project._id })} onClose={closeModal} onDone={done} />}
      {modal?.kind === "feature" && <FeatureModal p={modal.project} cfg={cfg} onClose={closeModal} onDone={done} />}
      {modal?.kind === "delete" && <DeleteModal p={modal.project} cfg={cfg} onClose={closeModal} onDone={done} />}
      {modal?.kind === "settings" && <SettingsModal cfg={cfg} viewer={viewer} onClose={closeModal} onSaved={(s) => { setCfg(s); toast.success("Settings saved."); closeModal(); refresh(); }} />}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ dialogs
const ConfirmModal = ({ p, title, text, action, tone, call, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  return (<Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={() => run(call, (d) => onDone(d.message))}>{busy ? "Please wait…" : action}</Btn></>}><Who p={p} /><p className="mb-3 text-sm text-gray-600">{text}</p><ErrBox>{err}</ErrBox></Modal>);
};
const ReasonModal = ({ p, title, text, action, tone, need, label, call, onClose, onDone }) => {
  const { busy, err, run } = useCall(); const [reason, setReason] = useState(""); const [local, setLocal] = useState("");
  const submit = () => { if (need && reason.trim().length < 3) return setLocal(`${label} is required (at least 3 characters).`); setLocal(""); run(() => call(reason.trim()), (d) => onDone(d.message)); };
  return (<Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={submit}>{busy ? "Please wait…" : action}</Btn></>}><Who p={p} /><p className="mb-3 text-sm text-gray-600">{text}</p>
    <Field label={label} required={need} error={local}><textarea className={inputCls} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field><ErrBox>{err}</ErrBox></Modal>);
};
const FeatureModal = ({ p, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall(); const [days, setDays] = useState(String(cfg?.featured_default_days || 30));
  return (<Modal title="Feature Project" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={() => run(() => api("feature", { project_id: p._id, days }), (d) => onDone(d.message))}>{busy ? "Please wait…" : "Mark as Featured"}</Btn></>}>
    <Who p={p} /><p className="mb-3 text-sm text-gray-600">Featured projects are shown first on the customer website. This does not change any subscription or payment.</p>
    <Field label="Featured for (days) — enter 0 for no expiry"><input className={inputCls} inputMode="numeric" value={days} onChange={(e) => /^\d{0,4}$/.test(e.target.value) && setDays(e.target.value)} /></Field><ErrBox>{err}</ErrBox></Modal>);
};
const DeleteModal = ({ p, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall(); const [reason, setReason] = useState(""); const [local, setLocal] = useState(""); const [count, setCount] = useState(null);
  useEffect(() => { api("enquiries", { project_id: p._id }).then((d) => setCount(d.total)).catch(() => {}); }, [p._id]);
  const need = cfg ? cfg.require_delete_reason : true;
  const submit = () => { if (need && reason.trim().length < 3) return setLocal("Delete reason is required (at least 3 characters)."); setLocal(""); run(() => api("delete", { project_id: p._id, reason: reason.trim() }), (d) => onDone(d.message)); };
  return (<Modal title="Delete Project" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone="red" disabled={busy} onClick={submit}>{busy ? "Deleting…" : "Confirm Delete"}</Btn></>}>
    <Who p={p} /><dl className="grid grid-cols-2 gap-2 mb-3 text-sm"><div><dt className="text-gray-500">Builder</dt><dd className="m-0 font-medium">{p.builder_name || "—"}</dd></div><div><dt className="text-gray-500">Associated enquiries</dt><dd className="m-0 font-medium">{count === null ? "…" : count}</dd></div></dl>
    <p className="mb-3 text-sm text-gray-600">Soft delete: the project disappears from every public page, while its photos, enquiries, payments and history are kept. It can be restored from the Deleted tab.</p>
    <Field label="Delete reason" required={need} error={local}><textarea className={inputCls} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field><ErrBox>{err}</ErrBox></Modal>);
};
const QuickModal = ({ p, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall(); const [d, setD] = useState(null); const [v, setV] = useState({});
  useEffect(() => { api("detail", { project_id: p._id }).then((r) => { setD(r.project); setV({ project_name: r.project.project_name, project_description: r.project.description, rera_id: r.project.rera_id, average_project_price: r.project.average_project_price, congfigurations: r.project.congfigurations, city_name: r.project.city_name, address_area: r.project.address_area, possession_status: r.project.construction_status }); }).catch(() => {}); }, [p._id]);
  const set = (k) => (e) => setV((x) => ({ ...x, [k]: e.target.value }));
  return (<Modal wide title="Update Project" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy || !d} onClick={() => run(() => api("update", { project_id: p._id, ...v }), (r) => onDone(r.message))}>{busy ? "Saving…" : "Save Changes"}</Btn></>}>
    {!d ? <p className="text-center text-gray-500">Loading…</p> : (<><p className="mb-3 text-xs text-gray-500">Quick edit of common fields. Use <b>Edit Project</b> for the complete form (photos, amenities, all property details).</p>
      <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
        <Field label="Project name" required error={fieldErr.project_name}><input className={inputCls} value={v.project_name || ""} onChange={set("project_name")} /></Field>
        <Field label="RERA number" error={fieldErr.rera_id}><input className={inputCls} value={v.rera_id || ""} onChange={set("rera_id")} /></Field>
        <Field label="City" error={fieldErr.city_name}><input className={inputCls} value={v.city_name || ""} onChange={set("city_name")} /></Field>
        <Field label="Locality" error={fieldErr.address_area}><input className={inputCls} value={v.address_area || ""} onChange={set("address_area")} /></Field>
        <Field label="Price (e.g. 5000000 - 7500000)" error={fieldErr.average_project_price}><input className={inputCls} value={v.average_project_price || ""} onChange={set("average_project_price")} /></Field>
        <Field label="Configurations" error={fieldErr.congfigurations}><input className={inputCls} value={v.congfigurations || ""} onChange={set("congfigurations")} /></Field>
        <Field label="Construction status"><select className={inputCls} value={v.possession_status || ""} onChange={set("possession_status")}><option value="">Not set</option><option>Ready To Move</option><option>Under Construction</option><option>New Launch</option></select></Field>
      </div><Field label="Description" error={fieldErr.project_description}><textarea className={inputCls} rows={4} value={v.project_description || ""} onChange={set("project_description")} /></Field></>)}
    <ErrBox>{err}</ErrBox></Modal>);
};
const Row = ({ k, children }) => <div className="py-2 border-b border-gray-100"><dt className="text-xs text-gray-500">{k}</dt><dd className="m-0 text-sm font-medium text-gray-800 break-words">{children || "—"}</dd></div>;
const Section = ({ title, children }) => <><h4 className="mt-5 mb-1 text-sm font-bold tracking-wide text-purple-700 uppercase">{title}</h4><dl className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">{children}</dl></>;
const DetailsModal = ({ id, onClose, onAct }) => {
  const { may } = useListingActions("projects");
  const [d, setD] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { api("detail", { project_id: id }).then((r) => setD(r.project)).catch((e) => setErr(e.message)); }, [id]);
  const map = d && d.latitude && d.longitude ? `https://www.google.com/maps?q=${encodeURIComponent(d.latitude + "," + d.longitude)}` : "";
  return (
    <Modal side title="Project Details" onClose={onClose} footer={d ? <><Btn tone="light" onClick={() => { onClose(); onAct("preview", d); }}>Preview Customer Page</Btn>{d.state !== "deleted" && may("edit") && <Btn onClick={() => { onClose(); onAct("edit", d); }}>Edit Project</Btn>}</> : null}>
      {err && <ErrBox>{err}</ErrBox>}{!d && !err && <p className="text-center text-gray-500">Loading…</p>}
      {d && (<>
        <img src={img(d.cover_image)} alt="" className="object-cover w-full mb-3 rounded-xl h-52" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} />
        <div className="flex flex-wrap items-center gap-2 mb-1"><h3 className="m-0 text-xl font-bold text-gray-800">{d.project_name}</h3>{d.featured && <Chip tone="purple">★ Featured</Chip>}</div>
        <div className="flex flex-wrap gap-2 mb-2">{d.state === "deleted" ? <Chip tone="gray">Deleted</Chip> : <><Chip tone={approvalTone[d.approval_status]}>{d.approval_status}</Chip><Chip tone={pubTone[d.publication_status]}>{d.publication_status}</Chip></>}</div>
        {d.rejection_reason && d.state === "rejected" && <div className="px-3 py-2 mb-2 text-sm text-red-700 rounded-lg bg-red-50">Rejection reason: {d.rejection_reason}</div>}
        <Section title="Basic information"><Row k="Project ID"><span className="font-mono text-xs">{d._id}</span></Row><Row k="Project type">{[d.building_type, d.project_type].filter(Boolean).join(" · ")}</Row><Row k="Builder">{d.builder.name}</Row><Row k="Company">{d.builder.company}</Row>
          <Row k="Contact">{[d.contact.name, d.contact.phone, d.contact.email].filter(Boolean).join(" · ")}</Row><Row k="RERA registration number">{d.rera_id}<span className="ml-2 text-xs font-normal text-gray-400">(number as entered, not verified)</span></Row></Section>
        <div className="mt-2 text-sm text-gray-700 whitespace-pre-wrap">{d.description || <span className="text-gray-400">No description provided.</span>}</div>
        <Section title="Configuration and pricing"><Row k="Configurations">{d.congfigurations}</Row><Row k="Price range">{priceText(d) + (d.average_project_price ? ` (${d.average_project_price})` : "")}</Row><Row k="Carpet area">{d.carpet_area ? `${d.carpet_area} ${d.carpet_area_unit}` : ""}</Row><Row k="Built-up area">{d.built_up_area}</Row><Row k="Furnishing">{d.furnished_type}</Row><Row k="Units / project size">{[d.units, d.total_project_size].filter(Boolean).join(" · ")}</Row></Section>
        <Section title="Status and timeline"><Row k="Launch date">{d.launch_date ? fmtDay(d.launch_date) : ""}</Row><Row k="Construction status">{d.construction_status}</Row><Row k="Possession date">{d.possession_date ? (fmtDay(d.possession_date) === "Invalid Date" ? d.possession_date : fmtDay(d.possession_date)) : ""}</Row>
          <Row k="Created">{fmt(d.created_at)}</Row><Row k="Last updated">{fmt(d.updated_at)}</Row><Row k="Featured until">{d.featured ? (d.featured_until ? fmt(d.featured_until) : "No expiry") : ""}</Row><Row k="Views / enquiries">{`${d.views} / ${d.enquiries}`}</Row></Section>
        <Section title="Location"><Row k="Address">{d.address}</Row><Row k="Locality / city">{[d.address_area, d.city_name].filter(Boolean).join(", ")}</Row><Row k="State / PIN">{[d.state_name, d.zip_code].filter(Boolean).join(" · ")}</Row><Row k="Coordinates">{d.latitude && d.longitude ? <>{d.latitude}, {d.longitude} {map && <a className="ml-1 text-purple-600" href={map} target="_blank" rel="noopener noreferrer">Open in Google Maps</a>}</> : ""}</Row><Row k="Nearby landmark">{d.near_landmark}</Row></Section>
        <h4 className="mt-5 mb-2 text-sm font-bold tracking-wide text-purple-700 uppercase">Amenities</h4>
        {Object.keys(d.amenity_groups).length === 0 ? <p className="text-sm text-gray-500">No amenities selected.</p> : Object.entries(d.amenity_groups).map(([cat, list]) => (
          <div key={cat} className="mb-3"><div className="mb-1 text-xs font-semibold text-gray-500 uppercase">{cat}</div><div className="flex flex-wrap gap-2">{list.map((a) => (<span key={a._id} className="inline-flex items-center gap-2 px-2.5 py-1 text-xs bg-purple-50 rounded-full">{a.icon && <img src={`${BASE}${a.icon}`} alt="" className="w-4 h-4" />}{a.name}</span>))}</div></div>))}
        <h4 className="mt-5 mb-2 text-sm font-bold tracking-wide text-purple-700 uppercase">Media</h4>
        {d.gallery.length ? <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">{d.gallery.map((g) => <a key={g} href={`${BASE}${g}`} target="_blank" rel="noopener noreferrer"><img src={`${BASE}${g}`} alt="" className="object-cover w-full h-20 rounded-lg" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} /></a>)}</div> : <p className="text-sm text-gray-500">No gallery images.</p>}
        <dl className="grid grid-cols-1 mt-2 sm:grid-cols-2 gap-x-6"><Row k="Brochure">{d.brochure ? <a className="text-purple-600" href={`${BASE}${d.brochure}`} target="_blank" rel="noopener noreferrer">Open brochure</a> : ""}</Row><Row k="Video">{d.video_url ? <a className="text-purple-600" href={d.video_url} target="_blank" rel="noopener noreferrer">{d.video_url}</a> : d.property_video ? <a className="text-purple-600" href={`${BASE}${d.property_video}`} target="_blank" rel="noopener noreferrer">Open video</a> : ""}</Row><Row k="Virtual tour">{d.virtual_tour}</Row></dl>
        <h4 className="mt-5 mb-2 text-sm font-bold tracking-wide text-purple-700 uppercase">Recent admin activity</h4>
        {d.history.length === 0 ? <p className="text-sm text-gray-500">No administrative actions recorded.</p> : <ul className="pl-0 m-0 list-none">{d.history.map((h, i) => <li key={i} className="py-1.5 text-sm text-gray-700 border-b border-gray-100"><b className="capitalize">{h.action.replace("_", " ")}</b> by {h.actor || "system"} · {fmt(h.created_at)}{h.reason ? ` — ${h.reason}` : ""}</li>)}</ul>}
      </>)}
    </Modal>
  );
};
const BuilderModal = ({ id, onClose }) => {
  const [d, setD] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { api("detail", { project_id: id }).then((r) => setD(r.project)).catch((e) => setErr(e.message)); }, [id]);
  return (<Modal title="Builder Details" onClose={onClose}>{err && <ErrBox>{err}</ErrBox>}{!d && !err && <p className="text-center text-gray-500">Loading…</p>}
    {d && <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-6"><Row k="Builder name">{d.builder.name}</Row><Row k="Company">{d.builder.company}</Row><Row k="Email">{d.builder.email}</Row><Row k="Phone">{d.builder.phone}</Row><Row k="City">{d.builder.city}</Row><Row k="Builder user ID"><span className="font-mono text-xs">{d.builder._id}</span></Row></dl>}</Modal>);
};
const EnquiriesModal = ({ p, onClose }) => {
  const [d, setD] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { api("enquiries", { project_id: p._id }).then(setD).catch((e) => setErr(e.message)); }, [p._id]);
  return (<Modal wide title={`Enquiries — ${p.project_name}`} onClose={onClose}>{err && <ErrBox>{err}</ErrBox>}{!d && !err && <p className="text-center text-gray-500">Loading…</p>}
    {d && (d.items.length === 0 ? <p className="text-sm text-gray-500">No enquiries recorded for this project.</p> : <><p className="mb-2 text-xs text-gray-500">{d.total} enquiry(ies){d.total > d.items.length ? `, showing the latest ${d.items.length}` : ""}</p><ul className="pl-0 m-0 list-none">{d.items.map((e) => <li key={e._id} className="py-2 text-sm border-b border-gray-100"><b>{e.name}</b> · {e.contact_number} · <span className="text-gray-500">{fmt(e.created_at)}</span><div className="text-gray-600">{e.message}</div></li>)}</ul></>)}</Modal>);
};
const ActivityModal = ({ p, onClose }) => {
  const [items, setItems] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { api("activity", { project_id: p._id, limit: 50 }).then((r) => setItems(r.items)).catch((e) => setErr(e.message)); }, [p._id]);
  return (<Modal wide title={`Activity — ${p.project_name}`} onClose={onClose}>{err && <ErrBox>{err}</ErrBox>}{!items && !err && <p className="text-center text-gray-500">Loading…</p>}
    {items && (items.length === 0 ? <p className="text-sm text-gray-500">No administrative actions recorded yet.</p> : <ul className="pl-0 m-0 list-none">{items.map((h, i) => <li key={i} className="py-2 text-sm border-b border-gray-100"><b className="capitalize">{h.action.replace("_", " ")}</b> · {h.actor || "system"} · {fmt(h.created_at)}{!h.ok && <Chip tone="red">failed</Chip>}{h.reason && <div className="text-xs text-gray-500">{h.reason}</div>}</li>)}</ul>)}</Modal>);
};
const AnalyticsModal = ({ onClose }) => {
  const [a, setA] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { api("analytics").then((r) => setA(r.analytics)).catch((e) => setErr(e.message)); }, []);
  const Card = ({ t, children }) => <div className="p-4 border border-gray-100 rounded-xl"><h4 className="m-0 mb-2 text-sm font-bold text-gray-700">{t}</h4>{children}</div>;
  return (<Modal wide title="Project Analytics" onClose={onClose}>{err && <ErrBox>{err}</ErrBox>}{!a && !err && <p className="text-center text-gray-500">Loading…</p>}
    {a && (<div className="grid grid-cols-1 gap-3 md:grid-cols-2">
      <Card t="Total project views"><div className="text-3xl font-bold text-purple-700">{a.total_views === null ? "Not available" : a.total_views}</div></Card>
      <Card t="Total enquiries"><div className="text-3xl font-bold text-blue-700">{a.total_enquiries}</div></Card>
      <Card t="Most viewed projects"><Bars items={a.most_viewed} /></Card><Card t="Most enquired projects"><Bars items={a.most_enquired} /></Card>
      <Card t="Projects by city"><Bars items={a.by_city} /></Card><Card t="Projects by builder"><Bars items={a.by_builder} /></Card>
      <Card t="By construction status"><Bars items={a.by_construction_status} /></Card><Card t="Monthly project submissions"><Bars items={a.monthly_submissions} /></Card>
      <Card t="Monthly views"><Bars items={a.monthly_views} /></Card><Card t="Enquiry trend"><Bars items={a.enquiry_trend} /></Card>
      <p className="m-0 text-xs text-gray-400 md:col-span-2">{a.note}</p></div>)}</Modal>);
};
const SettingsModal = ({ cfg, viewer, onClose, onSaved }) => {
  const { busy, err, fieldErr, run } = useCall(); const [s, setS] = useState(cfg || {}); const canEdit = !!viewer?.can_edit;
  const Check = ({ k, label }) => <label className="flex items-center gap-2 mb-2 text-sm text-gray-700"><input type="checkbox" checked={!!s[k]} disabled={!canEdit} onChange={(e) => setS({ ...s, [k]: e.target.checked })} />{label}</label>;
  const Num = ({ k, label }) => <Field label={label} error={fieldErr[k]}><input className={inputCls} disabled={!canEdit} inputMode="numeric" value={s[k] ?? ""} onChange={(e) => /^\d{0,4}$/.test(e.target.value) && setS({ ...s, [k]: e.target.value })} /></Field>;
  if (!cfg) return <Modal title="Project Settings" onClose={onClose}><p className="text-gray-500">Loading…</p></Modal>;
  return (<Modal title="Project Settings" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{canEdit && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), (d) => onSaved(d.settings))}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
    {!canEdit && <p className="px-3 py-2 mb-3 text-xs text-orange-700 rounded-lg bg-orange-50">You are signed in as <b>{viewer?.username}</b>. Only a superuser account can change these settings.</p>}
    <Check k="require_approval" label="Require admin approval for new projects submitted by builders" /><Check k="auto_publish_on_approval" label="Publish automatically when a project is approved" />
    <Check k="require_reject_reason" label="Rejection reason is mandatory" /><Check k="require_delete_reason" label="Delete reason is mandatory" />
    <p className="mt-3 mb-1 text-sm font-semibold text-gray-700">E-mail the builder when a project is…</p><Check k="notify_on_approve" label="Approved" /><Check k="notify_on_reject" label="Rejected" />
    <div className="grid grid-cols-2 gap-x-3 mt-3">
      <Field label="Default listing view"><select className={inputCls} disabled={!canEdit} value={s.default_view} onChange={(e) => setS({ ...s, default_view: e.target.value })}><option value="grid">Grid</option><option value="table">Table</option></select></Field>
      <Field label="Default page size" error={fieldErr.default_page_size}><select className={inputCls} disabled={!canEdit} value={s.default_page_size} onChange={(e) => setS({ ...s, default_page_size: Number(e.target.value) })}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select></Field>
      <Field label="Default sorting"><select className={inputCls} disabled={!canEdit} value={s.default_sort} onChange={(e) => setS({ ...s, default_sort: e.target.value })}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
      <Num k="featured_default_days" label="Featured duration (days)" /><Num k="max_images_per_project" label="Max images per project" /><Num k="max_image_size_mb" label="Max image size (MB)" /></div>
    <p className="mt-1 text-xs text-gray-500">Audit logging cannot be switched off. Upload limits are stored here for the upload forms; they are not yet enforced by the upload endpoints.</p><ErrBox>{err}</ErrBox></Modal>);
};

export default Projects;
