// Contact-page feedback form and the signed-in customer's own feedback with replies.
import React, { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { fmtDateTime, useSite } from "./siteConfig";

const API = process.env.REACT_APP_API_URL;
const RATINGS = ["", "Poor", "Fair", "Good", "Very Good", "Excellent"];
const EMPTY = { name: "", contact_number: "", email: "", property_name: "", category: "General Feedback", subject: "", feedback_msg: "", rating: 0, anonymous: false };
const DEFAULTS = { categories: ["General Feedback"], enabled: true, rating_enabled: true, attachments_enabled: false, allow_anonymous: false, max_length: 555 };
const input = "w-full px-3 py-2.5 text-[14.5px] text-gray-700 bg-white border border-gray-300 rounded-lg outline-none transition focus:border-[#D61F45] focus:ring-2 focus:ring-[#D61F45]/20";

const Field = ({ id, label, required, error, children, className = "" }) => (
  <div className={className}>
    <label className="block mb-1.5 text-sm font-semibold text-gray-700" htmlFor={id}>{label}{required && <span className="text-red-500"> *</span>}</label>
    {children}
    {error && <p role="alert" className="mt-1 mb-0 text-xs text-red-600">{error}</p>}
  </div>
);

const MyFeedback = ({ userId, version }) => {
  const { config } = useSite();
  const [items, setItems] = useState(null);
  const [error, setError] = useState(false);
  const load = useCallback(() => { setError(false); axios.post(`${API}/cust_api/my_feedback`, { user_id: userId }).then((r) => setItems(r.data.feedback)).catch(() => setError(true)); }, [userId]);
  useEffect(load, [load, version]);
  return (
    <section aria-label="My feedback" className="mt-8">
      <h3 className="mb-3 text-xl font-bold text-gray-800">My Feedback</h3>
      {error && <p role="alert" className="text-red-600">Could not load your feedback. <button type="button" className="underline bg-transparent border-0" onClick={load}>Retry</button></p>}
      {!error && items === null && <p className="text-gray-500">Loading…</p>}
      {!error && items?.length === 0 && <p className="text-gray-500">You have not sent any feedback yet.</p>}
      {items?.map((f) => (
        <article key={f.id} className="p-4 mb-3 border border-gray-200 rounded-xl">
          <div className="flex flex-wrap items-center justify-between gap-2"><strong className="text-gray-800">{f.subject || f.category}</strong><span className="px-2 py-0.5 text-xs font-bold rounded-full bg-[#FDE8EC] text-[#D61F45]">{f.status}</span></div>
          <div className="text-xs text-gray-500">{f.category} · {f.rating ? <span aria-label={`${f.rating} out of 5 stars`} className="text-yellow-500">{"★".repeat(f.rating)}<span className="text-gray-300">{"★".repeat(5 - f.rating)}</span></span> : "no rating"} · {fmtDateTime(f.created_at, config?.regional)}</div>
          <p className="mt-2 mb-0 break-words whitespace-pre-wrap">{f.message}</p>
          {f.replies.map((r, i) => <div key={i} className="p-3 mt-2 rounded-lg bg-[#FFF1F4]"><div className="text-xs font-bold text-[#D61F45]">Reply from ApnaGhar · {fmtDateTime(r.at, config?.regional)}</div><div className="break-words whitespace-pre-wrap">{r.message}</div></div>)}
        </article>
      ))}
    </section>
  );
};

const FeedbackForm = () => {
  const userId = sessionStorage.getItem("accessToken") || "";
  const [options, setOptions] = useState(DEFAULTS);
  const [form, setForm] = useState(EMPTY);
  const [me, setMe] = useState({});
  const [file, setFile] = useState(null);
  const [errors, setErrors] = useState({});
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);
  const fileRef = useRef(null);
  const set = (k, v) => { setForm((p) => ({ ...p, [k]: v })); setErrors((p) => ({ ...p, [k]: undefined })); };

  useEffect(() => { axios.get(`${API}/cust_api/feedback_options`).then((r) => setOptions((p) => ({ ...p, ...r.data }))).catch(() => {}); }, []);
  useEffect(() => {
    if (!userId) return;
    const fd = new FormData(); fd.append("user_id", userId);
    axios.post(`${API}/cust_api/get_profile`, fd).then((r) => {
      const d = r.data?.data || {};
      const mine = { name: d.full_name || "", email: d.email || "", contact_number: d.mobile_number ? String(d.mobile_number) : "" };
      setMe(mine);
      setForm((p) => ({ ...p, name: p.name || mine.name, email: p.email || mine.email, contact_number: p.contact_number || mine.contact_number }));
    }).catch(() => {});
  }, [userId]);

  const submit = (e) => {
    e.preventDefault();
    if (busy) return;
    if (options.rating_enabled && !form.rating) { setErrors({ rating: "Choose a rating from 1 to 5 stars." }); return; }
    const body = new FormData();
    Object.entries(form).forEach(([k, v]) => body.append(k, k === "rating" ? (options.rating_enabled ? v || "" : "") : String(v)));
    if (userId) body.append("user_id", userId);
    if (file) body.append("attachment", file);
    setBusy(true); setNotice(null); setErrors({});
    axios.post(`${API}/cust_api/give_us_feedback`, body)
      .then(() => {
        setNotice({ ok: true, text: "Thank you! Your feedback has been submitted successfully." });
        setForm({ ...EMPTY, ...me }); setFile(null); if (fileRef.current) fileRef.current.value = ""; setVersion((n) => n + 1);
      })
      .catch((error) => {
        const d = error.response?.data;
        setErrors(d?.errors || {});
        setNotice({ ok: false, text: d?.msg || "Sorry, we couldn't submit your feedback. Please try again." });
      })
      .finally(() => setBusy(false));
  };

  if (!options.enabled) {
    return (<>
      <div className="p-5 border border-gray-200 rounded-xl">Feedback submissions are paused at the moment. Please contact us using the details on this page.</div>
      {userId && <MyFeedback userId={userId} version={version} />}
    </>);
  }
  const anonymous = form.anonymous && options.allow_anonymous;
  return (<>
    {notice && <div role={notice.ok ? "status" : "alert"} className={`mb-4 px-4 py-3 text-[14.5px] font-medium rounded-lg border ${notice.ok ? "bg-green-50 text-green-700 border-green-200" : "bg-red-50 text-red-700 border-red-200"}`}>{notice.text}</div>}
    <form className="p-5 border border-gray-200 rounded-xl md:p-6" onSubmit={submit}>
      {options.allow_anonymous && <label className="flex items-center gap-2 mb-3 text-sm"><input type="checkbox" checked={form.anonymous} onChange={(e) => set("anonymous", e.target.checked)} /> Send anonymously (we will not be able to reply)</label>}
      {!anonymous && (
        <div className="grid grid-cols-1 gap-4 mb-4 sm:grid-cols-2">
          <Field id="name" label="Name" required error={errors.name}><input id="name" className={input} placeholder="Full Name" required maxLength={100} value={form.name} onChange={(e) => set("name", e.target.value)} /></Field>
          <Field id="contact_number" label="Phone Number" required={!userId} error={errors.contact_number}><input id="contact_number" type="tel" className={input} placeholder="+91 9876543210" required={!userId} pattern="\+?[0-9\s\-]{8,16}" title="Enter 8 to 15 digits" value={form.contact_number} onChange={(e) => set("contact_number", e.target.value)} /></Field>
          <Field id="email" label="Email" required={!userId} error={errors.email} className="sm:col-span-2"><input id="email" type="email" className={input} placeholder="example@gmail.com" required={!userId} value={form.email} onChange={(e) => set("email", e.target.value)} /></Field>
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Field id="category" label="Category" required error={errors.category}><select id="category" className={input} value={form.category} onChange={(e) => set("category", e.target.value)}>{options.categories.map((c) => <option key={c}>{c}</option>)}</select></Field>
        <Field id="property_name" label="Property/Project Name"><input id="property_name" className={input} placeholder="Optional" maxLength={255} value={form.property_name} onChange={(e) => set("property_name", e.target.value)} /></Field>
        <Field id="subject" label="Subject" className="sm:col-span-2"><input id="subject" className={input} maxLength={120} placeholder="Short summary (optional)" value={form.subject} onChange={(e) => set("subject", e.target.value)} /></Field>
      </div>
      <Field id="feedback_msg" label="Feedback" required error={errors.feedback_msg} className="mt-4">
        <div className="relative">
          <textarea id="feedback_msg" className={`${input} block h-32 pb-7 resize-none`} placeholder="Your feedback here..." required minLength={3} maxLength={options.max_length} value={form.feedback_msg} onChange={(e) => set("feedback_msg", e.target.value)} />
          <span className="absolute text-xs text-gray-400 pointer-events-none bottom-2 right-3">{form.feedback_msg.length}/{options.max_length}</span>
        </div>
      </Field>
      {options.rating_enabled && (
        <Field id="rating" label="Rating" required error={errors.rating} className="mt-4">
          <div className="flex items-center gap-1" id="rating">
            {[1, 2, 3, 4, 5].map((n) => <button key={n} type="button" aria-label={`${n} star${n > 1 ? "s" : ""}`} aria-pressed={form.rating === n} onClick={() => set("rating", n)} className={`p-0.5 text-3xl leading-none bg-transparent border-0 ${n <= form.rating ? "text-yellow-500" : "text-gray-300"}`}>★</button>)}
            <span className="ml-2 text-sm font-medium text-gray-600">{RATINGS[form.rating]}</span>
          </div>
        </Field>
      )}
      {options.attachments_enabled && !anonymous && (
        <Field id="attachment" label="Attachment (optional)" error={errors.attachment} className="mt-4">
          <input id="attachment" ref={fileRef} type="file" accept="image/png,image/jpeg,image/webp,application/pdf" className="block w-full text-sm" onChange={(e) => { const f = e.target.files[0] || null; if (f && f.size > 4 * 1024 * 1024) { e.target.value = ""; setFile(null); setErrors((p) => ({ ...p, attachment: "The file must be 4 MB or smaller." })); return; } setFile(f); setErrors((p) => ({ ...p, attachment: undefined })); }} />
        </Field>
      )}
      <button type="submit" disabled={busy} className={`flex items-center justify-center w-full mt-6 px-6 py-2.5 text-[15px] font-semibold text-white rounded-lg bg-[#D61F45] hover:bg-[#B91C3C] sm:w-auto ${busy ? "opacity-60 cursor-not-allowed" : ""}`}>{busy ? "Submitting…" : "Submit Feedback"}</button>
    </form>
    {userId && <MyFeedback userId={userId} version={version} />}
  </>);
};

export default FeedbackForm;
