import React, { useCallback, useEffect, useRef, useState } from "react";
import { MoreVertical, RefreshCw, Search } from "lucide-react";
import { Btn, cx } from "../VirtualTours/tourUi";

// Shared by Customer Feedback, General Settings and Notification Management.
export const BASE = process.env.REACT_APP_API_BASE_URL;

export const makeApi = (prefix) => async (path, body = {}, form = null) => {
  const token = sessionStorage.getItem("token");
  if (!token) throw { message: "Your admin session has expired. Please log in again.", code: "session" };
  const headers = { Authorization: `Token ${token}` };
  if (!form) headers["Content-Type"] = "application/json";
  let res;
  try { res = await fetch(`${BASE}/cust_api/${prefix}/${path}`, { method: "POST", headers, body: form || JSON.stringify(body) }); }
  catch (e) { throw { message: "Cannot reach the server. Check your connection and try again.", code: "network" }; }
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON body */ }
  if (!res.ok || data.status === 0) {
    const message = res.status === 401 ? "Your admin session has expired. Please log in again." : res.status === 413 ? "The upload is too large."
      : data.message || (res.status === 403 ? "You do not have permission for this." : res.status >= 500 ? "The server had a problem handling this request. Please try again." : `Request failed (${res.status}).`);
    throw { message, code: res.status === 401 ? "session" : data.code, errors: data.errors, http: res.status };
  }
  return data;
};

