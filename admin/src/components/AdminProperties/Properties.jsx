import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faHome, faCheckCircle, faHourglassHalf, faShieldAlt, faTimesCircle, faStar, faHandshake, faKey, faBan, faTrashAlt, faEllipsisV, faEye, faEdit, faCheck,
  faGlobe, faEyeSlash, faUndo, faSearch, faSlidersH, faThLarge, faList, faSyncAlt, faFileCsv, faCog, faPlus, faHistory, faTimes, faMapMarkerAlt, faSmile,
  faExternalLinkAlt, faLock, faUnlock, faEnvelope, faBed,
} from "@fortawesome/free-solid-svg-icons";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";

import { useListingActions } from "./listingAccess";

const BASE = process.env.REACT_APP_API_BASE_URL;
const CUSTOMER_SITE = `${window.location.protocol}//${window.location.hostname}:4000`;
const SORTS = [["created_desc", "Newest first"], ["created_asc", "Oldest first"], ["price_asc", "Price: low to high"], ["price_desc", "Price: high to low"], ["name_asc", "Name A-Z"], ["name_desc", "Name Z-A"], ["views_desc", "Most viewed"]];
const EMPTY = { category: "", building_type: "", property_type: "", configuration: "", city: "", locality: "", min_price: "", max_price: "", furnished_type: "", property_status: "", verification_status: "", featured: "", owner: "", owner_type: "", date_from: "", date_to: "" };
const BHKS = ["Studio/Single Room", "1 RK", "1 BHK", "1.5 BHK", "2 BHK", "2.5 BHK", "3 BHK", "3.5 BHK", "4 BHK", "5 BHK", "6 BHK", "6+ BHK"];
const PLACEHOLDER = "data:image/svg+xml;utf8," + encodeURIComponent("<svg xmlns='http://www.w3.org/2000/svg' width='600' height='360'><defs><linearGradient id='g' x1='0' x2='1' y1='0' y2='1'><stop offset='0' stop-color='#ede9fe'/><stop offset='1' stop-color='#dbeafe'/></linearGradient></defs><rect width='600' height='360' fill='url(#g)'/><g fill='#a78bfa'><path d='M300 100 190 190h30v80h160v-80h30z'/><rect x='282' y='220' width='36' height='50' fill='#fff'/></g></svg>");

