import React, { useCallback, useEffect, useRef, useState } from "react";
import { CalendarClock, Copy, Gift, ImagePlus, Star, Trash2, UploadCloud } from "lucide-react";
import { toast } from "react-toastify";
import { Btn, cx } from "../VirtualTours/tourUi";

// API client, formatting, badges, cards, the coupon ticket, the customer-site previews and the image picker.
export const BASE = process.env.REACT_APP_API_BASE_URL;

async function call(prefix, path, body, form) {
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
      : data.message || (res.status >= 500 ? "The server had a problem handling this request. Please try again." : `Request failed (${res.status}).`);
    throw { message, code: res.status === 401 ? "session" : data.code, errors: data.errors, http: res.status };
  }
  return data;
}
export const api = (path, body = {}, form = null) => call("admin_offers", path, body, form);
export const findUsers = (search) => call("admin_users", "list", { search, page_size: 10 });

export const minorText = (v) => `₹${((v || 0) / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
export const rupees = (v) => `₹${Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
export const when = (v, withTime = true) => (v ? new Date(v).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric", ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: true } : {}) }) : "—");
export const imageUrl = (src) => (!src ? "" : /^(blob:|data:|https?:)/.test(src) ? src : `${BASE}${src}`);
export const labelOf = (o) => {
  const v = Number(o.discount_value);
  if (o.discount_type === "percentage" && v) return `${v}% OFF`;
  if (o.discount_type === "fixed" && v) return `${rupees(v)} OFF`;
  return "";
};
// Same integer-paise arithmetic as the server; only used to show an example while typing.
export const discountOn = (o, price) => {
  const base = Math.round(Number(price || 0) * 100);
  let d = o.discount_type === "percentage" ? Math.round((base * Number(o.discount_value || 0)) / 100) : o.discount_type === "fixed" ? Math.round(Number(o.discount_value || 0) * 100) : 0;
  if (Number(o.max_discount) > 0) d = Math.min(d, Math.round(Number(o.max_discount) * 100));
  return Math.max(0, Math.min(d, base)) / 100;
};
export const copyText = async (text) => { try { await navigator.clipboard.writeText(text); toast.success(`${text} copied.`); } catch (e) { window.prompt("Copy:", text); } };
export const csv = (name, head, rows) => {
  const cell = (x) => { let s = String(x ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return `"${s.replace(/"/g, '""')}"`; };
  const url = URL.createObjectURL(new Blob([`﻿${[head, ...rows].map((l) => l.map(cell).join(",")).join("\r\n")}`], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a"); a.href = url; a.download = `${name}-${new Date().toISOString().slice(0, 10)}.csv`; a.click(); URL.revokeObjectURL(url);
};

const TONE = { green: "bg-green-50 text-green-700 ring-green-200", orange: "bg-orange-50 text-orange-700 ring-orange-200", red: "bg-red-50 text-red-700 ring-red-200", blue: "bg-blue-50 text-blue-700 ring-blue-200", slate: "bg-slate-100 text-slate-600 ring-slate-300", purple: "bg-purple-50 text-[#6d1fc9] ring-purple-200", amber: "bg-amber-50 text-amber-800 ring-amber-300" };
export const Pill = ({ tone = "slate", children }) => <span className={cx("inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-bold rounded-full ring-1 ring-inset whitespace-nowrap", TONE[tone])}>{children}</span>;
const APPROVAL = { approved: ["green", "Approved"], pending: ["orange", "Pending"], rejected: ["red", "Rejected"] };
const PUB = { live: ["green", "Active"], scheduled: ["blue", "Scheduled"], expired: ["slate", "Expired"], inactive: ["amber", "Inactive"], unpublished: ["slate", "Not published"], archived: ["slate", "Archived"] };
export const Approval = ({ v }) => <Pill tone={APPROVAL[v]?.[0]}>{APPROVAL[v]?.[1] || v}</Pill>;
export const Publication = ({ v }) => <Pill tone={PUB[v]?.[0]}>{PUB[v]?.[1] || v}</Pill>;
export const remaining = (o) => (o.publication === "expired" ? "Expired" : !o.end_at ? "No expiry" : o.days_left === null ? "Expired" : o.days_left === 0 ? "Ends today" : `${o.days_left} day${o.days_left === 1 ? "" : "s"} left`);

export const Banner = ({ src, name, className = "h-40" }) => {
  const [broken, setBroken] = useState("");
  const url = imageUrl(src);
  return (
    <div className={cx("relative flex items-center justify-center overflow-hidden bg-gradient-to-br from-[#201D4D] to-[#3b2f80]", className)}>
      {url && broken !== url ? <img src={url} alt={name || "Offer banner"} loading="lazy" onError={() => setBroken(url)} className="object-cover w-full h-full" />
        : <span className="flex flex-col items-center gap-1 text-purple-200" role="img" aria-label="No offer image"><Gift size={34} strokeWidth={1.4} /><span className="text-[11px]">{src ? "Image unavailable" : "No image"}</span></span>}
    </div>
  );
};

export const OfferCard = ({ o, menu, onOpen }) => (
  <article className="flex flex-col h-full overflow-hidden bg-white border shadow-sm rounded-2xl border-[#E2E8F0] transition hover:-translate-y-0.5 hover:shadow-md">
    <div className="relative">
      <button type="button" onClick={() => onOpen(o)} aria-label={`View ${o.offer_name}`} className="block w-full"><Banner src={o.offer_img} name={o.offer_name} className="h-40" /></button>
      {o.discount_label && <span className="absolute px-2.5 py-1 text-xs font-extrabold text-white rounded-full shadow top-2 left-2 bg-[#8B2CF5]">{o.discount_label}</span>}
      {o.is_featured && <span className="absolute bottom-2 left-2"><Pill tone="amber"><Star size={11} fill="currentColor" />Featured</Pill></span>}
      <div className="absolute top-2 right-2">{menu}</div>
    </div>
    <div className="flex flex-col flex-1 p-4">
      <h3 className="m-0 text-base font-bold leading-snug break-words text-[#201D4D]">{o.offer_name}</h3>
      <div className="text-xs font-semibold text-[#64748B] mt-0.5">{o.category}{o.coupon_code && ` · Code ${o.coupon_code}`}</div>
      <p className="flex-1 mt-2 mb-3 text-sm break-words text-[#475569]">{o.offer_description}</p>
      <div className="flex flex-wrap gap-1.5 mb-2"><Approval v={o.approval} /><Publication v={o.publication} /></div>
      {o.warning && <div className="px-2 py-1 mb-2 text-[11px] rounded bg-amber-50 text-amber-800">{o.warning}</div>}
      <div className="grid grid-cols-2 gap-1 pt-2 text-xs border-t text-[#64748B] border-[#E2E8F0]">
        <span>Starts: {o.start_at ? when(o.start_at, false) : "Immediately"}</span><span>Expires: {o.end_at ? when(o.end_at, false) : "No expiry"}</span>
        <span className="flex items-center gap-1 font-semibold text-[#172033]"><CalendarClock size={12} />{remaining(o)}</span><span>{o.redemptions} redeemed · {o.bookings} booking(s)</span>
        <span className="col-span-2">Created by {o.created_by}</span>
      </div>
    </div>
  </article>
);

export const CouponTicket = ({ c, menu }) => (
  <article className="relative flex h-full overflow-hidden bg-white border shadow-sm rounded-2xl border-[#E2E8F0] transition hover:shadow-md">
    <div className="flex flex-col items-center justify-center flex-none w-28 px-2 text-center text-white bg-[#201D4D] border-r-2 border-dashed border-white">
      <span className="text-lg font-extrabold leading-tight">{c.discount_label}</span>
      {c.max_discount && <span className="mt-1 text-[10px] text-purple-200">up to {rupees(c.max_discount)}</span>}
    </div>
    <span aria-hidden="true" className="absolute w-4 h-4 -translate-x-1/2 rounded-full left-28 -top-2 bg-[#F8FAFC]" />
    <span aria-hidden="true" className="absolute w-4 h-4 -translate-x-1/2 rounded-full left-28 -bottom-2 bg-[#F8FAFC]" />
    <div className="flex-1 min-w-0 p-3">
      <div className="flex items-start justify-between gap-2">
        <button type="button" onClick={() => copyText(c.code)} title="Copy code" className="flex items-center gap-1.5 px-2 py-1 font-mono text-sm font-bold border border-dashed rounded-lg text-[#8B2CF5] border-[#8B2CF5] bg-purple-50 break-all">{c.code}<Copy size={13} /></button>
        {menu}
      </div>
      <div className="mt-1.5 font-semibold text-sm text-[#172033] break-words">{c.name}</div>
      <div className="text-xs text-[#64748B] break-words">{c.description}</div>
      <div className="flex flex-wrap gap-1.5 my-2"><Publication v={c.publication} />{c.combinable && <Pill tone="purple">Stackable</Pill>}</div>
      <div className="text-xs text-[#64748B]">{c.min_order && <>Min {rupees(c.min_order)} · </>}Used {c.redemptions}{c.total_limit ? ` / ${c.total_limit}` : ""}{c.reserved ? ` · ${c.reserved} in checkout` : ""} · {c.per_user_limit ? `${c.per_user_limit} per user` : "multi-use"}</div>
      <div className="text-xs text-[#64748B]">{c.start_at ? `From ${when(c.start_at, false)} ` : ""}{c.end_at ? `until ${when(c.end_at)}` : "No expiry"}</div>
    </div>
  </article>
);

// Mirrors the website: red branding; "card" = the homepage offers carousel, "desktop" / "mobile" = the offer lists at those widths.
export const SitePreview = ({ o, mode }) => {
  const row = mode === "desktop";
  return (
    <div className={cx("mx-auto overflow-hidden bg-white border rounded-[14px] border-[#E2E8F0] shadow-[0_4px_18px_rgba(17,24,39,0.08)]", mode === "mobile" ? "max-w-[250px]" : mode === "card" ? "max-w-[300px]" : "max-w-full", row && "sm:flex")}>
      <div className={cx("relative", row && "sm:w-1/2")}>
        <Banner src={o.offer_img} className={mode === "mobile" ? "h-32" : "h-44"} />
        <span className="absolute top-2 left-2 max-w-[80%] truncate px-3 py-1 text-[11px] font-bold text-white rounded-full bg-gradient-to-r from-[#D61F45] to-[#B91C3C]">{labelOf(o) || o.offer_name || "Offer name"}</span>
        {o.is_featured && <span className="absolute px-2 py-0.5 text-[10px] font-bold text-white rounded-full bottom-2 right-2 bg-black/60">★ Featured</span>}
      </div>
      <div className={cx("p-3", row && "sm:w-1/2")}>
        <div className="flex items-start justify-between gap-2"><h4 className="m-0 text-[16px] font-bold text-[#17253a] break-words">{o.offer_name || "Offer name"}</h4>{o.coupon_code && <span className="flex-none px-2 py-0.5 rounded-full bg-[#D61F45]/10 text-[#D61F45] text-[10px] font-semibold">Use {o.coupon_code}</span>}</div>
        <p className="mt-1 mb-1 text-[13px] text-gray-600 break-words">{o.offer_description || "Description"}</p>
        <p className="m-0 text-[11px] text-gray-500">{o.valid_text}</p>
        {o.terms && <p className="mt-1 mb-0 text-[10px] text-gray-400 break-words">T&amp;C: {o.terms}</p>}
        <div className="grid grid-cols-2 gap-2 mt-3 text-[12px] font-semibold text-center"><span className="py-2 text-white rounded-lg bg-[#D61F45]">View Plans</span><span className="py-2 border rounded-lg text-[#D61F45] border-[#D61F45]">View Details</span></div>
      </div>
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ image upload with drag-and-drop and 16:9 crop
const TYPES = ["image/png", "image/jpeg", "image/webp"];
export function cropTo(file, { zoom, x, y }) {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      let w = img.width, h = Math.round((img.width * 9) / 16);
      if (h > img.height) { h = img.height; w = Math.round((img.height * 16) / 9); }
      w /= zoom; h /= zoom;
      const out = document.createElement("canvas");
      out.width = Math.min(1600, Math.round(w)); out.height = Math.round((out.width * 9) / 16);
      out.getContext("2d").drawImage(img, ((img.width - w) * x) / 100, ((img.height - h) * y) / 100, w, h, 0, 0, out.width, out.height);
      URL.revokeObjectURL(url);
      out.toBlob((b) => (b ? resolve(new File([b], `banner.${file.type.split("/")[1]}`, { type: file.type })) : reject(new Error("crop failed"))), file.type, 0.9);
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("The image could not be read.")); };
    img.src = url;
  });
}

export const ImagePicker = ({ existing, maxMb, onChange, error }) => {
  const [raw, setRaw] = useState(null);
  const [crop, setCrop] = useState({ on: false, zoom: 1, x: 50, y: 50 });
  const [removed, setRemoved] = useState(false);
  const [preview, setPreview] = useState("");
  const [local, setLocal] = useState("");
  const [over, setOver] = useState(false);
  const input = useRef(null);
  const notify = useRef(onChange);
  notify.current = onChange;
  const pick = useCallback((f) => {
    if (!f) return;
    if (!TYPES.includes(f.type)) return setLocal("Choose a PNG, JPG or WebP image.");
    if (f.size > maxMb * 1024 * 1024) return setLocal(`The image must be ${maxMb} MB or smaller.`);
    setLocal(""); setRemoved(false); setRaw(f); setCrop({ on: false, zoom: 1, x: 50, y: 50 });
    return undefined;
  }, [maxMb]);
  useEffect(() => {
    let live = true, url = "";
    if (!raw) { setPreview(removed ? "" : existing || ""); notify.current({ file: null, remove: removed, preview: removed ? "" : existing || "" }); return undefined; }
    (crop.on ? cropTo(raw, crop) : Promise.resolve(raw)).then((file) => { if (!live) return; url = URL.createObjectURL(file); setPreview(url); notify.current({ file, remove: false, preview: url }); }).catch((e) => setLocal(e.message));
    return () => { live = false; if (url) setTimeout(() => URL.revokeObjectURL(url), 1000); };
  }, [raw, crop, removed, existing]);
  return (
    <div className="mb-3">
      <div className="mb-1 text-sm font-medium text-[#172033]">Offer Banner Image</div>
      <div role="button" tabIndex={0} aria-label="Upload offer image" onClick={() => input.current.click()} onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), input.current.click())}
        onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files[0]); }} data-testid="dropzone"
        className={cx("flex flex-col items-center justify-center gap-1 p-3 text-center border-2 border-dashed rounded-xl cursor-pointer", over ? "border-[#8B2CF5] bg-purple-50" : "border-[#E2E8F0] bg-[#F8FAFC]")}>
        {preview ? <img src={imageUrl(preview)} alt="Selected banner" className="object-contain max-h-36" /> : <ImagePlus size={28} className="text-slate-400" />}
        <span className="flex items-center gap-1 text-xs text-[#64748B]"><UploadCloud size={13} />Drag and drop or click to {preview ? "replace" : "upload"} · PNG, JPG, WebP up to {maxMb} MB</span>
      </div>
      <input ref={input} type="file" accept={TYPES.join(",")} className="hidden" onChange={(e) => { pick(e.target.files[0]); e.target.value = ""; }} />
      <div className="flex flex-wrap items-center gap-3 mt-2 text-xs text-[#64748B]">
        {raw && <label className="flex items-center gap-1"><input type="checkbox" checked={crop.on} onChange={(e) => setCrop({ ...crop, on: e.target.checked })} />Crop to banner (16:9)</label>}
        {raw && crop.on && [["zoom", "Zoom", 1, 3, 0.1], ["x", "Left–right", 0, 100, 1], ["y", "Up–down", 0, 100, 1]].map(([k, l, min, max, step]) => <label key={k} className="flex items-center gap-1">{l}<input type="range" min={min} max={max} step={step} value={crop[k]} onChange={(e) => setCrop({ ...crop, [k]: Number(e.target.value) })} /></label>)}
        {preview && <Btn tone="light" small onClick={() => { setRaw(null); setRemoved(Boolean(existing)); }}><Trash2 size={13} />Remove image</Btn>}
      </div>
      {(local || error) && <div role="alert" className="mt-1 text-xs text-red-600">{local || error}</div>}
    </div>
  );
};
