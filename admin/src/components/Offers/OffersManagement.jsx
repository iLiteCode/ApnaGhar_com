import React, { useCallback, useEffect, useRef, useState } from "react";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import {
  Archive, ArchiveRestore, BadgeCheck, BarChart3, CalendarClock, CalendarPlus, CalendarX, CheckCircle2, ChevronDown, ChevronUp, ChevronsUpDown, Copy, Download, Eye, Gift, Hourglass,
  IndianRupee, LayoutGrid, List, MoreVertical, PauseCircle, Pencil, PlayCircle, Plus, Receipt, RefreshCw, Search, Send, Settings2, Smartphone, Star, StarOff, Tag, Ticket, Trash2, XCircle,
} from "lucide-react";
import { Btn, cx, ErrBox, inputCls, Modal, useCall } from "../VirtualTours/tourUi";
import { api, Approval, Banner, copyText, CouponTicket, csv, minorText, OfferCard, Publication, remaining, rupees, when } from "./offerUi";
import { CouponForm, OfferForm } from "./OfferForms";
import { Analytics, ConfirmAction, DetailsModal, exportRedemptions, NotifyModal, PreviewModal, RedemptionTable, SettingsModal } from "./OfferPanels";
import { useModuleCan } from "../../NavAccess";

const TABS = [["all", "All Offers"], ["active", "Active Offers"], ["pending", "Pending Approval"], ["scheduled", "Scheduled"], ["expired", "Expired"], ["rejected", "Rejected"],
  ["inactive", "Inactive"], ["coupons", "Coupons"], ["archived", "Archived"], ["redemptions", "Redemption History"], ["analytics", "Analytics"]];
const EMPTY = { search: "", category: "", approval: "", publication: "", discount_type: "", user_type: "", city: "", start_from: "", expiry_to: "", created_by: "" };
const SORTS = [["newest", "Newest"], ["oldest", "Oldest"], ["expiry", "Expiry date"], ["discount", "Highest discount"], ["redeemed", "Most redeemed"], ["priority", "Priority"], ["start", "Start date"], ["name_asc", "Name A–Z"], ["name_desc", "Name Z–A"]];
const COLUMNS = [["Sr. No."], ["Offer Image"], ["Offer Name", "name_asc", "name_desc"], ["Offer Category"], ["Discount", "discount"], ["Coupon Code"], ["Start Date", "start"], ["Expiry Date", "expiry"], ["Usage", "redeemed"], ["Approval"], ["Publication"], ["Created By", "newest", "oldest"], ["Actions"]];

const offerActions = (o, viewer, settings, may) => {
  const a = [["view", Eye, "View Details"]];
  if (o.publication !== "archived") {
    if (may.edit) a.push(["edit", Pencil, "Edit Offer"]);
    if (may.approve && o.approval !== "approved") a.push(["approve", CheckCircle2, "Approve Offer"]);
    if (may.reject && o.approval !== "rejected") a.push(["reject", XCircle, "Reject Offer"]);
    if (may.edit) a.push(o.is_active ? ["deactivate", PauseCircle, "Deactivate Offer"] : ["activate", PlayCircle, "Activate Offer"], ["schedule", CalendarPlus, "Schedule Offer"]);
    if (may.create) a.push(["duplicate", Copy, "Duplicate Offer"]);
    if (may.edit) a.push(o.is_featured ? ["unfeature", StarOff, "Remove Featured Status"] : ["feature", Star, "Mark as Featured"]);
  }
  a.push(["preview", Smartphone, "Preview Offer"], ["stats", BarChart3, "View Analytics"], ["history", Receipt, "View Redemption History"]);
  if (viewer?.is_superuser && o.publication === "live" && (settings?.promo_email || settings?.promo_sms)) a.push(["notify", Send, "Notify Opted-in Customers"]);
  if (may.delete) a.push(o.publication === "archived" ? ["restore", ArchiveRestore, "Restore Offer"] : ["archive", Archive, "Archive Offer"]);
  if (viewer?.is_superuser && o.source === "admin" && !o.redemptions && !o.bookings) a.push(["delete", Trash2, "Delete Offer"]);
  return a;
};
const couponActions = (c, may) => {
  const a = [["copy", Copy, "Copy Code"]];
  if (may.edit && !c.archived) a.push(["editc", Pencil, "Edit Coupon"], c.is_active ? ["deactivate", PauseCircle, "Deactivate Coupon"] : ["activate", PlayCircle, "Activate Coupon"]);
  if (may.create && !c.archived) a.push(["duplicate", Copy, "Duplicate Coupon"]);
  a.push(["usage", Receipt, "View Usage History"]);
  if (may.delete) a.push(c.archived ? ["restore", ArchiveRestore, "Restore Coupon"] : ["archive", Archive, "Archive Coupon"]);
  return a;
};

