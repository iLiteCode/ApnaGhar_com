import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowDown, ArrowUp, Check as Tick, Download, Plus, Search, Trash2, X } from "lucide-react";
import { Btn, Check, cx, ErrBox, Field, inputCls, Modal, Note, Spinner, useCall } from "../VirtualTours/tourUi";
import { api, audience, Chip, CustomerPreview, finalPrice, fmtDay, fromMinor, rupees, StatusChip, THEMES, USER_TYPE_LABEL, validityText } from "./planUi";

const Section = ({ title, children }) => (
  <fieldset className="p-3 mb-3 border rounded-xl border-[#E2E8F0]">
    <legend className="float-none w-auto px-1 m-0 text-xs font-bold tracking-wide uppercase text-[#64748B]">{title}</legend>
    {children}
  </fieldset>
);

// ------------------------------------------------------------------------------------------------ create / edit
export const PlanForm = ({ plan, meta, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [local, setLocal] = useState({});
  const [file, setFile] = useState(null);
  const [removeImage, setRemoveImage] = useState(false);
  const [v, setV] = useState(() => ({
    plan_name: plan?.plan_name || "", description: plan?.description || "", category_type: plan?.category_type || "Contact Details", target_user_types: plan?.target_user_types || [],
    display_order: plan?.display_order ?? 0, theme: plan?.theme || "auto", is_recommended: plan?.is_recommended || false, status: plan?.status || "Active", renewable: plan ? plan.renewable : true,
    is_free: plan?.is_free || false, plan_price: plan?.plan_price || "", offer_percentage: plan?.offer_percentage || "0", validity: plan?.validity || "30", validity_unit: plan?.validity_unit || "Days",
    no_of_units: plan?.no_of_units || "", extra_limits: plan?.extra_limits || {}, features: plan?.features?.length ? plan.features : [""],
  }));
  const set = (k, x) => setV((p) => ({ ...p, [k]: x }));
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : removeImage ? "" : plan?.plan_image || ""), [file, removeImage, plan]);
  useEffect(() => () => { if (preview.startsWith("blob:")) URL.revokeObjectURL(preview); }, [preview]);
  const untouched = plan && String(v.plan_price) === plan.plan_price && String(v.offer_percentage) === plan.offer_percentage && v.is_free === plan.is_free;
  const final = v.is_free ? 0 : untouched ? Number(plan.final_price) : finalPrice(v.plan_price, v.offer_percentage);
  const maxMb = meta.settings.max_image_mb;

  const pick = (f) => {
    setLocal((p) => ({ ...p, plan_image: "" }));
    if (!f) return setFile(null);
    if (!["image/png", "image/jpeg", "image/webp"].includes(f.type)) return setLocal((p) => ({ ...p, plan_image: "Choose a PNG, JPG or WebP image." }));
    if (f.size > maxMb * 1024 * 1024) return setLocal((p) => ({ ...p, plan_image: `The image must be ${maxMb} MB or smaller.` }));
    setRemoveImage(false);
    return setFile(f);
  };
  const moveFeature = (i, by) => { const a = [...v.features]; const j = i + by; if (j < 0 || j >= a.length) return; [a[i], a[j]] = [a[j], a[i]]; set("features", a); };
  const submit = () => {
    const e = {};
    if (v.plan_name.trim().length < 2) e.plan_name = "Enter the plan name.";
    if (v.description.trim().length < 5) e.description = "Enter a description (at least 5 characters).";
    if (!v.is_free) {
      if (!(Number(v.plan_price) > 0)) e.plan_price = "Enter a price above 0, or choose Free plan.";
      if (Number(v.offer_percentage) < 0 || Number(v.offer_percentage) > 100) e.offer_percentage = "0 to 100%.";
      else if (final !== null && final < 1 && !e.plan_price) e.offer_percentage = "The final price must be at least ₹1.";
    }
    if (!(Number.isInteger(Number(v.validity)) && Number(v.validity) >= 1)) e.validity = "Whole number, 1 or more.";
    if (!(Number.isInteger(Number(v.no_of_units)) && Number(v.no_of_units) >= 1)) e.no_of_units = "Whole number, 1 or more.";
    if (Object.values(v.extra_limits).some((n) => !(Number.isInteger(Number(n)) && Number(n) >= 1))) e.extra_limits = "Each additional limit needs a whole number, 1 or more.";
    if (!v.features.some((f) => f.trim())) e.features = "Add at least one feature.";
    setLocal(e);
    if (Object.keys(e).length) return;
    const form = new FormData();
    if (plan) form.append("plan_id", plan._id);
    Object.entries(v).forEach(([k, x]) => {
      if (k === "features") form.append(k, JSON.stringify(x.map((s) => s.trim()).filter(Boolean)));
      else if (k === "extra_limits" || k === "target_user_types") form.append(k, JSON.stringify(x));
      else if (k === "plan_price") form.append(k, v.is_free ? "0" : String(x));
      else if (k === "offer_percentage") form.append(k, v.is_free ? "0" : String(x || 0));
      else form.append(k, String(x));
    });
    if (file) form.append("plan_image", file);
    if (removeImage) form.append("remove_image", "true");
    run(() => api(plan ? "update" : "create", {}, form), onDone);
  };
  const E = { ...fieldErr, ...local };
  const live = { ...v, plan_image: preview, features: v.features, final_price: final ?? 0, offer_percentage: v.is_free ? 0 : v.offer_percentage, plan_price: v.plan_price };

  return (
    <Modal size="xl" title={plan ? "Edit Subscription Plan" : "Create New Plan"} subtitle={plan ? "Existing subscriptions keep the terms they were bought with." : "Nothing is saved until you press Save."} onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={submit}>{busy ? "Saving…" : plan ? "Save Changes" : "Save Plan"}</Btn></>}>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_280px]">
        <div className="min-w-0">
          <Section title="Basic information">
            <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
              <Field label="Plan Name" required error={E.plan_name}><input className={inputCls} maxLength={100} value={v.plan_name} onChange={(e) => set("plan_name", e.target.value)} /></Field>
              <Field label="Plan Category (primary benefit)" required error={E.category_type}><select className={inputCls} value={v.category_type} onChange={(e) => { const c = e.target.value; setV((p) => { const x = { ...p.extra_limits }; delete x[c]; return { ...p, category_type: c, extra_limits: x }; }); }}>{meta.categories.map((c) => <option key={c.value}>{c.value}</option>)}</select></Field>
            </div>
            <Field label="Plan Description" required error={E.description}><textarea className={inputCls} rows={2} maxLength={555} value={v.description} onChange={(e) => set("description", e.target.value)} /></Field>
            <Field label="Target User Types" error={E.target_user_types} help="Leave all unticked to sell to every customer.">
              <span className="flex flex-wrap gap-x-4">{meta.user_types.map((u) => <Check key={u} label={USER_TYPE_LABEL[u] || u} checked={v.target_user_types.includes(u)} onChange={(on) => set("target_user_types", on ? [...v.target_user_types, u] : v.target_user_types.filter((x) => x !== u))} />)}</span>
            </Field>
            <Field label="Plan Image" error={E.plan_image} help={`PNG, JPG or WebP up to ${maxMb} MB. Without an image the card shows a themed icon.`}>
              <input type="file" accept="image/png,image/jpeg,image/webp" className="block w-full text-sm" onChange={(e) => pick(e.target.files[0])} />
              {preview && <span className="flex items-center gap-3 mt-2"><img src={preview.startsWith("blob:") ? preview : `${process.env.REACT_APP_API_BASE_URL}${preview}`} alt="Selected plan banner" className="object-contain w-32 h-16 border rounded-lg bg-slate-50 border-[#E2E8F0]" /><Btn tone="light" small onClick={(e) => { e.preventDefault(); setFile(null); setRemoveImage(Boolean(plan?.plan_image)); }}><Trash2 size={13} />Remove image</Btn></span>}
            </Field>
            <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-3">
              <Field label="Card Style"><select className={inputCls} value={v.theme} onChange={(e) => set("theme", e.target.value)}><option value="auto">Automatic</option>{Object.entries(THEMES).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}</select></Field>
              <Field label="Display Order" error={E.display_order}><input type="number" min={0} className={inputCls} value={v.display_order} onChange={(e) => set("display_order", e.target.value)} /></Field>
              <Field label="Status" error={E.status}><select className={inputCls} value={v.status} onChange={(e) => set("status", e.target.value)}><option>Active</option><option>Inactive</option></select></Field>
            </div>
            <Check label="Recommended plan" checked={v.is_recommended} onChange={(x) => set("is_recommended", x)} note={meta.settings.single_recommended_per_category ? "Only one plan per category can be recommended." : ""} />
          </Section>
          <Section title="Pricing">
            <Check label="Free plan" checked={v.is_free} onChange={(x) => set("is_free", x)} note="Each customer can activate a free plan once." />
            <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-3">
              <Field label="Original Price (INR)" required={!v.is_free} error={E.plan_price}><input type="number" min={0} step="0.01" className={inputCls} disabled={v.is_free} value={v.is_free ? 0 : v.plan_price} onChange={(e) => set("plan_price", e.target.value)} /></Field>
              <Field label="Discount (%)" error={E.offer_percentage}><input type="number" min={0} max={100} step="0.01" className={inputCls} disabled={v.is_free} value={v.is_free ? 0 : v.offer_percentage} onChange={(e) => set("offer_percentage", e.target.value)} /></Field>
              <Field label="Final Price"><output className="block px-3 py-2 text-sm font-bold rounded-lg bg-purple-50 text-[#6d1fc9]" data-testid="final-price">{final === null ? "—" : rupees(final)}</output></Field>
            </div>
            <div className="text-xs text-[#64748B]">Currency: {meta.gateway.currency || "INR"}. The server recalculates the final price. Taxes are not itemised by the payment integration.</div>
            {!meta.settings.discounts_enabled && <Note>Discounts are switched off in Subscription Settings, so customers currently pay the original price.</Note>}
          </Section>
          <Section title="Validity">
            <div className="grid grid-cols-2 gap-x-3">
              <Field label="Duration" required error={E.validity}><input type="number" min={1} className={inputCls} value={v.validity} onChange={(e) => set("validity", e.target.value)} /></Field>
              <Field label="Unit" required error={E.validity_unit}><select className={inputCls} value={v.validity_unit} onChange={(e) => set("validity_unit", e.target.value)}><option value="Days">Days</option><option value="Month">Months</option><option value="Year">Years</option></select></Field>
            </div>
            <Check label="Renewal allowed" checked={v.renewable} onChange={(x) => set("renewable", x)} note="When off, a customer can buy this plan only once." />
          </Section>
          <Section title="Benefits and usage limits (enforced by the server)">
            <Field label={`${meta.categories.find((c) => c.value === v.category_type)?.label || "Primary limit"} (primary)`} required error={E.no_of_units}><input type="number" min={1} className={inputCls} value={v.no_of_units} onChange={(e) => set("no_of_units", e.target.value)} /></Field>
            <div className="mb-1 text-sm font-medium">Additional bundled benefits</div>
            {meta.categories.filter((c) => c.value !== v.category_type).map((c) => {
              const on = c.value in v.extra_limits;
              return (
                <div key={c.value} className="flex items-center gap-3 mb-1.5">
                  <span className="flex-1"><Check label={c.label} checked={on} onChange={(x) => { const n = { ...v.extra_limits }; if (x) n[c.value] = 1; else delete n[c.value]; set("extra_limits", n); }} /></span>
                  {on && <input type="number" min={1} aria-label={`${c.label} limit`} className={cx(inputCls, "!w-28")} value={v.extra_limits[c.value]} onChange={(e) => set("extra_limits", { ...v.extra_limits, [c.value]: e.target.value === "" ? "" : Number(e.target.value) })} />}
                </div>
              );
            })}
            {E.extra_limits && <div role="alert" className="text-xs text-red-600">{E.extra_limits}</div>}
            <div className="mt-2 text-xs text-[#64748B]">Unlimited access, virtual tour access, analytics, priority support, AI recommendations and verified badges are not metered by the server, so they cannot be sold as limits here.</div>
          </Section>
          <Section title="Feature descriptions shown to customers">
            {v.features.map((f, i) => (
              <div key={i} className="flex items-center gap-1.5 mb-1.5">
                <input className={inputCls} aria-label={`Feature ${i + 1}`} maxLength={120} value={f} onChange={(e) => set("features", v.features.map((x, j) => (j === i ? e.target.value : x)))} />
                <button type="button" aria-label="Move up" disabled={i === 0} onClick={() => moveFeature(i, -1)} className="p-1 text-[#64748B] disabled:opacity-30"><ArrowUp size={15} /></button>
                <button type="button" aria-label="Move down" disabled={i === v.features.length - 1} onClick={() => moveFeature(i, 1)} className="p-1 text-[#64748B] disabled:opacity-30"><ArrowDown size={15} /></button>
                <button type="button" aria-label="Remove feature" onClick={() => set("features", v.features.filter((_, j) => j !== i))} className="p-1 text-red-600"><Trash2 size={15} /></button>
              </div>
            ))}
            {v.features.length < 20 && <Btn tone="soft" small onClick={() => set("features", [...v.features, ""])}><Plus size={13} />Add feature</Btn>}
            {E.features && <div role="alert" className="mt-1 text-xs text-red-600">{E.features}</div>}
            <div className="mt-2 text-xs text-[#64748B]">Describe only what the benefits above or the website really provide.</div>
          </Section>
          <ErrBox>{err}</ErrBox>
        </div>
        <aside className="lg:sticky lg:top-0 lg:self-start" aria-label="Live customer preview">
          <div className="mb-2 text-xs font-bold tracking-wide uppercase text-[#64748B]">Live customer preview</div>
          <CustomerPreview plan={live} />
        </aside>
      </div>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ details / preview / confirm
