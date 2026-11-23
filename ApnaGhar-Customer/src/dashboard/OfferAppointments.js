// Dashboard section for appointments on "Hot Deals & Exclusive Offers".
//   "My Bookings"       - appointments the logged-in user requested as a customer
//   "Requests Received" - appointments other people requested on THIS user's offers (owner / builder)
// Which buttons appear comes from the server (`allowed_actions`), and the server re-checks every action.
import React, { useCallback, useEffect, useRef, useState } from "react";
import axios from "axios";
import { toast } from "react-toastify";
import {
  FaBell,
  FaTimes,
  FaRegCalendarCheck,
  FaMapMarkerAlt,
  FaUserTie,
  FaPhoneAlt,
  FaEnvelope,
  FaHistory,
  FaSyncAlt,
} from "react-icons/fa";
import {
  formatDate,
  formatTime12,
  mediaUrl,
  TIME_SLOTS,
} from "../containers/OfferBookingModal";

const API_URL = process.env.REACT_APP_API_URL;

const STATUS_STYLE = {
  PENDING: { label: "Pending", cls: "bg-orange-100 text-orange-700" },
  ACCEPTED: { label: "Accepted", cls: "bg-green-100 text-green-700" },
  REJECTED: { label: "Rejected", cls: "bg-red-100 text-red-700" },
  RESCHEDULED: { label: "Rescheduled", cls: "bg-blue-100 text-blue-700" },
  CANCELLED: { label: "Cancelled", cls: "bg-gray-200 text-gray-600" },
  COMPLETED: { label: "Completed", cls: "bg-emerald-100 text-emerald-800" },
};

const FILTERS = ["ALL", "PENDING", "ACCEPTED", "RESCHEDULED", "REJECTED", "CANCELLED", "COMPLETED"];

const pad = (n) => String(n).padStart(2, "0");
const toYmd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

const formatStamp = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "";

const inputCls =
  "w-full h-11 px-3 text-sm border border-[#F1D9DF] rounded-xl bg-white text-[#17253a] focus:outline-none focus:border-[#D61F45] focus:ring-1 focus:ring-[#D61F45]";
const btnPrimary =
  "px-3 py-2 text-[12px] font-semibold text-white bg-[#D61F45] rounded-lg hover:bg-[#B91C3C] transition-colors disabled:opacity-60";
const btnOutline =
  "px-3 py-2 text-[12px] font-semibold text-[#D61F45] bg-white border border-[#D61F45] rounded-lg hover:bg-[#FDE8EC] transition-colors disabled:opacity-60";

const StatusBadge = ({ status }) => {
  const s = STATUS_STYLE[status] || STATUS_STYLE.PENDING;
  return (
    <span className={`px-2.5 py-1 text-[11px] font-bold rounded-full ${s.cls}`}>{s.label}</span>
  );
};

const Shell = ({ title, onClose, children, wide }) => (
  <div
    className="fixed inset-0 z-[1100] flex items-center justify-center px-4 py-6 overflow-y-auto bg-black bg-opacity-50"
    onMouseDown={(e) => e.target === e.currentTarget && onClose()}
  >
    <div
      className={`relative w-full ${wide ? "max-w-xl" : "max-w-md"} p-6 bg-white shadow-2xl rounded-3xl`}
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <button
        type="button"
        onClick={onClose}
        className="absolute flex items-center justify-center w-8 h-8 text-gray-400 rounded-full top-3 right-3 hover:bg-[#FDE8EC] hover:text-[#D61F45]"
        aria-label="Close"
      >
        <FaTimes size={14} />
      </button>
      <h2 className="mt-0 mb-3 text-lg font-bold text-[#17253a]">{title}</h2>
      {children}
    </div>
  </div>
);

