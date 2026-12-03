import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Chart as ChartJS, BarElement, CategoryScale, Legend, LinearScale, LineElement, PointElement, Tooltip } from "chart.js";
import { Bar, Line } from "react-chartjs-2";
import { Download, ExternalLink, Search, Send } from "lucide-react";
import { Btn, Check, cx, ErrBox, Field, inputCls, Modal, Note, Spinner, useCall } from "../VirtualTours/tourUi";
import { api, Approval, Banner, csv, minorText, Pill, Publication, remaining, rupees, SitePreview, when } from "./offerUi";

ChartJS.register(BarElement, CategoryScale, Legend, LinearScale, LineElement, PointElement, Tooltip);
const Row = ({ k, children }) => <div className="py-2 border-b border-slate-100"><dt className="text-xs text-[#64748B]">{k}</dt><dd className="m-0 text-sm font-medium break-words text-[#172033]">{children || "—"}</dd></div>;

export const DetailsModal = ({ id, meta, onClose, onAct, buttons }) => {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const navigate = useNavigate();
  const load = useCallback(() => { setErr(""); api("detail", { offer_id: id }).then(setD).catch((e) => setErr(e.message)); }, [id]);
  useEffect(() => { load(); }, [load]);
  const o = d?.offer;
  const plans = (ids) => ids.map((i) => meta.options.plans.find((p) => p._id === i)?.name || i).join(", ");
  return (
    <Modal size="xl" title={o ? o.offer_name : "Offer Details"} subtitle={o && <span className="inline-flex flex-wrap gap-2"><Approval v={o.approval} /><Publication v={o.publication} />{o.is_featured && <Pill tone="amber">Featured</Pill>}</span>} onClose={onClose}
      footer={<>{o && buttons(o).map(([k, , label]) => k !== "view" && <Btn key={k} small tone={k === "delete" || k === "reject" || k === "archive" ? "red" : "light"} onClick={() => onAct(k, o)}>{label}</Btn>)}<Btn tone="light" small onClick={onClose}>Close</Btn></>}>
      {err && <><ErrBox>{err}</ErrBox><Btn tone="light" small onClick={load}>Retry</Btn></>}
      {!d && !err && <Spinner />}
      {o && (<>
        <Banner src={o.offer_img} name={o.offer_name} className="h-52 mb-3 rounded-xl" />
        {o.warning && <Note>{o.warning}</Note>}
        <dl className="grid grid-cols-1 m-0 gap-x-6 sm:grid-cols-2">
          <Row k="Description">{o.offer_description}</Row><Row k="Category">{o.category} ({o.source === "admin" ? "Admin promotion" : "Property owner offer"})</Row>
          <Row k="Discount">{o.discount_label ? `${o.discount_label}${o.max_discount ? `, up to ${rupees(o.max_discount)}` : ""}${o.min_order ? `, minimum ${rupees(o.min_order)}` : ""}` : "None configured"}</Row>
          <Row k="Applied at checkout">{o.applies_to_subscription ? `Yes — ${o.plan_ids.length ? plans(o.plan_ids) : "all plans"}` : "No (promotional)"}</Row>
          <Row k="Coupon code">{o.coupon_code}</Row><Row k="Validity">{o.start_at ? when(o.start_at) : "Immediately"} → {o.end_at ? when(o.end_at) : "No expiry"} ({remaining(o)})</Row>
          <Row k="Audience">{[o.audience.map((a) => meta.options.audiences[a]).join(", "), o.cities.length && `Cities: ${o.cities.join(", ")}`, o.sub_plan_ids.length && `Subscribers of: ${plans(o.sub_plan_ids)}`, o.user_ids.length && `${o.user_ids.length} selected user(s)`, o.first_purchase_only && "First purchase only"].filter(Boolean).join(" · ") || "All users"}</Row>
          <Row k="Usage">{`${o.redemptions} redeemed${o.total_limit ? ` of ${o.total_limit}` : ""} · ${o.per_user_limit ? `${o.per_user_limit} per user` : "unlimited per user"} · ${o.bookings} booking(s)`}</Row>
          <Row k="Tracked views / clicks">{`${o.views} / ${o.clicks}`}</Row><Row k="Priority">{String(o.priority)}</Row>
          <Row k="Created by">{o.created_by} · {when(o.created_at)}</Row><Row k="Last updated">{when(o.updated_at)}</Row>
          {o.reason && <Row k="Rejection reason">{o.reason}</Row>}{o.archived_at && <Row k="Archived">{when(o.archived_at)}</Row>}
          <Row k="Terms and Conditions">{o.terms}</Row><Row k="Offer ID"><span className="font-mono text-xs">{o._id}</span></Row>
        </dl>
        {o.properties.length > 0 && <><h4 className="mt-3 mb-1 text-sm font-bold text-[#201D4D]">Linked property</h4>{o.properties.map((p) => <div key={p.id} className="flex items-center gap-2 py-1 text-sm"><span className={cx(!p.available && "italic text-slate-500")}>{p.name}{p.city && `, ${p.city}`}</span>{p.available ? <Btn tone="soft" small onClick={() => navigate(`/property-details/${p.id}`)}><ExternalLink size={12} />View</Btn> : <span className="font-mono text-xs text-slate-400">ref …{p.id.slice(-6)}</span>}</div>)}</>}
        {o.notifications.length > 0 && <><h4 className="mt-3 mb-1 text-sm font-bold text-[#201D4D]">Notifications</h4>{o.notifications.map((n, i) => <div key={i} className="text-xs text-[#64748B]">{when(n.at)} · {n.event}: {n.summary || `${n.channel} ${n.ok ? "accepted" : `failed (${n.error})`}`}</div>)}</>}
        <h4 className="mt-3 mb-1 text-sm font-bold text-[#201D4D]">Admin activity</h4>
        {d.history.length === 0 ? <p className="text-sm text-[#64748B]">No admin actions recorded.</p> : d.history.map((h, i) => <div key={i} className="py-1 text-sm border-b border-slate-100"><b>{h.action.replace("offer_", "")}</b> by {h.actor} · {when(h.at)}{h.detail && <div className="text-xs text-[#64748B]">{h.detail}</div>}</div>)}
      </>)}
    </Modal>
  );
};

