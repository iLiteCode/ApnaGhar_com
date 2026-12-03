import React, { useState } from "react";
import { Check, Crown, Home, Layers, Star } from "lucide-react";
import { cx } from "../VirtualTours/tourUi";

// Shared API client, formatting and the two plan card looks (admin catalogue + customer-site preview).
export const BASE = process.env.REACT_APP_API_BASE_URL;

export async function api(path, body = {}, form = null) {
  const token = sessionStorage.getItem("token");
  if (!token) throw { message: "Your admin session has expired. Please log in again.", code: "session" };
  const headers = { Authorization: `Token ${token}` };
  if (!form) headers["Content-Type"] = "application/json";
  let res;
  try {
    res = await fetch(`${BASE}/cust_api/admin_plans/${path}`, { method: "POST", headers, body: form || JSON.stringify(body) });
  } catch (e) {
    throw { message: "Cannot reach the server. Check your connection and try again.", code: "network" };
  }
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON body */ }
  if (!res.ok || data.status === 0) {
    const message = res.status === 401 ? "Your admin session has expired. Please log in again."
      : res.status === 413 ? "The upload is too large." : data.message || (res.status >= 500 ? "The server had a problem handling this request. Please try again." : `Request failed (${res.status}).`);
    throw { message, code: res.status === 401 ? "session" : data.code, errors: data.errors, http: res.status };
  }
  return data;
}