// ---- one line of the history timeline ---------------------------------------------------------
const describeEntry = (e) => {
  const when = (d, t) => `${formatDate(d)} at ${formatTime12(t)}`;
  const note = e.note ? ` — "${e.note}"` : "";
  switch (e.action) {
    case "CREATED":
      return `Requested an appointment for ${when(e.date, e.time)}.${note}`;
    case "ACCEPTED":
      return `Owner accepted the appointment for ${when(e.date, e.time)}.`;
    case "REJECTED":
      return `Owner rejected the appointment.${note}`;
    case "RESCHEDULE_PROPOSED":
      return `Owner proposed ${when(e.proposed_date, e.proposed_time)} (current schedule: ${when(e.date, e.time)}).${note}${
        e.replaced_proposal
          ? ` Replaces the earlier proposal of ${when(e.replaced_proposal.date, e.replaced_proposal.time)}.`
          : ""
      }`;
    case "RESCHEDULE_ACCEPTED":
      return `Customer accepted the new schedule: ${when(e.new_date, e.new_time)} (was ${when(e.date, e.time)}).${note}`;
    case "RESCHEDULE_REJECTED":
      return `Customer declined the proposed ${
        e.rejected_proposal ? when(e.rejected_proposal.date, e.rejected_proposal.time) : "schedule"
      }; the request stays at ${when(e.date, e.time)}.${note}`;
    case "CANCELLED":
      return `${e.by_role === "owner" ? "Owner" : "Customer"} cancelled the appointment.${note}`;
    case "COMPLETED":
      return "Marked as completed.";
    default:
      return e.action;
  }
};

