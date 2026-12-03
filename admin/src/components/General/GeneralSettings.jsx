import React, { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { Building2, ExternalLink, Gauge, Globe, History, ImageIcon, Languages, LayoutList, Phone, RefreshCw, Save, Search as Seo, Share2, Smartphone, Undo2 } from "lucide-react";
import { Btn, cx, ErrBox, inputCls, Modal, Note, Spinner } from "../VirtualTours/tourUi";
import { Failed, makeApi, mediaUrl, Page, Pager, Panel, Pill, useLoad, when } from "../shared/adminKit";

const api = makeApi("admin_general");
const SOCIALS = [["linkedin", "LinkedIn URL"], ["facebook", "Facebook URL"], ["instagram", "Instagram URL"], ["youtube", "YouTube URL"], ["twitter", "X / Twitter URL"], ["whatsapp_channel", "WhatsApp Channel URL"], ["telegram", "Telegram URL"]];
// [key, label, type, help]
const SCHEMA = {
  business: ["Business Information", Building2, [["business_name", "Business Name"], ["about_houzza", "About ApnaGhar (company description)", "area"], ["address", "Registered Business Address", "area"], ["city", "City"], ["state", "State"], ["country", "Country"], ["pin_code", "PIN Code"], ["gst_number", "GST Number (optional)"], ["registration_info", "Business Registration Information", "area"]]],
  limits: ["Free Access & Usage Limits", Gauge, [
    ["free_view_count", "Free property contact views", "number", "Per account, lifetime allowance given when the account is created. Existing accounts keep what they have."],
    ["free_project_view_count", "Free project contact views", "number", "Per account, lifetime allowance given at registration."],
    ["free_post_count", "Free properties post", "number", "Per account, lifetime allowance given at registration."],
    ["free_project_post_count", "Free project post count", "number", "Per account, lifetime allowance given at registration."],
    ["max_images_per_property", "Maximum photos per property", "number", "Per property. 0 = no extra limit (each upload still allows 5)."],
    ["max_saved_properties", "Maximum saved listings", "number", "Per account at any one time. 0 = unlimited."],
    ["max_open_tours", "Maximum open virtual tour bookings", "number", "Per account at any one time. 0 = unlimited."]]],
  website: ["Website Configuration", Globe, [["website_name", "Website Name"], ["website_url", "Business Website URL", "url"]]],
  contact: ["Contact & Support", Phone, [["contact", "Primary Contact Number"], ["secondary_phone", "Secondary Contact Number"], ["whatsapp_number", "WhatsApp Support Number"], ["emaild_id", "Customer Support Email"], ["enquiry_email", "Business Enquiry Email"], ["office_address", "Office Address", "area"], ["maps_url", "Google Maps Location URL", "url"], ["latitude", "Latitude"], ["longitude", "Longitude"], ["working_days", "Support Working Days"], ["working_hours", "Support Working Hours"]]],
  social: ["Social Media Links", Share2, SOCIALS.map(([k, l]) => [k, l, "social"])],
  apps: ["Mobile Application", Smartphone, [
    ["app_launch_status", "Application Launch Status", [["auto", "Automatic - live once an app is marked available"], ["coming_soon", "Coming Soon (hide download links)"], ["unavailable", "Temporarily Unavailable (downloads disabled)"]], "Controls the website's Download App page."],
    ["playstore", "Google Play Store URL", "url", "https://play.google.com/store/apps/details?id=your.package.name"], ["android_available", "Android app is available", "bool"],
    ["appstore", "Apple App Store URL", "url", "https://apps.apple.com/in/app/your-app/id123456789"], ["ios_available", "iOS app is available", "bool"],
    ["app_version", "Application Version"], ["app_launch_date", "App Launch Date", "date", "Shown while Coming Soon; a past date is hidden."],
    ["app_qr_enabled", "Enable QR Code", "bool", "QR codes are generated from the store links above."],
    ["app_send_link_enabled", "Enable Send Download Link", "bool", "Uses the configured e-mail and SMS providers."],
    ["app_sms_template_id", "App Link SMS Template ID (MSG91)", "text", "A flow with the variable ##link##. Needed for SMS; the key comes from Mobile OTP Settings."],
    ["app_notify_enabled", "Enable Launch Notifications", "bool", "Sign-ups are listed under Notifications > App Launch Registrations."],
    ["app_hero_heading", "App Hero Heading", "area", "Optional. The second line is highlighted. Blank = default heading."],
    ["app_hero_description", "App Hero Description", "area", "Optional. Blank = default description."],
    ["app_launch_message", "Launch Announcement Message", "area", "Optional. Shown on the Download App page and used in launch notices."],
    ["qr_image", "Footer QR Code image (optional)", "image"],
    ["app_shot_home", "App Preview: Home screen", "image"], ["app_shot_search", "App Preview: Property Search", "image"], ["app_shot_details", "App Preview: Property Details", "image"],
    ["app_shot_saved", "App Preview: Saved Properties", "image"], ["app_shot_post", "App Preview: Post Property", "image"], ["app_shot_profile", "App Preview: User Profile", "image"]]],
  branding: ["Branding", ImageIcon, [["display_name", "Website Display Name"], ["tagline", "Website Tagline"], ["logo", "Customer Website Logo", "image"], ["admin_logo", "Admin Logo", "image"], ["favicon", "Favicon", "image"], ["footer_logo", "Footer Logo", "image"]]],
  seo: ["SEO & Metadata", Seo, [["meta_title", "Default Website Title"], ["meta_description", "Meta Description", "area"], ["meta_keywords", "Default Meta Keywords"], ["og_title", "Open Graph Title"], ["og_description", "Open Graph Description", "area"], ["og_image", "Social Sharing Image", "image"], ["canonical_url", "Canonical Website URL", "url"], ["allow_indexing", "Allow search engines to index the public website", "bool", "localhost and private addresses are always marked noindex, and the Admin panel is never indexed."]]],
  features: ["Feature Management", LayoutList, [["feature_property_posting", "Property Posting", "bool"], ["feature_project_posting", "Project Posting", "bool"], ["feature_comparison", "Property Comparison", "bool"], ["feature_saved_properties", "Saved Properties", "bool"], ["feature_saved_searches", "Saved Searches", "bool"], ["feature_language_selection", "Language Selection", "bool"], ["feature_dark_mode", "Dark Mode", "bool"], ["feature_download_app", "Download App page and navbar button", "bool"], ["maintenance_mode", "Maintenance Mode", "bool", "The website shows a maintenance screen and refuses customer submissions. The Admin panel keeps working."], ["maintenance_message", "Maintenance message", "area"]]],
  regional: ["Regional Preferences", Languages, [["default_language", "Default Language", [["en", "English"], ["mr", "Marathi"], ["hi", "Hindi"]], "Used only for visitors who have not chosen a language themselves."], ["date_format", "Date Format", [["DD MMM YYYY", "31 Dec 2026"], ["DD/MM/YYYY", "31/12/2026"], ["YYYY-MM-DD", "2026-12-31"]], "Used for notification and feedback dates on the website."], ["time_format", "Time Format", [["12h", "12 hour"], ["24h", "24 hour"]]]]],
};
const DEDICATED = [["feedback", "Customer Feedback", "/feedbacks"], ["offers", "Offers & Coupons", "/offers"], ["virtual_tours", "Virtual Tours", "/virtual-tour-all"], ["notifications", "Customer Notifications", "/notificationsList"]];
const label = (key) => { for (const [, , fields] of Object.values(SCHEMA)) { const f = fields.find((x) => x[0] === key); if (f) return f[1]; } return key.replace(/^show_/, "Show ").replace(/_/g, " "); };

const History_ = ({ onClose }) => {
  const [page, setPage] = useState(1);
  const { data: d, error, reload } = useLoad(() => api("history", { page }), page);
  return (
    <Modal size="xl" title="Change History" subtitle="Every General Settings change, newest first." onClose={onClose}>
      {error && <Failed error={error} onRetry={reload} />}{!d && !error && <Spinner />}
      {d && d.total === 0 && <p className="py-8 text-center text-[#64748B]">No changes have been recorded yet.</p>}
      {d?.history.map((h, i) => <div key={i} className="py-2 border-b border-slate-100"><div className="text-sm font-semibold">{h.by} <span className="font-normal text-[#64748B]">· {when(h.at)}</span></div>{h.changes.map((c) => <div key={c.field} className="text-xs break-all text-[#64748B]"><b className="text-[#172033]">{label(c.field)}:</b> “{String(c.from ?? "")}” → “{String(c.to ?? "")}”</div>)}</div>)}
      {d && d.total > 0 && <Pager meta={d} onPage={setPage} />}
    </Modal>
  );
};

const ImageSetting = ({ k, title, preview, canEdit, onSaved }) => {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [pick, setPick] = useState(null);
  const local = useMemo(() => (pick ? URL.createObjectURL(pick) : ""), [pick]);
  const send = (remove) => {
    const form = new FormData(); form.append("key", k); if (remove) form.append("remove", "true"); else form.append("image", pick);
    setBusy(true); setErr("");
    api("upload", {}, form).then((r) => { setPick(null); toast.success(r.message); onSaved(r); }).catch((e) => setErr(e.errors?.image || e.message)).finally(() => setBusy(false));
  };
  return (
    <div className="p-3 border rounded-xl border-[#E2E8F0]">
      <div className="mb-2 text-sm font-medium">{title}</div>
      <div className="flex items-center justify-center h-20 mb-2 rounded-lg bg-[#F8FAFC]">{local || preview ? <img src={local || mediaUrl(preview)} alt={`${title} preview`} className="object-contain max-h-16 max-w-full" /> : <span className="text-xs text-slate-400">Default ApnaGhar branding</span>}</div>
      {canEdit && <div className="flex flex-wrap items-center gap-2"><input type="file" aria-label={title} accept="image/png,image/jpeg,image/webp" className="text-xs" onChange={(e) => { const f = e.target.files[0]; if (f && f.size > 2 * 1024 * 1024) { setErr("The image must be 2 MB or smaller."); return; } setErr(""); setPick(f || null); }} />
        {pick && <Btn small disabled={busy} onClick={() => send(false)}>{busy ? "Saving…" : "Save image"}</Btn>}{!pick && preview && <Btn small tone="light" disabled={busy} onClick={() => send(true)}>Remove</Btn>}</div>}
      {err && <div role="alert" className="mt-1 text-xs text-red-600">{err}</div>}
    </div>
  );
};

const GeneralSettings = () => {
  const { data: d, loading, error, reload } = useLoad(() => api("get"), "g");
  const [saved, setSaved] = useState(null);
  const [draft, setDraft] = useState({});
  const [category, setCategory] = useState(() => new URLSearchParams(window.location.search).get("section") || "business");
  const [errors, setErrors] = useState({});
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [history, setHistory] = useState(false);
  const [previews, setPreviews] = useState({});
  useEffect(() => { if (d) { setSaved(d.values); setPreviews(d.previews); } }, [d]);

  const dirtyIn = useCallback((c) => SCHEMA[c][2].some(([k, , t]) => [k, ...(t === "social" ? [`show_${k}`] : [])].some((x) => x in draft)), [draft]);
  const dirty = Object.keys(draft).length > 0;
  useEffect(() => {
    if (!dirty) return undefined;
    const unload = (e) => { e.preventDefault(); e.returnValue = ""; };
    const click = (e) => { const a = e.target.closest?.("a[href]"); if (a && !a.target && !a.getAttribute("href").startsWith("#") && !window.confirm("You have unsaved settings. Leave this page and discard them?")) { e.preventDefault(); e.stopPropagation(); } };
    window.addEventListener("beforeunload", unload); document.addEventListener("click", click, true);
    return () => { window.removeEventListener("beforeunload", unload); document.removeEventListener("click", click, true); };
  }, [dirty]);

  const value = (k) => (k in draft ? draft[k] : saved?.[k]);
  const set = (k, v) => { setDraft((p) => { const n = { ...p, [k]: v }; if (String(v) === String(saved[k])) delete n[k]; return n; }); setErrors((p) => ({ ...p, [k]: undefined })); };
  const keys = (c) => SCHEMA[c][2].flatMap(([k, , t]) => (t === "image" ? [] : t === "social" ? [k, `show_${k}`] : [k]));
  const reset = () => { setDraft((p) => Object.fromEntries(Object.entries(p).filter(([k]) => !keys(category).includes(k)))); setErrors({}); setFailure(""); };
  const save = () => {
    const values = Object.fromEntries(keys(category).filter((k) => k in draft).map((k) => [k, draft[k]]));
    if (!Object.keys(values).length) return;
    if (values.maintenance_mode === true && !window.confirm("Turn on maintenance mode? Customers will see a maintenance screen until you switch it off.")) return;
    setBusy(true); setFailure(""); setErrors({});
    api("save", { category, values }).then((r) => { setSaved(r.values); setDraft((p) => Object.fromEntries(Object.entries(p).filter(([k]) => !(k in values)))); toast.success(r.message); })
      .catch((e) => { setErrors(e.errors || {}); setFailure(e.message); toast.error(e.message); }).finally(() => setBusy(false));
  };
  const canEdit = d?.can_edit;
  const website = saved?.website_url || `${window.location.protocol}//${window.location.hostname}:4000`;
  const [title, , fields] = SCHEMA[category] || SCHEMA.business;

  const control = ([k, text, type, help]) => {
    const error_ = errors[k];
    const note = <>{help && <span className="block mt-1 text-xs text-[#64748B]">{help}</span>}{error_ && <span role="alert" className="block mt-1 text-xs text-red-600">{error_}</span>}</>;
    if (type === "image") return <ImageSetting key={k} k={k} title={text} preview={previews[k]} canEdit={canEdit} onSaved={(r) => { setSaved(r.values); setPreviews((p) => ({ ...p, [k]: r.preview })); }} />;
    if (type === "bool") return <div key={k} className="sm:col-span-2"><label className="flex items-center justify-between gap-3 p-3 border cursor-pointer rounded-xl border-[#E2E8F0]"><span className="text-sm font-medium">{text}{help && <span className="block text-xs font-normal text-[#64748B]">{help}</span>}</span><input type="checkbox" role="switch" aria-label={text} className="w-5 h-5 accent-[#8B2CF5]" disabled={!canEdit} checked={Boolean(value(k))} onChange={(e) => set(k, e.target.checked)} /></label>{error_ && <span role="alert" className="text-xs text-red-600">{error_}</span>}</div>;
    const common = { id: `set-${k}`, className: cx(inputCls, error_ && "!border-red-400"), disabled: !canEdit, value: value(k) ?? "", onChange: (e) => set(k, e.target.value) };
    if (type === "social") return (
      <div key={k} className="sm:col-span-2"><label htmlFor={`set-${k}`} className="block mb-1 text-sm font-medium">{text}</label>
        <div className="flex flex-wrap items-center gap-2"><input {...common} className={cx(common.className, "!flex-1 !w-auto min-w-[200px]")} placeholder="https://…" />
          {/^https?:\/\//.test(value(k) || "") && <a href={value(k)} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs"><ExternalLink size={13} />Open link</a>}
          <label className="flex items-center gap-1 text-xs text-[#64748B]"><input type="checkbox" aria-label={`Show ${text}`} className="accent-[#8B2CF5]" disabled={!canEdit} checked={Boolean(value(`show_${k}`))} onChange={(e) => set(`show_${k}`, e.target.checked)} />Show on website</label></div>{note}</div>
    );
    return (
      <div key={k} className={type === "area" ? "sm:col-span-2" : ""}><label htmlFor={`set-${k}`} className="block mb-1 text-sm font-medium">{text}</label>
        {Array.isArray(type) ? <select {...common}>{type.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select> : type === "area" ? <textarea {...common} rows={2} maxLength={400} /> : <input {...common} type={type === "number" || type === "date" ? type : "text"} min={type === "number" ? 0 : undefined} />}{note}</div>
    );
  };

  return (
    <Page title="General Settings" subtitle="Manage platform configuration, business information, customer access limits and website preferences."
      actions={<>{dirty && <Pill tone="amber">Unsaved changes</Pill>}<Btn tone="light" onClick={() => (!dirty || window.confirm("Discard unsaved changes and reload?")) && (setDraft({}), reload())}><RefreshCw size={15} />Refresh</Btn>
        <Btn tone="light" onClick={() => window.open(website, "_blank", "noopener,noreferrer")}><Globe size={15} />View Website</Btn><Btn tone="navy" onClick={() => setHistory(true)}><History size={15} />View Change History</Btn>
        <Btn disabled={!canEdit || busy || !dirtyIn(category in SCHEMA ? category : "business")} onClick={save}><Save size={15} />{busy ? "Saving…" : "Save Changes"}</Btn></>}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      {loading && !saved && <Spinner />}
      {error && <Failed error={error} onRetry={reload} />}
      {saved && (<>
        <div className="mb-3 text-xs text-[#64748B]">{d?.last ? `Last updated ${when(d.last.at)} by ${d.last.by}` : "No changes recorded through this page yet."}</div>
        {!canEdit && <Note>Only a Super Admin account can change these settings.</Note>}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[250px_minmax(0,1fr)]">
          <nav aria-label="Settings categories" className="flex gap-1.5 overflow-x-auto lg:flex-col lg:overflow-visible lg:self-start">
            {Object.entries(SCHEMA).map(([k, [text, Icon]]) => <button key={k} type="button" aria-current={category === k ? "page" : undefined} onClick={() => { setCategory(k); setFailure(""); }} className={cx("flex items-center flex-none gap-2 px-3 py-2.5 text-sm font-semibold text-left rounded-xl border", category === k ? "bg-[#201D4D] border-[#201D4D] text-white" : "bg-white border-[#E2E8F0] text-[#475569] hover:border-purple-300")}><Icon size={16} /><span className="flex-1 whitespace-nowrap">{text}</span>{dirtyIn(k) && <span aria-label="unsaved" className="w-2 h-2 rounded-full bg-[#F59E0B]" />}</button>)}
          </nav>
          <div className="min-w-0">
            <Panel title={title}>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">{fields.map(control)}</div>
              {category === "features" && <div className="mt-4"><div className="mb-2 text-sm font-bold text-[#201D4D]">Managed on their own pages</div>{DEDICATED.map(([k, text, to]) => <div key={k} className="flex items-center justify-between gap-3 p-3 mb-2 border rounded-xl border-[#E2E8F0]"><span className="text-sm font-medium">{text} <Pill tone={d.dedicated[k] ? "green" : "slate"}>{d.dedicated[k] ? "On" : "Off"}</Pill></span><Link to={to} className="text-sm">Open settings</Link></div>)}</div>}
              {category === "limits" && <p className="mt-3 mb-0 text-xs text-[#64748B]">Paid plan benefits are managed in Subscription Plans and are not changed here.</p>}
              {category === "regional" && <p className="mt-3 mb-0 text-xs text-[#64748B]">Currency is INR and the timezone is Asia/Kolkata throughout the platform; neither is configurable.</p>}
              {category === "website" && <p className="mt-3 mb-0 text-xs text-[#64748B]">Payment, SMS, e-mail and AI keys have their own pages under Settings and are not repeated here.</p>}
              <ErrBox>{failure}</ErrBox>
              <div className="flex flex-wrap justify-end gap-2 mt-4"><Btn tone="light" disabled={!dirtyIn(category)} onClick={reset}><Undo2 size={14} />Reset Unsaved Changes</Btn><Btn disabled={!canEdit || busy || !dirtyIn(category)} onClick={save}><Save size={14} />Save {title}</Btn></div>
            </Panel>
          </div>
        </div>
      </>)}
      {history && <History_ onClose={() => setHistory(false)} />}
    </Page>
  );
};

export default GeneralSettings;