export const PreviewModal = ({ offer, onClose }) => {
  const [mode, setMode] = useState("card");
  return (
    <Modal size="lg" title="Preview Offer" subtitle={offer.publication === "live" ? "Currently visible to eligible visitors." : "Not currently visible on the website."} onClose={onClose}>
      <div className="flex gap-1 mb-3">{[["card", "Homepage card"], ["desktop", "Desktop"], ["mobile", "Mobile"]].map(([k, l]) => <button key={k} type="button" aria-pressed={mode === k} onClick={() => setMode(k)} className={cx("px-3 py-1 text-xs font-semibold rounded-lg", mode === k ? "bg-[#201D4D] text-white" : "bg-slate-100 text-[#64748B]")}>{l}</button>)}</div>
      <SitePreview mode={mode} o={{ ...offer, valid_text: offer.end_at ? `Valid until ${when(offer.end_at)}` : "No expiry" }} />
    </Modal>
  );
};

const CONFIRM = {
  approve: ["Approve Offer", "The offer becomes eligible for the website (subject to its validity and audience).", "green"],
  reject: ["Reject Offer", "The offer is hidden from the website. The reason is recorded and shown to admins.", "red"],
  activate: ["Activate Offer", "The offer is switched on.", "green"], deactivate: ["Deactivate Offer", "The offer is hidden from the website until activated again.", "red"],
  schedule: ["Schedule Publication", "The offer appears automatically at the start time (it still needs approval).", "primary"],
  feature: ["Mark as Featured", "Featured offers are listed first.", "primary"], unfeature: ["Remove Featured Status", "The offer loses its featured position.", "primary"],
  duplicate: ["Duplicate Offer", "Creates an inactive promotion awaiting approval, with no usage history.", "primary"],
  archive: ["Archive Offer", "The offer leaves the website. Redemption and booking history is kept and it can be restored.", "red"],
  restore: ["Restore Offer", "The offer returns as inactive. Activate it to publish it again.", "green"],
  delete: ["Delete Offer", "Permanently removes a promotion that was never redeemed or booked. This cannot be undone.", "red"],
};
export const ConfirmAction = ({ action, offer, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [title, text, tone] = CONFIRM[action];
  const [v, setV] = useState({ reason: "", start_at: "", end_at: offer.end_local || "", no_expiry: !offer.end_at });
  const [local, setLocal] = useState("");
  const submit = () => {
    if (action === "reject" && v.reason.trim().length < 3) return setLocal("A rejection reason is required.");
    if (action === "schedule" && !v.start_at) return setLocal("Choose the start date and time.");
    setLocal("");
    return run(() => api("action", { offer_id: offer._id, action, ...v, end_at: v.no_expiry ? "" : v.end_at }), onDone);
  };
  return (
    <Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={submit}>{busy ? "Please wait…" : title}</Btn></>}>
      <div className="flex items-center gap-3 p-2 mb-3 rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]"><Banner src={offer.offer_img} className="flex-none w-20 h-12 rounded-lg [&_span_span]:hidden" /><b className="text-sm break-words">{offer.offer_name}</b></div>
      <p className="mb-3 text-sm text-[#64748B]">{text}</p>
      {action === "reject" && <Field label="Rejection Reason" required error={fieldErr.reason}><textarea className={inputCls} rows={3} maxLength={100} value={v.reason} onChange={(e) => setV({ ...v, reason: e.target.value })} /></Field>}
      {action === "schedule" && <><Field label="Start (IST)" required error={fieldErr.start_at}><input type="datetime-local" className={inputCls} value={v.start_at} onChange={(e) => setV({ ...v, start_at: e.target.value })} /></Field><Field label="Expiry (IST)" error={fieldErr.end_at}><input type="datetime-local" className={inputCls} disabled={v.no_expiry} value={v.no_expiry ? "" : v.end_at} onChange={(e) => setV({ ...v, end_at: e.target.value })} /></Field><Check label="No expiry" checked={v.no_expiry} onChange={(x) => setV({ ...v, no_expiry: x })} /></>}
      <ErrBox>{local || err}</ErrBox>
    </Modal>
  );
};

