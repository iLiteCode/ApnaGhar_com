import React, { useEffect, useMemo, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Plus } from "lucide-react";
import { api, Btn, cx, ErrBox, fmtDate, Spinner, STATUS, StatusPill, todayIST } from "./tourUi";

// Month / week / day calendar over the same server-side filtering as the table (/admin_tours/calendar).
const day = (ymd) => new Date(`${ymd}T12:00:00Z`);
const ymd = (d) => d.toISOString().slice(0, 10);
const add = (s, n) => { const d = day(s); d.setUTCDate(d.getUTCDate() + n); return ymd(d); };
const monday = (s) => add(s, -((day(s).getUTCDay() + 6) % 7));
const addMonths = (s, n) => { const d = day(`${s.slice(0, 7)}-01`); d.setUTCMonth(d.getUTCMonth() + n); return ymd(d); };

const range = (view, anchor) => {
  if (view === "day") return [anchor];
  const first = view === "week" ? monday(anchor) : monday(`${anchor.slice(0, 7)}-01`);
  if (view === "week") return Array.from({ length: 7 }, (_, i) => add(first, i));
  const lastOfMonth = add(addMonths(anchor, 1), -1);
  const out = [];
  for (let d = first; d <= lastOfMonth || out.length % 7; d = add(d, 1)) out.push(d);
  return out;
};