const fmt = (v) => (v ? new Date(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");
const fmtDay = (v) => (v ? new Date(v).toLocaleDateString([], { dateStyle: "medium" }) : "—");
const inr = (n) => (n === null || n === undefined ? "" : n >= 1e7 ? `₹${(n / 1e7).toFixed(2).replace(/\.?0+$/, "")} Cr` : n >= 1e5 ? `₹${(n / 1e5).toFixed(2).replace(/\.?0+$/, "")} L` : `₹${Math.round(n).toLocaleString("en-IN")}`);
const priceText = (p) => (p.price === null || p.price === undefined ? "On request" : inr(p.price) + (p.is_rent ? " /mo" : ""));
const img = (u) => (u ? `${BASE}${u}` : PLACEHOLDER);
const cls = (...a) => a.filter(Boolean).join(" ");

async function api(path, body = {}) {
  const token = sessionStorage.getItem("token"); // the admin login stores its token here (LoginForm.jsx)
  if (!token) throw { message: "Your admin session has expired. Please log in again.", code: "session", http: 401 };
  let res;
  try {
    res = await fetch(`${BASE}/cust_api/admin_properties/${path}`, { method: "POST", headers: { Authorization: `Token ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(body) });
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

const TONES = { green: "bg-green-100 text-green-700", orange: "bg-orange-100 text-orange-700", red: "bg-red-100 text-red-700", gray: "bg-gray-200 text-gray-600", blue: "bg-blue-100 text-blue-700", purple: "bg-purple-100 text-purple-700", amber: "bg-amber-100 text-amber-700" };
const Chip = ({ tone = "gray", children }) => <span className={cls("inline-block px-2 py-0.5 text-xs font-semibold rounded-full whitespace-nowrap", TONES[tone])}>{children}</span>;
const approvalTone = { Approved: "green", "Pending Approval": "orange", Rejected: "red", Blocked: "red" };
const pubTone = { Published: "green", Unpublished: "gray", Draft: "amber", Blocked: "red" };
const statusTone = { Available: "green", Sold: "blue", Rented: "blue" };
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
    <div className="min-w-0"><div className="font-semibold text-gray-800 truncate">{p.property_name}</div><div className="text-sm text-gray-600 truncate">{p.owner_name || "Unknown owner"} · {p.city_name || "—"}</div></div></div>
);

// ------------------------------------------------------------------------------------------------ action menu
const ActionMenu = ({ p, onAct, onClose, anchor }) => {
  const { may } = useListingActions("properties");
  const ref = useRef(null);
  useEffect(() => {
    const h = (e) => ref.current && !ref.current.contains(e.target) && onClose();
    document.addEventListener("mousedown", h); window.addEventListener("scroll", onClose, true);
    return () => { document.removeEventListener("mousedown", h); window.removeEventListener("scroll", onClose, true); };
  }, [onClose]);
  const st = p.state; const gate = p.admin_approval;
  const items = [["view", faEye, "View Property"], ["preview", faExternalLinkAlt, "Preview Customer Page"]];
  if (st !== "deleted") {
    items.push(["edit", faEdit, "Edit Property (full form)"], ["quick", faEdit, "Update Property (quick)"]);
    if (["Pending", "Review", "Disapproved", "Unpublished"].includes(gate)) items.push(["approve", faCheck, "Approve Property"]);
    if (gate !== "Disapproved" && gate !== "Blocked") items.push(["reject", faTimesCircle, "Reject Property"]);
    items.push(p.verification_status === "Verified" ? ["unverify", faShieldAlt, "Remove Verification"] : ["verify", faShieldAlt, "Verify Property"]);
    items.push(p.featured ? ["unfeature", faStar, "Remove Featured Status"] : ["feature", faStar, "Mark as Featured"]);
    if (!p.is_rent && p.property_status !== "Sold") items.push(["sold", faHandshake, "Mark as Sold"]);
    if (p.is_rent && p.property_status !== "Rented") items.push(["rented", faKey, "Mark as Rented"]);
    if (p.property_status !== "Available") items.push(["available", faHome, "Mark as Available"]);
    items.push(gate === "Blocked" ? ["unblock", faUnlock, "Unblock Property"] : ["block", faLock, "Block Property"]);
    if (gate === "Unpublished") items.push(["publish", faGlobe, "Publish Property"]);
    if (["Approved", "Pending"].includes(gate)) items.push(["unpublish", faEyeSlash, "Unpublish Property"]);
  }
  items.push(["enquiries", faEnvelope, "View Enquiries"], ["activity", faHistory, "View Activity History"]);
  items.push(st === "deleted" ? ["restore", faUndo, "Restore Property"] : ["delete", faTrashAlt, "Delete Property", true]);
  const h = items.length * 38 + 12;
  const top = anchor.bottom + 4 + h > window.innerHeight ? Math.max(8, anchor.top - h - 4) : anchor.bottom + 4;
  return (
    <div ref={ref} role="menu" aria-label="Property actions" style={{ position: "fixed", top, left: Math.max(8, anchor.right - 250), width: 250, maxHeight: "80vh", overflowY: "auto" }} className="z-[1040] py-1 bg-white border border-gray-200 rounded-lg shadow-xl">
      {items.filter(([k]) => may(k)).map(([k, icon, label, danger]) => (
        <button key={k} role="menuitem" type="button" onClick={() => { onClose(); onAct(k, p); }} className={cls("flex items-center w-full gap-3 px-4 py-2 text-sm text-left hover:bg-purple-50", danger ? "text-red-600" : "text-gray-700")}>
          <FontAwesomeIcon icon={icon} className="w-4" />{label}</button>
      ))}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ page
const Properties = () => {
  const access = useListingActions("properties");
  const navigate = useNavigate();
  const location = useLocation();
  const [stats, setStats] = useState(null);
  const [statsError, setStatsError] = useState("");
  const [data, setData] = useState({ properties: [], total: 0, page: 1, pages: 1, page_size: 10, database_empty: false });
  const [cfg, setCfg] = useState(null);
  const [viewer, setViewer] = useState(null);
  const VALID_SCOPES = ["all", "active", "pending", "verified", "rejected", "unpublished", "featured", "blocked", "deleted", "sold", "rented"];
  const [scope, setScope] = useState(() => { const s = new URLSearchParams(window.location.search).get("scope"); return VALID_SCOPES.includes(s) ? s : "all"; });
  const [search, setSearch] = useState(""); const [debounced, setDebounced] = useState("");
  const [filters, setFilters] = useState(EMPTY); const [applied, setApplied] = useState(EMPTY);
  const [showFilters, setShowFilters] = useState(false);
  const [sort, setSort] = useState(""); const [pageSize, setPageSize] = useState(0); const [page, setPage] = useState(1);
  const [view, setView] = useState(localStorage.getItem("admin_properties_view") || "");
  const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const [errorCode, setErrorCode] = useState("");
  const [menu, setMenu] = useState(null); const [modal, setModal] = useState(null);
  const [selected, setSelected] = useState({});
  const seq = useRef(0);

  useEffect(() => { const t = setTimeout(() => setDebounced(search), 350); return () => clearTimeout(t); }, [search]);
  const loadStats = useCallback(() => api("stats").then((d) => { setStats(d.stats); setStatsError(""); }).catch((e) => setStatsError(e.message)), []);
  const loadSettings = useCallback(() => api("settings").then((d) => { setCfg(d.settings); setViewer({ ...d.viewer, can_edit: !!d.can_edit }); }).catch(() => {}), []);
  useEffect(() => { loadStats(); loadSettings(); }, [loadStats, loadSettings]);
  const effView = view || cfg?.default_view || "table";
  const setViewPref = (v) => { setView(v); localStorage.setItem("admin_properties_view", v); };

  const body = useMemo(() => {
    const b = { scope, search: debounced, sort: sort || undefined, page, page_size: pageSize || undefined, ...applied };
    Object.keys(b).forEach((k) => (b[k] === "" || b[k] === undefined) && delete b[k]);
    return b;
  }, [scope, debounced, sort, page, pageSize, applied]);

  const load = useCallback(async () => {
    const my = ++seq.current;
    setLoading(true); setError(""); setErrorCode("");
    try { const d = await api("list", body); if (my === seq.current) setData(d); }
    catch (e) { if (my === seq.current) { setError(e.message || "Could not load properties."); setErrorCode(e.code || ""); } }
    finally { if (my === seq.current) setLoading(false); }
  }, [body]);
  useEffect(() => { load(); }, [load]);

  const refresh = () => { load(); loadStats(); loadSettings(); };
  const relogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };
  const act = (kind, property) => {
    if (kind === "edit") return navigate(`/update-property/${property._id}`);
    if (kind === "preview") return window.open(`${CUSTOMER_SITE}/propertydetails/${property._id}`, "_blank", "noopener");
    setModal({ kind, property });
  };
  const closeModal = () => setModal(null);
  // sidebar links: /properties?scope=pending, ?settings=1 ...
  useEffect(() => {
    const q = new URLSearchParams(location.search);
    const s = q.get("scope");
    setScope(VALID_SCOPES.includes(s) ? s : "all"); setPage(1);
    if (q.get("settings") === "1") setModal({ kind: "settings" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search]);
  const done = (msg) => { toast.success(msg); closeModal(); setSelected({}); refresh(); };
  const pickScope = (s) => { setSelected({}); navigate(s === "all" ? "/properties" : `/properties?scope=${s}`, { replace: true }); };
  const applyFilters = () => { setApplied(filters); setPage(1); };
  const clearAll = () => { setFilters(EMPTY); setApplied(EMPTY); setSearch(""); if (access.seesAll) setScope("all"); setSort(""); setPage(1); setSelected({}); };
  const activeFilters = Object.values(applied).filter(Boolean).length + (scope !== "all" ? 1 : 0) + (debounced ? 1 : 0);
  const selIds = Object.keys(selected).filter((k) => selected[k]);
  const pageAll = data.properties.length > 0 && data.properties.every((p) => selected[p._id]);

  const csv = (rows) => {
    const head = ["Property ID", "Name", "Category", "Type", "Configuration", "Owner", "Owner Email", "Owner Mobile", "City", "Locality", "Price", "Area", "Verification", "Status", "Approval", "Publication", "Featured", "Posted", "Updated"];
    const safe = (v) => { let s = String(v ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return `"${s.replace(/"/g, '""')}"`; };
    const lines = [head.map(safe).join(","), ...rows.map((p) => [p._id, p.property_name, p.category, p.property_type, p.configuration, p.owner_name, p.owner_email, p.owner_mobile, p.city_name, p.address_area, p.price ?? "", `${p.area} ${p.area_unit}`.trim(), p.verification_status, p.property_status, p.approval_status, p.publication_status, p.featured ? "Yes" : "No", p.created_at, p.updated_at].map(safe).join(","))];
    const url = URL.createObjectURL(new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a"); a.href = url; a.download = `properties-${new Date().toISOString().slice(0, 10)}.csv`; a.click(); URL.revokeObjectURL(url);
    toast.success(`Exported ${rows.length} propert${rows.length === 1 ? "y" : "ies"}.`);
  };
  const exportAll = async () => { try { const d = await api("list", { ...body, export: true, page: 1 }); csv(d.properties); } catch (e) { toast.error(e.message); } };
  const exportSelected = () => csv(data.properties.filter((p) => selected[p._id]));

  const cards = [
    ["Total Properties", stats?.total, faHome, "bg-purple-100 text-purple-600", "all"], ["Active", stats?.active, faCheckCircle, "bg-green-100 text-green-600", "active"],
    ["Pending Approval", stats?.pending, faHourglassHalf, "bg-orange-100 text-orange-600", "pending"], ["Verified", stats?.verified, faShieldAlt, "bg-blue-100 text-blue-600", "verified"],
    ["Rejected", stats?.rejected, faTimesCircle, "bg-red-100 text-red-600", "rejected"], ["Featured", stats?.featured, faStar, "bg-indigo-100 text-indigo-600", "featured"],
    ["Sold", stats?.sold, faHandshake, "bg-teal-100 text-teal-600", "sold"], ["Rented", stats?.rented, faKey, "bg-cyan-100 text-cyan-600", "rented"],
    ["Blocked", stats?.blocked, faBan, "bg-rose-100 text-rose-600", "blocked"], ["Deleted", stats?.deleted, faTrashAlt, "bg-gray-200 text-gray-600", "deleted"],
  ];
  const tabs = [["all", "All"], ["active", "Active"], ["pending", "Pending"], ["verified", "Verified"], ["rejected", "Rejected"], ["unpublished", "Unpublished"], ["featured", "Featured"], ["blocked", "Blocked"], ["deleted", "Deleted"]];
  const startIdx = (data.page - 1) * data.page_size;
  const openMenu = (e, p) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ p, anchor: { top: r.top, bottom: r.bottom, right: r.right } }); };

  const Empty = () => {
    if (loading) return null;
    if (error) return (<div className="px-4 py-12 text-center text-red-600">{error}{" "}{errorCode === "session" ? <Btn className="ml-2" onClick={relogin}>Log in again</Btn> : <Btn tone="light" className="ml-2" onClick={refresh}>Retry</Btn>}</div>);
    if (data.properties.length) return null;
    if (data.database_empty) return (<div className="px-4 py-14 text-center"><FontAwesomeIcon icon={faHome} className="mb-3 text-5xl text-purple-300" /><h4 className="m-0 mb-1 text-lg font-bold text-gray-800">No properties yet</h4><p className="mb-4 text-sm text-gray-500">Properties posted by owners, builders and customers, or added here, will appear in this dashboard.</p><Link to="/add-property" className="inline-block px-4 py-2 text-sm font-semibold text-white no-underline bg-purple-600 rounded-lg hover:bg-purple-700"><FontAwesomeIcon icon={faPlus} className="mr-2" />Add Property</Link></div>);
    return (<div className="px-4 py-12 text-center text-gray-500">No properties match the current filters. <button type="button" className="ml-2 text-purple-600 underline" onClick={clearAll}>Clear all filters</button></div>);
  };
  const Skeleton = () => (effView === "table"
    ? <div className="p-4">{[...Array(5)].map((_, i) => <div key={i} className="h-10 mb-2 bg-gray-100 rounded animate-pulse" />)}</div>
    : <div className="grid grid-cols-1 gap-4 p-4 md:grid-cols-2 xl:grid-cols-3">{[...Array(6)].map((_, i) => <div key={i} className="overflow-hidden border border-gray-100 rounded-xl"><div className="h-40 bg-gray-100 animate-pulse" /><div className="p-3"><div className="w-2/3 h-4 mb-2 bg-gray-100 rounded animate-pulse" /><div className="w-1/2 h-3 bg-gray-100 rounded animate-pulse" /></div></div>)}</div>);
  const StatusChips = ({ p }) => (p.state === "deleted" ? <Chip tone="gray">Deleted</Chip> : <><Chip tone={approvalTone[p.approval_status]}>{p.approval_status}</Chip> <Chip tone={pubTone[p.publication_status]}>{p.publication_status}</Chip></>);

  return (
    <div className="w-full max-w-full min-w-0" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(14px, 2vw, 24px) 24px" }}>
      <ToastContainer position="top-right" autoClose={4000} />
      <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
        <div><h2 className="m-0 text-2xl font-bold text-gray-800">Property Management</h2><p className="m-0 mt-1 text-sm text-gray-500">Manage, review and monitor all registered properties on ApnaGhar.</p></div>
        <div className="flex flex-wrap gap-2">
          <Btn tone="light" onClick={refresh}><FontAwesomeIcon icon={faSyncAlt} className="mr-2" />Refresh</Btn>
          <Btn tone="light" onClick={() => setModal({ kind: "activity", property: null })}><FontAwesomeIcon icon={faHistory} className="mr-2" />Activity History</Btn>
          {access.canExport && <Btn tone="light" onClick={exportAll}><FontAwesomeIcon icon={faFileCsv} className="mr-2" />Export Properties</Btn>}
          {access.amenities && <Link to="/amenities" className="px-4 py-2 text-sm font-semibold text-gray-700 no-underline bg-gray-100 border border-gray-200 rounded-lg hover:bg-gray-200"><FontAwesomeIcon icon={faSmile} className="mr-2" />Amenities</Link>}
          {access.isSuper && <Btn tone="light" onClick={() => setModal({ kind: "settings" })}><FontAwesomeIcon icon={faCog} className="mr-2" />Property Settings</Btn>}
          {access.canCreate && <Link to="/add-property" className="px-4 py-2 text-sm font-semibold text-white no-underline bg-purple-600 rounded-lg shadow-sm hover:bg-purple-700"><FontAwesomeIcon icon={faPlus} className="mr-2" />Add Property</Link>}
        </div>
      </div>

      {statsError && !error && <ErrBox>Statistics could not be loaded: {statsError} <button type="button" className="ml-2 underline" onClick={loadStats}>Retry</button></ErrBox>}
      <div className="grid grid-cols-2 gap-3 mb-5 md:grid-cols-5">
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
          <div className="relative flex-1 min-w-[220px]"><FontAwesomeIcon icon={faSearch} className="absolute text-gray-400 left-3 top-3" /><input style={{ paddingLeft: 38 }} className={inputCls} placeholder="Search name, ID, owner, e-mail, mobile, city or locality" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} aria-label="Search properties" /></div>
          <select style={{ width: "auto" }} className={inputCls} value={sort || cfg?.default_sort || "created_desc"} onChange={(e) => { setSort(e.target.value); setPage(1); }} aria-label="Sort">{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <Btn tone={showFilters ? "purple" : "light"} onClick={() => setShowFilters((s) => !s)}><FontAwesomeIcon icon={faSlidersH} className="mr-2" />Filters{activeFilters ? ` (${activeFilters})` : ""}</Btn>
          {activeFilters > 0 && <Btn tone="light" onClick={clearAll}>Clear Filters</Btn>}
          <div className="flex overflow-hidden border border-gray-200 rounded-lg" role="group" aria-label="View mode">
            <button type="button" onClick={() => setViewPref("grid")} aria-pressed={effView === "grid"} className={cls("px-3 py-2 text-sm", effView === "grid" ? "bg-purple-600 text-white" : "bg-white text-gray-600")}><FontAwesomeIcon icon={faThLarge} /> Grid</button>
            <button type="button" onClick={() => setViewPref("table")} aria-pressed={effView === "table"} className={cls("px-3 py-2 text-sm", effView === "table" ? "bg-purple-600 text-white" : "bg-white text-gray-600")}><FontAwesomeIcon icon={faList} /> Table</button>
          </div>
        </div>
        {showFilters && (
          <div className="pt-4 mt-4 border-t border-gray-100">
            <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2 lg:grid-cols-4">
              <Field label="Listing"><select className={inputCls} value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })}><option value="">Any</option><option value="buy">Buy / Sale</option><option value="rent">Rent</option><option value="pg">PG</option><option value="commercial">Commercial</option><option value="residential">Residential</option><option value="plots">Plots / Land</option></select></Field>
              <Field label="Property type"><input className={inputCls} placeholder="e.g. Apartment" value={filters.property_type} onChange={(e) => setFilters({ ...filters, property_type: e.target.value })} /></Field>
              <Field label="BHK configuration"><select className={inputCls} value={filters.configuration} onChange={(e) => setFilters({ ...filters, configuration: e.target.value })}><option value="">Any</option>{BHKS.map((b) => <option key={b}>{b}</option>)}</select></Field>
              <Field label="Furnishing"><select className={inputCls} value={filters.furnished_type} onChange={(e) => setFilters({ ...filters, furnished_type: e.target.value })}><option value="">Any</option><option>Furnished</option><option>Semi-Furnished</option><option>Unfurnished</option></select></Field>
              <Field label="City"><input className={inputCls} value={filters.city} onChange={(e) => setFilters({ ...filters, city: e.target.value })} /></Field>
              <Field label="Locality"><input className={inputCls} value={filters.locality} onChange={(e) => setFilters({ ...filters, locality: e.target.value })} /></Field>
              <Field label="Minimum price / rent (₹)"><input className={inputCls} inputMode="numeric" value={filters.min_price} onChange={(e) => /^\d*$/.test(e.target.value) && setFilters({ ...filters, min_price: e.target.value })} /></Field>
              <Field label="Maximum price / rent (₹)"><input className={inputCls} inputMode="numeric" value={filters.max_price} onChange={(e) => /^\d*$/.test(e.target.value) && setFilters({ ...filters, max_price: e.target.value })} /></Field>
              <Field label="Property status"><select className={inputCls} value={filters.property_status} onChange={(e) => setFilters({ ...filters, property_status: e.target.value })}><option value="">Any</option><option>Available</option><option>Sold</option><option>Rented</option></select></Field>
              <Field label="Verification"><select className={inputCls} value={filters.verification_status} onChange={(e) => setFilters({ ...filters, verification_status: e.target.value })}><option value="">Any</option><option>Verified</option><option>Unverified</option></select></Field>
              <Field label="Featured"><select className={inputCls} value={filters.featured} onChange={(e) => setFilters({ ...filters, featured: e.target.value })}><option value="">Any</option><option value="true">Featured</option><option value="false">Not featured</option></select></Field>
              <Field label="Owner / builder name"><input className={inputCls} value={filters.owner} onChange={(e) => setFilters({ ...filters, owner: e.target.value })} /></Field>
              <Field label="Posted by"><select className={inputCls} value={filters.owner_type} onChange={(e) => setFilters({ ...filters, owner_type: e.target.value })}><option value="">Anyone</option><option>Owner</option><option>Builder</option><option>Agent</option><option>Cp</option></select></Field>
              <Field label="Registered from"><input type="date" className={inputCls} value={filters.date_from} onChange={(e) => setFilters({ ...filters, date_from: e.target.value })} /></Field>
              <Field label="Registered to"><input type="date" className={inputCls} value={filters.date_to} onChange={(e) => setFilters({ ...filters, date_to: e.target.value })} /></Field>
            </div>
            <div className="flex gap-2"><Btn onClick={applyFilters}>Apply Filters</Btn><Btn tone="light" onClick={clearAll}>Clear All</Btn></div>
          </div>
        )}
      </div>

      {selIds.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 px-4 py-3 mb-3 bg-purple-50 border border-purple-200 rounded-xl" role="region" aria-label="Bulk actions">
          <b className="mr-2 text-purple-800">{selIds.length} selected</b>
          {[["approve", "Approve Selected", "green"], ["reject", "Reject Selected", "light"], ["publish", "Publish Selected", "light"], ["unpublish", "Unpublish Selected", "light"], ["block", "Block Selected", "light"]].filter(([k]) => access.may(k)).map(([k, l, t]) => <Btn key={k} tone={t} onClick={() => setModal({ kind: "bulk", action: k, ids: selIds })}>{l}</Btn>)}
          {access.canExport && <Btn tone="light" onClick={exportSelected}>Export Selected</Btn>}{access.may("delete") && <Btn tone="red" onClick={() => setModal({ kind: "bulk", action: "delete", ids: selIds })}>Delete Selected</Btn>}
          <button type="button" className="ml-auto text-sm text-purple-700 underline" onClick={() => setSelected({})}>Clear selection</button>
        </div>)}

      <div className="overflow-hidden bg-white border border-gray-100 shadow-sm rounded-xl">
        {loading && <Skeleton />}
        {!loading && !error && data.properties.length > 0 && effView === "grid" && (
          <div className="grid grid-cols-1 gap-4 p-4 md:grid-cols-2 xl:grid-cols-3">
            {data.properties.map((p) => (
              <div key={p._id} className={cls("flex flex-col overflow-hidden transition bg-white border shadow-sm rounded-xl hover:shadow-lg hover:-translate-y-0.5", selected[p._id] ? "border-purple-500 ring-2 ring-purple-200" : "border-gray-100")}>
                <div className="relative"><img src={img(p.cover_image)} alt={p.property_name} className="object-cover w-full h-44" loading="lazy" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} />
                  <label className="absolute px-2 py-1 bg-white rounded-lg shadow bottom-2 left-2"><input type="checkbox" aria-label={`Select ${p.property_name}`} checked={!!selected[p._id]} onChange={(e) => setSelected({ ...selected, [p._id]: e.target.checked })} /></label>
                  <div className="absolute flex flex-wrap gap-1 top-2 left-2"><StatusChips p={p} />{p.featured && <Chip tone="purple">★ Featured</Chip>}</div>
                  <button type="button" aria-label={`Actions for ${p.property_name}`} aria-haspopup="menu" onClick={(e) => openMenu(e, p)} className="absolute px-2.5 py-1.5 text-gray-700 bg-white rounded-lg shadow top-2 right-2 hover:bg-purple-50"><FontAwesomeIcon icon={faEllipsisV} /></button></div>
                <div className="flex flex-col flex-1 p-4">
                  <h4 className="m-0 text-base font-bold text-gray-800 truncate" title={p.property_name}>{p.property_name}</h4>
                  <div className="text-xs text-gray-500 truncate">{[p.category, p.property_type, p.configuration].filter(Boolean).join(" · ")}</div>
                  <div className="mt-1 text-sm text-gray-600"><FontAwesomeIcon icon={faMapMarkerAlt} className="mr-1 text-purple-400" />{[p.address_area, p.city_name].filter(Boolean).join(", ") || "Location not set"}</div>
                  <div className="mt-2 text-lg font-bold text-purple-700">{priceText(p)}</div>
                  <dl className="grid grid-cols-2 gap-x-3 gap-y-1 mt-2 text-xs text-gray-600">
                    <div><dt className="text-gray-400">Owner</dt><dd className="m-0 font-medium truncate">{p.owner_name || "—"}</dd></div><div><dt className="text-gray-400">Area</dt><dd className="m-0 font-medium">{p.area ? `${p.area} ${p.area_unit}` : "—"}</dd></div>
                    <div><dt className="text-gray-400">Status</dt><dd className="m-0"><Chip tone={statusTone[p.property_status] || "gray"}>{p.property_status}</Chip></dd></div><div><dt className="text-gray-400">Verification</dt><dd className="m-0"><Chip tone={p.verification_status === "Verified" ? "green" : "orange"}>{p.verification_status}</Chip></dd></div>
                  </dl>
                  {p.state === "rejected" && p.rejection_reason && <div className="px-2 py-1 mt-2 text-xs text-red-700 rounded bg-red-50">Rejected: {p.rejection_reason}</div>}
                  <div className="flex gap-4 pt-3 mt-auto text-xs text-gray-500"><span><FontAwesomeIcon icon={faEye} className="mr-1" />{p.views}</span><span><FontAwesomeIcon icon={faEnvelope} className="mr-1" />{p.enquiries}</span><span>{fmtDay(p.created_at)}</span>
                    <button type="button" className="ml-auto font-semibold text-purple-600 hover:underline" onClick={() => act("view", p)}>View</button></div>
                </div>
              </div>))}
          </div>)}
        {!loading && !error && data.properties.length > 0 && effView === "table" && (
          <div className="overflow-auto" style={{ maxHeight: "70vh" }}><table className="w-full text-sm text-left">
            <thead className="text-xs tracking-wide text-gray-600 uppercase bg-gray-50"><tr>
              <th className="px-3 py-3" style={{ position: "sticky", top: 0, background: "#f9fafb", zIndex: 2 }}><input type="checkbox" aria-label="Select all on this page" checked={pageAll} onChange={(e) => { const n = { ...selected }; data.properties.forEach((p) => { n[p._id] = e.target.checked; }); setSelected(n); }} /></th>
              {["Sr. No.", "Image", "Property", "Property ID", "Category", "Type", "Configuration", "Owner / Builder", "Contact", "City", "Location", "Price / Rent", "Area", "Verification", "Status", "Approval", "Featured", "Posted", "Updated", "Actions"].map((h) => <th key={h} className="px-3 py-3 whitespace-nowrap" style={{ position: "sticky", top: 0, background: "#f9fafb", zIndex: 2 }}>{h}</th>)}</tr></thead>
            <tbody>{data.properties.map((p, i) => (
              <tr key={p._id} className={cls("border-t border-gray-100 hover:bg-purple-50/40", selected[p._id] && "bg-purple-50/60")}>
                <td className="px-3 py-3"><input type="checkbox" aria-label={`Select ${p.property_name}`} checked={!!selected[p._id]} onChange={(e) => setSelected({ ...selected, [p._id]: e.target.checked })} /></td>
                <td className="px-3 py-3">{startIdx + i + 1}</td>
                <td className="px-3 py-3"><img src={img(p.cover_image)} alt="" className="object-cover w-14 h-10 rounded" loading="lazy" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} /></td>
                <td className="px-3 py-3 font-semibold text-gray-800 whitespace-nowrap">{p.property_name}</td>
                <td className="px-3 py-3"><span className="font-mono text-xs text-gray-500" title={p._id}>…{p._id.slice(-8)}</span></td>
                <td className="px-3 py-3 whitespace-nowrap">{p.category}</td><td className="px-3 py-3">{p.property_type || "—"}</td><td className="px-3 py-3 whitespace-nowrap">{p.configuration || "—"}</td>
                <td className="px-3 py-3 whitespace-nowrap">{p.owner_name || "—"}<div className="text-xs text-gray-400">{p.owner_type}</div></td>
                <td className="px-3 py-3 whitespace-nowrap">{p.owner_mobile ? `${p.owner_country_code} ${p.owner_mobile}` : "—"}<div className="text-xs text-gray-400">{p.owner_email}</div></td>
                <td className="px-3 py-3 whitespace-nowrap">{p.city_name || "—"}</td><td className="px-3 py-3">{p.address_area || "—"}</td>
                <td className="px-3 py-3 font-semibold text-purple-700 whitespace-nowrap">{priceText(p)}</td><td className="px-3 py-3 whitespace-nowrap">{p.area ? `${p.area} ${p.area_unit}` : "—"}</td>
                <td className="px-3 py-3"><Chip tone={p.verification_status === "Verified" ? "green" : "orange"}>{p.verification_status}</Chip></td>
                <td className="px-3 py-3"><Chip tone={statusTone[p.property_status] || "gray"}>{p.property_status}</Chip></td>
                <td className="px-3 py-3 whitespace-nowrap"><StatusChips p={p} /></td>
                <td className="px-3 py-3">{p.featured ? <Chip tone="purple">★ Yes</Chip> : <span className="text-gray-400">No</span>}</td>
                <td className="px-3 py-3 whitespace-nowrap">{fmtDay(p.created_at)}</td><td className="px-3 py-3 whitespace-nowrap">{fmtDay(p.updated_at)}</td>
                <td className="px-3 py-3"><button type="button" aria-label={`Actions for ${p.property_name}`} aria-haspopup="menu" onClick={(e) => openMenu(e, p)} className="px-2 py-1 text-gray-600 rounded hover:bg-gray-100"><FontAwesomeIcon icon={faEllipsisV} /></button></td>
              </tr>))}</tbody></table></div>)}
        <Empty />
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm text-gray-600 border-t border-gray-100">
          <div>{error ? "Properties could not be loaded" : loading ? "Loading…" : data.total ? `Showing ${startIdx + 1}–${Math.min(startIdx + data.page_size, data.total)} of ${data.total}` : "0 properties"}</div>
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1">Rows<select className="px-2 py-1 border border-gray-300 rounded" value={pageSize || data.page_size} onChange={(e) => { setPageSize(Number(e.target.value)); setPage(1); }}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select></label>
            <Btn tone="light" disabled={data.page <= 1} onClick={() => setPage(data.page - 1)}>Prev</Btn><span>Page {data.page} / {data.pages}</span><Btn tone="light" disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)}>Next</Btn>
          </div>
        </div>
      </div>

      {menu && <ActionMenu p={menu.p} anchor={menu.anchor} onAct={act} onClose={() => setMenu(null)} />}
      {modal?.kind === "view" && <DetailsModal id={modal.property._id} onClose={closeModal} onAct={act} />}
      {modal?.kind === "enquiries" && <EnquiriesModal p={modal.property} onClose={closeModal} />}
      {modal?.kind === "activity" && <ActivityModal p={modal.property} onClose={closeModal} />}
      {modal?.kind === "quick" && <QuickModal p={modal.property} onClose={closeModal} onDone={done} />}
      {modal?.kind === "settings" && <SettingsModal cfg={cfg} viewer={viewer} onClose={closeModal} onSaved={(s) => { setCfg(s); toast.success("Settings saved."); closeModal(); refresh(); }} />}
      {modal?.kind === "bulk" && <BulkModal action={modal.action} ids={modal.ids} cfg={cfg} onClose={closeModal} onDone={done} />}
      {modal?.kind === "feature" && <FeatureModal p={modal.property} cfg={cfg} onClose={closeModal} onDone={done} />}
      {["reject", "block", "delete"].includes(modal?.kind) && <ReasonModal p={modal.property} kind={modal.kind} cfg={cfg} onClose={closeModal} onDone={done} />}
      {["approve", "publish", "unpublish", "verify", "unverify", "unfeature", "sold", "rented", "available", "unblock", "restore"].includes(modal?.kind) && <ConfirmModal p={modal.property} kind={modal.kind} cfg={cfg} onClose={closeModal} onDone={done} />}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ dialogs