export const NotifyModal = ({ offer, meta, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  const [v, setV] = useState({ send_email: meta.settings.promo_email, send_sms: false });
  const [count, setCount] = useState(null);
  const [perr, setPerr] = useState("");
  useEffect(() => { setCount(null); setPerr(""); if (v.send_email || v.send_sms) api("notify", { offer_id: offer._id, ...v }).then((d) => setCount(d.recipients)).catch((e) => setPerr(e.message)); }, [offer._id, v]);
  return (
    <Modal title="Notify Opted-in Customers" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn><Btn disabled={busy || !count} onClick={() => run(() => api("notify", { offer_id: offer._id, ...v, confirm: true }), onDone)}><Send size={14} />{busy ? "Sending…" : `Send to ${count ?? 0}`}</Btn></>}>
      <p className="mb-3 text-sm text-[#64748B]">Only customers who switched on promotional messages on the website, and are eligible for this offer, receive it (at most 500 per send).</p>
      <Check label="E-mail" checked={v.send_email} disabled={!meta.settings.promo_email} note={!meta.settings.promo_email ? "Switched off in Offer Settings." : ""} onChange={(x) => setV({ ...v, send_email: x })} />
      <Check label="SMS" checked={v.send_sms} disabled={!meta.settings.promo_sms} note={!meta.settings.promo_sms ? "Switched off in Offer Settings." : ""} onChange={(x) => setV({ ...v, send_sms: x })} />
      {count !== null && <div className="text-sm">Eligible opted-in recipients: <b>{count}</b></div>}
      <ErrBox>{perr || err}</ErrBox>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ redemption history
const REDEMPTION_HEAD = ["Customer Name", "Email Address", "Mobile Number", "Offer / Coupon", "Coupon Code", "Plan", "Original", "Discount", "Final Paid", "Transaction ID", "Date", "Payment"];
export const exportRedemptions = async (query) => {
  const d = await api("redemptions", { ...query, page: 1, page_size: 1000 });
  csv("redemptions", REDEMPTION_HEAD, d.redemptions.map((r) => [r.name, r.email, r.mobile, r.promo_name, r.code, r.plan_name, r.original_minor / 100, r.discount_minor / 100, r.final_minor / 100, r.transaction_id, when(r.date), `${r.status} / ${r.payment_status}`]));
  return d.total;
};
export const RedemptionTable = ({ promoId, version }) => {
  const [f, setF] = useState({ search: "", status: "redeemed", date_from: "", date_to: "", page: 1, page_size: 10 });
  const [q, setQ] = useState("");
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [retry, setRetry] = useState(0);
  const seq = useRef(0);
  useEffect(() => { const t = setTimeout(() => setQ(f.search), 350); return () => clearTimeout(t); }, [f.search]);
  const query = useMemo(() => ({ ...f, search: q, ...(promoId ? { promo_id: promoId } : {}) }), [f, q, promoId]);
  const key = JSON.stringify(query);
  useEffect(() => { const my = ++seq.current; setErr(""); api("redemptions", JSON.parse(key)).then((r) => my === seq.current && setD(r)).catch((e) => my === seq.current && setErr(e.message)); }, [key, version, retry]);
  const set = (k, x) => setF((p) => ({ ...p, [k]: x, page: k === "page" ? x : 1 }));
  return (
    <div>
      <div className="grid grid-cols-1 gap-2 mb-3 sm:grid-cols-3 lg:grid-cols-6">
        <label className="flex items-center gap-2 px-3 bg-white border rounded-lg sm:col-span-2 border-[#E2E8F0]"><Search size={15} className="text-slate-400" /><input aria-label="Search redemptions" className="flex-1 min-w-0 py-2 text-sm bg-transparent border-0 outline-none" placeholder="Customer, code, offer, plan or transaction" value={f.search} onChange={(e) => set("search", e.target.value)} /></label>
        <select aria-label="Redemption status" className={inputCls} value={f.status} onChange={(e) => set("status", e.target.value)}><option value="redeemed">Redeemed (verified)</option><option value="reserved">In checkout</option><option value="released">Released (not paid)</option><option value="all">All</option></select>
        <input type="date" aria-label="From date" className={inputCls} value={f.date_from} onChange={(e) => set("date_from", e.target.value)} />
        <input type="date" aria-label="To date" className={inputCls} value={f.date_to} onChange={(e) => set("date_to", e.target.value)} />
        <Btn tone="light" onClick={() => exportRedemptions(query).catch((e) => setErr(e.message))}><Download size={14} />Export CSV</Btn>
      </div>
      {err && <><ErrBox>{err}</ErrBox><Btn tone="light" small onClick={() => setRetry((n) => n + 1)}>Retry</Btn></>}
      {!d && !err && <Spinner />}
      {d && (
        <div className="overflow-x-auto bg-white border rounded-2xl border-[#E2E8F0]">
          <table className="w-full text-[13px] text-left min-w-[1150px]">
            <thead className="bg-[#F1F3F9] text-[11px] uppercase text-[#475569]"><tr>{REDEMPTION_HEAD.map((h) => <th key={h} className="px-2 py-2.5">{h}</th>)}</tr></thead>
            <tbody>
              {d.redemptions.length === 0 && <tr><td colSpan={12} className="py-10 text-center text-[#64748B]">No redemptions recorded for this view. Entries appear only after real checkouts.</td></tr>}
              {d.redemptions.map((r) => (
                <tr key={r._id} className="align-top border-t border-slate-100">
                  <td className="px-2 py-2 font-semibold">{r.name}</td><td className="px-2 py-2 break-all">{r.email || "—"}</td><td className="px-2 py-2">{r.mobile || "—"}</td><td className="px-2 py-2">{r.promo_name}<div className="text-xs text-[#64748B]">{r.kind}</div></td>
                  <td className="px-2 py-2 font-mono">{r.code || "—"}</td><td className="px-2 py-2">{r.plan_name}</td><td className="px-2 py-2">{minorText(r.original_minor)}</td><td className="px-2 py-2 text-[#16A34A]">−{minorText(r.discount_minor)}</td><td className="px-2 py-2 font-bold">{minorText(r.final_minor)}</td>
                  <td className="px-2 py-2 font-mono text-xs break-all max-w-[130px]">{r.transaction_id || "—"}</td><td className="px-2 py-2 whitespace-nowrap">{when(r.date)}</td>
                  <td className="px-2 py-2"><Pill tone={r.status === "redeemed" ? "green" : r.status === "reserved" ? "blue" : "slate"}>{r.status}</Pill><div className="text-xs text-[#64748B]">{r.payment_status}{r.environment === "test" && " (test)"}</div></td>
                </tr>))}
            </tbody>
          </table>
          <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs border-t text-[#64748B] border-[#E2E8F0]"><span>{d.total} record(s)</span><span className="flex items-center gap-2"><Btn tone="light" small disabled={d.page <= 1} onClick={() => set("page", d.page - 1)}>Previous</Btn>Page {d.page} / {d.pages}<Btn tone="light" small disabled={d.page >= d.pages} onClick={() => set("page", d.page + 1)}>Next</Btn></span></div>
        </div>
      )}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ analytics
const Table = ({ title, head, rows, empty }) => (
  <section className="p-3 bg-white border rounded-2xl border-[#E2E8F0]"><h4 className="m-0 mb-2 text-sm font-bold text-[#201D4D]">{title}</h4>
    {rows.length === 0 ? <p className="py-4 text-sm text-center text-[#64748B]">{empty}</p> : <div className="overflow-x-auto"><table className="w-full text-[13px]"><thead><tr>{head.map((h) => <th key={h} className="py-1 text-left text-[11px] uppercase text-[#64748B]">{h}</th>)}</tr></thead><tbody>{rows.map((r, i) => <tr key={i} className="border-t border-slate-100">{r.map((c, j) => <td key={j} className="py-1.5 pr-2">{c}</td>)}</tr>)}</tbody></table></div>}
  </section>
);
export const Analytics = ({ offerId, version }) => {
  const [range, setRange] = useState({ date_from: "", date_to: "" });
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => { setErr(""); api("analytics", { ...range, ...(offerId ? { offer_id: offerId } : {}) }).then(setD).catch((e) => setErr(e.message)); }, [range, offerId, version, retry]);
  const t = d?.totals;
  const has = d && (t.views || t.clicks || t.attempts || t.redemptions);
  const options = { responsive: true, maintainAspectRatio: false, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } };
  return (
    <div>
      <div className="flex flex-wrap items-end gap-2 mb-3">
        <label className="text-xs text-[#64748B]">From<input type="date" aria-label="Analytics from" className={inputCls} value={range.date_from || d?.date_from || ""} onChange={(e) => setRange((r) => ({ date_to: r.date_to || d?.date_to || "", date_from: e.target.value }))} /></label>
        <label className="text-xs text-[#64748B]">To<input type="date" aria-label="Analytics to" className={inputCls} value={range.date_to || d?.date_to || ""} onChange={(e) => setRange((r) => ({ date_from: r.date_from || d?.date_from || "", date_to: e.target.value }))} /></label>
        <Btn tone="light" onClick={() => setRange({ date_from: "", date_to: "" })}>Last 30 days</Btn>
      </div>
      {err && <><ErrBox>{err}</ErrBox><Btn tone="light" small onClick={() => setRetry((n) => n + 1)}>Retry</Btn></>}
      {!d && !err && <Spinner />}
      {d && (<>
        <div className="grid grid-cols-2 gap-3 mb-3 md:grid-cols-4">
          {[["Offer Views", t.views, "unique per browser per day"], ["Offer Clicks", t.clicks, t.click_through === null ? "no views yet" : `${t.click_through}% of views`], ["Coupon Attempts", t.attempts, `${t.failed_attempts} refused`], ["Successful Redemptions", t.redemptions, t.test_redemptions ? `${t.test_redemptions} in test mode` : "verified payments"],
            ["Coupon Conversion", t.coupon_conversion === null ? "—" : `${t.coupon_conversion}%`, "coupon redemptions ÷ attempts"], ["Discount Given", minorText(t.discount_minor), "excludes test mode"], ["Associated Revenue", minorText(t.revenue_minor), "paid amounts, excludes test"]]
            .map(([l, v, h]) => <div key={l} className="p-3 bg-white border rounded-2xl border-[#E2E8F0]"><div className="text-xl font-bold text-[#172033]">{v}</div><div className="text-xs font-semibold text-[#64748B]">{l}</div><div className="text-[11px] text-slate-400">{h}</div></div>)}
        </div>
        {!has && <div className="py-8 mb-3 text-center bg-white border rounded-2xl border-[#E2E8F0] text-[#64748B]">No tracked activity in this period. Views and clicks are recorded from now on; nothing is estimated for the past.</div>}
        {has ? (
          <div className="grid grid-cols-1 gap-3 mb-3 xl:grid-cols-2">
            <section className="p-3 bg-white border rounded-2xl border-[#E2E8F0]"><h4 className="m-0 mb-2 text-sm font-bold text-[#201D4D]">Daily trend</h4><div className="h-60"><Line options={options} data={{ labels: d.daily.map((x) => x.day.slice(5)), datasets: [["Views", "views", "#2563EB"], ["Clicks", "clicks", "#8B2CF5"], ["Redemptions", "redemptions", "#16A34A"]].map(([label, k, c]) => ({ label, data: d.daily.map((x) => x[k]), borderColor: c, backgroundColor: c, tension: 0.2, pointRadius: 2 })) }} /></div></section>
            <section className="p-3 bg-white border rounded-2xl border-[#E2E8F0]"><h4 className="m-0 mb-2 text-sm font-bold text-[#201D4D]">Monthly redemptions</h4>{d.monthly.length ? <div className="h-60"><Bar options={options} data={{ labels: d.monthly.map((m) => m.month), datasets: [{ label: "Redemptions", data: d.monthly.map((m) => m.redemptions), backgroundColor: "#8B2CF5" }] }} /></div> : <p className="py-10 text-sm text-center text-[#64748B]">No redemptions yet.</p>}</section>
          </div>) : null}
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-3">
          <Table title="Most redeemed coupons" head={["Code", "Redeemed", "Discount"]} rows={d.coupons.map((c) => [<span className="font-mono">{c.code}</span>, c.redemptions, minorText(c.discount_minor)])} empty="No coupon redemptions." />
          <Table title="Best performing offers" head={["Offer", "Views", "Clicks", "Redeemed"]} rows={d.offers.map((o) => [o.name, o.views, o.clicks, o.redemptions])} empty="No tracked offer activity." />
          <Table title="City-wise performance" head={["City", "Views", "Clicks", "Redeemed"]} rows={d.cities.map((c) => [c.city, c.views, c.clicks, c.redemptions])} empty="No city data yet." />
        </div>
      </>)}
    </div>
  );
};

// ------------------------------------------------------------------------------------------------ settings
export const SettingsModal = ({ onClose, onSaved }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [d, setD] = useState(null);
  const [s, setS] = useState(null);
  const [loadErr, setLoadErr] = useState("");
  useEffect(() => { api("settings").then((r) => { setD(r); setS(r.settings); }).catch((e) => setLoadErr(e.message)); }, []);
  const canEdit = d?.viewer.is_superuser;
  const set = (k, x) => setS((p) => ({ ...p, [k]: x }));
  const tog = (k, label, note) => <Check label={label} note={note} checked={s[k]} disabled={!canEdit} onChange={(x) => set(k, x)} />;
  const num = (k, label, help) => <Field label={label} help={help} error={fieldErr[k]}><input type="number" min={0} className={inputCls} disabled={!canEdit} value={s[k]} onChange={(e) => set(k, e.target.value === "" ? "" : Number(e.target.value))} /></Field>;
  const H = ({ children }) => <h4 className="pb-1 mt-3 mb-2 text-sm font-bold border-b text-[#201D4D] border-[#E2E8F0]">{children}</h4>;
  return (
    <Modal size="lg" title="Offer & Coupon Settings" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{canEdit && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), onSaved)}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
      <ErrBox>{loadErr}</ErrBox>{!s && !loadErr && <Spinner />}
      {s && (<>
        {!canEdit && <Note>Only a Super Admin account can change these settings.</Note>}
        {tog("offers_enabled", "Offers enabled", "When off, the website shows no offers, applies none and accepts no new ones.")}
        {tog("coupons_enabled", "Coupons enabled")}{tog("homepage_offers", "Show offers on the homepage")}
        {tog("require_approval", "New offers require approval", "Applies to offers created by admins and by property owners.")}
        <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
          {num("max_featured", "Maximum featured offers")}{num("default_validity_days", "Default offer / coupon validity (days)", "0 = none")}
          {num("default_coupon_limit", "Default coupon total usage limit", "0 = unlimited")}{num("new_user_days", "“New user” means registered within (days)")}
        </div>
        <H>Checkout</H>
        {tog("allow_stacking", "Allow coupon stacking", "A coupon may be combined with a running offer when both allow it.")}
        {tog("allow_full_discount", "Allow discounts that make a plan free", "When off, such a discount is refused.")}
        {num("max_image_mb", "Maximum image size (MB)")}
        {tog("staff_can_manage", "Staff Admins may create and manage offers and coupons", "Deleting, promotions and these settings stay Super Admin only.")}
        <H>Notifications</H>
        {tog("expiry_notifications", "Send expiry notices", "E-mails the offer's creator before it ends.")}
        {num("expiry_notice_days", "Expiry notice (days before)")}
        {tog("promo_email", "Allow promotional e-mail", d.email_configured ? "Only to customers who opted in; sent by a Super Admin from an offer's menu." : "E-mail is not configured yet.")}
        {tog("promo_sms", "Allow promotional SMS", "Needs the SMS provider and the template below; opted-in customers only.")}
        <Field label="Promotional SMS flow template ID (MSG91)" help="Variables: offer, code, date." error={fieldErr.sms_template_id}><input className={inputCls} disabled={!canEdit} value={s.sms_template_id} onChange={(e) => set("sms_template_id", e.target.value)} /></Field>
        <ErrBox>{err}</ErrBox>
      </>)}
    </Modal>
  );
};
