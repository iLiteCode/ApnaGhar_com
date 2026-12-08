import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "react-toastify";
import { AlertTriangle, CalendarClock, CheckCircle2, ExternalLink, Mail, MessageCircle, Phone, RefreshCw, X } from "lucide-react";
import { Avatar, Btn, cx, ErrBox, inputCls, Spinner, Thumb, useCall } from "../VirtualTours/tourUi";
import { Failed, Pill, useLoad, when } from "../shared/adminKit";
import { api, CATEGORY, KIND, listingPath, mailHref, NA, openWhatsApp, price, PriorityPill, StatusPill, telHref } from "./enquiryShared";
import { useModuleCan } from "../../NavAccess";

const Section = ({ title, children }) => (
  <section className="mb-4"><h4 className="m-0 mb-2 text-xs font-bold tracking-wide uppercase text-[#6d1fc9]">{title}</h4><div className="p-3 bg-white border rounded-xl border-[#E2E8F0]">{children}</div></section>
);
const Item = ({ label, children, wide }) => (
  <div className={cx("min-w-0", wide && "col-span-2")}><div className="text-[11px] text-[#64748B]">{label}</div><div className="text-sm font-medium break-words text-[#172033]">{children || <NA />}</div></div>
);
const Grid = ({ children }) => <div className="grid grid-cols-2 gap-x-3 gap-y-2">{children}</div>;
const FOLLOW = { completed: ["green", "Completed"], rescheduled: ["slate", "Rescheduled"], scheduled: ["blue", "Scheduled"] };

