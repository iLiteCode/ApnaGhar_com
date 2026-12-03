import React, { useEffect, useRef, useState } from "react";
import { Building2, X } from "lucide-react";

// Shared API client, formatting and small controls of the Virtual Tour Management screens.
export const BASE = process.env.REACT_APP_API_BASE_URL;
export const TZ = "Asia/Kolkata";

export async function api(path, body = {}) {
  const token = sessionStorage.getItem("token");
  if (!token) throw { message: "Your admin session has expired. Please log in again.", code: "session" };
  let res;
  try {
    res = await fetch(`${BASE}/cust_api/admin_tours/${path}`, { method: "POST", headers: { Authorization: `Token ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch (e) {
    throw { message: "Cannot reach the server. Check your connection and try again.", code: "network" };
  }
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON body */ }
  if (!res.ok || data.status === 0) {
    const message = res.status === 401 ? "Your admin session has expired. Please log in again."
      : data.message || (res.status >= 500 ? "The server had a problem handling this request. Please try again." : `Request failed (${res.status}).`);
    throw { message, code: res.status === 401 ? "session" : data.code, errors: data.errors, http: res.status };
  }
  return data;
}

export const cx = (...a) => a.filter(Boolean).join(" ");
export const todayIST = () => new Intl.DateTimeFormat("en-CA", { timeZone: TZ }).format(new Date());
export const fmtDate = (ymd) => {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(ymd || "")) return ymd || "—";
  return new Date(`${ymd}T12:00:00Z`).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric", timeZone: "UTC" });
};
export const fmtStamp = (v) => (v ? new Date(v).toLocaleString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: true }) : "—");

export const STATUS = {
  pending: ["Pending", "bg-orange-50 text-orange-700 ring-orange-200", "#F97316"],
  confirmed: ["Confirmed", "bg-blue-50 text-blue-700 ring-blue-200", "#2563EB"],
  upcoming: ["Upcoming", "bg-purple-50 text-purple-700 ring-purple-200", "#8B2CF5"],
  in_progress: ["In Progress", "bg-cyan-50 text-cyan-700 ring-cyan-200", "#0891B2"],
  completed: ["Completed", "bg-green-50 text-green-700 ring-green-200", "#16A34A"],
  cancelled: ["Cancelled", "bg-red-50 text-red-700 ring-red-200", "#DC2626"],
  rescheduled: ["Rescheduled", "bg-amber-50 text-amber-800 ring-amber-300", "#F59E0B"],
  expired: ["Expired", "bg-slate-100 text-slate-600 ring-slate-300", "#64748B"],
  deleted: ["Deleted", "bg-slate-200 text-slate-700 ring-slate-300", "#475569"],
};
export const StatusPill = ({ s }) => {
  const [label, tone] = STATUS[s] || [s, "bg-slate-100 text-slate-600 ring-slate-300"];
  return <span className={cx("inline-flex items-center px-2 py-0.5 text-xs font-semibold rounded-full ring-1 ring-inset whitespace-nowrap", tone)}>{label}</span>;
};
export const Tag = ({ children, tone = "bg-red-50 text-red-600" }) => <span className={cx("inline-block px-1.5 py-px text-[10px] font-semibold rounded whitespace-nowrap", tone)}>{children}</span>;

const BTN = {
  primary: "text-white bg-[#8B2CF5] border border-[#8B2CF5] hover:bg-[#7a1fe0]",
  navy: "text-white bg-[#201D4D] border border-[#201D4D] hover:bg-[#2d2968]",
  light: "text-[#172033] bg-white border border-[#E2E8F0] hover:bg-slate-50",
  soft: "text-[#6d1fc9] bg-purple-50 border border-purple-100 hover:bg-purple-100",
  red: "text-white bg-[#DC2626] border border-[#DC2626] hover:bg-red-700",
  green: "text-white bg-[#16A34A] border border-[#16A34A] hover:bg-green-700",
};
export const Btn = ({ tone = "primary", small, className = "", ...p }) => (
  <button type="button" {...p} className={cx("inline-flex items-center justify-center gap-1.5 font-semibold rounded-lg transition-colors disabled:opacity-50 disabled:cursor-not-allowed focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-1 focus-visible:ring-purple-500",
    small ? "px-2.5 py-1 text-xs" : "px-3.5 py-2 text-sm", BTN[tone], className)} />
);
export const inputCls = "w-full px-3 py-2 text-sm bg-white border border-[#E2E8F0] rounded-lg text-[#172033] focus:outline-none focus:ring-2 focus:ring-purple-300 focus:border-[#8B2CF5] disabled:bg-slate-100";
export const Field = ({ label, required, error, help, className = "", children }) => (
  <label className={cx("block mb-3 text-sm font-medium text-[#172033]", className)}>
    {label}{required && <span className="ml-0.5 text-red-600">*</span>}
    <span className="block mt-1 font-normal">{children}</span>
    {help && <span className="block mt-1 text-xs font-normal text-[#64748B]">{help}</span>}
    {error && <span role="alert" className="block mt-1 text-xs text-red-600">{error}</span>}
  </label>
);
export const Check = ({ label, checked, onChange, disabled, note }) => (
  <label className={cx("flex items-start gap-2 mb-2 text-sm text-[#172033]", disabled && "opacity-60")}>
    <input type="checkbox" className="mt-1 accent-[#8B2CF5]" checked={!!checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
    <span>{label}{note && <span className="block text-xs text-[#64748B]">{note}</span>}</span>
  </label>
);
export const ErrBox = ({ children }) => (children ? <div role="alert" className="px-3 py-2 mb-3 text-sm text-red-700 border border-red-200 rounded-lg bg-red-50">{children}</div> : null);
export const Note = ({ children }) => <div className="px-3 py-2 mb-3 text-xs border rounded-lg text-amber-800 bg-amber-50 border-amber-200">{children}</div>;
export const Spinner = ({ text = "Loading…" }) => (
  <div className="py-10 text-sm text-center text-[#64748B]"><span className="inline-block w-5 h-5 mr-2 align-middle border-2 border-[#8B2CF5] rounded-full border-t-transparent animate-spin" />{text}</div>
);

export const Modal = ({ title, subtitle, onClose, children, footer, size = "md" }) => {
  const box = useRef(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const before = document.activeElement;
    box.current?.focus();
    const key = (e) => e.key === "Escape" && close.current();
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("keydown", key); before?.focus?.(); };
  }, []);
  return (
    <div className="fixed inset-0 z-[1050] flex items-center justify-center p-2 sm:p-4 bg-[#201D4D]/55" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
        className={cx("flex flex-col w-full bg-white shadow-2xl rounded-2xl max-h-[94vh] focus:outline-none", { md: "max-w-md", lg: "max-w-2xl", xl: "max-w-4xl" }[size])}>
        <div className="flex items-start justify-between gap-3 px-5 py-3.5 border-b border-[#E2E8F0]">
          <div className="min-w-0"><h3 className="m-0 text-lg font-bold text-[#201D4D]">{title}</h3>{subtitle && <div className="text-xs text-[#64748B] mt-0.5">{subtitle}</div>}</div>
          <button type="button" onClick={onClose} aria-label="Close" className="p-1 rounded text-[#64748B] hover:bg-slate-100"><X size={18} /></button>
        </div>
        <div className="flex-1 px-5 py-4 overflow-y-auto">{children}</div>
        {footer && <div className="flex flex-wrap justify-end gap-2 px-5 py-3 border-t border-[#E2E8F0]">{footer}</div>}
      </div>
    </div>
  );
};

export const useCall = () => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [fieldErr, setFieldErr] = useState({});
  const run = async (fn, onOk) => {
    if (busy) return;
    setBusy(true); setErr(""); setFieldErr({});
    try { onOk(await fn()); } catch (e) { setErr(e.message || "Something went wrong."); setFieldErr(e.errors || {}); } finally { setBusy(false); }
  };
  return { busy, err, fieldErr, run, setErr, setFieldErr };
};

const initials = (name) => (name || "?").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
export const Avatar = ({ person, size = 34 }) => {
  const [broken, setBroken] = useState(false);
  return person.image && !broken
    ? <img src={`${BASE}${person.image}`} alt="" onError={() => setBroken(true)} className="flex-none object-cover rounded-full" style={{ width: size, height: size }} />
    : <span aria-hidden="true" style={{ width: size, height: size }} className={cx("flex flex-none items-center justify-center rounded-full text-xs font-bold", person.available ? "bg-purple-100 text-[#6d1fc9]" : "bg-slate-100 text-slate-400")}>{person.available ? initials(person.name) : "–"}</span>;
};
export const Thumb = ({ item, size = 44 }) => {
  const [broken, setBroken] = useState(false);
  const src = item.image && (/^https?:/.test(item.image) ? item.image : `${BASE}${item.image}`);
  return src && !broken
    ? <img src={src} alt="" onError={() => setBroken(true)} className="flex-none object-cover rounded-lg" style={{ width: size, height: size }} />
    : <span aria-hidden="true" style={{ width: size, height: size }} className="flex items-center justify-center flex-none rounded-lg bg-slate-100 text-slate-400"><Building2 size={20} /></span>;
};

export const Person = ({ p, compact }) => (
  <div className="flex items-start min-w-0 gap-2">
    <Avatar person={p} />
    <div className="min-w-0 leading-snug">
      <div className={cx("font-semibold truncate", p.available ? "text-[#172033]" : "text-slate-500 italic")} title={p.name}>{p.name}</div>
      {!p.available && <div className="text-xs text-[#64748B]" title={p.id}>Record no longer exists · ref …{p.id.slice(-6)}</div>}
      {p.available && <>
        <div className="text-xs text-[#64748B] truncate" title={p.email}>{p.email || "No e-mail on file"}</div>
        <div className="text-xs text-[#64748B] whitespace-nowrap">{p.mobile || "No mobile on file"}</div>
        {!compact && <div className="flex gap-1 mt-0.5">{p.user_type && <Tag tone="bg-slate-100 text-slate-600">{p.user_type}</Tag>}{p.removed && <Tag>Account deleted</Tag>}</div>}
      </>}
    </div>
  </div>
);