const Menu = ({ items, anchor, onPick, onClose }) => {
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
    <div ref={ref} role="menu" data-offer-menu="" style={{ position: "fixed", top, left: Math.max(8, anchor.right - 250), width: 250, maxHeight: "calc(100vh - 16px)" }} className="z-[1040] py-1.5 overflow-y-auto bg-white border border-[#E2E8F0] rounded-xl shadow-xl">
      {items.map(([k, Icon, label]) => <button key={k} role="menuitem" type="button" onClick={() => { onClose(); onPick(k); }} className={cx("flex items-center w-full gap-3 px-4 py-2 text-sm text-left hover:bg-purple-50 focus:bg-purple-50 focus:outline-none", ["delete", "archive", "reject"].includes(k) ? "text-[#DC2626]" : "text-[#172033]")}><Icon size={15} />{label}</button>)}
    </div>
  );
};

const CouponConfirm = ({ coupon, action, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  const title = `${action[0].toUpperCase()}${action.slice(1)} Coupon`;
  const text = { activate: "Eligible customers can use this code.", deactivate: "The code stops working immediately. Past redemptions are kept.", duplicate: "An inactive copy with a new code is created.", archive: "The code can no longer be used; its history is kept.", restore: "The coupon returns as inactive." }[action];
  return (
    <Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={action === "archive" || action === "deactivate" ? "red" : "primary"} disabled={busy} onClick={() => run(() => api("coupons/action", { coupon_id: coupon._id, action }), onDone)}>{busy ? "Please wait…" : title}</Btn></>}>
      <p className="mb-2 font-mono font-bold text-[#8B2CF5]">{coupon.code}</p><p className="mb-3 text-sm text-[#64748B]">{text}</p><ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const OffersManagement = () => {
  const may = useModuleCan("offers");
  const [tab, setTab] = useState("all");
  const [f, setF] = useState(EMPTY);
  const [sort, setSort] = useState("newest");
  const [search, setSearch] = useState("");
  const [view, setView] = useState(() => localStorage.getItem("offer_view") || "cards");
  const [paging, setPaging] = useState({ page: 1, page_size: 12 });
  const [couponFilter, setCouponFilter] = useState({ status: "current", discount_type: "" });
  const [meta, setMeta] = useState(null);
  const [coupons, setCoupons] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [version, setVersion] = useState(0);
  const [menu, setMenu] = useState(null);
  const [modal, setModal] = useState(null);
  const [details, setDetails] = useState(null);
  const seq = useRef(0);
  const offerTab = !["coupons", "redemptions", "analytics"].includes(tab);

  useEffect(() => { const t = setTimeout(() => setSearch(f.search.trim()), 350); return () => clearTimeout(t); }, [f.search]);
  const key = JSON.stringify({ ...f, search, sort, tab: offerTab ? tab : "all", ...paging });
  const ckey = JSON.stringify({ search, ...couponFilter, ...paging });
  useEffect(() => {
    const my = ++seq.current;
    setLoading(true); setError(null);
    Promise.all([api("list", JSON.parse(key)), tab === "coupons" ? api("coupons", JSON.parse(ckey)) : Promise.resolve(null)])
      .then(([list, c]) => { if (my === seq.current) { setMeta(list); if (c) setCoupons(c); } })
      .catch((e) => my === seq.current && setError(e))
      .finally(() => my === seq.current && setLoading(false));
  }, [key, ckey, tab, version]);

  const refresh = () => setVersion((n) => n + 1);
  const resetPage = () => setPaging((p) => ({ ...p, page: 1 }));
  const set = (k, v) => { setF((p) => ({ ...p, [k]: v })); resetPage(); };
  const pickTab = (t) => { setTab(t); resetPage(); };
  const clear = () => { setF(EMPTY); setSort("newest"); setCouponFilter({ status: "current", discount_type: "" }); resetPage(); };
  const pickView = (v) => { setView(v); localStorage.setItem("offer_view", v); setPaging({ page: 1, page_size: v === "cards" ? 12 : 10 }); };
  const closeMenu = useCallback(() => setMenu(null), []);
  const done = (r) => { toast.success(r.message); setModal(null); refresh(); if (r.offer && details) setDetails(r.offer._id); };
  const relogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };
  const act = (kind, o) => {
    if (kind === "view") return setDetails(o._id);
    if (kind === "edit") return setModal({ kind: "offer", offer: o });
    if (kind === "preview") return setModal({ kind: "preview", offer: o });
    if (kind === "stats") return setModal({ kind: "stats", offer: o });
    if (kind === "history") return setModal({ kind: "history", offer: o });
    if (kind === "notify") return setModal({ kind: "notify", offer: o });
    return setModal({ kind: "confirm", action: kind, offer: o });
  };
  const actCoupon = (kind, c) => {
    if (kind === "copy") return copyText(c.code);
    if (kind === "editc") return setModal({ kind: "coupon", coupon: c });
    if (kind === "usage") return setModal({ kind: "usage", coupon: c });
    return setModal({ kind: "cconfirm", action: kind, coupon: c });
  };
  const exportReport = async () => {
    try {
      if (tab === "redemptions") return toast.success(`Exported ${await exportRedemptions({ status: "redeemed" })} redemption(s).`);
      if (tab === "coupons") {
        const d = await api("coupons", { ...JSON.parse(ckey), page: 1, page_size: 1000 });
        csv("coupons", ["Code", "Name", "Discount", "Min order", "Max discount", "Status", "Used", "Total limit", "Per user", "Start", "Expiry"], d.coupons.map((c) => [c.code, c.name, c.discount_label, c.min_order, c.max_discount, c.publication, c.redemptions, c.total_limit || "unlimited", c.per_user_limit || "unlimited", when(c.start_at), when(c.end_at)]));
        return toast.success(`Exported ${d.total} coupon(s).`);
      }
      const d = await api("list", { ...JSON.parse(key), page: 1, page_size: 1000 });
      csv("offers", ["Offer", "Category", "Description", "Discount", "Coupon", "Start", "Expiry", "Redemptions", "Bookings", "Approval", "Publication", "Created by"], d.offers.map((o) => [o.offer_name, o.category, o.offer_description, o.discount_label, o.coupon_code, when(o.start_at), when(o.end_at), o.redemptions, o.bookings, o.approval, o.publication, o.created_by]));
      return toast.success(`Exported ${d.total} offer(s).`);
    } catch (e) { return toast.error(e.message); }
  };

  const s = meta?.stats;
  const viewer = meta?.viewer;
  const readOnly = !(may.create || may.edit || may.delete || may.approve || may.reject);
  const opt = meta?.options;
  const offers = meta?.offers || [];
  const list = tab === "coupons" ? coupons : meta;
  const cards = [
    ["Total Offers", s?.total, Gift, "bg-purple-50 text-[#8B2CF5]", "all"], ["Active Offers", s?.active, BadgeCheck, "bg-green-50 text-green-600", "active"],
    ["Pending Approval", s?.pending, Hourglass, "bg-orange-50 text-orange-600", "pending"], ["Scheduled Offers", s?.scheduled, CalendarClock, "bg-blue-50 text-blue-600", "scheduled"],
    ["Expired Offers", s?.expired, CalendarX, "bg-slate-100 text-slate-600", "expired"], ["Active Coupons", s?.active_coupons, Ticket, "bg-fuchsia-50 text-fuchsia-600", "coupons"],
    ["Total Redemptions", s?.redemptions, Receipt, "bg-indigo-50 text-indigo-600", "redemptions"], ["Total Discount Given", s && minorText(s.discount_minor), IndianRupee, "bg-emerald-50 text-emerald-600", "analytics"],
  ];
  const dots = (items, onPick, name, light) => <button type="button" aria-label={`Actions for ${name}`} aria-haspopup="menu" className={cx("p-1.5 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500", light ? "bg-white/90 shadow text-[#172033]" : "text-[#64748B] hover:bg-purple-100")}
    onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ items, onPick, anchor: { bottom: r.bottom, right: r.right } }); }}><MoreVertical size={17} /></button>;
  const sel = (k, label, options) => <select aria-label={label} className={inputCls} value={f[k]} onChange={(e) => set(k, e.target.value)}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>;
  const SortHead = ({ label, a, b }) => {
    if (!a) return label;
    const on = sort === a ? "a" : b && sort === b ? "b" : "";
    const Icon = on === "a" ? ChevronUp : on === "b" ? ChevronDown : ChevronsUpDown;
    return <button type="button" className="inline-flex items-center gap-1 font-bold uppercase hover:text-[#8B2CF5]" onClick={() => { setSort(on === "a" && b ? b : a); resetPage(); }}>{label}<Icon size={12} /></button>;
  };
  const filtered = Object.values(f).some(Boolean);

  return (
    <div className="w-full max-w-full min-w-0 min-h-screen bg-[#F8FAFC]" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(12px, 1.8vw, 24px) 24px" }}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      <header className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div><h2 className="m-0 text-2xl font-bold text-[#201D4D]">Offers & Coupons Management</h2><p className="m-0 mt-1 text-sm text-[#64748B]">Create, manage and monitor promotional offers, discount coupons and marketing campaigns.</p></div>
        <div className="flex flex-wrap gap-2">
          <Btn tone="light" onClick={refresh}><RefreshCw size={15} className={loading ? "animate-spin" : ""} />Refresh</Btn>
          <Btn tone="light" onClick={() => pickTab("analytics")}><BarChart3 size={15} />Analytics</Btn>
          {may.export && <Btn tone="light" onClick={exportReport}><Download size={15} />Export Report</Btn>}
          {may.isSuper && <Btn tone="navy" onClick={() => setModal({ kind: "settings" })}><Settings2 size={15} />Offer Settings</Btn>}
          {may.create && <Btn tone="soft" disabled={!viewer} onClick={() => setModal({ kind: "coupon", coupon: null })}><Tag size={15} />Create Coupon</Btn>}
          {may.create && <Btn disabled={!viewer} onClick={() => setModal({ kind: "offer", offer: null })}><Plus size={16} />Create Offer</Btn>}
        </div>
      </header>

      {meta && !meta.settings.offers_enabled && <div className="px-3 py-2 mb-3 text-sm border rounded-lg text-amber-800 bg-amber-50 border-amber-200">Offers are switched off: the website shows none.</div>}
      {viewer && readOnly && <div className="mb-3 text-xs text-[#64748B]">Your account can view offers and coupons but not change them.</div>}

      <div className="grid grid-cols-2 gap-3 mb-4 lg:grid-cols-4">
        {cards.map(([label, value, Icon, tone, target]) => (
          <button key={label} type="button" onClick={() => { clear(); pickTab(target); }} className={cx("flex items-center gap-3 p-3 text-left bg-white border shadow-sm rounded-2xl transition hover:-translate-y-0.5 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500", tab === target ? "border-[#8B2CF5]" : "border-[#E2E8F0]")}>
            <span className={cx("flex items-center justify-center flex-none w-10 h-10 rounded-xl", tone)}><Icon size={19} /></span>
            <span className="min-w-0"><span className="block text-xl font-bold leading-tight break-words text-[#172033]">{value ?? (error ? "—" : "…")}</span><span className="block text-xs leading-tight text-[#64748B]">{label}</span></span>
          </button>
        ))}
      </div>

      <div className="flex gap-1.5 pb-1 mb-3 overflow-x-auto md:flex-wrap md:overflow-visible" role="tablist" aria-label="Offer management">
        {TABS.map(([k, label]) => <button key={k} type="button" role="tab" aria-selected={tab === k} onClick={() => pickTab(k)} className={cx("flex-none px-3.5 py-1.5 text-sm font-semibold rounded-full border", tab === k ? "bg-[#201D4D] border-[#201D4D] text-white" : "bg-white border-[#E2E8F0] text-[#64748B] hover:border-purple-300")}>{label}{s && (k === "coupons" ? ` ${s.coupons}` : k === "redemptions" || k === "analytics" ? "" : ` ${s[k]}`)}</button>)}
      </div>

      {tab === "redemptions" && <RedemptionTable version={version} />}
      {tab === "analytics" && <Analytics version={version} />}

      {(offerTab || tab === "coupons") && (<>
        <section aria-label="Filters" className="p-3 mb-3 bg-white border shadow-sm rounded-2xl border-[#E2E8F0]">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5">
            <label className="flex items-center gap-2 px-3 bg-white border rounded-lg sm:col-span-2 border-[#E2E8F0] focus-within:ring-2 focus-within:ring-purple-300"><Search size={15} className="flex-none text-slate-400" /><input aria-label="Search" className="flex-1 min-w-0 py-2 text-sm bg-transparent border-0 outline-none" placeholder={tab === "coupons" ? "Search by coupon code or name" : "Search by offer name or coupon code"} value={f.search} onChange={(e) => set("search", e.target.value)} /></label>
            {tab === "coupons" ? (<>
              <select aria-label="Coupon status" className={inputCls} value={couponFilter.status} onChange={(e) => { setCouponFilter((p) => ({ ...p, status: e.target.value })); resetPage(); }}>{[["current", "All current"], ["live", "Active"], ["scheduled", "Scheduled"], ["expired", "Expired"], ["inactive", "Inactive"], ["archived", "Archived"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
              <select aria-label="Coupon discount type" className={inputCls} value={couponFilter.discount_type} onChange={(e) => { setCouponFilter((p) => ({ ...p, discount_type: e.target.value })); resetPage(); }}><option value="">Any discount type</option><option value="percentage">Percentage</option><option value="fixed">Fixed amount</option></select>
            </>) : (<>
              {sel("category", "Offer category", [["", "All categories"], ...(opt ? [opt.property_category, ...opt.categories] : []).map((c) => [c, c])])}
              {sel("approval", "Approval status", [["", "Any approval"], ["approved", "Approved"], ["pending", "Pending"], ["rejected", "Rejected"]])}
              {sel("publication", "Publication status", [["", "Any publication"], ["live", "Active"], ["scheduled", "Scheduled"], ["expired", "Expired"], ["inactive", "Inactive"], ["unpublished", "Not published"], ["archived", "Archived"]])}
              {sel("discount_type", "Discount type", [["", "Any discount type"], ["percentage", "Percentage"], ["fixed", "Fixed amount"], ["none", "No discount"]])}
              {sel("user_type", "Target user type", [["", "Any user type"], ["Owner", "Owners / Buyers / Tenants"], ["Agent", "Agents"], ["Builder", "Builders / Developers"], ["Cp", "Channel Partners"]])}
              {sel("city", "City", [["", "Any city"], ...(opt?.cities || []).map((c) => [c, c])])}
              {sel("created_by", "Created by", [["", "Any creator"], ...(opt?.creators || []).map((c) => [c, c])])}
              <label className="flex items-center gap-2 text-xs text-[#64748B]">Starts from<input type="date" aria-label="Start date" className={inputCls} value={f.start_from} onChange={(e) => set("start_from", e.target.value)} /></label>
              <label className="flex items-center gap-2 text-xs text-[#64748B]">Expires by<input type="date" aria-label="Expiry date" className={inputCls} value={f.expiry_to} onChange={(e) => set("expiry_to", e.target.value)} /></label>
              <select aria-label="Sort" className={inputCls} value={sort} onChange={(e) => { setSort(e.target.value); resetPage(); }}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            </>)}
            <Btn tone="light" onClick={clear}>Clear Filters</Btn>
          </div>
        </section>

        <div className="flex items-center justify-between mb-3">
          <span className="text-sm text-[#64748B]">{loading ? "Loading…" : `${list?.total ?? 0} ${tab === "coupons" ? "coupon(s)" : "offer(s)"}`}</span>
          {offerTab && <div className="flex gap-1" role="group" aria-label="View">{[["cards", LayoutGrid, "Card View"], ["table", List, "Table View"]].map(([k, Icon, label]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => pickView(k)} className={cx("flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg", view === k ? "bg-[#201D4D] text-white" : "bg-white border border-[#E2E8F0] text-[#64748B]")}><Icon size={14} />{label}</button>)}</div>}
        </div>

        {loading && <div data-testid="skeleton" className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <div key={i} className="bg-white border h-72 rounded-2xl border-[#E2E8F0] animate-pulse"><div className="h-36 bg-slate-100 rounded-t-2xl" /><div className="w-2/3 h-4 m-4 rounded bg-slate-100" /><div className="w-1/2 h-4 m-4 rounded bg-slate-100" /></div>)}</div>}
        {!loading && error && <div className="py-12 text-center bg-white border rounded-2xl border-[#E2E8F0]"><div role="alert" className="mb-3 text-[#DC2626]">{error.message}</div>{error.code === "session" ? <Btn onClick={relogin}>Log in again</Btn> : <Btn tone="light" onClick={refresh}><RefreshCw size={14} />Retry</Btn>}</div>}
        {!loading && !error && list?.total === 0 && <div className="py-14 text-center bg-white border rounded-2xl border-[#E2E8F0]"><Gift size={30} className="mx-auto mb-2 text-slate-300" /><div className="font-semibold text-[#172033]">{filtered ? "Nothing matches these filters" : tab === "coupons" ? "No coupons yet" : "No offers in this tab"}</div><div className="mb-3 text-sm text-[#64748B]">{filtered ? "Clear the filters and try again." : tab === "coupons" ? "Create a coupon to offer checkout discounts." : "Create an offer or look in another tab."}</div>{filtered && <Btn tone="soft" small onClick={clear}>Clear Filters</Btn>}</div>}

        {!loading && !error && tab === "coupons" && coupons?.total > 0 && <div className="grid grid-cols-1 gap-4 lg:grid-cols-2 2xl:grid-cols-3">{coupons.coupons.map((c) => <CouponTicket key={c._id} c={c} menu={dots(couponActions(c, may), (k) => actCoupon(k, c), c.code)} />)}</div>}
        {!loading && !error && offerTab && meta?.total > 0 && view === "cards" && <div className="grid items-stretch grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">{offers.map((o) => <OfferCard key={o._id} o={o} onOpen={(x) => setDetails(x._id)} menu={dots(offerActions(o, viewer, meta.settings, may), (k) => act(k, o), o.offer_name, true)} />)}</div>}
        {!loading && !error && offerTab && meta?.total > 0 && view === "table" && (
          <div className="overflow-auto bg-white border rounded-2xl border-[#E2E8F0] max-h-[70vh]">
            <table className="w-full text-[13px] text-left min-w-[1350px]" style={{ borderCollapse: "separate", borderSpacing: 0 }}>
              <thead><tr>{COLUMNS.map(([label, a, b]) => <th key={label} className={cx("sticky top-0 z-10 px-2 py-3 text-[11px] font-bold uppercase align-bottom bg-[#F1F3F9] text-[#475569] border-b border-[#E2E8F0]", label === "Actions" && "right-0 z-20 text-center")}><SortHead label={label} a={a} b={b} /></th>)}</tr></thead>
              <tbody>{offers.map((o, i) => (
                <tr key={o._id} className="align-top group hover:bg-purple-50/50">
                  {[<span className="text-[#64748B]">{(meta.page - 1) * meta.page_size + i + 1}</span>, <Banner src={o.offer_img} name={o.offer_name} className="w-20 h-12 rounded-lg [&_span_span]:hidden" />,
                    <div className="w-[230px]"><button type="button" onClick={() => setDetails(o._id)} className="font-semibold text-left break-words text-[#201D4D] hover:underline">{o.offer_name}</button><div className="text-xs break-words text-[#64748B]">{o.offer_description}</div></div>,
                    o.category, o.discount_label || "—", o.coupon_code ? <span className="font-mono font-bold text-[#8B2CF5]">{o.coupon_code}</span> : "—", o.start_at ? when(o.start_at, false) : "Immediately",
                    <>{o.end_at ? when(o.end_at, false) : "No expiry"}<div className="text-xs text-[#64748B]">{remaining(o)}</div></>, <>{o.redemptions}{o.total_limit ? ` / ${o.total_limit}` : ""}<div className="text-xs text-[#64748B]">{o.bookings} booking(s)</div></>,
                    <Approval v={o.approval} />, <Publication v={o.publication} />, o.created_by].map((c, j) => <td key={j} className="px-2 py-3 border-b border-slate-100">{c}</td>)}
                  <td className="sticky right-0 px-2 py-3 text-center bg-white border-b border-l border-slate-100 group-hover:bg-[#faf6ff]">{dots(offerActions(o, viewer, meta.settings, may), (k) => act(k, o), o.offer_name)}</td>
                </tr>))}</tbody>
            </table>
          </div>
        )}
        {!loading && !error && list?.total > 0 && (
          <div className="flex flex-wrap items-center justify-between gap-3 mt-3 text-sm text-[#64748B]">
            <span>Showing {(list.page - 1) * list.page_size + 1}–{Math.min(list.page * list.page_size, list.total)} of {list.total}</span>
            <span className="flex items-center gap-2"><label className="flex items-center gap-1">Rows<select aria-label="Rows per page" className="px-2 py-1 border rounded border-[#E2E8F0]" value={paging.page_size} onChange={(e) => setPaging({ page: 1, page_size: Number(e.target.value) })}>{[10, 12, 24, 48, 100].map((n) => <option key={n}>{n}</option>)}</select></label>
              <Btn tone="light" small disabled={list.page <= 1} onClick={() => setPaging((p) => ({ ...p, page: list.page - 1 }))}>Previous</Btn>Page {list.page} / {list.pages}<Btn tone="light" small disabled={list.page >= list.pages} onClick={() => setPaging((p) => ({ ...p, page: list.page + 1 }))}>Next</Btn></span>
          </div>
        )}
      </>)}

      {menu && <Menu items={menu.items} anchor={menu.anchor} onPick={menu.onPick} onClose={closeMenu} />}
      {details && meta && <DetailsModal key={`${details}-${version}`} id={details} meta={meta} onClose={() => !modal && setDetails(null)} onAct={act} buttons={(o) => offerActions(o, viewer, meta.settings, may)} />}
      {meta && modal?.kind === "offer" && <OfferForm offer={modal.offer} meta={meta} onClose={() => setModal(null)} onDone={done} />}
      {meta && modal?.kind === "coupon" && <CouponForm coupon={modal.coupon} meta={meta} onClose={() => setModal(null)} onDone={(r) => { done(r); pickTab("coupons"); }} />}
      {modal?.kind === "confirm" && <ConfirmAction action={modal.action} offer={modal.offer} onClose={() => setModal(null)} onDone={(r) => { if (modal.action === "delete") setDetails(null); done(r); }} />}
      {modal?.kind === "cconfirm" && <CouponConfirm action={modal.action} coupon={modal.coupon} onClose={() => setModal(null)} onDone={done} />}
      {modal?.kind === "preview" && <PreviewModal offer={modal.offer} onClose={() => setModal(null)} />}
      {modal?.kind === "stats" && <Modal size="xl" title="Offer Analytics" subtitle={modal.offer.offer_name} onClose={() => setModal(null)}><Analytics offerId={modal.offer._id} version={version} /></Modal>}
      {modal?.kind === "history" && <Modal size="xl" title="Redemption History" subtitle={modal.offer.offer_name} onClose={() => setModal(null)}><RedemptionTable promoId={modal.offer._id} version={version} /></Modal>}
      {modal?.kind === "usage" && <Modal size="xl" title="Coupon Usage History" subtitle={modal.coupon.code} onClose={() => setModal(null)}><RedemptionTable promoId={modal.coupon._id} version={version} /></Modal>}
      {meta && modal?.kind === "notify" && <NotifyModal offer={modal.offer} meta={meta} onClose={() => setModal(null)} onDone={done} />}
      {modal?.kind === "settings" && <SettingsModal onClose={() => setModal(null)} onSaved={done} />}
    </div>
  );
};

export default OffersManagement;