const TourCalendar = ({ filters, version, canCreate, onOpen, onSchedule, onReschedule }) => {
  const [view, setView] = useState(window.innerWidth < 768 ? "day" : "month");
  const [anchor, setAnchor] = useState(todayIST());
  const [events, setEvents] = useState(null);
  const [err, setErr] = useState("");
  const [retry, setRetry] = useState(0);
  const dragged = useRef(null);
  const days = useMemo(() => range(view, anchor), [view, anchor]);
  const from = days[0];
  const to = days[days.length - 1];
  const key = JSON.stringify(filters);

  useEffect(() => {
    let live = true;
    setEvents(null); setErr("");
    api("calendar", { ...JSON.parse(key), date_from: from, date_to: to }).then((d) => live && setEvents(d.events)).catch((e) => live && setErr(e.message));
    return () => { live = false; };
  }, [key, from, to, version, retry]);

  const byDay = useMemo(() => (events || []).reduce((m, e) => ((m[e.schedule_date] = m[e.schedule_date] || []).push(e), m), {}), [events]);
  const move = (n) => setAnchor(view === "month" ? addMonths(anchor, n) : add(anchor, n * (view === "week" ? 7 : 1)));
  const title = view === "month" ? day(anchor).toLocaleDateString("en-IN", { month: "long", year: "numeric", timeZone: "UTC" })
    : view === "week" ? `${fmtDate(from)} – ${fmtDate(to)}` : day(anchor).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const today = todayIST();

  const Event = ({ e, full }) => (
    <button type="button" draggable={e.actions.includes("reschedule")} onDragStart={(ev) => { dragged.current = e; ev.dataTransfer.setData("text/plain", e.code); }} onClick={() => onOpen(e)}
      title={`${e.code} · ${e.property.name} · ${e.customer.name} · ${e.state_label}`}
      className={cx("block w-full text-left rounded-md bg-white border border-[#E2E8F0] hover:shadow-md transition-shadow", full ? "p-2.5 mb-2" : "px-1.5 py-1 mb-1")}
      style={{ borderLeft: `3px solid ${STATUS[e.state]?.[2] || "#64748B"}` }}>
      <span className="block text-[11px] font-bold text-[#172033]">{e.time_text}</span>
      <span className="block text-[11px] truncate text-[#64748B]">{e.property.name}</span>
      {full && <span className="flex flex-wrap items-center gap-2 mt-1 text-xs text-[#64748B]"><StatusPill s={e.state} />{e.code} · {e.customer.name} · {e.platform_label}</span>}
    </button>
  );
  const drop = (d) => (ev) => {
    ev.preventDefault();
    const e = dragged.current;
    dragged.current = null;
    if (e && d !== e.schedule_date && d >= today) onReschedule(e, d);
  };

  return (
    <div className="bg-white border rounded-2xl border-[#E2E8F0] shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 p-3 border-b border-[#E2E8F0]">
        <div className="flex items-center gap-2">
          <Btn tone="light" small onClick={() => setAnchor(todayIST())}>Today</Btn>
          <Btn tone="light" small aria-label="Previous" onClick={() => move(-1)}><ChevronLeft size={15} /></Btn>
          <Btn tone="light" small aria-label="Next" onClick={() => move(1)}><ChevronRight size={15} /></Btn>
          <h3 className="m-0 text-base font-bold text-[#201D4D]" aria-live="polite">{title}</h3>
        </div>
        <div className="flex gap-1" role="group" aria-label="Calendar view">
          {["month", "week", "day"].map((v) => <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)} className={cx("px-3 py-1 text-xs font-semibold capitalize rounded-lg", view === v ? "bg-[#201D4D] text-white" : "bg-slate-100 text-[#64748B] hover:bg-slate-200")}>{v}</button>)}
        </div>
      </div>
      {err && <div className="p-3"><ErrBox>{err}</ErrBox><Btn tone="light" small onClick={() => setRetry((n) => n + 1)}>Retry</Btn></div>}
      {!err && events === null && <Spinner text="Loading calendar…" />}
      {!err && events !== null && view === "day" && (
        <div className="p-3">
          {(byDay[anchor] || []).map((e) => <Event key={e._id} e={e} full />)}
          {!byDay[anchor] && <div className="py-8 text-sm text-center text-[#64748B]">No tours on this day.</div>}
          {canCreate && anchor >= today && <Btn tone="soft" small onClick={() => onSchedule(anchor)}><Plus size={14} />Schedule tour on this day</Btn>}
        </div>
      )}
      {!err && events !== null && view !== "day" && (
        <div className="overflow-x-auto">
          <div className="grid grid-cols-7 min-w-[760px]">
            {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="px-2 py-1.5 text-xs font-bold text-center uppercase bg-[#F8FAFC] text-[#64748B] border-b border-[#E2E8F0]">{d}</div>)}
            {days.map((d) => (
              <div key={d} onDragOver={(e) => e.preventDefault()} onDrop={drop(d)}
                className={cx("group p-1.5 border-b border-r border-[#E2E8F0]", view === "week" ? "min-h-[300px]" : "min-h-[112px]", view === "month" && d.slice(0, 7) !== anchor.slice(0, 7) && "bg-slate-50/70")}>
                <div className="flex items-center justify-between mb-1">
                  <button type="button" onClick={() => { setAnchor(d); setView("day"); }} aria-label={`Open ${fmtDate(d)}`} className={cx("w-6 h-6 text-xs font-semibold rounded-full", d === today ? "bg-[#8B2CF5] text-white" : "text-[#172033] hover:bg-purple-50")}>{day(d).getUTCDate()}</button>
                  {canCreate && d >= today && <button type="button" onClick={() => onSchedule(d)} aria-label={`Schedule a tour on ${fmtDate(d)}`} className="p-0.5 rounded text-[#8B2CF5] opacity-40 group-hover:opacity-100 focus:opacity-100 hover:bg-purple-50"><Plus size={14} /></button>}
                </div>
                {(byDay[d] || []).slice(0, view === "week" ? 20 : 3).map((e) => <Event key={e._id} e={e} />)}
                {view === "month" && (byDay[d] || []).length > 3 && <button type="button" className="text-[11px] font-semibold text-[#8B2CF5]" onClick={() => { setAnchor(d); setView("day"); }}>+{byDay[d].length - 3} more</button>}
              </div>
            ))}
          </div>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-3 px-3 py-2 text-xs text-[#64748B]">
        {["pending", "confirmed", "rescheduled", "in_progress", "completed", "cancelled", "expired"].map((s) => <span key={s} className="flex items-center gap-1"><span className="w-2.5 h-2.5 rounded-sm" style={{ background: STATUS[s][2] }} />{STATUS[s][0]}</span>)}
        <span className="ml-auto">Drag an open tour onto another date to reschedule it (you will be asked to confirm). Times are IST.</span>
      </div>
    </div>
  );
};

export default TourCalendar;
