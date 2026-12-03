import React, { useEffect, useState } from "react";
import { Wand2, X } from "lucide-react";
import { Btn, Check, cx, ErrBox, Field, inputCls, Modal, Note, useCall } from "../VirtualTours/tourUi";
import { api, discountOn, findUsers, ImagePicker, rupees, SitePreview, when } from "./offerUi";

const Section = ({ title, children }) => (
  <fieldset className="p-3 mb-3 border rounded-xl border-[#E2E8F0]"><legend className="float-none w-auto px-1 m-0 text-xs font-bold tracking-wide uppercase text-[#64748B]">{title}</legend>{children}</fieldset>
);
const Ticks = ({ options, value, onChange }) => <span className="flex flex-wrap gap-x-4">{options.map(([k, l]) => <Check key={k} label={l} checked={value.includes(k)} onChange={(on) => onChange(on ? [...value, k] : value.filter((x) => x !== k))} />)}</span>;

const UserPicker = ({ value, onChange }) => {
  const [q, setQ] = useState("");
  const [found, setFound] = useState([]);
  const [names, setNames] = useState({});
  useEffect(() => {
    if (q.trim().length < 2) { setFound([]); return undefined; }
    const t = setTimeout(() => findUsers(q.trim()).then((d) => setFound(d.users)).catch(() => setFound([])), 300);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <Field label="Selected Eligible Users" help="Only these accounts, when set.">
      <span className="flex flex-wrap gap-1 mb-1">{value.map((id) => <span key={id} className="inline-flex items-center gap-1 px-2 py-0.5 text-xs rounded-full bg-purple-50 text-[#6d1fc9]">{names[id] || `User …${id.slice(-6)}`}<button type="button" aria-label="Remove user" onClick={(e) => { e.preventDefault(); onChange(value.filter((x) => x !== id)); }}><X size={11} /></button></span>)}</span>
      <input className={inputCls} placeholder="Search name, e-mail or mobile" value={q} onChange={(e) => setQ(e.target.value)} />
      {found.length > 0 && <span className="block mt-1 overflow-y-auto border rounded-lg max-h-36 border-[#E2E8F0]">{found.map((u) => <button key={u._id} type="button" onClick={(e) => { e.preventDefault(); if (!value.includes(u._id)) onChange([...value, u._id]); setNames((n) => ({ ...n, [u._id]: u.full_name })); setQ(""); }} className="block w-full px-3 py-1.5 text-left text-sm hover:bg-purple-50">{u.full_name || "Unnamed"} <span className="text-xs text-[#64748B]">{u.email}</span></button>)}</span>}
    </Field>
  );
};

const initialRules = (x, meta, coupon) => ({
  discount_type: x?.discount_type || (coupon ? "percentage" : "none"), discount_value: x?.discount_value || "", max_discount: x?.max_discount || "", min_order: x?.min_order || "",
  plan_ids: x?.plan_ids || [], start_at: x?.start_local || "", end_at: x?.end_local || "", no_expiry: x ? !x.end_at : false, audience: x?.audience || [], cities: (x?.cities || []).join(", "),
  user_ids: x?.user_ids || [], sub_plan_ids: x?.sub_plan_ids || [], total_limit: x ? x.total_limit : coupon ? meta.settings.default_coupon_limit : 0, per_user_limit: x ? x.per_user_limit : 1,
  first_purchase_only: x?.first_purchase_only || false, combinable: x?.combinable || false, is_active: x ? x.is_active : true,
});
const payload = (v, isNew) => {
  const out = { ...v, cities: v.cities.split(",").map((c) => c.trim()).filter(Boolean), end_at: v.no_expiry ? "" : v.end_at };
  if (!isNew && !v.no_expiry && !v.end_at) delete out.end_at;
  return out;
};
const checkRules = (v, e, applies) => {
  if (applies && v.discount_type === "none") e.discount_type = "Choose a discount type.";
  if (v.discount_type !== "none") {
    if (!(Number(v.discount_value) > 0)) e.discount_value = "Enter a discount above 0.";
    else if (v.discount_type === "percentage" && Number(v.discount_value) > 100) e.discount_value = "A percentage cannot exceed 100.";
  }
  if (Number(v.max_discount) < 0 || Number(v.min_order) < 0) e.min_order = "Amounts cannot be negative.";
  if (v.start_at && v.end_at && !v.no_expiry && v.end_at <= v.start_at) e.end_at = "The expiry must be after the start.";
};

const DiscountFields = ({ v, set, E, meta, applies, allowNone }) => {
  const plans = meta.options.plans.filter((p) => !p.archived);
  const [sample, setSample] = useState("");
  const plan = plans.find((p) => p._id === sample) || plans.find((p) => v.plan_ids.includes(p._id)) || plans[0];
  const off = plan ? discountOn(v, plan.price) : 0;
  const eligible = plan && Number(plan.price) >= Number(v.min_order || 0) && (!v.plan_ids.length || v.plan_ids.includes(plan._id));
  return (
    <>
      <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
        <Field label="Discount Type" error={E.discount_type}><select className={inputCls} value={v.discount_type} onChange={(e) => set("discount_type", e.target.value)}>{allowNone && <option value="none">No discount (announcement)</option>}<option value="percentage">Percentage</option><option value="fixed">Fixed amount</option></select></Field>
        <Field label={v.discount_type === "fixed" ? "Discount Amount (INR)" : "Discount Percentage"} error={E.discount_value}><input type="number" min={0} step="0.01" className={inputCls} disabled={v.discount_type === "none"} value={v.discount_value} onChange={(e) => set("discount_value", e.target.value)} /></Field>
        <Field label="Maximum Discount (INR)" help="Blank = no cap" error={E.max_discount}><input type="number" min={0} step="0.01" className={inputCls} value={v.max_discount} onChange={(e) => set("max_discount", e.target.value)} /></Field>
        <Field label="Minimum Purchase (INR)" help="Blank = none" error={E.min_order}><input type="number" min={0} step="0.01" className={inputCls} value={v.min_order} onChange={(e) => set("min_order", e.target.value)} /></Field>
      </div>
      {applies && <Field label="Applicable Subscription Plans" error={E.plan_ids} help="None ticked = every plan. Subscriptions are the only paid service; currency INR."><Ticks options={plans.map((p) => [p._id, `${p.name} (${rupees(p.price)})`])} value={v.plan_ids} onChange={(x) => set("plan_ids", x)} /></Field>}
      {applies && plan && v.discount_type !== "none" && (
        <div className="flex flex-wrap items-center gap-2 p-2 mb-3 text-sm rounded-lg bg-purple-50" data-testid="discount-preview">
          Example on <select aria-label="Example plan" className="px-1 py-0.5 text-xs border rounded" value={plan._id} onChange={(e) => setSample(e.target.value)}>{plans.map((p) => <option key={p._id} value={p._id}>{p.name}</option>)}</select>
          {eligible ? <span>{rupees(plan.price)} − {rupees(off)} = <b>{rupees(Math.round((Number(plan.price) - off) * 100) / 100)}</b></span> : <span className="text-amber-800">not eligible for this plan</span>}
        </div>
      )}
    </>
  );
};

const ValidityFields = ({ v, set, E }) => (
  <Section title="Validity (India Standard Time)">
    <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
      <Field label="Start date and time" help="Blank = immediately. A future time schedules publication." error={E.start_at}><input type="datetime-local" className={inputCls} value={v.start_at} onChange={(e) => set("start_at", e.target.value)} /></Field>
      <Field label="Expiry date and time" error={E.end_at}><input type="datetime-local" className={inputCls} disabled={v.no_expiry} value={v.no_expiry ? "" : v.end_at} onChange={(e) => set("end_at", e.target.value)} /></Field>
    </div>
    <Check label="No expiry" checked={v.no_expiry} onChange={(x) => set("no_expiry", x)} />
  </Section>
);

const AudienceFields = ({ v, set, E, meta }) => (
  <Section title="Target audience (enforced by the server)">
    <Field label="Customer groups" error={E.audience} help="Nothing selected anywhere here = all users. Buyers and tenants register as Owners, so they share one group."><Ticks options={Object.entries(meta.options.audiences)} value={v.audience} onChange={(x) => set("audience", x)} /></Field>
    <Field label="Selected Cities" help="Comma separated, matched with the customer's profile city." error={E.cities}><input className={inputCls} value={v.cities} onChange={(e) => set("cities", e.target.value)} /></Field>
    <Field label="Subscribers of these plans" error={E.sub_plan_ids}><Ticks options={meta.options.plans.map((p) => [p._id, p.name])} value={v.sub_plan_ids} onChange={(x) => set("sub_plan_ids", x)} /></Field>
    <UserPicker value={v.user_ids} onChange={(x) => set("user_ids", x)} />
  </Section>
);

const UsageFields = ({ v, set, E }) => (
  <Section title="Usage restrictions (checkout discounts)">
    <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
      <Field label="Maximum Total Redemptions" help="0 = unlimited" error={E.total_limit}><input type="number" min={0} className={inputCls} value={v.total_limit} onChange={(e) => set("total_limit", e.target.value)} /></Field>
      <Field label="Maximum Usage Per User" help="1 = one-time use, 0 = multiple uses without limit" error={E.per_user_limit}><input type="number" min={0} className={inputCls} value={v.per_user_limit} onChange={(e) => set("per_user_limit", e.target.value)} /></Field>
    </div>
    <Check label="First purchase only" checked={v.first_purchase_only} onChange={(x) => set("first_purchase_only", x)} />
    <Check label="Allow combining with another offer / coupon" checked={v.combinable} onChange={(x) => set("combinable", x)} note="Also needs “Allow coupon stacking” in Offer Settings; both sides must allow it." />
  </Section>
);

export const OfferForm = ({ offer, meta, onClose, onDone }) => {
  const { busy, err, fieldErr, run } = useCall();
  const [local, setLocal] = useState({});
  const [img, setImg] = useState({ file: null, remove: false, preview: offer?.offer_img || "" });
  const [mode, setMode] = useState("card");
  const owner = offer?.source === "owner";
  const [v, setV] = useState(() => ({
    offer_name: offer?.offer_name || "", offer_description: offer?.offer_description || "", category: offer?.category || meta.options.categories[0], terms: offer?.terms || "",
    priority: offer?.priority || 0, is_featured: offer?.is_featured || false, applies_to_subscription: offer?.applies_to_subscription || false, coupon_code: offer?.coupon_code || "",
    ...initialRules(offer, meta, false),
  }));
  const set = (k, x) => { setV((p) => ({ ...p, [k]: x })); setLocal((p) => (p[k] ? { ...p, [k]: "" } : p)); };
  const submit = () => {
    const e = {};
    if (v.offer_name.trim().length < 2) e.offer_name = "Enter the offer name.";
    if (v.offer_description.trim().length < 3) e.offer_description = "Enter a description.";
    if (!offer && !v.no_expiry && !v.end_at && !meta.settings.default_validity_days) e.end_at = "Set an expiry date, or tick “No expiry”.";
    checkRules(v, e, v.applies_to_subscription);
    setLocal(e);
    if (Object.keys(e).length) return;
    const form = new FormData();
    if (offer) form.append("offer_id", offer._id);
    const data = payload(v, !offer);
    if (owner) delete data.applies_to_subscription;
    Object.entries(data).forEach(([k, x]) => form.append(k, Array.isArray(x) ? JSON.stringify(x) : String(x)));
    if (img.file) form.append("offer_img", img.file);
    if (img.remove) form.append("remove_image", "true");
    run(() => api(offer ? "update" : "create", {}, form), onDone);
  };
  const E = { ...fieldErr, ...local };
  const live = { ...v, offer_img: img.preview, valid_text: v.no_expiry || !v.end_at ? "No expiry" : `Valid until ${when(`${v.end_at}:00+05:30`)}` };
  return (
    <Modal size="xl" title={offer ? "Edit Offer" : "Create Offer"} subtitle={!offer && meta.settings.require_approval ? "New offers wait for approval." : "Nothing is saved until you press Save."} onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={submit}>{busy ? "Saving…" : offer ? "Save Changes" : "Save Offer"}</Btn></>}>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div className="min-w-0">
          <Section title="Basic information">
            {owner && <Note>This offer was created by a property owner. You can edit its presentation and validity; it cannot discount subscriptions.</Note>}
            <Field label="Offer Name" required error={E.offer_name}><input className={inputCls} maxLength={120} value={v.offer_name} onChange={(e) => set("offer_name", e.target.value)} /></Field>
            <Field label="Offer Description" required error={E.offer_description}><textarea className={inputCls} rows={3} maxLength={1000} value={v.offer_description} onChange={(e) => set("offer_description", e.target.value)} /></Field>
            <ImagePicker existing={offer?.offer_img} maxMb={meta.settings.max_image_mb} onChange={setImg} error={E.offer_img} />
            <div className="grid grid-cols-1 gap-x-3 sm:grid-cols-2">
              <Field label="Offer Category" required error={E.category}><select className={inputCls} value={v.category} onChange={(e) => set("category", e.target.value)}>{owner && !offer.category.endsWith("Offer") ? null : null}{owner && <option>{meta.options.property_category}</option>}{meta.options.categories.map((c) => <option key={c}>{c}</option>)}</select></Field>
              <Field label="Display Priority" help="Higher shows first" error={E.priority}><input type="number" min={0} className={inputCls} value={v.priority} onChange={(e) => set("priority", e.target.value)} /></Field>
            </div>
            <Field label="Terms and Conditions" error={E.terms}><textarea className={inputCls} rows={2} maxLength={3000} value={v.terms} onChange={(e) => set("terms", e.target.value)} /></Field>
            <Check label={`Featured offer (up to ${meta.settings.max_featured})`} checked={v.is_featured} onChange={(x) => set("is_featured", x)} />
            {E.is_featured && <div role="alert" className="text-xs text-red-600">{E.is_featured}</div>}
          </Section>
          <Section title="Discount">
            {!owner && <Check label="Apply this discount automatically at subscription checkout" checked={v.applies_to_subscription} onChange={(x) => setV((p) => ({ ...p, applies_to_subscription: x, discount_type: x && p.discount_type === "none" ? "percentage" : p.discount_type }))} note="Without this the discount is promotional text only: ApnaGhar takes online payment only for subscriptions." />}
            <DiscountFields v={v} set={set} E={E} meta={meta} applies={v.applies_to_subscription} allowNone />
            <Field label="Show a coupon code on this offer" error={E.coupon_code} help="Create the coupon first; its own rules decide the discount."><select className={inputCls} value={v.coupon_code} onChange={(e) => set("coupon_code", e.target.value)}><option value="">None</option>{meta.options.coupon_codes.map((c) => <option key={c}>{c}</option>)}</select></Field>
          </Section>
          <ValidityFields v={v} set={set} E={E} />
          <AudienceFields v={v} set={set} E={E} meta={meta} />
          <UsageFields v={v} set={set} E={E} />
          <ErrBox>{err}</ErrBox>
        </div>
        <aside className="lg:sticky lg:top-0 lg:self-start" aria-label="Live offer preview">
          <div className="flex gap-1 mb-2" role="group" aria-label="Preview mode">{[["card", "Homepage card"], ["desktop", "Desktop"], ["mobile", "Mobile"]].map(([k, l]) => <button key={k} type="button" aria-pressed={mode === k} onClick={() => setMode(k)} className={cx("px-2.5 py-1 text-xs font-semibold rounded-lg", mode === k ? "bg-[#201D4D] text-white" : "bg-slate-100 text-[#64748B]")}>{l}</button>)}</div>
          <SitePreview o={live} mode={mode} />
          <p className="mt-2 text-[11px] text-[#64748B]">The website shows offers as cards (homepage carousel and offer list); it has no separate full-width promotional banner.</p>
        </aside>
      </div>
    </Modal>
  );
};