export const relogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };
export const when = (v, withTime = true) => (v ? new Date(v).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric", ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: true } : {}) }) : "—");
export const mediaUrl = (src) => (!src ? "" : /^(blob:|data:|https?:)/.test(src) ? src : `${BASE}${src}`);
export const csv = (name, head, rows) => {
  const cell = (x) => { let s = String(x ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return `"${s.replace(/"/g, '""')}"`; };
  const url = URL.createObjectURL(new Blob([`﻿${[head, ...rows].map((l) => l.map(cell).join(",")).join("\r\n")}`], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a"); a.href = url; a.download = `${name}-${new Date().toISOString().slice(0, 10)}.csv`; a.click(); URL.revokeObjectURL(url);
};
export const useDebounced = (value, ms = 350) => { const [v, setV] = useState(value); useEffect(() => { const t = setTimeout(() => setV(value), ms); return () => clearTimeout(t); }, [value, ms]); return v; };

// loads on every change of `key`; stale answers are ignored
export const useLoad = (fn, key) => {
  const [state, setState] = useState({ data: null, loading: true, error: null });
  const [n, setN] = useState(0);
  const seq = useRef(0);
  const call = useRef(fn);
  call.current = fn;
  useEffect(() => {
    const my = ++seq.current;
    setState((s) => ({ ...s, loading: true, error: null }));
    call.current().then((data) => my === seq.current && setState({ data, loading: false, error: null })).catch((error) => my === seq.current && setState((s) => ({ ...s, loading: false, error })));
  }, [key, n]);
  return { ...state, reload: useCallback(() => setN((x) => x + 1), []) };
};

export const Page = ({ title, subtitle, actions, children }) => (
  <div className="w-full max-w-full min-w-0 min-h-screen bg-[#F8FAFC]" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(12px, 1.8vw, 24px) 24px" }}>
    <header className="flex flex-wrap items-start justify-between gap-3 mb-4">
      <div><h2 className="m-0 text-2xl font-bold text-[#201D4D]">{title}</h2><p className="m-0 mt-1 text-sm text-[#64748B]">{subtitle}</p></div>
      <div className="flex flex-wrap items-center gap-2">{actions}</div>
    </header>
    {children}
  </div>
);

export const Stats = ({ cards, active, onPick }) => (
  <div className="grid grid-cols-2 gap-3 mb-4 lg:grid-cols-4">
    {cards.map(([key, label, value, Icon, tone]) => {
      const Tag = onPick ? "button" : "div";
      return (
        <Tag key={key} {...(onPick ? { type: "button", onClick: () => onPick(key), "aria-pressed": active === key } : {})} className={cx("flex items-center gap-3 p-3 text-left bg-white border shadow-sm rounded-2xl transition hover:-translate-y-0.5 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500", active === key ? "border-[#8B2CF5]" : "border-[#E2E8F0]")}>
          <span className={cx("flex items-center justify-center flex-none w-10 h-10 rounded-xl", tone)}><Icon size={19} /></span>
          <span className="min-w-0"><span className="block text-xl font-bold leading-tight break-words text-[#172033]">{value ?? "…"}</span><span className="block text-xs leading-tight text-[#64748B]">{label}</span></span>
        </Tag>
      );
    })}
  </div>
);

export const Tabs = ({ tabs, value, onChange, label }) => (
  <div className="flex gap-1.5 pb-1 mb-3 overflow-x-auto md:flex-wrap md:overflow-visible" role="tablist" aria-label={label}>
    {tabs.map(([k, text, n]) => <button key={k} type="button" role="tab" aria-selected={value === k} onClick={() => onChange(k)} className={cx("flex-none px-3.5 py-1.5 text-sm font-semibold rounded-full border", value === k ? "bg-[#201D4D] border-[#201D4D] text-white" : "bg-white border-[#E2E8F0] text-[#64748B] hover:border-purple-300")}>{text}{n !== undefined && <span className={cx("ml-1.5 text-xs", value === k ? "text-purple-200" : "text-slate-400")}>{n}</span>}</button>)}
  </div>
);

export const SearchBox = ({ value, onChange, placeholder, label = "Search", className = "sm:col-span-2" }) => (
  <label className={cx("flex items-center gap-2 px-3 bg-white border rounded-lg border-[#E2E8F0] focus-within:ring-2 focus-within:ring-purple-300", className)}>
    <Search size={15} className="flex-none text-slate-400" /><input aria-label={label} className="flex-1 min-w-0 py-2 text-sm bg-transparent border-0 outline-none" placeholder={placeholder} value={value} onChange={(e) => onChange(e.target.value)} />
  </label>
);

export const Empty = ({ icon: Icon, title, text, children }) => (
  <div className="px-4 py-14 text-center bg-white border rounded-2xl border-[#E2E8F0]">
    <span className="flex items-center justify-center w-16 h-16 mx-auto mb-3 rounded-full bg-purple-50 text-[#8B2CF5]"><Icon size={28} /></span>
    <div className="font-semibold text-[#172033]">{title}</div><div className="max-w-md mx-auto mb-3 text-sm text-[#64748B]">{text}</div>{children}
  </div>
);
export const Failed = ({ error, onRetry }) => (
  <div className="py-12 text-center bg-white border rounded-2xl border-[#E2E8F0]"><div role="alert" className="mb-3 text-[#DC2626]">{error.message}</div>
    {error.code === "session" ? <Btn onClick={relogin}>Log in again</Btn> : <Btn tone="light" onClick={onRetry}><RefreshCw size={14} />Retry</Btn>}</div>
);
export const Skeleton = ({ rows = 5 }) => <div data-testid="skeleton" className="p-4 bg-white border rounded-2xl border-[#E2E8F0]">{Array.from({ length: rows }, (_, i) => <div key={i} className="h-10 mb-3 rounded-lg bg-slate-100 animate-pulse" />)}</div>;

export const Pager = ({ meta, onPage, onSize }) => (
  <div className="flex flex-wrap items-center justify-between gap-3 mt-3 text-sm text-[#64748B]">
    <span>{meta.total ? `Showing ${(meta.page - 1) * meta.page_size + 1}–${Math.min(meta.page * meta.page_size, meta.total)} of ${meta.total}` : "0 records"}</span>
    <span className="flex items-center gap-2">
      {onSize && <label className="flex items-center gap-1">Rows<select aria-label="Rows per page" className="px-2 py-1 border rounded border-[#E2E8F0]" value={meta.page_size} onChange={(e) => onSize(Number(e.target.value))}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select></label>}
      <Btn tone="light" small disabled={meta.page <= 1} onClick={() => onPage(meta.page - 1)}>Previous</Btn>Page {meta.page} / {meta.pages}<Btn tone="light" small disabled={meta.page >= meta.pages} onClick={() => onPage(meta.page + 1)}>Next</Btn>
    </span>
  </div>
);

export const TableShell = ({ columns, minWidth = 1200, children }) => (
  <div className="overflow-auto bg-white border rounded-2xl border-[#E2E8F0] max-h-[70vh]">
    <table className="w-full text-[13px] text-left" style={{ borderCollapse: "separate", borderSpacing: 0, minWidth }}>
      <thead><tr>{columns.map((c) => <th key={c} scope="col" className={cx("sticky top-0 z-10 px-2 py-3 text-[11px] font-bold uppercase align-bottom bg-[#F1F3F9] text-[#475569] border-b border-[#E2E8F0]", c === "Actions" && "right-0 z-20 text-center")}>{c}</th>)}</tr></thead>
      <tbody>{children}</tbody>
    </table>
  </div>
);
export const Td = ({ children, className = "", actions }) => <td className={cx("px-2 py-3 align-top border-b border-slate-100", actions && "sticky right-0 text-center bg-white border-l group-hover:bg-[#faf6ff]", className)}>{children}</td>;

const Menu = ({ items, anchor, onClose }) => {
  const ref = useRef(null);
  useEffect(() => {
    ref.current?.querySelector("button")?.focus();
    const out = (e) => ref.current && !ref.current.contains(e.target) && onClose();
    const key = (e) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); const all = [...ref.current.querySelectorAll("button")]; all[(all.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : all.length - 1)) % all.length]?.focus(); }
    };
    const scroll = (e) => !ref.current?.contains(e.target) && onClose();
    document.addEventListener("mousedown", out); document.addEventListener("keydown", key); window.addEventListener("scroll", scroll, true);
    return () => { document.removeEventListener("mousedown", out); document.removeEventListener("keydown", key); window.removeEventListener("scroll", scroll, true); };
  }, [onClose]);
  const top = Math.max(8, Math.min(anchor.bottom + 4, window.innerHeight - items.length * 36 - 20));
  return (
    <div ref={ref} role="menu" data-row-menu="" style={{ position: "fixed", top, left: Math.max(8, anchor.right - 240), width: 240, maxHeight: "calc(100vh - 16px)" }} className="z-[1040] py-1.5 overflow-y-auto bg-white border border-[#E2E8F0] rounded-xl shadow-xl">
      {items.map(([label, Icon, run, danger]) => <button key={label} role="menuitem" type="button" onClick={() => { onClose(); run(); }} className={cx("flex items-center w-full gap-3 px-4 py-2 text-sm text-left hover:bg-purple-50 focus:bg-purple-50 focus:outline-none", danger ? "text-[#DC2626]" : "text-[#172033]")}><Icon size={15} />{label}</button>)}
    </div>
  );
};
export const useMenu = () => {
  const [menu, setMenu] = useState(null);
  const close = useCallback(() => setMenu(null), []);
  const dots = (name, items) => <button type="button" aria-label={`Actions for ${name}`} aria-haspopup="menu" className="p-1.5 rounded-lg text-[#64748B] hover:bg-purple-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500"
    onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ items, anchor: { bottom: r.bottom, right: r.right } }); }}><MoreVertical size={17} /></button>;
  return { dots, node: menu && <Menu {...menu} onClose={close} /> };
};

const TONES = { green: "bg-green-50 text-green-700 ring-green-200", orange: "bg-orange-50 text-orange-700 ring-orange-200", red: "bg-red-50 text-red-700 ring-red-200", blue: "bg-blue-50 text-blue-700 ring-blue-200", slate: "bg-slate-100 text-slate-600 ring-slate-300", purple: "bg-purple-50 text-[#6d1fc9] ring-purple-200", amber: "bg-amber-50 text-amber-800 ring-amber-300", cyan: "bg-cyan-50 text-cyan-700 ring-cyan-200" };
export const Pill = ({ tone = "slate", children }) => <span className={cx("inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-bold rounded-full ring-1 ring-inset whitespace-nowrap", TONES[tone])}>{children}</span>;
export const Panel = ({ title, children, className = "" }) => <section className={cx("p-4 bg-white border shadow-sm rounded-2xl border-[#E2E8F0]", className)}>{title && <h4 className="m-0 mb-3 text-sm font-bold text-[#201D4D]">{title}</h4>}{children}</section>;