const Row = ({ k, children }) => <div className="py-2 border-b border-slate-100"><dt className="text-xs text-[#64748B]">{k}</dt><dd className="m-0 text-sm font-medium break-words text-[#172033]">{children || "—"}</dd></div>;
export const DetailsModal = ({ id, onClose, onAct, canManage }) => {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const load = useCallback(() => { setErr(""); api("detail", { plan_id: id }).then(setD).catch((e) => setErr(e.message)); }, [id]);
  useEffect(() => { load(); }, [load]);
  const p = d?.plan;
  return (
    <Modal size="lg" title={p ? p.plan_name : "Plan Details"} subtitle={p && <span className="inline-flex gap-2"><StatusChip p={p} />{p.is_recommended && <Chip tone="gold">Recommended</Chip>}</span>} onClose={onClose}
      footer={<>{p && <Btn tone="light" onClick={() => onAct("subscribers", p)}>View Subscribers</Btn>}{p && canManage && !p.archived && <Btn onClick={() => onAct("edit", p)}>Edit Plan</Btn>}<Btn tone="light" onClick={onClose}>Close</Btn></>}>
      {err && <><ErrBox>{err}</ErrBox><Btn tone="light" small onClick={load}>Retry</Btn></>}
      {!d && !err && <Spinner />}
      {p && (<>
        <dl className="grid grid-cols-1 m-0 gap-x-6 sm:grid-cols-2">
          <Row k="Category">{p.category_type}</Row><Row k="Sold to">{audience(p.target_user_types)}</Row>
          <Row k="Original price">{rupees(p.plan_price)}</Row><Row k="Discount">{p.offer_percentage}%</Row>
          <Row k="Final price">{p.is_free ? "Free" : rupees(p.final_price)}</Row><Row k="Validity">{validityText(p.validity, p.validity_unit)}</Row>
          <Row k="Enforced benefits">{p.benefits.map((b) => `${b.units} ${b.label.toLowerCase()}`).join(", ")}</Row><Row k="Renewal">{p.renewable ? "Allowed" : "One-time purchase"}</Row>
          <Row k="Subscribers">{`${p.subscribers} total · ${p.active_subscribers} active · ${p.purchases} purchases`}</Row><Row k="Display order">{String(p.display_order)}</Row>
          <Row k="Created">{fmtDay(p.created_at)}</Row><Row k="Last updated">{p.updated_at ? fmtDay(p.updated_at) : "Not since creation"}</Row>
          <Row k="Description">{p.description}</Row><Row k="Features">{p.features.map((f, i) => <div key={i}>• {f}</div>)}</Row>
          <Row k="Plan ID"><span className="font-mono text-xs">{p._id}</span></Row>
        </dl>
        <h4 className="mt-3 mb-1 text-sm font-bold text-[#201D4D]">Change history</h4>
        {d.history.length === 0 ? <p className="text-sm text-[#64748B]">No admin changes recorded.</p> : <ul className="pl-0 m-0 list-none">{d.history.map((h, i) => <li key={i} className="py-1.5 text-sm border-b border-slate-100"><b>{h.action.replace("plan_", "")}</b> by {h.actor} · {fmtDay(h.at)}{h.detail && <div className="text-xs text-[#64748B]">{h.detail}</div>}</li>)}</ul>}
      </>)}
    </Modal>
  );
};

