import React, { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate, useParams } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import {
  Archive, ArchiveRestore, ArrowLeft, BadgeCheck, CalendarX, Columns3, Copy, Eye, History, IndianRupee, LayoutGrid, List, MoreVertical, PauseCircle, Pencil, PlayCircle,
  Plus, Receipt, RefreshCw, Search, Settings2, Smartphone, Star, StarOff, Trash2, TrendingUp, UserCheck, Users, Wallet,
} from "lucide-react";
import { Btn, cx, inputCls } from "../VirtualTours/tourUi";
import { api, Chip, fmtDay, fromMinor, PlanBanner, PlanCard, rupees, StatusChip, validityText } from "./planUi";
import PaymentsCenter from "./PaymentsCenter";
import { Tabs } from "../shared/adminKit";
import { ComparisonModal, ConfirmAction, DetailsModal, PlanForm, PreviewModal, SettingsModal, SubscribersModal, SubscriptionTable } from "./PlanModals";
import { useModuleCan } from "../../NavAccess";

const EMPTY = { search: "", status: "current", category: "", user_type: "", price_min: "", price_max: "", validity_unit: "", discount: "", featured: "" };
const SORTS = [["order", "Display order"], ["created_desc", "Newest first"], ["created_asc", "Oldest first"], ["price_asc", "Price: low to high"], ["price_desc", "Price: high to low"],
  ["subscribers_desc", "Most subscribers"], ["subscribers_asc", "Fewest subscribers"], ["name_asc", "Name A–Z"]];

const menuItems = (p, viewer, may, history) => {
  const items = [["view", Eye, "View Plan Details"]];
  if (!p.archived) {
    if (may.edit) items.push(["edit", Pencil, "Edit Plan"]);
    if (may.create) items.push(["duplicate", Copy, "Duplicate Plan"]);
    if (may.edit) {
      items.push(p.status === "Active" ? ["deactivate", PauseCircle, "Deactivate Plan"] : ["activate", PlayCircle, "Activate Plan"],
        p.is_recommended ? ["unrecommend", StarOff, "Remove Recommended Status"] : ["recommend", Star, "Mark as Recommended"]);
    }
  }
  if (history) items.push(["subscribers", Users, "View Subscribers"], ["history", Receipt, "View Purchase History"]);
  items.push(["preview", Smartphone, "Preview Customer Plan"]);
  if (may.edit) items.push(p.archived ? ["restore", ArchiveRestore, "Restore Archived Plan"] : ["archive", Archive, "Archive Plan"]);
  if (viewer?.is_superuser && p.purchases === 0) items.push(["delete", Trash2, "Delete Plan"]);
  return items;
};

const ActionMenu = ({ plan, anchor, viewer, onAct, onClose }) => {
  const ref = useRef(null);
  const may = useModuleCan("plans");
  const history = useModuleCan("plan_history").view;
  const items = menuItems(plan, viewer, may, history);
  useEffect(() => {
    ref.current?.querySelector("button")?.focus();
    const out = (e) => ref.current && !ref.current.contains(e.target) && onClose();
    const key = (e) => {
      if (e.key === "Escape") onClose();
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const all = [...ref.current.querySelectorAll("button")];
        all[(all.indexOf(document.activeElement) + (e.key === "ArrowDown" ? 1 : all.length - 1)) % all.length]?.focus();
      }
    };
    const scroll = (e) => !ref.current?.contains(e.target) && onClose();
    document.addEventListener("mousedown", out); document.addEventListener("keydown", key); window.addEventListener("scroll", scroll, true);
    return () => { document.removeEventListener("mousedown", out); document.removeEventListener("keydown", key); window.removeEventListener("scroll", scroll, true); };
  }, [onClose]);
  const top = Math.max(8, Math.min(anchor.bottom + 4, window.innerHeight - items.length * 36 - 20));
  return (
    <div ref={ref} role="menu" data-plan-menu="" style={{ position: "fixed", top, left: Math.max(8, anchor.right - 248), width: 248, maxHeight: "calc(100vh - 16px)" }} className="z-[1040] py-1.5 overflow-y-auto bg-white border border-[#E2E8F0] rounded-xl shadow-xl">
      {items.map(([k, Icon, label]) => <button key={k} role="menuitem" type="button" onClick={() => { onClose(); onAct(k, plan); }}
        className={cx("flex items-center w-full gap-3 px-4 py-2 text-sm text-left hover:bg-purple-50 focus:bg-purple-50 focus:outline-none", k === "delete" || k === "archive" ? "text-[#DC2626]" : "text-[#172033]")}><Icon size={15} />{label}</button>)}
    </div>
  );
};

