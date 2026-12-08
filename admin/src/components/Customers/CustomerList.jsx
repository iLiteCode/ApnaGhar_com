import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import {
  faUsers, faUserCheck, faUserShield, faBan, faEnvelope, faMobileAlt, faEllipsisV, faEye, faEdit, faLock, faUnlock, faKey, faTrashAlt,
  faUndo, faCog, faSearch, faUserCircle, faTimes, faHistory, faSyncAlt, faClone,
} from"@fortawesome/free-solid-svg-icons";
import { useLocation, useNavigate } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { useModuleCan } from "../../NavAccess";

const BASE = process.env.REACT_APP_API_BASE_URL;
const USER_TYPES = [["Owner", "Owner / Buyer / Tenant"], ["Agent", "Agent"], ["Builder", "Builder / Developer"], ["Cp", "Channel Partner"]];
const COUNTRY_CODES = ["+91", "+1", "+44", "+61", "+81", "+49", "+971", "+7", "+27"];
const SORTS = [["created_desc", "Newest first"], ["created_asc", "Oldest first"], ["name_asc", "Name A-Z"], ["name_desc", "Name Z-A"], ["login_desc", "Last login (recent)"], ["login_asc", "Last login (oldest)"]];
const DURATIONS = [["24h", "24 Hours"], ["7d", "7 Days"], ["30d", "30 Days"], ["permanent", "Permanent Block"], ["custom", "Custom Expiry Date"]];
const typeLabel = (t) => (USER_TYPES.find((x) => x[0] === t) || [t, t || "N/A"])[1];
const fmt = (v) => (v ? new Date(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");

// ------------------------------------------------------------------------------------------------ API
async function api(path, body = {}, form = null) {
  const token = sessionStorage.getItem("token"); // the admin login stores its token here (LoginForm.jsx)
  if (!token) throw { message: "Your admin session has expired. Please log in again.", code: "session", http: 401 };
  const headers = { Authorization: `Token ${token}` };
  if (!form) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(`${BASE}/cust_api/admin_users/${path}`, { method: "POST", headers, body: form || JSON.stringify(body) });
  } catch (e) {
    throw { message: "Cannot reach the server. Check your connection and try again.", code: "network" };
  }
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON body */ }
  if (!res.ok || data.status === 0) {
    const msg = res.status === 401 ? "Your admin session has expired. Please log in again."
      : res.status === 403 ? (data.message || "You do not have permission for this action.")
      : res.status >= 500 ? "The server had a problem handling this request. Please try again in a moment."
      : data.message || `Request failed (${res.status}).`;
    throw { message: msg, code: res.status === 401 ? "session" : data.code, errors: data.errors, http: res.status };
  }
  return data;
}

// ------------------------------------------------------------------------------------------------ small UI pieces
const cls = (...a) => a.filter(Boolean).join(" ");
const Chip = ({ tone, children }) => {
  const t = { green: "bg-green-100 text-green-700", orange: "bg-orange-100 text-orange-700", red: "bg-red-100 text-red-700", gray: "bg-gray-200 text-gray-600", blue: "bg-blue-100 text-blue-700", purple: "bg-purple-100 text-purple-700" }[tone];
  return <span className={cls("inline-block px-2 py-0.5 text-xs font-semibold rounded-full whitespace-nowrap", t)}>{children}</span>;
};
const StateChip = ({ s }) => ({ active: <Chip tone="green">Active</Chip>, blocked: <Chip tone="red">Blocked</Chip>, deleted: <Chip tone="gray">Deleted</Chip>, unverified: <Chip tone="orange">Unverified</Chip> }[s] || <Chip tone="gray">{s}</Chip>);
const Verif = ({ ok }) => (ok ? <Chip tone="green">Verified</Chip> : <Chip tone="orange">Unverified</Chip>);
const Avatar = ({ u, size = 40 }) => (u.profile_image
  ? <img src={`${BASE}${u.profile_image}`} alt="" style={{ width: size, height: size }} className="object-cover rounded-full" onError={(e) => { e.currentTarget.style.display = "none"; }} />
  : <FontAwesomeIcon icon={faUserCircle} style={{ fontSize: size }} className="text-purple-300" />);