const CONFIRM = {
  approve: ["Approve Property", "Approve", "green", (c) => (c && !c.auto_publish_on_approval ? "The property is approved but stays hidden until you publish it." : "The property is approved and published, so it is listed on the customer website.")],
  publish: ["Publish Property", "Publish", "green", () => "The property becomes visible on the customer website."],
  unpublish: ["Unpublish Property", "Unpublish", "red", () => "The property is hidden from every public listing, search and detail page until you publish it again."],
  verify: ["Verify Property", "Mark Verified", "green", () => "Marks the property as verified by the admin team. This is an internal review flag, not a legal or ownership check."],
  unverify: ["Remove Verification", "Remove", "purple", () => "The property is shown as Unverified again."],
  unfeature: ["Remove Featured Status", "Remove Featured", "purple", () => "The property stops appearing in featured positions."],
  sold: ["Mark as Sold", "Mark Sold", "purple", () => "The property is marked as sold and leaves the public listings."],
  rented: ["Mark as Rented", "Mark Rented", "purple", () => "The property is marked as rented and leaves the public listings."],
  available: ["Mark as Available", "Mark Available", "green", () => "The property becomes available again and is listed if it is approved."],
  unblock: ["Unblock Property", "Unblock", "green", () => "The property returns to the status it had before it was blocked."],
  restore: ["Restore Property", "Restore", "green", () => "The property is restored as Unpublished. It is not listed until you publish it."],
};
const ConfirmModal = ({ p, kind, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall(); const [t, a, tone, text] = CONFIRM[kind];
  return (<Modal title={t} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={() => run(() => api(kind, { property_id: p._id }), (d) => onDone(d.message))}>{busy ? "Please wait…" : a}</Btn></>}><Who p={p} /><p className="mb-3 text-sm text-gray-600">{text(cfg)}</p><ErrBox>{err}</ErrBox></Modal>);
};
const REASON = {
  reject: ["Reject Property", "Confirm Reject", "red", "require_reject_reason", "Rejection reason", "The owner can see this reason. The property is hidden from the customer website."],
  block: ["Block Property", "Confirm Block", "red", "require_block_reason", "Block reason", "The property is hidden everywhere on the customer website. Its data and enquiries are kept."],
  delete: ["Delete Property", "Confirm Delete", "red", "require_delete_reason", "Delete reason", "Soft delete: the property disappears from every public page while its photos, enquiries and history are kept. It can be restored from the Deleted tab."],
};
const ReasonModal = ({ p, kind, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall(); const [reason, setReason] = useState(""); const [local, setLocal] = useState(""); const [count, setCount] = useState(null);
  const [title, action, tone, key, label, text] = REASON[kind]; const need = cfg ? cfg[key] : true;
  useEffect(() => { if (kind === "delete") api("enquiries", { property_id: p._id }).then((d) => setCount(d.total)).catch(() => {}); }, [kind, p._id]);
  const submit = () => { if (need && reason.trim().length < 3) return setLocal(`${label} is required (at least 3 characters).`); setLocal(""); run(() => api(kind, { property_id: p._id, reason: reason.trim() }), (d) => onDone(d.message)); };
  return (<Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={submit}>{busy ? "Please wait…" : action}</Btn></>}><Who p={p} />
    {kind === "delete" && <dl className="grid grid-cols-2 gap-2 mb-3 text-sm"><div><dt className="text-gray-500">Owner</dt><dd className="m-0 font-medium">{p.owner_name || "—"}</dd></div><div><dt className="text-gray-500">Associated enquiries</dt><dd className="m-0 font-medium">{count === null ? "…" : count}</dd></div></dl>}
    <p className="mb-3 text-sm text-gray-600">{text}</p><Field label={label} required={need} error={local}><textarea className={inputCls} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field><ErrBox>{err}</ErrBox></Modal>);
};
const FeatureModal = ({ p, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall(); const [days, setDays] = useState(String(cfg?.featured_default_days || 30));
  return (<Modal title="Mark as Featured" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={() => run(() => api("feature", { property_id: p._id, days }), (d) => onDone(d.message))}>{busy ? "Please wait…" : "Mark as Featured"}</Btn></>}><Who p={p} />
    <p className="mb-3 text-sm text-gray-600">Featured properties are shown first on the customer website. This does not change any subscription or payment.</p>
    <Field label="Featured for (days) — enter 0 for no expiry"><input className={inputCls} inputMode="numeric" value={days} onChange={(e) => /^\d{0,4}$/.test(e.target.value) && setDays(e.target.value)} /></Field><ErrBox>{err}</ErrBox></Modal>);
};
const BulkModal = ({ action, ids, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall(); const [reason, setReason] = useState(""); const [local, setLocal] = useState(""); const [result, setResult] = useState(null);
  const needReason = ["reject", "block", "delete"].includes(action); const settingKey = { reject: "require_reject_reason", block: "require_block_reason", delete: "require_delete_reason" }[action];
  const need = needReason && (cfg ? cfg[settingKey] : true); const danger = ["delete", "block", "reject", "unpublish"].includes(action);
  const submit = () => { if (need && reason.trim().length < 3) return setLocal("A reason is required (at least 3 characters)."); setLocal(""); run(() => api("bulk", { action, ids, reason: reason.trim() }), setResult); };
  if (result) return (<Modal wide title="Bulk action result" onClose={() => onDone(result.message)} footer={<Btn onClick={() => onDone(result.message)}>Close</Btn>}>
    <div className={cls("px-3 py-2 mb-3 text-sm rounded-lg", result.all_ok ? "bg-green-50 text-green-700" : "bg-amber-50 text-amber-800")}>{result.message}</div>
    <ul className="pl-0 m-0 list-none">{result.results.map((r) => <li key={r._id} className="py-1.5 text-sm border-b border-gray-100"><Chip tone={r.ok ? "green" : "red"}>{r.ok ? "OK" : "Failed"}</Chip> <b>{r.name || r._id}</b> — <span className="text-gray-600">{r.message}</span></li>)}</ul></Modal>);
  return (<Modal title={`${action[0].toUpperCase() + action.slice(1)} ${ids.length} selected propert${ids.length === 1 ? "y" : "ies"}`} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={danger ? "red" : "green"} disabled={busy} onClick={submit}>{busy ? "Working…" : `Confirm ${action}`}</Btn></>}>
    <p className="mb-3 text-sm text-gray-600">{danger ? "This affects every selected property. " : ""}Each property is processed on its own; any that cannot be changed are listed afterwards with the reason.</p>
    {needReason && <Field label="Reason" required={need} error={local}><textarea className={inputCls} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>}<ErrBox>{err}</ErrBox></Modal>);
};
const QuickModal = ({ p, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall(); const [d, setD] = useState(null); const [v, setV] = useState({}); const [master, setMaster] = useState(null); const [sel, setSel] = useState([]);
  useEffect(() => {
    api("detail", { property_id: p._id }).then((r) => { const x = r.property; setD(x); setSel(x.amenity_ids || []); setV({ property_name: x.property_name, property_description: x.description, [x.is_rent ? "rent" : "property_price"]: x.price ?? "", custom_deposit_amount: x.deposit, carpet_area: x.carpet_area, area: x.built_up_area, furnished_type: x.furnished_type, bhk_type: x.configuration, address: x.address, city_name: x.city_name, address_area: x.address_area }); }).catch(() => {});
    api("amenities").then((r) => setMaster(r.groups)).catch(() => {});
  }, [p._id]);
  const set = (k) => (e) => setV((x) => ({ ...x, [k]: e.target.value }));
  const toggle = (id) => setSel((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const priceKey = d?.is_rent ? "rent" : "property_price";
  return (<Modal wide title="Update Property" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy || !d} onClick={() => run(() => api("update", { property_id: p._id, ...v, amenities: sel }), (r) => onDone(r.message))}>{busy ? "Saving…" : "Save Changes"}</Btn></>}>
    {!d ? <p className="text-center text-gray-500">Loading…</p> : (<><p className="mb-3 text-xs text-gray-500">Quick edit of common fields and amenities. Use <b>Edit Property</b> for the complete form (photos, videos and every property detail).</p>
      <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
        <Field label="Property name" error={fieldErr.property_name}><input className={inputCls} value={v.property_name || ""} onChange={set("property_name")} /></Field>
        <Field label={d.is_rent ? "Monthly rent (₹)" : "Price (₹)"} error={fieldErr[priceKey]}><input className={inputCls} inputMode="decimal" value={v[priceKey] ?? ""} onChange={set(priceKey)} /></Field>
        <Field label="Deposit" error={fieldErr.custom_deposit_amount}><input className={inputCls} value={v.custom_deposit_amount || ""} onChange={set("custom_deposit_amount")} /></Field>
        <Field label="Furnishing" error={fieldErr.furnished_type}><select className={inputCls} value={v.furnished_type || ""} onChange={set("furnished_type")}><option value="">Not set</option><option>Furnished</option><option>Semi-Furnished</option><option>Unfurnished</option></select></Field>
        <Field label="Carpet area" error={fieldErr.carpet_area}><input className={inputCls} inputMode="decimal" value={v.carpet_area || ""} onChange={set("carpet_area")} /></Field>
        <Field label="Built-up area" error={fieldErr.area}><input className={inputCls} inputMode="decimal" value={v.area || ""} onChange={set("area")} /></Field>
        <Field label="Configuration" error={fieldErr.bhk_type}><select className={inputCls} value={v.bhk_type || ""} onChange={set("bhk_type")}><option value="">Not set</option>{BHKS.map((b) => <option key={b}>{b}</option>)}</select></Field>
        <Field label="City" error={fieldErr.city_name}><input className={inputCls} value={v.city_name || ""} onChange={set("city_name")} /></Field>
        <Field label="Locality" error={fieldErr.address_area}><input className={inputCls} value={v.address_area || ""} onChange={set("address_area")} /></Field>
        <Field label="Address" error={fieldErr.address}><input className={inputCls} value={v.address || ""} onChange={set("address")} /></Field>
      </div>
      <Field label="Description" error={fieldErr.property_description}><textarea className={inputCls} rows={3} value={v.property_description || ""} onChange={set("property_description")} /></Field>
      <h4 className="mt-2 mb-2 text-sm font-bold text-gray-700">Amenities ({sel.length} selected) {fieldErr.amenities && <span className="text-red-600">— {fieldErr.amenities}</span>}</h4>
      {!master ? <p className="text-sm text-gray-500">Loading amenities…</p> : Object.entries(master).map(([cat, list]) => (
        <div key={cat} className="mb-3"><div className="mb-1 text-xs font-semibold tracking-wide text-gray-500 uppercase">{cat}</div><div className="flex flex-wrap gap-2">{list.map((a) => (
          <button type="button" key={a._id} onClick={() => toggle(a._id)} aria-pressed={sel.includes(a._id)} className={cls("inline-flex items-center gap-2 px-2.5 py-1 text-xs border rounded-full", sel.includes(a._id) ? "bg-purple-600 text-white border-purple-600" : "bg-white text-gray-700 border-gray-300 hover:bg-purple-50")}>{a.icon && <img src={`${BASE}${a.icon}`} alt="" className="w-4 h-4" />}{a.name}</button>))}</div></div>))}
    </>)}<ErrBox>{err}</ErrBox></Modal>);
};
const Row = ({ k, children }) => <div className="py-2 border-b border-gray-100"><dt className="text-xs text-gray-500">{k}</dt><dd className="m-0 text-sm font-medium text-gray-800 break-words">{children || "—"}</dd></div>;
const Section = ({ title, children }) => <><h4 className="mt-5 mb-1 text-sm font-bold tracking-wide text-purple-700 uppercase">{title}</h4><dl className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">{children}</dl></>;
const DetailsModal = ({ id, onClose, onAct }) => {
  const { may } = useListingActions("properties");
  const [d, setD] = useState(null); const [err, setErr] = useState(""); const [enq, setEnq] = useState(null);
  useEffect(() => { api("detail", { property_id: id }).then((r) => setD(r.property)).catch((e) => setErr(e.message)); api("enquiries", { property_id: id }).then(setEnq).catch(() => {}); }, [id]);
  const map = d && d.latitude && d.longitude ? `https://www.google.com/maps?q=${encodeURIComponent(d.latitude + "," + d.longitude)}` : "";
  return (
    <Modal side title="Property Details" onClose={onClose} footer={d ? <><Btn tone="light" onClick={() => { onClose(); onAct("preview", d); }}>Open Customer Page</Btn>{d.state !== "deleted" && may("edit") && <Btn onClick={() => { onClose(); onAct("edit", d); }}>Edit Property</Btn>}</> : null}>
      {err && <ErrBox>{err}</ErrBox>}{!d && !err && <p className="text-center text-gray-500">Loading…</p>}
      {d && (<>
        {d.images.length ? <div className="mb-3"><img src={img(d.images[0])} alt="" className="object-cover w-full rounded-xl h-52" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} />
          {d.images.length > 1 && <div className="grid grid-cols-4 gap-2 mt-2 sm:grid-cols-5">{d.images.slice(1).map((g) => <a key={g} href={`${BASE}${g}`} target="_blank" rel="noopener noreferrer"><img src={`${BASE}${g}`} alt="" className="object-cover w-full h-16 rounded-lg" onError={(e) => { e.currentTarget.src = PLACEHOLDER; }} /></a>)}</div>}</div>
          : <img src={PLACEHOLDER} alt="" className="object-cover w-full mb-3 rounded-xl h-52" />}
        <div className="flex flex-wrap items-center gap-2 mb-1"><h3 className="m-0 text-xl font-bold text-gray-800">{d.property_name}</h3>{d.featured && <Chip tone="purple">★ Featured</Chip>}</div>
        <div className="flex flex-wrap gap-2 mb-2">{d.state === "deleted" ? <Chip tone="gray">Deleted</Chip> : <><Chip tone={approvalTone[d.approval_status]}>{d.approval_status}</Chip><Chip tone={pubTone[d.publication_status]}>{d.publication_status}</Chip></>}<Chip tone={statusTone[d.property_status] || "gray"}>{d.property_status}</Chip><Chip tone={d.verification_status === "Verified" ? "green" : "orange"}>{d.verification_status}</Chip></div>
        {d.rejection_reason && d.state === "rejected" && <div className="px-3 py-2 mb-2 text-sm text-red-700 rounded-lg bg-red-50">Rejection reason: {d.rejection_reason}</div>}
        {d.block_reason && d.state === "blocked" && <div className="px-3 py-2 mb-2 text-sm text-red-700 rounded-lg bg-red-50">Block reason: {d.block_reason}</div>}
        <Section title="Basic information"><Row k="Property ID"><span className="font-mono text-xs">{d._id}</span></Row><Row k="Category">{d.category}</Row><Row k="Property type">{[d.building_type, d.property_type].filter(Boolean).join(" · ")}</Row><Row k="Ownership">{d.ownership}</Row><Row k="Age of property">{d.age_of_property}</Row><Row k="Floor">{[d.property_floor, d.total_floor && `of ${d.total_floor}`].filter(Boolean).join(" ")}</Row></Section>
        <div className="mt-2 text-sm text-gray-700 whitespace-pre-wrap">{d.description || <span className="text-gray-400">No description provided.</span>}</div>
        <Section title="Configuration, price and area"><Row k="Configuration">{d.configuration}</Row><Row k={d.is_rent ? "Monthly rent" : "Price"}>{priceText(d)}</Row><Row k="Deposit">{d.deposit || d.security_deposit_type}</Row><Row k="Maintenance">{d.maintenance_cost}</Row><Row k="Carpet area">{d.carpet_area ? `${d.carpet_area} ${d.carpet_area_unit}` : ""}</Row><Row k="Built-up area">{d.built_up_area ? `${d.built_up_area} ${d.built_up_unit}` : ""}</Row><Row k="Furnishing">{d.furnished_type}</Row><Row k="Facing / bathrooms / parking">{[d.facing, d.bathrooms && `${d.bathrooms} bath`, d.parking && `parking ${d.parking}`].filter(Boolean).join(" · ")}</Row></Section>
        <Section title="Owner information"><Row k="Name">{d.owner.name}</Row><Row k="Posted by">{d.owner.type}{d.owner.company ? ` · ${d.owner.company}` : ""}</Row><Row k="Mobile">{d.owner.mobile}</Row><Row k="Email">{d.owner.email}</Row></Section>
        <Section title="Address and location"><Row k="Address">{d.address}</Row><Row k="Locality / city">{[d.address_area, d.city_name].filter(Boolean).join(", ")}</Row><Row k="State / PIN">{[d.state_name, d.zip_code].filter(Boolean).join(" · ")}</Row><Row k="Coordinates">{d.latitude && d.longitude ? <>{d.latitude}, {d.longitude} {map && <a className="ml-1 text-purple-600" href={map} target="_blank" rel="noopener noreferrer">Open in Google Maps</a>}</> : ""}</Row><Row k="Nearby landmark">{d.near_landmark}</Row></Section>
        <h4 className="mt-5 mb-2 text-sm font-bold tracking-wide text-purple-700 uppercase">Amenities</h4>
        {Object.keys(d.amenity_groups).length === 0 ? <p className="text-sm text-gray-500">No amenities selected.</p> : Object.entries(d.amenity_groups).map(([cat, list]) => (
          <div key={cat} className="mb-3"><div className="mb-1 text-xs font-semibold text-gray-500 uppercase">{cat}</div><div className="flex flex-wrap gap-2">{list.map((a) => (<span key={a._id} className="inline-flex items-center gap-2 px-2.5 py-1 text-xs bg-purple-50 rounded-full">{a.icon && <img src={`${BASE}${a.icon}`} alt="" className="w-4 h-4" />}{a.name}</span>))}</div></div>))}
        <Section title="Videos and tour"><Row k="Video">{d.video_url ? <a className="text-purple-600" href={d.video_url} target="_blank" rel="noopener noreferrer">{d.video_url}</a> : d.property_video ? <a className="text-purple-600" href={`${BASE}${d.property_video}`} target="_blank" rel="noopener noreferrer">Open video</a> : ""}</Row><Row k="Virtual tour">{d.virtual_tour}</Row></Section>
        <Section title="Verification and status"><Row k="Verification">{d.verification_status}{d.verified_at ? ` · ${fmt(d.verified_at)}` : ""}</Row><Row k="Property status">{d.property_status}</Row><Row k="Featured until">{d.featured ? (d.featured_until ? fmt(d.featured_until) : "No expiry") : ""}</Row><Row k="Created">{fmt(d.created_at)}</Row><Row k="Last updated">{fmt(d.updated_at)}</Row><Row k="Views">{String(d.views)}</Row></Section>
        <h4 className="mt-5 mb-2 text-sm font-bold tracking-wide text-purple-700 uppercase">Enquiries ({enq ? enq.total : "…"})</h4>
        {!enq ? <p className="text-sm text-gray-500">Loading…</p> : enq.items.length === 0 ? <p className="text-sm text-gray-500">No enquiries recorded.</p> : <ul className="pl-0 m-0 list-none">{enq.items.slice(0, 10).map((e) => <li key={e._id} className="py-1.5 text-sm border-b border-gray-100"><b>{e.name}</b> · {e.contact_number} · <span className="text-gray-500">{fmt(e.created_at)}</span><div className="text-gray-600">{e.message}</div></li>)}</ul>}
        <h4 className="mt-5 mb-2 text-sm font-bold tracking-wide text-purple-700 uppercase">Activity history</h4>
        {d.history.length === 0 ? <p className="text-sm text-gray-500">No administrative actions recorded.</p> : <ul className="pl-0 m-0 list-none">{d.history.map((h, i) => <li key={i} className="py-1.5 text-sm text-gray-700 border-b border-gray-100"><b className="capitalize">{h.action.replace("_", " ")}</b> by {h.actor || "system"} · {fmt(h.created_at)}{h.reason ? ` — ${h.reason}` : ""}</li>)}</ul>}
      </>)}
    </Modal>
  );
};
const EnquiriesModal = ({ p, onClose }) => {
  const [d, setD] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { api("enquiries", { property_id: p._id }).then(setD).catch((e) => setErr(e.message)); }, [p._id]);
  return (<Modal wide title={`Enquiries — ${p.property_name}`} onClose={onClose}>{err && <ErrBox>{err}</ErrBox>}{!d && !err && <p className="text-center text-gray-500">Loading…</p>}
    {d && (d.items.length === 0 ? <p className="text-sm text-gray-500">No enquiries recorded for this property.</p> : <><p className="mb-2 text-xs text-gray-500">{d.total} enquiry(ies)</p><ul className="pl-0 m-0 list-none">{d.items.map((e) => <li key={e._id} className="py-2 text-sm border-b border-gray-100"><b>{e.name}</b> · {e.contact_number} · <span className="text-gray-500">{fmt(e.created_at)}</span><div className="text-gray-600">{e.message}</div></li>)}</ul></>)}</Modal>);
};
const ActivityModal = ({ p, onClose }) => {
  const [items, setItems] = useState(null); const [err, setErr] = useState("");
  useEffect(() => { api("activity", { property_id: p?._id, limit: 50 }).then((r) => setItems(r.items)).catch((e) => setErr(e.message)); }, [p]);
  return (<Modal wide title={p ? `Activity — ${p.property_name}` : "Property Activity History"} onClose={onClose}>{err && <ErrBox>{err}</ErrBox>}{!items && !err && <p className="text-center text-gray-500">Loading…</p>}
    {items && (items.length === 0 ? <p className="text-sm text-gray-500">No administrative actions recorded yet.</p> : <ul className="pl-0 m-0 list-none">{items.map((h, i) => <li key={i} className="py-2 text-sm border-b border-gray-100"><b className="capitalize">{h.action.replace("_", " ")}</b> · {h.actor || "system"} · {fmt(h.created_at)}{!h.ok && <Chip tone="red">failed</Chip>}<div className="text-xs text-gray-500">{h.updated?.name || h.previous?.name || (h.property_id ? `Property ${h.property_id}` : "Settings")}{h.reason ? ` — ${h.reason}` : ""}</div></li>)}</ul>)}</Modal>);
};
const SettingsModal = ({ cfg, viewer, onClose, onSaved }) => {
  const { busy, err, fieldErr, run } = useCall(); const [s, setS] = useState(cfg || {}); const canEdit = !!viewer?.can_edit;
  const Check = ({ k, label }) => <label className="flex items-center gap-2 mb-2 text-sm text-gray-700"><input type="checkbox" checked={!!s[k]} disabled={!canEdit} onChange={(e) => setS({ ...s, [k]: e.target.checked })} />{label}</label>;
  const Num = ({ k, label }) => <Field label={label} error={fieldErr[k]}><input className={inputCls} disabled={!canEdit} inputMode="numeric" value={s[k] ?? ""} onChange={(e) => /^\d{0,4}$/.test(e.target.value) && setS({ ...s, [k]: e.target.value })} /></Field>;
  const Perm = ({ k, label }) => <Field label={label} error={fieldErr[k]}><select className={inputCls} disabled={!canEdit} value={s[k]} onChange={(e) => setS({ ...s, [k]: e.target.value })}><option value="staff">Any admin</option><option value="superuser">Superuser only</option></select></Field>;
  if (!cfg) return <Modal title="Property Management Settings" onClose={onClose}><p className="text-gray-500">Loading…</p></Modal>;
  return (<Modal wide title="Property Management Settings" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{canEdit && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), (d) => onSaved(d.settings))}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
    {!canEdit && <p className="px-3 py-2 mb-3 text-xs text-orange-700 rounded-lg bg-orange-50">You are signed in as <b>{viewer?.username}</b>. Only a superuser account can change these settings.</p>}
    <p className="mb-1 text-sm font-semibold text-gray-700">Approval and publishing</p>
    <Check k="require_approval" label="Property approval required: new customer properties are hidden until approved" /><Check k="auto_publish_on_approval" label="Publish automatically when a property is approved" /><Check k="verification_required" label="Verification required before a property can be approved or published" />
    <Check k="require_reject_reason" label="Rejection reason is mandatory" /><Check k="require_block_reason" label="Block reason is mandatory" /><Check k="require_delete_reason" label="Delete reason is mandatory" />
    <div className="grid grid-cols-2 gap-x-3 mt-2"><Num k="min_images" label="Minimum images before approval (0 = none)" /><Num k="listing_expiry_days" label="Listing expiry in days (0 = never)" /><Num k="featured_default_days" label="Featured duration (days)" />
      <Field label="Default view"><select className={inputCls} disabled={!canEdit} value={s.default_view} onChange={(e) => setS({ ...s, default_view: e.target.value })}><option value="table">Table</option><option value="grid">Grid</option></select></Field>
      <Field label="Default page size" error={fieldErr.default_page_size}><select className={inputCls} disabled={!canEdit} value={s.default_page_size} onChange={(e) => setS({ ...s, default_page_size: Number(e.target.value) })}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select></Field>
      <Field label="Default sorting"><select className={inputCls} disabled={!canEdit} value={s.default_sort} onChange={(e) => setS({ ...s, default_sort: e.target.value })}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field></div>
    <p className="mt-2 mb-1 text-sm font-semibold text-gray-700">Who may…</p>
    <div className="grid grid-cols-2 gap-x-3"><Perm k="edit_permission" label="Edit / approve / feature properties" /><Perm k="delete_permission" label="Delete properties" /><Perm k="block_permission" label="Block and unblock" /><Perm k="restore_permission" label="Restore deleted properties" /></div>
    <p className="mt-1 text-xs text-gray-500"><FontAwesomeIcon icon={faBed} className="mr-1" />Activity logging is always on and cannot be switched off. Expired listings are hidden (unpublished), never deleted.</p><ErrBox>{err}</ErrBox></Modal>);
};

export default Properties;