export const CouponForm = ({ coupon, meta, onClose, onDone }) => {
  const { busy, err, fieldErr, run, setErr } = useCall();
  const [local, setLocal] = useState({});
  const [v, setV] = useState(() => ({ code: coupon?.code || "", name: coupon?.name || "", description: coupon?.description || "", ...initialRules(coupon, meta, true) }));
  const set = (k, x) => { setV((p) => ({ ...p, [k]: x })); setLocal((p) => (p[k] ? { ...p, [k]: "" } : p)); };
  const generate = () => api("coupons/generate", { prefix: v.name.split(" ")[0] || "APNA" }).then((d) => set("code", d.code)).catch((e) => setErr(e.message));
  const submit = () => {
    const e = {};
    if (!coupon && !/^[A-Z0-9][A-Z0-9_-]{2,23}$/.test(v.code)) e.code = "3 to 24 characters: letters, numbers, - or _.";
    if (v.name.trim().length < 2) e.name = "Enter the coupon name.";
    if (!coupon && !v.no_expiry && !v.end_at && !meta.settings.default_validity_days) e.end_at = "Set an expiry date, or tick “No expiry”.";
    checkRules(v, e, true);
    setLocal(e);
    if (Object.keys(e).length) return;
    run(() => api("coupons/save", { ...payload(v, !coupon), ...(coupon ? { coupon_id: coupon._id } : {}) }), onDone);
  };
  const E = { ...fieldErr, ...local };
  return (
    <Modal size="lg" title={coupon ? `Edit Coupon ${coupon.code}` : "Create Coupon"} subtitle="Applied by customers at subscription checkout." onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={submit}>{busy ? "Saving…" : "Save Coupon"}</Btn></>}>
      <Section title="Coupon">
        <Field label="Coupon Code" required error={E.code} help={coupon ? "A code cannot be changed; duplicate the coupon instead." : "Stored in capitals without spaces."}>
          <span className="flex gap-2"><input className={cx(inputCls, "font-mono uppercase")} maxLength={24} disabled={Boolean(coupon)} value={v.code} onChange={(e) => set("code", e.target.value.toUpperCase().replace(/\s/g, ""))} />{!coupon && <Btn tone="soft" onClick={(e) => { e.preventDefault(); generate(); }}><Wand2 size={14} />Generate</Btn>}</span>
        </Field>
        <Field label="Coupon Name" required error={E.name}><input className={inputCls} maxLength={120} value={v.name} onChange={(e) => set("name", e.target.value)} /></Field>
        <Field label="Description" error={E.description}><textarea className={inputCls} rows={2} maxLength={1000} value={v.description} onChange={(e) => set("description", e.target.value)} /></Field>
        <Check label="Active" checked={v.is_active} onChange={(x) => set("is_active", x)} />
      </Section>
      <Section title="Discount"><DiscountFields v={v} set={set} E={E} meta={meta} applies /></Section>
      <ValidityFields v={v} set={set} E={E} />
      <UsageFields v={v} set={set} E={E} />
      <AudienceFields v={v} set={set} E={E} meta={meta} />
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};