const EnquiryDrawer = ({ target, version, locked, onClose, onAct, onChanged }) => {
  const navigate = useNavigate();
  const { data: d, error, reload } = useLoad(() => api("detail", { kind: target.kind, enquiry_id: target._id }), `${target.kind}|${target._id}|${version}`);
  const r = d?.enquiry && d.enquiry._id === target._id ? d.enquiry : null;
  const { busy, err, run } = useCall();
  const [note, setNote] = useState("");
  const [shown, setShown] = useState(false);
  const box = useRef(null);
  const closing = useRef(null);
  closing.current = { onClose, locked };

  useEffect(() => {
    const before = document.activeElement;
    const frame = requestAnimationFrame(() => setShown(true));
    box.current?.focus();
    const key = (e) => e.key === "Escape" && !closing.current.locked && closing.current.onClose();
    document.addEventListener("keydown", key);
    return () => { cancelAnimationFrame(frame); document.removeEventListener("keydown", key); before?.focus?.(); };
  }, []);

  const can = useModuleCan("enquiries").edit;
  const act = (payload, after) => run(() => api("action", { kind: r.kind, enquiry_id: r._id, ...payload }), (x) => { toast.success(x.message); after?.(); onChanged(); });
  const c = r?.customer;

  return (
    <div className={cx("fixed inset-0 z-[1030] flex justify-end transition-colors duration-200", shown ? "bg-[#201D4D]/45" : "bg-transparent")} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={box} tabIndex={-1} role="dialog" aria-label="Enquiry details" className={cx("flex flex-col h-full bg-[#F8FAFC] shadow-2xl transition-transform duration-200 focus:outline-none", shown ? "translate-x-0" : "translate-x-full")} style={{ width: "min(580px, 100vw)" }}>
        <header className="flex items-start justify-between gap-3 px-4 py-3 bg-white border-b border-[#E2E8F0]">
          <div className="min-w-0">
            <h3 className="m-0 text-lg font-bold text-[#201D4D]">Enquiry {r?.ref || ""}</h3>
            {r && <div className="flex flex-wrap gap-1.5 mt-1"><StatusPill v={r.status} /><PriorityPill v={r.priority} /><Pill tone="purple">{KIND[r.kind]} enquiry</Pill>{r.overdue && <Pill tone="red"><AlertTriangle size={11} />Follow-up overdue</Pill>}</div>}
          </div>
          <button type="button" aria-label="Close details" onClick={onClose} className="p-1.5 rounded-lg text-[#64748B] hover:bg-slate-100"><X size={18} /></button>
        </header>

        <div className="flex-1 p-4 overflow-y-auto">
          {error && <Failed error={error} onRetry={reload} />}
          {!r && !error && <Spinner />}
          {r && (<>
            <Section title="Quick actions">
              <div className="flex flex-wrap gap-2">
                {r.mobile && <a className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-semibold no-underline border rounded-lg bg-purple-50 border-purple-100 text-[#6d1fc9]" href={telHref(r.mobile)}><Phone size={14} />Call</a>}
                {r.email && <a className="inline-flex items-center gap-1.5 px-3 py-2 text-sm font-semibold no-underline border rounded-lg bg-purple-50 border-purple-100 text-[#6d1fc9]" href={mailHref(r)}><Mail size={14} />Email</a>}
                {r.mobile && <Btn tone="soft" onClick={() => openWhatsApp(r.mobile)}><MessageCircle size={14} />WhatsApp</Btn>}
                {can && <Btn tone="light" onClick={() => onAct("status", r)}><RefreshCw size={14} />Update Status</Btn>}
                {can && <Btn onClick={() => onAct("schedule", r)}><CalendarClock size={14} />Schedule Follow-up</Btn>}
                {!r.mobile && !r.email && <span className="text-sm text-[#64748B]">No contact details on file.</span>}
              </div>
            </Section>

            <Section title="Customer information">
              <div className="flex items-center gap-3 mb-3">
                <Avatar person={{ name: r.name, image: r.customer_image, available: true }} size={48} />
                <div className="min-w-0"><div className="font-bold break-words text-[#201D4D]">{r.name}</div><div className="text-xs text-[#64748B]">{c ? (c.removed ? "Registered account (deleted)" : "Registered customer") : "No linked customer account"}</div></div>
              </div>
              <Grid>
                <Item label="E-mail">{r.email}</Item><Item label="Mobile">{r.mobile}</Item>
                <Item label="User type">{c?.user_type}</Item><Item label="City">{c?.city}</Item>
                <Item label="Registered on">{c?.registered_at && when(c.registered_at, false)}</Item><Item label="Sign-up method">{c?.method}</Item>
              </Grid>
            </Section>

            <Section title={`${KIND[r.kind]} information`}>
              {!r.listing_available && <div className="px-2 py-1.5 mb-2 text-xs rounded-lg bg-amber-50 text-amber-800">{KIND[r.kind]} unavailable: the listing was removed. Details saved with the enquiry are shown.</div>}
              <div className="flex gap-3 mb-3"><Thumb item={{ image: r.listing_image }} size={72} />
                <div className="min-w-0"><div className="font-bold break-words text-[#201D4D]">{r.listing_title || <NA>{KIND[r.kind]} unavailable</NA>}</div><div className="text-xs break-all text-[#64748B]">ID {r.listing_id || "—"}</div><div className="font-semibold text-[#6d1fc9]">{price(r.price)}</div></div>
              </div>
              <Grid>
                <Item label="Category">{CATEGORY[r.category]}{r.deal && r.deal.toLowerCase() !== (CATEGORY[r.category] || "").toLowerCase() ? ` (${r.deal})` : ""}</Item><Item label="Type">{r.listing_type}</Item>
                <Item label="Location" wide>{[r.location, r.city].filter(Boolean).join(" · ")}</Item>
                <Item label="Owner / builder" wide>{r.owner && [r.owner.company || r.owner.name, r.owner.type, r.owner.mobile, r.owner.email].filter(Boolean).join(" · ")}</Item>
              </Grid>
              {r.listing_available && <Btn tone="soft" small className="mt-3" onClick={() => navigate(listingPath(r))}><ExternalLink size={13} />View {KIND[r.kind]}</Btn>}
            </Section>

            <Section title="Enquiry information">
              <p className="p-3 mt-0 mb-3 text-sm break-words whitespace-pre-wrap rounded-lg bg-[#F8FAFC]">{r.message || <NA>No message</NA>}</p>
              <Grid>
                <Item label="Received">{when(r.created_at)}</Item><Item label="Status"><StatusPill v={r.status} /></Item>
                <Item label="Priority"><PriorityPill v={r.priority} /></Item><Item label="Source">{r.source}</Item>
                <Item label="Assigned admin" wide>{r.assigned_admin || <NA>Unassigned</NA>}</Item>
              </Grid>
              {can && (
                <label className="block mt-2 text-xs text-[#64748B]">Assign to
                  <select className={cx(inputCls, "mt-1")} disabled={busy} value={r.assigned_admin_id} onChange={(e) => act({ action: "assign", assigned_admin_id: e.target.value })}>
                    <option value="">Unassigned</option>{d.admins.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                  </select>
                </label>
              )}
            </Section>

            <Section title="Follow-ups">
              {r.followups.length === 0 && <p className="m-0 text-sm text-[#64748B]">No follow-up scheduled yet.</p>}
              {[...r.followups].reverse().map((f) => (
                <div key={f.id} data-testid="followup" className={cx("p-2.5 mb-2 border rounded-lg", f.overdue ? "border-red-300 bg-red-50" : "border-[#E2E8F0]")}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <b className="text-sm text-[#172033]">{when(f.at)}</b>
                    {f.overdue ? <Pill tone="red"><AlertTriangle size={11} />Overdue</Pill> : <Pill tone={FOLLOW[f.state]?.[0]}>{FOLLOW[f.state]?.[1]}</Pill>}
                  </div>
                  {f.note && <div className="mt-1 text-sm break-words">{f.note}</div>}
                  <div className="text-xs text-[#64748B]">{f.assigned_admin ? `Assigned to ${f.assigned_admin} · ` : ""}Added by {f.created_by}, {when(f.created_at)}{f.done_at ? ` · ${f.state} by ${f.done_by}, ${when(f.done_at)}` : ""}</div>
                  {can && f.state === "scheduled" && <div className="flex gap-2 mt-2"><Btn small tone="green" disabled={busy} onClick={() => act({ action: "complete_followup", followup_id: f.id })}><CheckCircle2 size={13} />Mark Completed</Btn><Btn small tone="light" onClick={() => onAct("schedule", r, f)}>Reschedule</Btn></div>}
                </div>
              ))}
            </Section>

            <Section title="Internal notes (never shown to the customer)">
              {r.notes.map((n, i) => <div key={i} className="p-2 mb-1.5 text-sm rounded-lg bg-amber-50"><div className="break-words whitespace-pre-wrap">{n.text}</div><div className="text-xs text-[#64748B]">{n.by} · {when(n.at)}</div></div>)}
              {r.notes.length === 0 && <p className="mt-0 text-sm text-[#64748B]">No notes yet.</p>}
              {can && <div className="flex gap-2"><input aria-label="Internal note" className={inputCls} maxLength={1000} placeholder="Add an internal note" value={note} onChange={(e) => setNote(e.target.value)} /><Btn tone="light" disabled={busy || note.trim().length < 2} onClick={() => act({ action: "note", note }, () => setNote(""))}>Add</Btn></div>}
            </Section>
            <ErrBox>{err}</ErrBox>

            <Section title="Activity timeline">
              <ol className="pl-4 m-0 ml-1 list-none border-l-2 border-purple-100">
                {r.activity.map((a, i) => <li key={i} className="relative py-1 text-sm"><span aria-hidden="true" className="absolute w-2 h-2 rounded-full -left-[21px] top-2.5 bg-[#8B2CF5]" /><b>{a.action}</b> <span className="text-[#64748B]">{a.by ? `by ${a.by} · ` : "· "}{when(a.at)}</span>{a.detail && <div className="text-xs break-words text-[#64748B]">{a.detail}</div>}</li>)}
              </ol>
            </Section>
          </>)}
        </div>
      </div>
    </div>
  );
};

export default EnquiryDrawer;