const OfferAppointments = () => {
  const userId = sessionStorage.getItem("accessToken");

  const [tab, setTab] = useState("mine"); // mine | received
  const [filter, setFilter] = useState("ALL");
  const [page, setPage] = useState(1);
  const [rows, setRows] = useState([]);
  const [counts, setCounts] = useState({});
  const [otherCount, setOtherCount] = useState({ mine: null, received: null });
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");

  const [modal, setModal] = useState(null); // {type, appt}
  const [busy, setBusy] = useState(false);
  const [modalError, setModalError] = useState("");
  const [reason, setReason] = useState("");
  const [newDate, setNewDate] = useState("");
  const [newTime, setNewTime] = useState("");
  const [message, setMessage] = useState("");
  const [history, setHistory] = useState({ loading: false, rows: [] });

  const [notes, setNotes] = useState([]);
  const [unread, setUnread] = useState(0);
  const [showNotes, setShowNotes] = useState(false);
  const notesRef = useRef(null);
  const seq = useRef(0);

  const call = useCallback(
    async (endpoint, params = {}) => {
      const fd = new FormData();
      fd.append("user_id", userId);
      Object.entries(params).forEach(([k, v]) => fd.append(k, v));
      const res = await axios.post(`${API_URL}/cust_api/${endpoint}`, fd);
      return res.data;
    },
    [userId],
  );

  const endpointFor = (t) => (t === "mine" ? "get_my_offer_appointments" : "get_offer_appointment_requests");

  // The list for the current tab/filter/page. Only the newest request may update the screen.
  const load = useCallback(async () => {
    if (!userId) return;
    const mine = ++seq.current;
    setLoading(true);
    setLoadError("");
    try {
      const data = await call(endpointFor(tab), {
        status: filter === "ALL" ? "" : filter,
        page,
        page_size: 10,
      });
      if (mine !== seq.current) return;
      setRows(data.data || []);
      setCounts(data.counts || {});
      setTotalPages(data.total_pages || 1);
      setOtherCount((o) => ({ ...o, [tab]: data.counts || {} }));
    } catch (err) {
      if (mine !== seq.current) return;
      setRows([]);
      setLoadError(err?.response?.data?.message || "Could not load appointments. Please try again.");
    } finally {
      if (mine === seq.current) setLoading(false);
    }
  }, [call, tab, filter, page, userId]);

  useEffect(() => {
    load();
  }, [load]);

  // The other tab's counts (badge) without loading its list.
  useEffect(() => {
    if (!userId) return;
    const other = tab === "mine" ? "received" : "mine";
    call(endpointFor(other), { page: 1, page_size: 1 })
      .then((d) => setOtherCount((o) => ({ ...o, [other]: d.counts || {} })))
      .catch(() => {});
  }, [call, tab, userId, rows]);

  const loadNotes = useCallback(async () => {
    if (!userId) return;
    try {
      const d = await call("get_appointment_notifications");
      setNotes(d.data || []);
      setUnread(d.unread_count || 0);
    } catch (e) {
      /* the bell simply stays empty */
    }
  }, [call, userId]);

  useEffect(() => {
    loadNotes();
    const timer = setInterval(loadNotes, 60000);
    return () => clearInterval(timer);
  }, [loadNotes]);

  useEffect(() => {
    if (!showNotes) return undefined;
    const outside = (e) => notesRef.current && !notesRef.current.contains(e.target) && setShowNotes(false);
    document.addEventListener("mousedown", outside);
    return () => document.removeEventListener("mousedown", outside);
  }, [showNotes]);

  const toggleNotes = async () => {
    const opening = !showNotes;
    setShowNotes(opening);
    if (opening && unread > 0) {
      try {
        await call("mark_appointment_notifications_read");
        setUnread(0);
      } catch (e) {
        /* ignore */
      }
    }
  };

  const switchTab = (t) => {
    if (t === tab) return;
    setTab(t);
    setFilter("ALL");
    setPage(1);
  };

  const closeModal = () => {
    setModal(null);
    setBusy(false);
    setModalError("");
    setReason("");
    setNewDate("");
    setNewTime("");
    setMessage("");
  };

  const openModal = async (type, appt) => {
    setModalError("");
    setReason("");
    setMessage("");
    setNewDate("");
    setNewTime("");
    setModal({ type, appt });
    if (type === "history") {
      setHistory({ loading: true, rows: [] });
      try {
        const d = await call("get_offer_appointment_history", { appointment_id: appt.appointment_id });
        setHistory({ loading: false, rows: d.history || [] });
      } catch (err) {
        setHistory({ loading: false, rows: [] });
        setModalError(err?.response?.data?.message || "Could not load the history.");
      }
    }
  };

  // Run one action; the server decides whether it is allowed.
  const act = async (endpoint, params, okMessage) => {
    setBusy(true);
    setModalError("");
    try {
      const d = await call(endpoint, params);
      toast.success(d.message || okMessage);
      closeModal();
      load();
      loadNotes();
    } catch (err) {
      const msg = err?.response?.data?.message || "Something went wrong. Please try again.";
      setModalError(msg);
      toast.error(msg);
      setBusy(false);
      load(); // the appointment may have changed under us; show the current state
    }
  };

  const submitModal = () => {
    const { type, appt } = modal;
    const id = { appointment_id: appt.appointment_id };
    if (type === "accept") return act("accept_offer_appointment", id);
    if (type === "complete") return act("complete_offer_appointment", id);
    if (type === "reject") {
      if (reason.trim().length < 3) return setModalError("Please give a reason (at least 3 characters).");
      return act("reject_offer_appointment", { ...id, reason });
    }
    if (type === "cancel") {
      if (appt.role === "owner" && reason.trim().length < 3) {
        return setModalError("Please give a reason (at least 3 characters).");
      }
      return act("cancel_offer_appointment", { ...id, reason });
    }
    if (type === "reschedule") {
      if (!newDate || !newTime) return setModalError("Please choose a new date and time.");
      return act("reschedule_offer_appointment", { ...id, new_date: newDate, new_time: newTime, message });
    }
    if (type === "accept_reschedule") return act("respond_offer_reschedule", { ...id, decision: "accept" });
    if (type === "reject_reschedule") return act("respond_offer_reschedule", { ...id, decision: "reject", message });
    return undefined;
  };

  const minDate = toYmd(new Date());
  const max = new Date();
  max.setDate(max.getDate() + 90);
  const maxDate = toYmd(max);

  if (!userId) {
    return (
      <div className="px-4 py-14 text-center text-[14px] text-gray-500 bg-white border border-[#FDE8EC] rounded-2xl">
        Please log in to see your appointments.
      </div>
    );
  }

  const tabBadge = (t) => {
    const c = otherCount[t] || (t === tab ? counts : null);
    return c ? c.PENDING || 0 : 0;
  };

  const ACTION_LABEL = {
    accept: "Accept",
    reject: "Reject",
    reschedule: "Reschedule",
    complete: "Mark Completed",
    cancel: "Cancel Appointment",
    accept_reschedule: "Accept New Time",
    reject_reschedule: "Decline New Time",
  };

  const MODAL_TITLE = {
    accept: "Accept this appointment?",
    complete: "Mark as completed?",
    reject: "Reject appointment",
    cancel: "Cancel appointment",
    reschedule: "Propose a new schedule",
    accept_reschedule: "Accept the new schedule?",
    reject_reschedule: "Decline the new schedule?",
    history: "Appointment history",
  };

  return (
    <div className="w-full">
      {/* ---------------------------- header ---------------------------- */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <h1 className="m-0 text-xl font-bold text-[#17253a] flex items-center gap-2">
            <FaRegCalendarCheck className="text-[#D61F45]" size={18} /> Offer Appointments
          </h1>
          <p className="m-0 mt-1 text-sm text-gray-500">
            Appointments for Hot Deals &amp; Exclusive Offers
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button type="button" onClick={load} className={btnOutline} title="Refresh">
            <FaSyncAlt className="inline mr-1" size={11} /> Refresh
          </button>
          <div className="relative" ref={notesRef}>
            <button
              type="button"
              onClick={toggleNotes}
              className="relative flex items-center justify-center w-10 h-10 text-[#D61F45] bg-white border border-[#F1D9DF] rounded-full hover:bg-[#FDE8EC]"
              aria-label="Appointment notifications"
            >
              <FaBell size={15} />
              {unread > 0 && (
                <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 text-[10px] font-bold leading-[18px] text-center text-white bg-[#D61F45] rounded-full">
                  {unread > 9 ? "9+" : unread}
                </span>
              )}
            </button>
            {showNotes && (
              <div className="absolute right-0 z-30 mt-2 w-[min(92vw,360px)] max-h-[420px] overflow-y-auto bg-white border border-[#F1D9DF] shadow-2xl rounded-2xl">
                <p className="px-4 py-3 m-0 text-sm font-bold text-[#17253a] border-b border-[#FDE8EC]">
                  Notifications
                </p>
                {notes.length === 0 ? (
                  <p className="px-4 py-8 m-0 text-sm text-center text-gray-500">No notifications yet.</p>
                ) : (
                  notes.map((n) => (
                    <div key={n.id} className="px-4 py-3 border-b border-[#FDE8EC] last:border-b-0">
                      <p className="m-0 text-[13px] font-semibold text-[#17253a]">{n.title}</p>
                      <p className="m-0 mt-0.5 text-[12px] text-gray-600">{n.message}</p>
                      <p className="m-0 mt-1 text-[11px] text-gray-400">{formatStamp(n.created_at)}</p>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ---------------------------- tabs ---------------------------- */}
      <div className="flex flex-wrap gap-2 mb-3">
        {[
          ["mine", "My Bookings"],
          ["received", "Requests Received"],
        ].map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => switchTab(key)}
            className={`flex items-center gap-2 px-4 py-2.5 text-sm font-semibold border rounded-2xl transition-all ${
              tab === key
                ? "bg-[#D61F45] text-white border-[#D61F45]"
                : "bg-white text-[#17253a] border-[#F1D9DF] hover:border-[#D61F45]"
            }`}
          >
            {label}
            {tabBadge(key) > 0 && (
              <span
                className={`px-1.5 text-[11px] font-bold rounded-full ${
                  tab === key ? "bg-white text-[#D61F45]" : "bg-[#D61F45] text-white"
                }`}
                title="Pending"
              >
                {tabBadge(key)}
              </span>
            )}
          </button>
        ))}
      </div>

      {/* ---------------------------- status filters ---------------------------- */}
      <div className="flex gap-2 pb-2 mb-3 overflow-x-auto whitespace-nowrap">
        {FILTERS.map((f) => (
          <button
            key={f}
            type="button"
            onClick={() => {
              setFilter(f);
              setPage(1);
            }}
            className={`px-3 py-1.5 text-[12px] font-semibold rounded-full border transition-colors ${
              filter === f
                ? "bg-[#17253a] text-white border-[#17253a]"
                : "bg-white text-gray-600 border-[#E2E8F0] hover:border-[#17253a]"
            }`}
          >
            {f === "ALL" ? "All" : STATUS_STYLE[f].label}
            {counts[f] !== undefined ? ` (${counts[f]})` : ""}
          </button>
        ))}
      </div>

      {/* ---------------------------- list ---------------------------- */}
      {loading ? (
        <div className="px-4 py-14 text-center text-[14px] text-gray-500 bg-white border border-[#FDE8EC] rounded-2xl">
          Loading appointments...
        </div>
      ) : loadError ? (
        <div className="px-4 py-10 text-center text-[14px] text-red-600 bg-white border border-red-100 rounded-2xl">
          {loadError}{" "}
          <button type="button" onClick={load} className="underline">
            Try again
          </button>
        </div>
      ) : rows.length === 0 ? (
        <div className="px-4 py-14 text-center text-[14px] text-gray-500 bg-white border border-[#FDE8EC] rounded-2xl">
          {tab === "mine"
            ? "You have not booked any offer appointments yet."
            : "No appointment requests on your offers yet."}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {rows.map((a) => {
            const isOwnerView = a.role === "owner";
            return (
              <div
                key={a.appointment_id}
                className="p-4 bg-white border border-[#FDE8EC] md:p-5 rounded-2xl shadow-[0_8px_24px_rgba(214,31,69,0.06)] hover:border-[#D61F45] transition-all"
              >
                <div className="flex flex-col gap-4 sm:flex-row">
                  <img
                    src={mediaUrl(a.property_image || a.offer_image)}
                    alt={a.property_name}
                    className="object-cover w-full h-40 rounded-xl sm:w-36 sm:h-28 flex-shrink-0"
                    onError={(e) => {
                      e.currentTarget.onerror = null;
                      e.currentTarget.src = "/image/property-search.jpg";
                    }}
                  />
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="m-0 text-[12px] font-semibold text-gray-500">{a.appointment_id}</p>
                      <StatusBadge status={a.status} />
                    </div>
                    <p className="m-0 mt-1 text-[15px] font-bold text-[#17253a] truncate">{a.property_name}</p>
                    <p className="m-0 text-[13px] font-semibold text-[#D61F45] truncate">
                      {a.offer_name}
                      {a.offer_description ? ` · ${a.offer_description}` : ""}
                    </p>
                    {a.property_location && (
                      <p className="flex items-center gap-1 m-0 mt-1 text-[12px] text-gray-500">
                        <FaMapMarkerAlt size={11} /> {a.property_location}
                      </p>
                    )}

                    <div className="grid grid-cols-1 gap-x-6 gap-y-1 mt-3 text-[13px] text-[#17253a] sm:grid-cols-2">
                      <p className="m-0">
                        <span className="text-gray-500">Date: </span>
                        <b>{formatDate(a.appointment_date)}</b>
                      </p>
                      <p className="m-0">
                        <span className="text-gray-500">Time: </span>
                        <b>{formatTime12(a.appointment_time)}</b>
                      </p>
                      {isOwnerView ? (
                        <>
                          <p className="m-0">
                            <span className="text-gray-500">Customer: </span>
                            <b>{a.customer_name}</b>
                          </p>
                          <p className="flex items-center gap-1 m-0">
                            <FaPhoneAlt size={11} className="text-gray-500" />
                            <a className="text-[#17253a]" href={`tel:+91${a.customer_phone}`}>
                              {a.customer_phone}
                            </a>
                          </p>
                          {a.customer_email && (
                            <p className="flex items-center gap-1 m-0 sm:col-span-2 truncate">
                              <FaEnvelope size={11} className="text-gray-500" />
                              {a.customer_email}
                            </p>
                          )}
                          <p className="m-0 sm:col-span-2">
                            <span className="text-gray-500">Booked on: </span>
                            {formatStamp(a.created_at)}
                          </p>
                        </>
                      ) : (
                        <>
                          <p className="flex items-center gap-1 m-0">
                            <FaUserTie size={11} className="text-gray-500" />
                            <b>{a.owner_name || "Owner"}</b>
                            {a.owner_type ? ` (${a.owner_type})` : ""}
                          </p>
                          {a.owner_phone ? (
                            <p className="flex items-center gap-1 m-0">
                              <FaPhoneAlt size={11} className="text-gray-500" />
                              <a className="text-[#17253a]" href={`tel:${a.owner_phone.replace(/\s/g, "")}`}>
                                {a.owner_phone}
                              </a>
                            </p>
                          ) : (
                            <p className="m-0 text-gray-400">Contact shown once accepted</p>
                          )}
                          <p className="m-0 sm:col-span-2">
                            <span className="text-gray-500">Booked on: </span>
                            {formatStamp(a.created_at)}
                          </p>
                        </>
                      )}
                    </div>

                    {a.customer_message && (
                      <p className="p-2 mt-3 mb-0 text-[12px] text-gray-600 rounded-lg bg-[#F8FAFC]">
                        <b>{isOwnerView ? "Customer message: " : "Your message: "}</b>
                        {a.customer_message}
                      </p>
                    )}

                    {a.status === "REJECTED" && a.rejection_reason && (
                      <p className="p-2 mt-3 mb-0 text-[12px] text-red-700 rounded-lg bg-red-50">
                        <b>Reason for rejection: </b>
                        {a.rejection_reason}
                      </p>
                    )}
                    {a.status === "CANCELLED" && a.cancellation_reason && (
                      <p className="p-2 mt-3 mb-0 text-[12px] text-gray-600 rounded-lg bg-gray-100">
                        <b>Cancellation reason: </b>
                        {a.cancellation_reason}
                      </p>
                    )}
                    {a.status === "RESCHEDULED" && a.reschedule_proposal && (
                      <div className="p-3 mt-3 text-[13px] text-blue-800 rounded-xl bg-blue-50">
                        <p className="m-0">
                          <b>{isOwnerView ? "You proposed: " : "Proposed new schedule: "}</b>
                          {formatDate(a.reschedule_proposal.date)} at {formatTime12(a.reschedule_proposal.time)}
                        </p>
                        {a.reschedule_proposal.message && (
                          <p className="m-0 mt-1 text-[12px]">"{a.reschedule_proposal.message}"</p>
                        )}
                        <p className="m-0 mt-1 text-[12px] text-blue-600">
                          {isOwnerView ? "Waiting for the customer to respond." : "Please accept or decline this time."}
                        </p>
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2 mt-4">
                      {(a.allowed_actions || []).map((act) => (
                        <button
                          key={act}
                          type="button"
                          className={["accept", "accept_reschedule"].includes(act) ? btnPrimary : btnOutline}
                          onClick={() => openModal(act, a)}
                        >
                          {ACTION_LABEL[act]}
                        </button>
                      ))}
                      <button
                        type="button"
                        className="px-3 py-2 text-[12px] font-semibold text-gray-600 bg-white border border-gray-300 rounded-lg hover:bg-gray-50 transition-colors"
                        onClick={() => openModal("history", a)}
                      >
                        <FaHistory className="inline mr-1" size={11} /> History
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-3 mt-5">
          <button type="button" className={btnOutline} disabled={page <= 1} onClick={() => setPage((p) => Math.max(p - 1, 1))}>
            Previous
          </button>
          <span className="text-sm text-gray-600">
            Page {page} of {totalPages}
          </span>
          <button type="button" className={btnOutline} disabled={page >= totalPages} onClick={() => setPage((p) => Math.min(p + 1, totalPages))}>
            Next
          </button>
        </div>
      )}

      {/* ---------------------------- action dialogs ---------------------------- */}
      {modal && (
        <Shell title={MODAL_TITLE[modal.type]} onClose={closeModal} wide={modal.type === "history"}>
          <p className="mt-0 mb-3 text-[13px] text-gray-500">
            {modal.appt.appointment_id} · {modal.appt.property_name} · {formatDate(modal.appt.appointment_date)} at{" "}
            {formatTime12(modal.appt.appointment_time)}
          </p>

          {modal.type === "history" ? (
            history.loading ? (
              <p className="py-6 text-sm text-center text-gray-500">Loading history...</p>
            ) : (
              <ol className="pl-0 m-0 list-none max-h-[55vh] overflow-y-auto">
                {history.rows.map((e, i) => (
                  <li key={`${e.at}-${i}`} className="relative pb-4 pl-6 border-l-2 border-[#FDE8EC] ml-2">
                    <span className="absolute -left-[7px] top-1 w-3 h-3 rounded-full bg-[#D61F45]" />
                    <div className="flex flex-wrap items-center gap-2">
                      {e.to_status && <StatusBadge status={e.to_status} />}
                      <span className="text-[11px] text-gray-400">{formatStamp(e.at)}</span>
                    </div>
                    <p className="m-0 mt-1 text-[13px] text-[#17253a]">{describeEntry(e)}</p>
                  </li>
                ))}
              </ol>
            )
          ) : (
            <>
              {modal.type === "reject" && (
                <textarea
                  rows={3}
                  className={`${inputCls} h-auto py-2 resize-none`}
                  placeholder="Reason for rejecting (the customer will see this)"
                  maxLength={500}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              )}
              {modal.type === "cancel" && (
                <textarea
                  rows={3}
                  className={`${inputCls} h-auto py-2 resize-none`}
                  placeholder={modal.appt.role === "owner" ? "Reason for cancelling (required)" : "Reason (optional)"}
                  maxLength={500}
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                />
              )}
              {modal.type === "reschedule" && (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <input
                    type="date"
                    className={inputCls}
                    min={minDate}
                    max={maxDate}
                    value={newDate}
                    onChange={(e) => setNewDate(e.target.value)}
                    aria-label="New date"
                  />
                  <select className={inputCls} value={newTime} onChange={(e) => setNewTime(e.target.value)} aria-label="New time">
                    <option value="">Select a time</option>
                    {TIME_SLOTS.map((t) => (
                      <option key={t} value={t}>
                        {formatTime12(t)}
                      </option>
                    ))}
                  </select>
                  <textarea
                    rows={2}
                    className={`${inputCls} h-auto py-2 resize-none sm:col-span-2`}
                    placeholder="Message to the customer (optional)"
                    maxLength={500}
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                  />
                </div>
              )}
              {modal.type === "accept_reschedule" && modal.appt.reschedule_proposal && (
                <p className="m-0 text-sm text-[#17253a]">
                  New schedule: <b>{formatDate(modal.appt.reschedule_proposal.date)} at {formatTime12(modal.appt.reschedule_proposal.time)}</b>
                </p>
              )}
              {modal.type === "reject_reschedule" && (
                <textarea
                  rows={2}
                  className={`${inputCls} h-auto py-2 resize-none`}
                  placeholder="Message to the owner (optional)"
                  maxLength={500}
                  value={message}
                  onChange={(e) => setMessage(e.target.value)}
                />
              )}
              {(modal.type === "accept" || modal.type === "complete") && (
                <p className="m-0 text-sm text-gray-600">
                  {modal.type === "accept"
                    ? "The customer will be notified and the slot will be reserved for you."
                    : "Use this once the appointment has taken place."}
                </p>
              )}

              {modalError && (
                <p className="p-2 mt-3 mb-0 text-[13px] text-red-700 rounded-lg bg-red-50" role="alert">
                  {modalError}
                </p>
              )}

              <div className="grid grid-cols-2 gap-3 mt-5">
                <button type="button" className={`${btnOutline} py-2.5 text-sm`} onClick={closeModal} disabled={busy}>
                  Back
                </button>
                <button type="button" className={`${btnPrimary} py-2.5 text-sm`} onClick={submitModal} disabled={busy}>
                  {busy ? "Please wait..." : "Confirm"}
                </button>
              </div>
            </>
          )}
          {modal.type === "history" && modalError && (
            <p className="p-2 mt-3 mb-0 text-[13px] text-red-700 rounded-lg bg-red-50">{modalError}</p>
          )}
        </Shell>
      )}
    </div>
  );
};

export default OfferAppointments;