const SubscriptionManagement = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const { plan_id: routePlan } = useParams();
  const historyPage = location.pathname.endsWith("plans-purchase-history");
  const may = useModuleCan("plans");
  const history = useModuleCan("plan_history");
  const [f, setF] = useState(EMPTY);
  const [sort, setSort] = useState("order");
  const [search, setSearch] = useState("");
  const [view, setView] = useState(() => localStorage.getItem("plan_view") || "cards");
  const [d, setD] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [version, setVersion] = useState(0);
  const [menu, setMenu] = useState(null);
  const [modal, setModal] = useState(null);
  const [historyTab, setHistoryTab] = useState("payments");
  const seq = useRef(0);

  useEffect(() => { const t = setTimeout(() => setSearch(f.search.trim()), 350); return () => clearTimeout(t); }, [f.search]);
  const key = JSON.stringify({ ...f, search, sort });
  useEffect(() => {
    const my = ++seq.current;
    setLoading(true); setError(null);
    api("list", JSON.parse(key)).then((r) => my === seq.current && setD(r)).catch((e) => my === seq.current && setError(e)).finally(() => my === seq.current && setLoading(false));
  }, [key, version]);

  // sidebar "Add Plan" (/add-plan) and old edit links (/update-plan/:id) open the matching form on this page
  const opened = useRef("");
  useEffect(() => {
    if (!d || opened.current === location.pathname) return;
    if (location.pathname.endsWith("/add-plan")) { opened.current = location.pathname; if (may.create) setModal({ kind: "form", plan: null }); else toast.info("Your account may view plans but not create them."); }
    else if (routePlan) { opened.current = location.pathname; const p = d.plans.find((x) => x._id === routePlan); if (p && may.edit) setModal({ kind: "form", plan: p }); }
  }, [d, location.pathname, routePlan, may]);

  const refresh = () => setVersion((n) => n + 1);
  const set = (k, v) => setF((p) => ({ ...p, [k]: v }));
  const closeMenu = useCallback(() => setMenu(null), []);
  const close = () => { setModal(null); opened.current = ""; if (location.pathname !== "/plans-purchase" && !historyPage) navigate("/plans-purchase", { replace: true }); };
  const done = (r) => { toast.success(r.message); close(); refresh(); };
  const act = (kind, plan) => setModal({ kind: kind === "edit" ? "form" : kind, plan });
  const pickView = (v) => { setView(v); localStorage.setItem("plan_view", v); };
  const relogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };

  const s = d?.stats;
  const viewer = d?.viewer;
  const plans = d?.plans || [];
  const cards = [
    ["Total Plans", s?.total_plans, LayoutGrid, "bg-purple-50 text-[#8B2CF5]", { ...EMPTY, status: "current" }],
    ["Active Plans", s?.active_plans, BadgeCheck, "bg-green-50 text-green-600", { ...EMPTY, status: "Active" }],
    ["Inactive Plans", s?.inactive_plans, PauseCircle, "bg-amber-50 text-amber-600", { ...EMPTY, status: "Inactive" }],
    ["Total Subscribers", s?.total_subscribers, Users, "bg-indigo-50 text-indigo-600"],
    ["Active Subscriptions", s?.active_subscriptions, UserCheck, "bg-blue-50 text-blue-600"],
    ["Expired Subscriptions", s?.expired_subscriptions, CalendarX, "bg-slate-100 text-slate-600"],
    ["Total Subscription Revenue", s && fromMinor(s.revenue_minor), Wallet, "bg-emerald-50 text-emerald-600"],
    ["Current Month Revenue", s && fromMinor(s.month_revenue_minor), TrendingUp, "bg-fuchsia-50 text-fuchsia-600"],
  ];
  const dots = (p, light) => <button type="button" aria-label={`Actions for ${p.plan_name}`} aria-haspopup="menu" className={cx("p-1.5 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500", light ? "bg-white/90 text-[#172033] shadow" : "text-[#64748B] hover:bg-purple-100")}
    onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ plan: p, anchor: { bottom: r.bottom, right: r.right } }); }}><MoreVertical size={17} /></button>;
  const sel = (k, label, options) => <select aria-label={label} className={inputCls} value={f[k]} onChange={(e) => set(k, e.target.value)}>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>;

  return (
    <div className="w-full max-w-full min-w-0 min-h-screen bg-[#F8FAFC]" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(12px, 1.8vw, 24px) 24px" }}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      <header className="flex flex-wrap items-start justify-between gap-3 mb-4">
        <div>
          <h2 className="m-0 text-2xl font-bold text-[#201D4D]">{historyPage ? "Subscription Plan History" : "Subscription Plan Management"}</h2>
          <p className="m-0 mt-1 text-sm text-[#64748B]">{historyPage ? "Every purchase and subscription across all plans." : "Create, manage and monitor subscription plans, pricing, benefits and customer subscriptions."}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Btn tone="light" onClick={refresh}><RefreshCw size={15} className={loading ? "animate-spin" : ""} />Refresh</Btn>
          <Btn tone="light" onClick={() => setModal({ kind: "compare" })}><Columns3 size={15} />Plan Comparison</Btn>
          {historyPage ? may.view && <Btn tone="light" onClick={() => navigate("/plans-purchase")}><ArrowLeft size={15} />Back to Plans</Btn> : history.view && <Btn tone="light" onClick={() => navigate("/plans-purchase-history")}><History size={15} />Plan History</Btn>}
          {may.isSuper && <Btn tone="navy" onClick={() => setModal({ kind: "settings" })}><Settings2 size={15} />Subscription Settings</Btn>}
          {may.create && <Btn disabled={!viewer} onClick={() => setModal({ kind: "form", plan: null })}><Plus size={16} />Create New Plan</Btn>}
        </div>
      </header>

      {d && !d.gateway.enabled && <div className="px-3 py-2 mb-3 text-sm border rounded-lg text-amber-800 bg-amber-50 border-amber-200">Online payments are not configured, so customers cannot buy paid plans yet. <button type="button" className="underline" onClick={() => navigate("/admin-settings/razorpay-setting")}>Open Razorpay settings</button></div>}
      {d && !d.settings.enabled && <div className="px-3 py-2 mb-3 text-sm border rounded-lg text-amber-800 bg-amber-50 border-amber-200">The subscription service is switched off: the website shows no plans.</div>}
      {viewer && !may.create && !may.edit && <div className="mb-3 text-xs text-[#64748B]">Your account can view plans and subscriptions but not change them.</div>}

      {!historyPage && <><div className="grid grid-cols-2 gap-3 mb-2 lg:grid-cols-4">
        {cards.map(([label, value, Icon, tone, filter]) => {
          const Tag = filter && !historyPage ? "button" : "div";
          return (
            <Tag key={label} {...(Tag === "button" ? { type: "button", onClick: () => setF(filter) } : {})} className="flex items-center gap-3 p-3 text-left bg-white border shadow-sm rounded-2xl border-[#E2E8F0] transition hover:-translate-y-0.5 hover:shadow-md">
              <span className={cx("flex items-center justify-center flex-none w-10 h-10 rounded-xl", tone)}><Icon size={19} /></span>
              <span className="min-w-0"><span className="block text-xl font-bold leading-tight break-words text-[#172033]">{value ?? (error ? "—" : "…")}</span><span className="block text-xs leading-tight text-[#64748B]">{label}</span></span>
            </Tag>
          );
        })}
      </div>
      <p className="mb-4 text-xs text-[#64748B]"><IndianRupee size={11} className="inline" /> Revenue counts verified live-mode payments, net of refunds{s ? ` (refunds ${fromMinor(s.refunded_minor)}; test-mode payments ${fromMinor(s.test_revenue_minor)} excluded)` : ""}.{s?.unverified_purchases ? ` ${s.unverified_purchases} earlier purchase(s) have no verified amount and are not counted.` : ""}</p></>}

      {historyPage ? (
        <>
          <Tabs label="History view" value={historyTab} onChange={setHistoryTab} tabs={[["payments", "Payments & Receipts"], ["subscriptions", "Manage Subscriptions"]]} />
          {historyTab === "payments" ? <PaymentsCenter version={version} /> : <SubscriptionTable key={version} viewer={viewer} onChanged={(r) => { toast.success(r.message); refresh(); }} />}
        </>
      ) : (<>
        <section aria-label="Filters" className="p-3 mb-4 bg-white border shadow-sm rounded-2xl border-[#E2E8F0]">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-5">
            <label className="flex items-center gap-2 px-3 bg-white border rounded-lg sm:col-span-2 border-[#E2E8F0] focus-within:ring-2 focus-within:ring-purple-300"><Search size={15} className="flex-none text-slate-400" /><input aria-label="Search by plan name" className="flex-1 min-w-0 py-2 text-sm bg-transparent border-0 outline-none" placeholder="Search by plan name" value={f.search} onChange={(e) => set("search", e.target.value)} /></label>
            {sel("status", "Plan status", [["current", "All plans"], ["Active", "Active"], ["Inactive", "Inactive"], ["archived", "Archived"]])}
            {sel("category", "Plan category", [["", "All categories"], ...(d?.categories || []).map((c) => [c.value, c.value])])}
            {sel("user_type", "Customer category", [["", "Any customer type"], ["Owner", "Owner / Buyer / Tenant"], ["Agent", "Agent"], ["Builder", "Builder / Developer"], ["Cp", "Channel Partner"]])}
            <div className="flex gap-2"><input type="number" min={0} aria-label="Minimum price" placeholder="Min ₹" className={inputCls} value={f.price_min} onChange={(e) => set("price_min", e.target.value)} /><input type="number" min={0} aria-label="Maximum price" placeholder="Max ₹" className={inputCls} value={f.price_max} onChange={(e) => set("price_max", e.target.value)} /></div>
            {sel("validity_unit", "Validity", [["", "Any validity"], ["Days", "In days"], ["Month", "In months"], ["Year", "In years"]])}
            {sel("discount", "Discount", [["", "Any discount"], ["yes", "Discounted"], ["no", "No discount"]])}
            {sel("featured", "Featured", [["", "Featured or not"], ["yes", "Recommended only"], ["no", "Not recommended"]])}
            <select aria-label="Sort" className={inputCls} value={sort} onChange={(e) => setSort(e.target.value)}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            <Btn tone="light" onClick={() => { setF(EMPTY); setSort("order"); }}>Clear Filters</Btn>
          </div>
        </section>

        <div className="flex items-center justify-between mb-3">
          <span className="text-sm text-[#64748B]">{loading ? "Loading plans…" : `${plans.length} plan(s)`}</span>
          <div className="flex gap-1" role="group" aria-label="View">
            {[["cards", LayoutGrid, "Card View"], ["table", List, "Table View"]].map(([k, Icon, label]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => pickView(k)} className={cx("flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-lg", view === k ? "bg-[#201D4D] text-white" : "bg-white border border-[#E2E8F0] text-[#64748B]")}><Icon size={14} />{label}</button>)}
          </div>
        </div>

        {loading && <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3" data-testid="skeleton">{[0, 1, 2].map((i) => <div key={i} className="bg-white border h-96 rounded-2xl border-[#E2E8F0] animate-pulse"><div className="h-32 bg-slate-100 rounded-t-2xl" /><div className="w-2/3 h-5 m-4 rounded bg-slate-100" /><div className="w-1/2 h-8 m-4 rounded bg-slate-100" /></div>)}</div>}
        {!loading && error && <div className="py-12 text-center bg-white border rounded-2xl border-[#E2E8F0]"><div role="alert" className="mb-3 text-[#DC2626]">{error.message}</div>{error.code === "session" ? <Btn onClick={relogin}>Log in again</Btn> : <Btn tone="light" onClick={refresh}><RefreshCw size={14} />Retry</Btn>}</div>}
        {!loading && !error && plans.length === 0 && <div className="py-14 text-center bg-white border rounded-2xl border-[#E2E8F0]"><LayoutGrid size={30} className="mx-auto mb-2 text-slate-300" /><div className="font-semibold text-[#172033]">No plans match this view</div><div className="mb-3 text-sm text-[#64748B]">Change the filters or create a new plan.</div><Btn tone="soft" small onClick={() => setF(EMPTY)}>Clear Filters</Btn></div>}
        {!loading && !error && plans.length > 0 && view === "cards" && (
          <div className="grid items-stretch grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">{plans.map((p) => <PlanCard key={p._id} plan={p} menu={dots(p, true)} />)}</div>
        )}
        {!loading && !error && plans.length > 0 && view === "table" && (
          <div className="overflow-auto bg-white border rounded-2xl border-[#E2E8F0] max-h-[70vh]">
            <table className="w-full text-[13px] text-left min-w-[1000px]">
              <thead><tr>{["Plan", "Category", "Original", "Discount", "Final", "Validity", "Subscribers", "Active", "Status", "Updated", "Actions"].map((h) => <th key={h} className="sticky top-0 px-3 py-3 text-[11px] font-bold uppercase bg-[#F1F3F9] text-[#475569]">{h}</th>)}</tr></thead>
              <tbody>{plans.map((p) => (
                <tr key={p._id} className="border-t border-slate-100 hover:bg-purple-50/50">
                  <td className="px-3 py-2.5"><div className="flex items-center gap-2"><div className="w-14 h-10 overflow-hidden rounded-lg"><PlanBanner plan={p} className="h-10 [&>svg]:w-5 [&>svg]:h-5" /></div><div><button type="button" onClick={() => act("view", p)} className="font-semibold text-left text-[#201D4D] hover:underline">{p.plan_name}</button>{p.is_recommended && <div><Chip tone="gold">Recommended</Chip></div>}</div></div></td>
                  <td className="px-3 py-2.5">{p.category_type}</td><td className="px-3 py-2.5">{rupees(p.plan_price)}</td><td className="px-3 py-2.5">{p.offer_percentage}%</td>
                  <td className="px-3 py-2.5 font-bold text-[#8B2CF5]">{p.is_free ? "Free" : rupees(p.final_price)}</td><td className="px-3 py-2.5 whitespace-nowrap">{validityText(p.validity, p.validity_unit)}</td>
                  <td className="px-3 py-2.5">{p.subscribers}</td><td className="px-3 py-2.5">{p.active_subscribers}</td><td className="px-3 py-2.5"><StatusChip p={p} /></td>
                  <td className="px-3 py-2.5 whitespace-nowrap text-[#64748B]">{fmtDay(p.updated_at || p.created_at)}</td><td className="px-3 py-2.5">{dots(p)}</td>
                </tr>))}</tbody>
            </table>
          </div>
        )}
      </>)}

      {menu && <ActionMenu plan={menu.plan} anchor={menu.anchor} viewer={viewer} onAct={act} onClose={closeMenu} />}
      {d && modal?.kind === "form" && <PlanForm plan={modal.plan} meta={d} onClose={close} onDone={done} />}
      {modal?.kind === "view" && <DetailsModal id={modal.plan._id} canManage={may.edit} onAct={act} onClose={close} />}
      {modal?.kind === "preview" && <PreviewModal plan={modal.plan} onClose={close} />}
      {modal?.kind === "subscribers" && <SubscribersModal plan={modal.plan} title="Plan Subscribers" initialState="active" viewer={viewer} onClose={close} onChanged={(r) => { toast.success(r.message); refresh(); }} />}
      {modal?.kind === "history" && <SubscribersModal plan={modal.plan} title="Purchase History" initialState="" viewer={viewer} onClose={close} onChanged={(r) => { toast.success(r.message); refresh(); }} />}
      {["activate", "deactivate", "recommend", "unrecommend", "duplicate", "archive", "restore", "delete"].includes(modal?.kind) && <ConfirmAction action={modal.kind} plan={modal.plan} onClose={close} onDone={done} />}
      {modal?.kind === "compare" && <ComparisonModal onClose={close} />}
      {modal?.kind === "settings" && <SettingsModal onClose={close} onSaved={done} />}
    </div>
  );
};

export default SubscriptionManagement;