const inputCls = "w-full px-3 py-2 text-sm bg-white border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-purple-400 disabled:bg-gray-100";
const Btn = ({ tone = "purple", className = "", ...p }) => (
  <button type="button" {...p} className={cls("px-4 py-2 text-sm font-semibold rounded-lg transition-colors disabled:opacity-60 disabled:cursor-not-allowed",
    { purple: "text-white shadow-sm bg-purple-600 hover:bg-purple-700", red: "text-white shadow-sm bg-red-600 hover:bg-red-700", green: "text-white shadow-sm bg-green-600 hover:bg-green-700", gray: "text-white shadow-sm bg-gray-500 hover:bg-gray-600", light: "text-gray-700 bg-gray-100 hover:bg-gray-200 border border-gray-200" }[tone], className)} />
);
const Field = ({ label, required, error, children }) => (
  <label className="block mb-3 text-sm font-medium text-gray-700">
    {label}{required && <span className="ml-0.5 text-red-500">*</span>}
    <div className="mt-1">{children}</div>
    {error && <span role="alert" className="block mt-1 text-xs text-red-600">{error}</span>}
  </label>
);
const Modal = ({ title, onClose, children, wide, footer }) => {
  useEffect(() => {
    const k = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", k);
    return () => document.removeEventListener("keydown", k);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-[1050] flex items-center justify-center p-3 bg-black/50" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className={cls("flex flex-col w-full bg-white rounded-xl shadow-2xl max-h-[92vh]", wide ? "max-w-2xl" : "max-w-md")}>
        <div className="flex items-center justify-between px-5 py-3 border-b border-gray-200">
          <h3 className="m-0 text-lg font-bold text-gray-800">{title}</h3>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1 text-gray-500 hover:text-gray-800"><FontAwesomeIcon icon={faTimes} /></button>
        </div>
        <div className="flex-1 px-5 py-4 overflow-y-auto">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 px-5 py-3 border-t border-gray-200">{footer}</div>}
      </div>
    </div>
  );
};
const Who = ({ u }) => (
  <div className="flex items-center gap-3 p-3 mb-4 rounded-lg bg-purple-50">
    <Avatar u={u} size={40} />
    <div className="min-w-0"><div className="font-semibold text-gray-800 truncate">{u.full_name || "—"}</div><div className="text-sm text-gray-600 truncate">{u.email || "No email"}</div></div>
  </div>
);

const DupFlag = ({ label, onClick }) => (
  <button type="button" onClick={onClick} title="Show the accounts that share this value" className="block p-0 mt-1 bg-transparent border-0"><Chip tone="red">{label}</Chip></button>
);

// ------------------------------------------------------------------------------------------------ row action menu(fixed-position so the scrolling table cannot clip it)
const ActionMenu = ({ u, onAct, onClose, anchor }) => {
  const may = useModuleCan("users");
  const ref = useRef(null);
  useEffect(() => {
    const h = (e) => ref.current && !ref.current.contains(e.target) && onClose();
    document.addEventListener("mousedown", h);
    window.addEventListener("scroll", onClose, true);
    return () => { document.removeEventListener("mousedown", h); window.removeEventListener("scroll", onClose, true); };
  }, [onClose]);
  const items = u.state === "deleted"
    ? [["view", faEye, "View Details"], ["restore", faUndo, "Restore User"]]
    : [["view", faEye, "View Details"], ["edit", faEdit, "Edit User"], u.state === "blocked" ? ["unblock", faUnlock, "Unblock User"] : ["block", faLock, "Block User"],
      ["reset", faKey, "Send Password Reset Link"], ["delete", faTrashAlt, "Delete User", true]];
  const top = Math.min(anchor.bottom + 4, window.innerHeight - items.length * 40 - 16);
  return (
    <div ref={ref} role="menu" style={{ position: "fixed", top, left: Math.max(8, anchor.right - 224), width: 224 }} className="z-[1040] py-1 bg-white border border-gray-200 rounded-lg shadow-xl">
      {items.filter(([k]) => k === "view" || (["delete", "restore"].includes(k) ? may.delete : may.edit)).map(([k, icon, label, danger]) => (
        <button key={k} role="menuitem" type="button" onClick={() => { onClose(); onAct(k, u); }}
          className={cls("flex items-center w-full gap-3 px-4 py-2 text-sm text-left hover:bg-purple-50", danger ? "text-red-600" : "text-gray-700")}>
          <FontAwesomeIcon icon={icon} className="w-4" />{label}
        </button>
      ))}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ page
const CustomerList = () => {
  const may = useModuleCan("users");
  const [stats, setStats] = useState(null);
  const [data, setData] = useState({ users: [], total: 0, page: 1, pages: 1, page_size: 10 });
  const [cfg, setCfg] = useState(null);
  const [canElevate, setCanElevate] = useState(false);
  const [viewer, setViewer] = useState(null);
  const navigate = useNavigate();
  const location = useLocation();
  const urlView = () => { const q = new URLSearchParams(window.location.search); const sc = q.get("scope"); return { scope: ["all", "active", "blocked", "deleted", "duplicates"].includes(sc)? sc : "all", user_type: q.get("user_type") || "", registration_method: q.get("registration_method") || "" }; };
  const [f, setF] = useState({ search: "", ...urlView(), email_verified: "", mobile_verified: "", email_verified: "", mobile_verified: "", city: "", date_from: "", date_to: "", sort: "", page_size: 0, page: 1 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [errorCode, setErrorCode] = useState("");
  const [statsError, setStatsError] = useState("");
  const [menu, setMenu] = useState(null);
  const [modal, setModal] = useState(null); // {kind, user}
  const [debounced, setDebounced] = useState("");
  const seq = useRef(0);

  useEffect(() => { const t = setTimeout(() => setDebounced(f.search), 350); return () => clearTimeout(t); }, [f.search]);

  const loadStats = useCallback(() => api("stats").then((d) => { setStats(d.stats); setStatsError(""); }).catch((e) => setStatsError(e.message)), []);
  const loadSettings = useCallback(() => api("settings").then((d) => { setCfg(d.settings); setCanElevate(!!d.can_edit); setViewer({ ...d.viewer, can_edit_sensitive: !!d.can_edit_sensitive }); }).catch(() => {}), []);
  useEffect(() => { loadStats(); loadSettings(); }, [loadStats, loadSettings]);

  const load = useCallback(async () => {
    const my = ++seq.current;
    setLoading(true); setError(""); setErrorCode("");
    const body = { ...f, search: debounced };
    Object.keys(body).forEach((k) => (body[k] === "" || body[k] === 0) && delete body[k]);
    try {
      const d = await api("list", body);
      if (my === seq.current) setData(d);
    } catch (e) {
      if (my === seq.current) { setError(e.message || "Could not load users."); setErrorCode(e.code || ""); }
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [f, debounced]);
  useEffect(() => { load(); }, [load]);

  const refresh = () => { load(); loadStats(); loadSettings(); };
  const relogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };
  const set = (k, v) => {
    setF((p) => ({ ...p, [k]: v, page: k === "page" ? v : 1 }));
    if (["scope", "user_type", "registration_method"].includes(k)) { // keep the URL (and the sidebar highlight) in step with the filters
      const q = new URLSearchParams(location.search);
      if (v && v !== "all") q.set(k, v); else q.delete(k);
      navigate({ pathname: "/customers", search: q.toString() ? `?${q.toString()}` : "" }, { replace: true });
    }
  };
  const act = (kind, user) => setModal({ kind, user });
  const closeModal = () => setModal(null);

  // sidebar links: /customers?scope=blocked, ?user_type=Owner, ?registration_method=email, ?settings=1
  useEffect(() => {
    const v = urlView();
    setF((p) => ({ ...p, ...v, page: 1 }));
    if (new URLSearchParams(location.search).get("settings") === "1") setModal({ kind: "settings", user: null });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.search]);
  const done = (msg) => { toast.success(msg); closeModal(); refresh(); };

  const cards = useMemo(() => [
    ["Total Users", stats?.total, faUsers, "bg-purple-100 text-purple-600"], ["Active Users", stats?.active, faUserCheck, "bg-green-100 text-green-600"],
    ["Verified Users", stats?.verified, faUserShield, "bg-blue-100 text-blue-600"], ["Blocked Users", stats?.blocked, faBan, "bg-red-100 text-red-600"],
    ["Email Registered", stats?.email_registered, faEnvelope, "bg-indigo-100 text-indigo-600"], ["Mobile Registered", stats?.mobile_registered, faMobileAlt, "bg-orange-100 text-orange-600"],
  ], [stats]);

  const tabs = [["all", "All Users"], ["active", "Active"], ["blocked", "Blocked"], ["deleted", `Deleted${stats ? ` (${stats.deleted})` : ""}`],
    ...(may.isSuper ? [["duplicates", `Duplicate Accounts${stats ? ` (${stats.duplicate_accounts || 0})` : ""}`]] : [])];
  const startIdx = (data.page - 1) * data.page_size;

  return (
    <div className="w-full max-w-full min-w-0" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(14px, 2vw, 24px) 24px" }}>
      <ToastContainer position="top-right" autoClose={4000} />
      <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
        <div>
          <h2 className="m-0 text-2xl font-bold text-gray-800">User Management</h2>
          <p className="m-0 mt-1 text-sm text-gray-500">Manage registered customers, owners, buyers, tenants, builders and developers.</p>
        </div>
        <div className="flex gap-2">
          <Btn tone="light" onClick={refresh} aria-label="Refresh"><FontAwesomeIcon icon={faSyncAlt} className="mr-2" />Refresh</Btn>
          <Btn onClick={() => act("activity", null)}><FontAwesomeIcon icon={faHistory} className="mr-2" />Activity</Btn>
          {may.isSuper && <Btn onClick={() => act("settings", null)}><FontAwesomeIcon icon={faCog} className="mr-2" />User Management Settings</Btn>}
        </div>
      </div>

      {statsError && !error && <div role="alert" className="px-3 py-2 mb-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg">Statistics could not be loaded: {statsError} <button type="button" className="ml-2 underline" onClick={loadStats}>Retry</button></div>}
      <div className="grid grid-cols-2 gap-3 mb-5 md:grid-cols-3 xl:grid-cols-6">
        {cards.map(([label, n, icon, tone]) => (
          <div key={label} className="flex items-center gap-3 p-4 bg-white border border-gray-100 shadow-sm rounded-xl">
            <span className={cls("flex items-center justify-center w-10 h-10 rounded-lg", tone)}><FontAwesomeIcon icon={icon} /></span>
            <div><div className="text-2xl font-bold leading-tight text-gray-800">{n === undefined ? (statsError ? "—" : "…") : n}</div><div className="text-xs text-gray-500">{label}</div></div>
          </div>
        ))}
      </div>

      {may.isSuper && stats?.duplicate_accounts > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 mb-4 text-sm text-orange-800 border border-orange-200 rounded-xl bg-orange-50">
          <span><FontAwesomeIcon icon={faClone} className="mr-2" /><b>{stats.duplicate_accounts}</b> accounts share a mobile number or email address with another account.</span>
          <Btn onClick={() => act("duplicates", null)}>Review duplicates</Btn>
        </div>
      )}

      <div className="p-4 mb-4 bg-white border border-gray-100 shadow-sm rounded-xl">
        <div className="flex flex-wrap gap-2 mb-3">
          {tabs.map(([k, label]) => (
            <button key={k} type="button" onClick={() => set("scope", k)} className={cls("px-4 py-1.5 text-sm font-semibold rounded-full", f.scope === k ? "bg-purple-600 text-white" : "bg-gray-100 text-gray-700 hover:bg-gray-200")}>{label}</button>
          ))}
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <div className="relative sm:col-span-2">
            <FontAwesomeIcon icon={faSearch} className="absolute text-gray-400 left-3 top-3" />
            <input className={cls(inputCls, "pl-9")} placeholder="Search name, email, mobile, company or user ID" value={f.search} onChange={(e) => set("search", e.target.value)} aria-label="Search users" />
          </div>
          <select className={inputCls} value={f.user_type} onChange={(e) => set("user_type", e.target.value)} aria-label="User type"><option value="">All user types</option>{USER_TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <select className={inputCls} value={f.registration_method} onChange={(e) => set("registration_method", e.target.value)} aria-label="Registration method"><option value="">Any registration</option><option value="email">Email registered</option><option value="mobile">Mobile registered</option></select>
          <select className={inputCls} value={f.email_verified} onChange={(e) => set("email_verified", e.target.value)} aria-label="Email verification"><option value="">Email: any</option><option value="true">Email verified</option><option value="false">Email unverified</option></select>
          <select className={inputCls} value={f.mobile_verified} onChange={(e) => set("mobile_verified", e.target.value)} aria-label="Mobile verification"><option value="">Mobile: any</option><option value="true">Mobile verified</option><option value="false">Mobile unverified</option></select>
          <input className={inputCls} placeholder="City" value={f.city} onChange={(e) => set("city", e.target.value)} aria-label="City" />
          <select className={inputCls} value={f.sort || cfg?.default_sort || "created_desc"} onChange={(e) => set("sort", e.target.value)} aria-label="Sort">{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
          <label className="text-xs text-gray-500">Registered from<input type="date" className={inputCls} value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></label>
          <label className="text-xs text-gray-500">Registered to<input type="date" className={inputCls} value={f.date_to} onChange={(e) => set("date_to", e.target.value)} /></label>
          <div className="flex items-end"><Btn tone="light" className="w-full" onClick={() => setF({ search: "", scope: "all", user_type: "", registration_method: "", email_verified: "", mobile_verified: "", city: "", date_from: "", date_to: "", sort: "", page_size: 0, page: 1 })}>Clear filters</Btn></div>
        </div>
      </div>

      <div className="overflow-hidden bg-white border border-gray-100 shadow-sm rounded-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-xs tracking-wide text-gray-600 uppercase bg-gray-50">
              <tr>{["Sr. No.", "Photo", "Full Name", "Email Address", "Mobile Number", "User Type", "Company", "City", "Registration", "Email", "Mobile", "Status", "Registered", "Last Login", "Actions"].map((h) => <th key={h} className="px-3 py-3 whitespace-nowrap">{h}</th>)}</tr>
            </thead>
            <tbody>
              {loading && <tr><td colSpan={15} className="px-3 py-10 text-center text-gray-500"><span className="inline-block w-5 h-5 mr-2 align-middle border-2 border-purple-500 rounded-full border-t-transparent animate-spin" />Loading users…</td></tr>}
              {!loading && error && <tr><td colSpan={15} className="px-3 py-10 text-center text-red-600">{error}{" "}{errorCode === "session" ? <Btn className="ml-2" onClick={relogin}>Log in again</Btn> : <button type="button" className="ml-2 underline" onClick={refresh}>Retry</button>}</td></tr>}
              {!loading && !error && data.users.length === 0 && <tr><td colSpan={15} className="px-3 py-10 text-center text-gray-500">No users match the current filters.</td></tr>}
              {!loading && !error && data.users.map((u, i) => (
                <tr key={u._id} className="border-t border-gray-100 hover:bg-purple-50/40">
                  <td className="px-3 py-3">{startIdx + i + 1}</td>
                  <td className="px-3 py-3"><Avatar u={u} /></td>
                  <td className="px-3 py-3 font-semibold text-gray-800 whitespace-nowrap">{u.full_name || "—"}</td>
                  <td className="px-3 py-3">{u.email || <span className="text-gray-400">N/A</span>}{u.duplicate_email && <DupFlag label="Duplicate Email" onClick={() => act("duplicates", u)} />}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{u.mobile_number ? `${u.country_code} ${u.mobile_number}` : <span className="text-gray-400">N/A</span>}{u.duplicate_mobile && <DupFlag label="Duplicate Mobile" onClick={() => act("duplicates", u)} />}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{typeLabel(u.user_type)}</td>
                  <td className="px-3 py-3">{u.user_type === "Builder" ? u.company_name || "—" : "—"}</td>
                  <td className="px-3 py-3">{u.city || "—"}</td>
                  <td className="px-3 py-3"><Chip tone={u.registration_method === "email" ? "blue" : "purple"}>{u.registration_method === "email" ? "Email" : "Mobile"}</Chip></td>
                  <td className="px-3 py-3"><Verif ok={u.email_verified} /></td>
                  <td className="px-3 py-3"><Verif ok={u.mobile_verified} /></td>
                  <td className="px-3 py-3"><StateChip s={u.state} />{u.state === "blocked" && u.blocked_until && <div className="mt-1 text-[11px] text-gray-500">until {fmt(u.blocked_until)}</div>}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{fmt(u.created_at)}</td>
                  <td className="px-3 py-3 whitespace-nowrap">{fmt(u.last_login_at)}</td>
                  <td className="px-3 py-3">
                    <button type="button" aria-label={`Actions for ${u.full_name}`} aria-haspopup="menu" className="px-2 py-1 text-gray-600 rounded hover:bg-gray-100"
                      onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ u, anchor: { bottom: r.bottom, right: r.right } }); }}>
                      <FontAwesomeIcon icon={faEllipsisV} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm text-gray-600 border-t border-gray-100">
          <div>{error ? "Users could not be loaded" : loading ? "Loading…" : data.total ? `Showing ${startIdx + 1}–${Math.min(startIdx + data.page_size, data.total)} of ${data.total}` : "0 users"}</div>
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1">Rows
              <select className="px-2 py-1 border border-gray-300 rounded" value={f.page_size || data.page_size} onChange={(e) => set("page_size", Number(e.target.value))}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select>
            </label>
            <Btn tone="light" disabled={data.page <= 1} onClick={() => set("page", data.page - 1)}>Prev</Btn>
            <span>Page {data.page} / {data.pages}</span>
            <Btn tone="light" disabled={data.page >= data.pages} onClick={() => set("page", data.page + 1)}>Next</Btn>
          </div>
        </div>
      </div>

      {menu && <ActionMenu u={menu.u} anchor={menu.anchor} onAct={act} onClose={() => setMenu(null)} />}
      {modal?.kind === "view" && <DetailsModal id={modal.user._id} onClose={closeModal} onAct={act} />}
      {modal?.kind === "edit" && <EditModal u={modal.user} viewer={viewer} onClose={closeModal} onDone={done} />}
      {modal?.kind === "block" && <BlockModal u={modal.user} cfg={cfg} onClose={closeModal} onDone={done} />}
      {modal?.kind === "unblock" && <ConfirmModal u={modal.user} title="Unblock User Account" text="This restores the account's access. The password and verification status are not changed." action="Confirm Unblock" tone="green" call={() => api("unblock", { user_id: modal.user._id })} okMsg="User unblocked." onClose={closeModal} onDone={done} />}
      {modal?.kind === "restore" && <ConfirmModal u={modal.user} title="Restore User" text="The account is restored with its previous status. A block that was active before deletion stays active." action="Restore User" tone="green" call={() => api("restore", { user_id: modal.user._id })} okMsg="User restored." onClose={closeModal} onDone={done} />}
      {modal?.kind === "reset" && <ConfirmModal u={modal.user} title="Send Password Reset Link" text="A one-time reset code is e-mailed to the user's verified address. You never see or set their password." action="Send Reset Code" tone="purple" call={() => api("reset-password", { user_id: modal.user._id })} okMsg="Password reset code sent to the user." onClose={closeModal} onDone={done} />}
      {modal?.kind === "delete" && <DeleteModal u={modal.user} cfg={cfg} onClose={closeModal} onDone={done} />}
      {modal?.kind === "settings" && <SettingsModal cfg={cfg} canEdit={canElevate} onClose={closeModal} onSaved={(s) => { setCfg(s); toast.success("Settings saved."); closeModal(); refresh(); }} />}
      {modal?.kind === "activity" && <ActivityModal onClose={closeModal} />}
      {modal?.kind === "duplicates" && may.isSuper && <DuplicatesModal userId={modal.user?._id} onClose={closeModal} onChanged={refresh} />}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ modals
const useCall = () => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [fieldErr, setFieldErr] = useState({});
  const run = async (fn, onOk) => {
    if (busy) return;
    setBusy(true); setErr(""); setFieldErr({});
    try { onOk(await fn()); } catch (e) { setErr(e.message); setFieldErr(e.errors || {}); } finally { setBusy(false); }
  };
  return { busy, err, fieldErr, run };
};
const ErrBox = ({ children }) => (children ? <div role="alert" className="px-3 py-2 mb-3 text-sm text-red-700 bg-red-50 border border-red-200 rounded-lg">{children}</div> : null);

const ConfirmModal = ({ u, title, text, action, tone, call, okMsg, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  return (
    <Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={() => run(call, (d) => onDone(d.message || okMsg))}>{busy ? "Please wait…" : action}</Btn></>}>
      <Who u={u} /><p className="mb-3 text-sm text-gray-600">{text}</p><ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const BlockModal = ({ u, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  const [reason, setReason] = useState("");
  const [duration, setDuration] = useState(cfg?.default_block_duration || "7d");
  const [until, setUntil] = useState("");
  const need = cfg ? cfg.require_block_reason : true;
  const [local, setLocal] = useState("");
  const submit = () => {
    if (need && reason.trim().length < 3) return setLocal("Block reason is required (at least 3 characters).");
    if (duration === "custom" && !until) return setLocal("Choose the expiry date and time.");
    setLocal("");
    run(() => api("block", { user_id: u._id, reason: reason.trim(), duration, custom_until: duration === "custom" ? new Date(until).toISOString() : undefined }), (d) => onDone(d.message));
  };
  return (
    <Modal title="Block User Account" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone="red" disabled={busy} onClick={submit}>{busy ? "Blocking…" : "Confirm Block"}</Btn></>}>
      <Who u={u} />
      <p className="mb-3 text-sm text-gray-600">The user cannot log in and every session is rejected immediately. Their data, properties and projects are kept.</p>
      <Field label="Block Reason" required error={local && local.includes("reason") ? local : ""}><textarea className={inputCls} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why is this account being blocked?" /></Field>
      <Field label="Block Duration"><select className={inputCls} value={duration} onChange={(e) => setDuration(e.target.value)}>{DURATIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
      {duration === "custom" && <Field label="Block until" required error={local && local.includes("expiry") ? local : ""}><input type="datetime-local" className={inputCls} value={until} onChange={(e) => setUntil(e.target.value)} /></Field>}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const DeleteModal = ({ u, cfg, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  const [reason, setReason] = useState("");
  const [local, setLocal] = useState("");
  const [info, setInfo] = useState(null);
  useEffect(() => { api("detail", { user_id: u._id }).then((d) => setInfo(d.user)).catch(() => {}); }, [u._id]);
  const need = cfg ? cfg.require_delete_reason : true;
  const submit = () => {
    if (need && reason.trim().length < 3) return setLocal("Delete reason is required (at least 3 characters).");
    setLocal("");
    run(() => api("delete", { user_id: u._id, reason: reason.trim() }), (d) => onDone(d.message));
  };
  return (
    <Modal title="Delete User" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone="red" disabled={busy} onClick={submit}>{busy ? "Deleting…" : "Confirm Delete"}</Btn></>}>
      <Who u={u} />
      <dl className="grid grid-cols-2 gap-2 mb-3 text-sm">
        <div><dt className="text-gray-500">Mobile</dt><dd className="m-0 font-medium">{u.mobile_number ? `${u.country_code} ${u.mobile_number}` : "N/A"}</dd></div>
        <div><dt className="text-gray-500">Properties / Projects</dt><dd className="m-0 font-medium">{info ? `${info.posted_properties} / ${info.posted_projects}` : "…"}</dd></div>
      </dl>
      <p className="mb-3 text-sm text-gray-600">This is a soft delete: the user disappears from the active list and cannot log in. Properties, projects and payment records are kept, and the account can be restored from the Deleted Users tab.</p>
      <Field label="Delete Reason" required error={local}><textarea className={inputCls} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Why is this account being deleted?" /></Field>
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const EditModal = ({ u, viewer, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [v, setV] = useState({ full_name: u.full_name || "", email: u.email || "", country_code: u.country_code || "+91", mobile_number: u.mobile_number || "", city: u.city || "", user_type: u.user_type || "Owner", company_name: u.company_name || "", account_type: u.account_type || "public", admin_password: "" });
  const [photo, setPhoto] = useState(null);
  const [local, setLocal] = useState({});
  const sensitive = v.email.trim().toLowerCase() !== (u.email || "").toLowerCase() || v.mobile_number !== (u.mobile_number || "") || v.country_code !== (u.country_code || "+91") || v.user_type !== u.user_type || v.account_type !== (u.account_type || "public");
  const emailChanged = v.email.trim().toLowerCase() !== (u.email || "").toLowerCase();
  const up = (k) => (e) => setV((p) => ({ ...p, [k]: e.target.value }));
  const submit = () => {
    const e = {};
    if (v.full_name.trim().length < 2) e.full_name = "Full name is required.";
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.email.trim())) e.email = "Enter a valid email address.";
    if (!/^\d{10}$/.test(v.mobile_number)) e.mobile_number = "Enter a valid 10-digit mobile number.";
    else if (v.country_code === "+91" && !/^[6-9]/.test(v.mobile_number)) e.mobile_number = "Indian numbers start with 6-9.";
    if (!v.city.trim()) e.city = "City is required.";
    if (v.user_type === "Builder" && !v.company_name.trim()) e.company_name = "Company name is required for builders.";
    if (sensitive && !v.admin_password) e.admin_password = "Enter your admin password to confirm.";
    setLocal(e);
    if (Object.keys(e).length) return;
    const form = new FormData();
    form.append("user_id", u._id);
    Object.entries(v).forEach(([k, val]) => form.append(k, val));
    if (photo) form.append("profile_image", photo);
    run(() => api("update", {}, form), (d) => onDone(d.message));
  };
  const E = { ...fieldErr, ...local };
  return (
    <Modal wide title="Edit User" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={submit}>{busy ? "Saving…" : "Save Changes"}</Btn></>}>
      <div className="flex items-center gap-3 mb-4"><Avatar u={photo ? { profile_image: "" } : u} size={56} />
        <label className="text-sm text-gray-600">Profile photo<input type="file" accept="image/*" className="block mt-1 text-sm" onChange={(e) => setPhoto(e.target.files[0] || null)} /></label></div>
      <div className="grid grid-cols-1 gap-x-4 sm:grid-cols-2">
        <Field label="Full Name" required error={E.full_name}><input className={inputCls} value={v.full_name} onChange={up("full_name")} maxLength={100} /></Field>
        <Field label="Email Address" required error={E.email}><input className={inputCls} type="email" value={v.email} onChange={up("email")} /></Field>
        <Field label="Country Code"><select className={inputCls} value={v.country_code} onChange={up("country_code")}>{COUNTRY_CODES.map((c) => <option key={c}>{c}</option>)}</select></Field>
        <Field label="Mobile Number" required error={E.mobile_number}><input className={inputCls} inputMode="numeric" maxLength={10} value={v.mobile_number} onChange={(e) => /^\d{0,10}$/.test(e.target.value) && up("mobile_number")(e)} /></Field>
        <Field label="City" required error={E.city}><input className={inputCls} value={v.city} onChange={up("city")} /></Field>
        <Field label="User Type" error={E.user_type}><select className={inputCls} value={v.user_type} onChange={up("user_type")}>{USER_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
        {v.user_type === "Builder" && <Field label="Company Name" required error={E.company_name}><input className={inputCls} value={v.company_name} onChange={up("company_name")} /></Field>}
        <Field label="Account Type" error={E.account_type}><select className={inputCls} value={v.account_type} onChange={up("account_type")}><option value="public">Public</option><option value="private">Private</option></select></Field>
      </div>
      {emailChanged && <p className="px-3 py-2 mb-3 text-xs text-orange-700 bg-orange-50 rounded-lg">Changing the e-mail resets its verification: the user must verify the new address before it can be used to log in.</p>}
      {viewer && sensitive && !viewer.can_edit_sensitive && <p className="px-3 py-2 mb-3 text-xs text-orange-700 bg-orange-50 rounded-lg">You are signed in as <b>{viewer.username}</b> ({viewer.is_superuser ? "superuser" : "staff"}). The server only lets a superuser account change e-mail, mobile, role or account type, so this save will be refused.</p>}
      {sensitive && <Field label="Your admin password (required for this change)" required error={E.admin_password}><input type="password" autoComplete="current-password" className={inputCls} value={v.admin_password} onChange={up("admin_password")} /></Field>}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const DetailsModal = ({ id, onClose, onAct }) => {
  const may = useModuleCan("users");
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("detail", { user_id: id }).then((r) => setD(r.user)).catch((e) => setErr(e.message)); }, [id]);
  const Row = ({ k, children }) => <div className="py-2 border-b border-gray-100"><dt className="text-xs text-gray-500">{k}</dt><dd className="m-0 text-sm font-medium text-gray-800 break-words">{children || "—"}</dd></div>;
  return (
    <Modal wide title="User Details" onClose={onClose} footer={d && d.state !== "deleted" && may.edit ? <Btn onClick={() => { onClose(); onAct("edit", d); }}>Edit User</Btn> : null}>
      {err && <ErrBox>{err}</ErrBox>}
      {!d && !err && <p className="text-center text-gray-500">Loading…</p>}
      {d && (<>
        <div className="flex items-center gap-4 mb-3"><Avatar u={d} size={72} /><div><div className="text-lg font-bold text-gray-800">{d.full_name}</div><div className="flex gap-2 mt-1"><StateChip s={d.state} /><Chip tone="blue">{typeLabel(d.user_type)}</Chip></div></div></div>
        <dl className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
          <Row k="User ID"><span className="font-mono text-xs">{d._id}</span></Row>
          <Row k="Email Address">{d.email}</Row>
          <Row k="Mobile Number">{d.mobile_number ? `${d.country_code} ${d.mobile_number}` : ""}</Row>
          <Row k="Country Code">{d.country_code}</Row>
          <Row k="City">{d.city}</Row>
          <Row k="Account Type">{d.account_type}</Row>
          <Row k="Company Name">{d.company_name}</Row>
          <Row k="Registration Method">{d.registration_method === "email" ? "Email" : "Mobile"}</Row>
          <Row k="Email Verification"><Verif ok={d.email_verified} /> {d.email_verified_at && <span className="text-xs text-gray-500">{fmt(d.email_verified_at)}</span>}</Row>
          <Row k="Mobile Verification"><Verif ok={d.mobile_verified} /> {!d.mobile_verified && d.mobile_number && <span className="text-xs text-gray-500">contact number only</span>}</Row>
          <Row k="Account Status">{d.status}</Row>
          <Row k="Registration Date">{fmt(d.created_at)}</Row>
          <Row k="Last Updated">{fmt(d.updated_at)}</Row>
          <Row k="Last Login">{fmt(d.last_login_at)}</Row>
          <Row k="Total Posted Properties">{String(d.posted_properties)}</Row>
          <Row k="Total Posted Projects">{String(d.posted_projects)}</Row>
          <Row k="Active Subscription">{d.subscription ? `${d.subscription.plan_name} (until ${d.subscription.expires})` : "None"}</Row>
          <Row k="Password">{d.password_set ? "Set (never shown)" : "Not set"}</Row>
          {d.state === "blocked" && <><Row k="Block Reason">{d.block_reason}</Row><Row k="Blocked Until">{d.blocked_until ? fmt(d.blocked_until) : "Permanent"}</Row></>}
          {d.state === "deleted" && <><Row k="Delete Reason">{d.delete_reason}</Row><Row k="Deleted At">{fmt(d.deleted_at)}</Row></>}
        </dl>
        <h4 className="mt-4 mb-2 text-sm font-bold text-gray-700">Recent admin activity</h4>
        {d.history.length === 0 ? <p className="text-sm text-gray-500">No administrative actions recorded.</p> : (
          <ul className="pl-0 m-0 list-none">{d.history.map((h, i) => <li key={i} className="py-1.5 text-sm text-gray-700 border-b border-gray-100"><b className="capitalize">{h.action.replace("_", " ")}</b> by {h.actor || "system"} · {fmt(h.created_at)}{h.reason ? ` — ${h.reason}` : ""}{!h.ok ? " (failed)" : ""}</li>)}</ul>)}
      </>)}
    </Modal>
  );
};

const ActivityModal = ({ onClose }) => {
  const [items, setItems] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("activity", { limit: 50 }).then((r) => setItems(r.items)).catch((e) => setErr(e.message)); }, []);
  return (
    <Modal wide title="Admin Activity History" onClose={onClose}>
      {err && <ErrBox>{err}</ErrBox>}
      {!items && !err && <p className="text-center text-gray-500">Loading…</p>}
      {items && items.length === 0 && <p className="text-sm text-gray-500">No activity yet.</p>}
      {items && <ul className="pl-0 m-0 list-none">{items.map((h, i) => <li key={i} className="py-2 text-sm border-b border-gray-100"><b className="capitalize">{h.action.replace("_", " ")}</b> · {h.actor || "system"} · {fmt(h.created_at)}{!h.ok && <Chip tone="red">failed</Chip>}<div className="text-xs text-gray-500">{h.target_user_id ? `User ${h.target_user_id}` : "Settings"}{h.reason ? ` — ${h.reason}` : ""}</div></li>)}</ul>}
    </Modal>
  );
};

const SettingsModal = ({ cfg, canEdit, onClose, onSaved }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [s, setS] = useState(cfg || {});
  const tog = (k) => (e) => setS((p) => ({ ...p, [k]: e.target.checked }));
  const Check = ({ k, label }) => <label className="flex items-center gap-2 mb-2 text-sm text-gray-700"><input type="checkbox" checked={!!s[k]} onChange={tog(k)} disabled={!canEdit} />{label}</label>;
  if (!cfg) return <Modal title="User Management Settings" onClose={onClose}><p className="text-gray-500">Loading…</p></Modal>;
  return (
    <Modal title="User Management Settings" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{canEdit && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), (d) => onSaved(d.settings))}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
      {!canEdit && <p className="px-3 py-2 mb-3 text-xs text-orange-700 bg-orange-50 rounded-lg">Only a superuser account can change these settings.</p>}
      <Field label="Default records per page" error={fieldErr.default_page_size}><select className={inputCls} disabled={!canEdit} value={s.default_page_size} onChange={(e) => setS({ ...s, default_page_size: Number(e.target.value) })}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select></Field>
      <Field label="Default block duration" error={fieldErr.default_block_duration}><select className={inputCls} disabled={!canEdit} value={s.default_block_duration} onChange={(e) => setS({ ...s, default_block_duration: e.target.value })}>{DURATIONS.filter((d) => d[0] !== "custom").map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
      <Field label="Default table sorting" error={fieldErr.default_sort}><select className={inputCls} disabled={!canEdit} value={s.default_sort} onChange={(e) => setS({ ...s, default_sort: e.target.value })}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
      <Check k="require_block_reason" label="Block reason is mandatory" />
      <Check k="require_delete_reason" label="Delete reason is mandatory" />
      <p className="mt-3 mb-1 text-sm font-semibold text-gray-700">E-mail the user when their account is…</p>
      <Check k="notify_on_block" label="Blocked" /><Check k="notify_on_unblock" label="Unblocked" /><Check k="notify_on_delete" label="Deleted" />
      <p className="mt-2 text-xs text-gray-500">Authentication security checks and the admin audit log are always on and cannot be switched off here.</p>
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ duplicate accounts (Super Admin; the server enforces it too)
const RELATED = [["properties", "Properties"], ["projects", "Projects"], ["plan_orders", "Plan orders"], ["offers", "Offers"], ["enquiries", "Enquiries"], ["virtual_tours", "Virtual tours"], ["saved_properties", "Saved"]];
const dupKind = (k) => (k === "email" ? "Email address" : "Mobile number");

const DuplicatesModal = ({ userId, onClose, onChanged }) => {
  const [groups, setGroups] = useState(null);
  const [err, setErr] = useState("");
  const [target, setTarget] = useState(null); // {group, account}
  const load = useCallback(() => api("duplicates").then((r) => { setGroups(r.groups); setErr(""); }).catch((e) => setErr(e.message)), []);
  useEffect(() => { load(); }, [load]);
  if (target) return <ReleaseModal {...target} onClose={() => setTarget(null)} onDone={(msg) => { toast.success(msg); setTarget(null); setGroups(null); load(); onChanged(); }} />;
  const shown = (groups || []).filter((g) => !userId || g.accounts.some((a) => a._id === userId));
  return (
    <Modal wide title="Duplicate Accounts" onClose={onClose} footer={<Btn tone="light" onClick={onClose}>Close</Btn>}>
      <p className="mb-3 text-sm text-gray-600">No account is merged, blocked or deleted automatically. Decide which account the customer really uses, then remove the shared value from the other one(s). Their properties, plans, payments and history stay where they are.</p>
      <ErrBox>{err}</ErrBox>
      {!groups && !err && <p className="text-center text-gray-500">Loading…</p>}
      {groups && shown.length === 0 && <p className="text-sm text-gray-500">No duplicate mobile numbers or email addresses.</p>}
      {shown.map((g) => (
        <section key={`${g.kind}:${g.value}`} className="mb-4 border border-gray-200 rounded-lg">
          <h4 className="px-3 py-2 m-0 text-sm font-bold text-gray-800 break-all bg-gray-50">{dupKind(g.kind)}: {g.value} · {g.accounts.length} accounts</h4>
          {g.accounts.map((a) => (
            <div key={a._id} className="px-3 py-3 border-t border-gray-100">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-gray-800">{a.full_name || "—"} <StateChip s={a.state} /><Chip tone="blue">{typeLabel(a.user_type)}</Chip></div>
                  <div className="text-xs text-gray-600 break-all">{a.email || "No email"} · {a.mobile_number ? `${a.country_code} ${a.mobile_number}` : "No mobile"}</div>
                  <div className="text-xs text-gray-500">ID <span className="font-mono">{a._id}</span> · registered {fmt(a.created_at)} · last login {fmt(a.last_login_at)} · password {a.password_set ? "set" : "not set"}</div>
                  <div className="text-xs text-gray-500">{RELATED.map(([k, l]) => `${l}: ${a.related[k]}`).join(" · ")}</div>
                </div>
                <Btn tone="light" onClick={() => setTarget({ group: g, account: a })}>Remove from this account</Btn>
              </div>
            </div>
          ))}
        </section>
      ))}
    </Modal>
  );
};

const ReleaseModal = ({ group, account, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  const [reason, setReason] = useState("");
  const [password, setPassword] = useState("");
  const [needConfirm, setNeedConfirm] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [local, setLocal] = useState({});
  const submit = () => {
    const e = {};
    if (reason.trim().length < 3) e.reason = "A reason is required (at least 3 characters).";
    if (!password) e.password = "Enter your admin password to confirm.";
    setLocal(e);
    if (Object.keys(e).length) return;
    run(() => api("duplicates/release", { user_id: account._id, kind: group.kind, value: group.value, reason: reason.trim(), admin_password: password, confirm_no_login: confirmed })
      .catch((x) => { if (x.code === "no_sign_in_left") setNeedConfirm(true); throw x; }), (d) => onDone(d.message));
  };
  return (
    <Modal title="Resolve Duplicate" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Back</Btn><Btn tone="red" disabled={busy || (needConfirm && !confirmed)} onClick={submit}>{busy ? "Please wait…" : "Confirm Removal"}</Btn></>}>
      <Who u={account} />
      <p className="mb-3 text-sm text-gray-600">The {dupKind(group.kind).toLowerCase()} <b className="break-all">{group.value}</b> will be removed from this account, so it can no longer be used to sign in to it. The removed value is kept in the account record and the admin activity log. Nothing else changes.</p>
      <Field label="Reason" required error={local.reason}><textarea className={inputCls} rows={3} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="How was the owner of this value confirmed?" /></Field>
      <Field label="Your admin password" required error={local.password}><input type="password" autoComplete="current-password" className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
      {needConfirm && <label className="flex items-start gap-2 mb-3 text-sm text-orange-800"><input type="checkbox" className="mt-1" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />I understand this account will be left with no way to sign in.</label>}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

export default CustomerList;