export const PreviewModal = ({ plan, onClose }) => (
  <Modal title="Customer Preview" subtitle={plan.status === "Active" && !plan.archived ? "How this plan appears on the website." : "This plan is not on sale; this is how it would appear."} onClose={onClose}>
    <CustomerPreview plan={plan} />
  </Modal>
);

const CONFIRM = {
  activate: ["Activate Plan", "Customers will be able to buy this plan.", "green"],
  deactivate: ["Deactivate Plan", "The plan disappears from the customer website. Existing subscriptions are not affected.", "red"],
  recommend: ["Mark as Recommended", "A Recommended badge is shown on this plan.", "primary"],
  unrecommend: ["Remove Recommended Status", "The Recommended badge is removed.", "primary"],
  duplicate: ["Duplicate Plan", "An inactive copy is created that you can edit before activating.", "primary"],
  archive: ["Archive Plan", "The plan can no longer be purchased. Subscribers keep their benefits and history, and you can restore it later.", "red"],
  restore: ["Restore Archived Plan", "The plan returns as Inactive.", "green"],
  delete: ["Delete Plan", "This permanently removes a plan that has never been purchased. It cannot be undone.", "red"],
};
export const ConfirmAction = ({ action, plan, onClose, onDone }) => {
  const { busy, err, run } = useCall();
  const [title, text, tone] = CONFIRM[action];
  return (
    <Modal title={title} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy} onClick={() => run(() => api("action", { plan_id: plan._id, action }), onDone)}>{busy ? "Please wait…" : title}</Btn></>}>
      <div className="p-3 mb-3 text-sm rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]"><b>{plan.plan_name}</b><div className="text-[#64748B]">{plan.is_free ? "Free" : rupees(plan.final_price)} · {validityText(plan.validity, plan.validity_unit)} · {plan.active_subscribers} active subscriber(s)</div></div>
      <p className="mb-3 text-sm text-[#64748B]">{text}</p>
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ comparison
export const ComparisonModal = ({ onClose }) => {
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  useEffect(() => { api("list", { status: "current", sort: "price_asc" }).then(setD).catch((e) => setErr(e.message)); }, []);
  const plans = d?.plans || [];
  const features = [...new Set(plans.flatMap((p) => p.features))];
  const no = <span className="inline-flex text-slate-300" aria-label="Not included"><X size={16} /></span>;
  const yes = <span className="inline-flex text-[#16A34A]" aria-label="Included"><Tick size={17} /></span>;
  const line = (label, cell, key = label) => <tr key={key}><th scope="row" className="sticky left-0 px-3 py-2 text-left text-xs font-semibold bg-white border-b text-[#64748B] border-slate-100 min-w-[160px]">{label}</th>{plans.map((p) => <td key={p._id} className="px-3 py-2 text-center border-b border-slate-100">{cell(p)}</td>)}</tr>;
  return (
    <Modal size="xl" title="Plan Comparison" subtitle="Live values of every plan that is not archived." onClose={onClose}>
      {err && <ErrBox>{err}</ErrBox>}
      {!d && !err && <Spinner />}
      {d && plans.length === 0 && <p className="text-center text-[#64748B]">There are no plans to compare.</p>}
      {plans.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" style={{ borderCollapse: "separate", borderSpacing: 0 }}>
            <thead><tr><th className="sticky left-0 bg-white" />{plans.map((p) => <th key={p._id} scope="col" className="px-3 py-2 text-center align-bottom min-w-[150px] border-b-2 border-[#8B2CF5]"><div className="font-bold text-[#201D4D]">{p.plan_name}</div><div className="mt-1"><StatusChip p={p} /></div></th>)}</tr></thead>
            <tbody>
              {line("Original price", (p) => rupees(p.plan_price))}
              {line("Discount", (p) => (Number(p.offer_percentage) > 0 ? `${p.offer_percentage}%` : no))}
              {line("Final price", (p) => <b className="text-[#8B2CF5]">{p.is_free ? "Free" : rupees(p.final_price)}</b>)}
              {line("Validity", (p) => validityText(p.validity, p.validity_unit))}
              {d.categories.map((c) => line(c.label, (p) => { const b = p.benefits.find((x) => x.category === c.value); return b ? <b>{b.units}</b> : no; }, c.value))}
              {line("Virtual tour booking", () => <span className="text-xs text-[#64748B]">Not plan-limited</span>)}
              {line("Renewal", (p) => (p.renewable ? yes : no))}
              {line("Sold to", (p) => <span className="text-xs">{audience(p.target_user_types)}</span>)}
              {features.map((f) => line(f, (p) => (p.features.includes(f) ? yes : no), `f:${f}`))}
            </tbody>
          </table>
        </div>
      )}
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ subscribers / purchase history
const STATE = { active: ["green", "Active"], scheduled: ["blue", "Scheduled"], expired: ["slate", "Expired"], cancelled: ["red", "Cancelled"] };
const PAY = { verified: ["green", "Verified"], free: ["blue", "Free"], unverified: ["amber", "Not verified"], refunded: ["red", "Refunded"], partially_refunded: ["amber", "Part refunded"] };
const csvCell = (x) => { let s = String(x ?? ""); if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`; return `"${s.replace(/"/g, '""')}"`; };