export const rupees = (v) => `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
export const fromMinor = (v) => rupees((v || 0) / 100);
export const fmtDay = (v) => (v ? new Date(v.length === 10 ? `${v}T12:00:00Z` : v).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric", timeZone: "Asia/Kolkata" }) : "—");
export const validityText = (n, unit) => { const word = { Days: "day", Month: "month", Year: "year" }[unit] || unit; return `${n || "—"} ${word}${Number(n) === 1 ? "" : "s"}`; };
export const USER_TYPE_LABEL = { Owner: "Owner / Buyer / Tenant", Agent: "Agent", Builder: "Builder / Developer", Cp: "Channel Partner" };
export const audience = (list) => (list?.length ? list.map((x) => USER_TYPE_LABEL[x] || x).join(", ") : "All customers");

// Same arithmetic as the server (integer paise, half-up), only for showing the result while typing.
export const finalPrice = (price, discount) => {
  const p = Math.round(Number(price || 0) * 100);
  const d = Math.round(Number(discount || 0) * 100);
  if (!Number.isFinite(p) || !Number.isFinite(d) || p < 0 || d < 0 || d > 10000) return null;
  return Math.round((p * (10000 - d)) / 10000) / 100;
};

export const THEMES = {
  blue: { label: "Soft blue", head: "bg-gradient-to-br from-sky-50 to-blue-100 text-[#172033]", accent: "text-blue-600", ring: "border-blue-200", chip: "bg-white/80 text-blue-700", Icon: Home },
  purple: { label: "Purple & indigo", head: "bg-gradient-to-br from-[#8B2CF5] to-[#4f46e5] text-white", accent: "text-[#8B2CF5]", ring: "border-purple-200", chip: "bg-white/20 text-white", Icon: Layers },
  gold: { label: "Navy & gold", head: "bg-gradient-to-br from-[#201D4D] to-[#2f2a6b] text-white", accent: "text-[#a97c0a]", ring: "border-[#D4A017]/50", chip: "bg-[#D4A017]/20 text-[#f4d46b]", Icon: Crown },
};
export const themeOf = (p) => {
  if (THEMES[p.theme]) return p.theme;
  const n = (p.plan_name || "").toLowerCase();
  return n.includes("premium") ? "gold" : n.includes("standard") ? "purple" : "blue";
};

export const imageUrl = (src) => (!src ? "" : /^(blob:|data:|https?:)/.test(src) ? src : `${BASE}${src}`);

export const PlanBanner = ({ plan, className = "h-32" }) => {
  const [broken, setBroken] = useState("");
  const t = THEMES[themeOf(plan)];
  const src = imageUrl(plan.plan_image);
  return (
    <div className={cx("relative flex items-center justify-center overflow-hidden", t.head, className)}>
      {src && broken !== src
        ? <img src={src} alt={`${plan.plan_name || "Plan"} banner`} onError={() => setBroken(src)} className="object-contain w-full h-full" />
        : <t.Icon size={46} strokeWidth={1.4} className={themeOf(plan) === "gold" ? "text-[#D4A017]" : "opacity-80"} aria-label="Plan icon" />}
    </div>
  );
};

export const Chip = ({ tone = "slate", children }) => (
  <span className={cx("inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-bold rounded-full whitespace-nowrap",
    { green: "bg-green-50 text-green-700", red: "bg-red-50 text-red-700", slate: "bg-slate-100 text-slate-600", amber: "bg-amber-50 text-amber-800", purple: "bg-purple-50 text-[#6d1fc9]", blue: "bg-blue-50 text-blue-700", gold: "bg-[#D4A017] text-white" }[tone])}>{children}</span>
);
export const StatusChip = ({ p }) => (p.archived ? <Chip tone="slate">Archived</Chip> : p.status === "Active" ? <Chip tone="green">Active</Chip> : <Chip tone="amber">Inactive</Chip>);

export const PlanCard = ({ plan, menu }) => {
  const t = THEMES[themeOf(plan)];
  const off = Number(plan.offer_percentage) > 0;
  return (
    <article className={cx("flex flex-col h-full overflow-hidden bg-white border rounded-2xl shadow-sm transition hover:-translate-y-0.5 hover:shadow-md", t.ring, plan.archived && "opacity-75")}>
      <div className="relative">
        <PlanBanner plan={plan} className="h-32" />
        {plan.is_recommended && <span className="absolute top-2 left-2"><Chip tone="gold"><Star size={11} fill="currentColor" />Recommended</Chip></span>}
        {menu && <div className="absolute top-2 right-2">{menu}</div>}
      </div>
      <div className="flex flex-col flex-1 p-4">
        <div className="flex items-start justify-between gap-2">
          <h3 className="m-0 text-lg font-bold leading-snug text-[#201D4D]">{plan.plan_name}</h3>
          <StatusChip p={plan} />
        </div>
        <div className="text-xs font-semibold mt-0.5 text-[#64748B]">{plan.category_type} · {audience(plan.target_user_types)}</div>
        <p className="mt-2 mb-3 text-sm text-[#64748B] line-clamp-2" title={plan.description}>{plan.description}</p>
        <div className="flex flex-wrap items-end gap-2">
          <span className={cx("text-3xl font-extrabold leading-none", t.accent)}>{plan.is_free ? "Free" : rupees(plan.final_price)}</span>
          {off && !plan.is_free && <><span className="text-sm line-through text-slate-400">{rupees(plan.plan_price)}</span><Chip tone="green">{plan.offer_percentage}% off</Chip></>}
        </div>
        <div className="mt-1 text-xs text-[#64748B]">Valid for {validityText(plan.validity, plan.validity_unit)}{!plan.renewable && " · one-time purchase"}</div>
        <ul className="flex-1 p-0 mt-3 mb-3 list-none">
          {plan.benefits.map((b) => <li key={b.category} className="flex gap-2 mb-1 text-sm font-semibold text-[#172033]"><Check size={16} className={cx("flex-none mt-0.5", t.accent)} />{b.units} {b.label.toLowerCase()}</li>)}
          {plan.features.map((f, i) => <li key={`${f}-${i}`} className="flex gap-2 mb-1 text-sm text-[#475569]"><Check size={16} className="flex-none mt-0.5 text-slate-300" />{f}</li>)}
        </ul>
        <div className="grid grid-cols-2 gap-2 pt-3 border-t border-[#E2E8F0]">
          <div><div className="text-lg font-bold text-[#172033]">{plan.subscribers}</div><div className="text-[11px] text-[#64748B]">Total subscribers</div></div>
          <div><div className="text-lg font-bold text-[#16A34A]">{plan.active_subscribers}</div><div className="text-[11px] text-[#64748B]">Active subscribers</div></div>
        </div>
        <div className="mt-2 text-[11px] text-slate-400">Created {fmtDay(plan.created_at)} · Updated {plan.updated_at ? fmtDay(plan.updated_at) : "not since creation"}</div>
      </div>
    </article>
  );
};

// Mirrors the plan card of the customer website (dashboard/Subscription.js): red theme, image left, price and validity tiles.
export const CustomerPreview = ({ plan }) => {
  const off = Number(plan.offer_percentage) > 0 && !plan.is_free;
  const src = imageUrl(plan.plan_image);
  return (
    <div className="relative flex flex-col gap-3 p-3 bg-white border rounded-2xl border-[#FDE8EC] shadow-[0_8px_24px_rgba(214,31,69,0.08)]">
      <div className="relative w-full h-36 overflow-hidden rounded-xl bg-[#FFF1F4] flex items-center justify-center">
        {src ? <img src={src} alt="" className="object-cover w-full h-full" /> : <Crown size={44} className="text-[#D61F45] opacity-60" />}
        {off && <span className="absolute px-2 py-0.5 text-[11px] font-bold text-white rounded-md top-2 left-2 bg-[#D61F45]">{plan.offer_percentage}% OFF</span>}
        {plan.is_recommended && <span className="absolute px-2 py-0.5 text-[11px] font-bold text-white rounded-md top-2 right-2 bg-[#17253a]">★ Recommended</span>}
      </div>
      <div>
        <h4 className="m-0 text-[17px] font-bold text-[#17253a] break-words">{plan.plan_name || "Plan name"}</h4>
        <p className="m-0 mt-0.5 text-[13px] text-gray-500">{plan.category_type}{plan.no_of_units ? ` · ${plan.no_of_units} units` : ""}</p>
        <div className="grid grid-cols-2 gap-2 mt-2">
          <div className="px-3 py-2 rounded-xl bg-[#FFF7F9]"><p className="m-0 text-[11px] text-gray-500">Price</p>
            <p className="m-0 text-[17px] font-extrabold text-[#D61F45]">{rupees(plan.final_price)}{off && <span className="ml-1 text-[12px] font-medium text-gray-400 line-through">{rupees(plan.plan_price)}</span>}</p></div>
          <div className="px-3 py-2 rounded-xl bg-[#FFF7F9]"><p className="m-0 text-[11px] text-gray-500">Validity</p><p className="m-0 text-[15px] font-bold text-[#17253a]">{plan.validity || "—"} {plan.validity_unit}</p></div>
        </div>
        <div className="mt-2 py-2 text-center text-[14px] font-semibold text-white rounded-xl bg-gradient-to-r from-[#D61F45] to-[#B91C3C]">{plan.is_free ? "Activate Free Plan" : "Pay Now"}</div>
        <div className="p-3 mt-2 rounded-xl bg-[#FFF7F9] border border-[#FDE8EC]">
          <p className="m-0 text-[12px] font-bold text-[#17253a]">Features</p>
          <p className="m-0 mt-1 text-[13px] text-gray-600 whitespace-pre-line break-words">{plan.features?.filter(Boolean).join("\n") || "—"}</p>
          {plan.description && <><p className="m-0 mt-2 text-[12px] font-bold text-[#17253a]">Description</p><p className="m-0 mt-1 text-[13px] text-gray-600 break-words">{plan.description}</p></>}
        </div>
      </div>
    </div>
  );
};