export const SubscriptionTable = ({ planId, initialState = "", viewer, onChanged }) => {
  const [f, setF] = useState({ search: "", state: initialState, payment_status: "", user_type: "", date_from: "", date_to: "", page: 1, page_size: 10 });
  const [q, setQ] = useState("");
  const [d, setD] = useState(null);
  const [err, setErr] = useState("");
  const [version, setVersion] = useState(0);
  const [open, setOpen] = useState(null);
  const [adjust, setAdjust] = useState(null);
  const seq = useRef(0);
  useEffect(() => { const t = setTimeout(() => setQ(f.search), 350); return () => clearTimeout(t); }, [f.search]);
  const query = useMemo(() => ({ ...f, search: q, ...(planId ? { plan_id: planId } : {}) }), [f, q, planId]);
  const key = JSON.stringify({ ...query, search: q });
  useEffect(() => { const my = ++seq.current; setErr(""); api("subscriptions", JSON.parse(key)).then((r) => my === seq.current && setD(r)).catch((e) => my === seq.current && setErr(e.message)); }, [key, version]);
  const set = (k, x) => setF((p) => ({ ...p, [k]: x, page: k === "page" ? x : 1 }));
  const exportCsv = async () => {
    const r = await api("subscriptions", { ...query, page: 1, page_size: 1000 }).catch((e) => { setErr(e.message); return null; });
    if (!r) return;
    const head = ["Customer", "Email", "Mobile", "User type", "Plan", "Purchased", "Expires", "Amount", "Payment", "Status", "Transaction ID"];
    const body = r.subscriptions.map((s) => [s.name, s.email, s.mobile, s.user_type, s.plan_name, s.purchase_date, s.expiry_date, s.amount_minor == null ? "not recorded" : s.amount_minor / 100, s.payment_status, s.state, s.transaction_id]);
    const url = URL.createObjectURL(new Blob([`﻿${[head, ...body].map((l) => l.map(csvCell).join(",")).join("\r\n")}`], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a"); a.href = url; a.download = "subscriptions.csv"; a.click(); URL.revokeObjectURL(url);
  };
  const rows = d?.subscriptions || [];
  const cols = ["Customer", "Mobile", "User Type", "Plan", "Purchased", "Expires", "Payment", "Status", "Benefits (used / left)", "Transaction ID", ""];
  return (
    <div>
      <div className="grid grid-cols-1 gap-2 mb-3 sm:grid-cols-3 lg:grid-cols-4">
        <label className="flex items-center gap-2 px-3 bg-white border rounded-lg border-[#E2E8F0] sm:col-span-2"><Search size={15} className="text-slate-400" /><input aria-label="Search subscriptions" className="flex-1 min-w-0 py-2 text-sm bg-transparent border-0 outline-none" placeholder="Name, e-mail, mobile, plan or transaction ID" value={f.search} onChange={(e) => set("search", e.target.value)} /></label>
        <select aria-label="Subscription status" className={inputCls} value={f.state} onChange={(e) => set("state", e.target.value)}><option value="">Any status</option>{Object.entries(STATE).map(([k, x]) => <option key={k} value={k}>{x[1]}</option>)}</select>
        <select aria-label="Payment status" className={inputCls} value={f.payment_status} onChange={(e) => set("payment_status", e.target.value)}><option value="">Any payment</option>{Object.entries(PAY).map(([k, x]) => <option key={k} value={k}>{x[1]}</option>)}</select>
        <select aria-label="User type" className={inputCls} value={f.user_type} onChange={(e) => set("user_type", e.target.value)}><option value="">All user types</option>{Object.entries(USER_TYPE_LABEL).map(([k, x]) => <option key={k} value={k}>{x}</option>)}</select>
        <input type="date" aria-label="Purchased from" className={inputCls} value={f.date_from} onChange={(e) => set("date_from", e.target.value)} />
        <input type="date" aria-label="Purchased to" className={inputCls} value={f.date_to} onChange={(e) => set("date_to", e.target.value)} />
        <Btn tone="light" onClick={exportCsv}><Download size={14} />Export CSV</Btn>
      </div>
      {err && <><ErrBox>{err}</ErrBox><Btn tone="light" small onClick={() => setVersion((n) => n + 1)}>Retry</Btn></>}
      {!d && !err && <Spinner />}
      {d && (
        <div className="overflow-x-auto bg-white border rounded-xl border-[#E2E8F0]">
          <table className="w-full text-[13px] text-left min-w-[1000px]">
            <thead className="bg-[#F1F3F9] text-[11px] uppercase text-[#475569]"><tr>{cols.map((c, i) => <th key={i} className="px-2 py-2.5">{c}</th>)}</tr></thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={cols.length} className="py-10 text-center text-[#64748B]">No subscriptions match.</td></tr>}
              {rows.map((s) => (
                <React.Fragment key={s._id}>
                  <tr className="align-top border-t border-slate-100 hover:bg-purple-50/40">
                    <td className="px-2 py-2"><div className={cx("font-semibold", !s.user_available && "italic text-slate-500")}>{s.name}</div><div className="text-xs text-[#64748B]">{s.email}</div></td>
                    <td className="px-2 py-2 whitespace-nowrap">{s.mobile || "—"}</td><td className="px-2 py-2">{s.user_type || "—"}</td><td className="px-2 py-2">{s.plan_name}</td>
                    <td className="px-2 py-2 whitespace-nowrap">{fmtDay(s.purchase_date)}</td><td className="px-2 py-2 whitespace-nowrap">{fmtDay(s.expiry_date)}</td>
                    <td className="px-2 py-2"><Chip tone={PAY[s.payment_status]?.[0]}>{PAY[s.payment_status]?.[1] || s.payment_status}</Chip><div className="text-xs text-[#64748B] mt-0.5">{s.amount_minor == null ? "Amount not recorded" : fromMinor(s.amount_minor)}{s.environment === "test" && " (test)"}</div></td>
                    <td className="px-2 py-2"><Chip tone={STATE[s.state]?.[0]}>{STATE[s.state]?.[1]}</Chip></td>
                    <td className="px-2 py-2">{s.benefits.map((b) => <div key={b.category} className="text-xs whitespace-nowrap">{b.category}: {b.remaining == null ? `${b.units} granted` : `${b.used ?? "—"} / ${b.remaining} left of ${b.units}`}</div>)}</td>
                    <td className="px-2 py-2 font-mono text-xs break-all max-w-[140px]">{s.transaction_id || "—"}</td>
                    <td className="px-2 py-2"><Btn tone="soft" small onClick={() => setOpen(open === s._id ? null : s._id)}>{open === s._id ? "Hide" : "Details"}</Btn></td>
                  </tr>
                  {open === s._id && (
                    <tr className="bg-[#F8FAFC]"><td colSpan={cols.length} className="px-3 py-3 text-xs text-[#475569]">
                      <div>Starts {fmtDay(s.start_date)} · Agreed validity {s.validity} · {s.has_snapshot ? `Agreed price ${s.agreed_price == null ? "—" : rupees(s.agreed_price)}` : "Purchased before price snapshots were kept"} · Payment mode {s.payment_mode || "—"} ({s.transaction_status || "—"})</div>
                      {s.history.map((h, i) => <div key={i}>• {fmtDay(h.at)} {h.by}: {h.note} — {h.reason}</div>)}
                      {viewer?.is_superuser && s.state !== "cancelled" && (
                        <div className="flex gap-2 mt-2">
                          {s.state === "active" && <><Btn tone="light" small onClick={() => setAdjust({ s, action: "extend" })}>Extend expiry</Btn><Btn tone="light" small onClick={() => setAdjust({ s, action: "set_units" })}>Adjust remaining units</Btn></>}
                          {["active", "scheduled"].includes(s.state) && <Btn tone="red" small onClick={() => setAdjust({ s, action: "cancel" })}>Cancel subscription</Btn>}
                        </div>)}
                    </td></tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table>
          <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs text-[#64748B] border-t border-[#E2E8F0]">
            <span>{d.total} subscription(s)</span>
            <span className="flex items-center gap-2">
              <select aria-label="Rows per page" className="px-1 py-0.5 border rounded border-[#E2E8F0]" value={f.page_size} onChange={(e) => set("page_size", Number(e.target.value))}>{[10, 25, 50, 100].map((n) => <option key={n}>{n}</option>)}</select>
              <Btn tone="light" small disabled={d.page <= 1} onClick={() => set("page", d.page - 1)}>Previous</Btn><span>Page {d.page} / {d.pages}</span><Btn tone="light" small disabled={d.page >= d.pages} onClick={() => set("page", d.page + 1)}>Next</Btn>
            </span>
          </div>
        </div>
      )}
      {adjust && <AdjustModal {...adjust} onClose={() => setAdjust(null)} onDone={(r) => { setAdjust(null); setVersion((n) => n + 1); onChanged?.(r); }} />}
    </div>
  );
};

const AdjustModal = ({ s, action, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [v, setV] = useState({ days: 7, units: s.benefits[0]?.remaining ?? 0, category: s.benefits[0]?.category, reason: "" });
  const [local, setLocal] = useState("");
  const title = { extend: "Extend Subscription", set_units: "Adjust Remaining Units", cancel: "Cancel Subscription" }[action];
  const submit = () => { if (v.reason.trim().length < 3) return setLocal("A reason is required."); setLocal(""); return run(() => api("subscriptions/adjust", { subscription_id: s._id, action, ...v }), onDone); };
  return (
    <Modal title={title} subtitle={`${s.name} · ${s.plan_name}`} onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn><Btn tone={action === "cancel" ? "red" : "primary"} disabled={busy} onClick={submit}>{busy ? "Saving…" : title}</Btn></>}>
      {action === "extend" && <Field label="Extra days" error={fieldErr.days}><input type="number" min={1} className={inputCls} value={v.days} onChange={(e) => setV({ ...v, days: e.target.value })} /></Field>}
      {action === "set_units" && <><Field label="Benefit"><select className={inputCls} value={v.category} onChange={(e) => setV({ ...v, category: e.target.value })}>{s.benefits.map((b) => <option key={b.category}>{b.category}</option>)}</select></Field><Field label="Remaining units" error={fieldErr.units}><input type="number" min={0} className={inputCls} value={v.units} onChange={(e) => setV({ ...v, units: e.target.value })} /></Field></>}
      {action === "cancel" && <Note>The benefits are removed immediately. No refund is issued from this screen.</Note>}
      <Field label="Reason (recorded in the audit log)" required error={fieldErr.reason}><textarea className={inputCls} rows={3} maxLength={300} value={v.reason} onChange={(e) => setV({ ...v, reason: e.target.value })} /></Field>
      <ErrBox>{local || err}</ErrBox>
    </Modal>
  );
};

export const SubscribersModal = ({ plan, initialState, title, viewer, onClose, onChanged }) => (
  <Modal size="xl" title={title} subtitle={plan.plan_name} onClose={onClose}>
    <SubscriptionTable planId={plan._id} initialState={initialState} viewer={viewer} onChanged={onChanged} />
  </Modal>
);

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
  const num = (k, label, help, min = 0) => <Field label={label} help={help} error={fieldErr[k]}><input type="number" min={min} className={inputCls} disabled={!canEdit} value={s[k]} onChange={(e) => set(k, e.target.value === "" ? "" : Number(e.target.value))} /></Field>;
  const H = ({ children }) => <h4 className="pb-1 mt-3 mb-2 text-sm font-bold border-b text-[#201D4D] border-[#E2E8F0]">{children}</h4>;
  return (
    <Modal size="lg" title="Subscription Settings" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Close</Btn>{canEdit && <Btn disabled={busy} onClick={() => run(() => api("settings/save", s), onSaved)}>{busy ? "Saving…" : "Save Settings"}</Btn>}</>}>
      <ErrBox>{loadErr}</ErrBox>
      {!s && !loadErr && <Spinner />}
      {s && (<>
        {!canEdit && <Note>Only a Super Admin account can change these settings.</Note>}
        {tog("enabled", "Subscription service enabled", "When off, the website shows no plans and refuses new purchases.")}
        {tog("free_plans_enabled", "Free plans available")}
        {tog("discounts_enabled", "Apply plan discounts", "When off, customers see and pay the original price.")}
        <div className="p-3 mb-2 text-sm rounded-xl bg-[#F8FAFC] border border-[#E2E8F0]">
          Currency <b>{d.gateway.currency}</b> · Razorpay <b>{d.gateway.enabled ? `enabled (${d.gateway.environment} mode)` : "not configured"}</b> · Webhook <b>{d.gateway.webhook ? "configured" : "not configured"}</b>.{" "}
          <Link to="/admin-settings/razorpay-setting">Razorpay settings</Link>
          <div className="text-xs text-[#64748B]">Auto-renewal is not supported by the current payment integration.</div>
        </div>
        <H>Catalogue</H>
        <Field label="Order of plans on the website" error={fieldErr.customer_sort}><select className={inputCls} disabled={!canEdit} value={s.customer_sort} onChange={(e) => set("customer_sort", e.target.value)}><option value="newest">Newest first</option><option value="display_order">By display order</option><option value="price_asc">Price: low to high</option><option value="price_desc">Price: high to low</option></select></Field>
        {tog("single_recommended_per_category", "Only one recommended plan per category")}
        {tog("staff_can_manage", "Staff Admins may create and edit plans", "Deleting settings, adjusting subscriptions and these settings stay Super Admin only.")}
        {num("max_image_mb", "Maximum plan image size (MB)", "", 1)}
        <H>Notifications</H>
        {tog("email_notifications", "E-mail notifications", d.email_configured ? "" : "E-mail is not configured yet.")}
        {tog("sms_notifications", "SMS notifications", "Needs the SMS provider (Mobile OTP Settings) and the template below.")}
        <Field label="SMS flow template ID (MSG91)" error={fieldErr.sms_template_id} help="Variables: name, plan, date."><input className={inputCls} disabled={!canEdit} value={s.sms_template_id} onChange={(e) => set("sms_template_id", e.target.value)} /></Field>
        {tog("notify_on_purchase", "Notify the customer when a subscription is activated")}
        <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
          {num("expiry_reminder_days", "Expiry reminder (days before)", "0 = off")}
          {num("renewal_reminder_days", "Renewal reminder (days after expiry)", "0 = off")}
        </div>
        <ErrBox>{err}</ErrBox>
      </>)}
    </Modal>
  );
};
