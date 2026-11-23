// Appointment booking dialog for "Hot Deals & Exclusive Offers" (opened by the Book Now button in OffersForYou).
// It only talks to the offer-appointment endpoints; regular property booking is untouched.
import React, { useEffect, useMemo, useState } from "react";
import { useHistory } from "react-router-dom";
import axios from "axios";
import { toast } from "react-toastify";
import {
  FaTimes,
  FaMapMarkerAlt,
  FaUserTie,
  FaRegCalendarCheck,
  FaCheckCircle,
} from "react-icons/fa";

const API_URL = process.env.REACT_APP_API_URL;

// 08:00 .. 21:00 in 30-minute steps (the backend accepts the same window, IST).
export const TIME_SLOTS = (() => {
  const out = [];
  for (let h = 8; h <= 21; h += 1) {
    for (const m of [0, 30]) {
      if (h === 21 && m === 30) continue;
      out.push(`${String(h).padStart(2, "0")}:${m === 0 ? "00" : "30"}`);
    }
  }
  return out;
})();

export const formatTime12 = (hhmm) => {
  if (!hhmm) return "";
  const [h, m] = hhmm.split(":").map(Number);
  const suffix = h >= 12 ? "PM" : "AM";
  return `${h % 12 === 0 ? 12 : h % 12}:${String(m).padStart(2, "0")} ${suffix}`;
};

export const formatDate = (ymd) => {
  if (!ymd) return "";
  const [y, mo, d] = ymd.split("-").map(Number);
  return new Date(y, mo - 1, d).toLocaleDateString("en-IN", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
};

const pad = (n) => String(n).padStart(2, "0");
const toYmd = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

export const mediaUrl = (path) => {
  if (!path) return "/image/property-search.jpg";
  if (/^https?:\/\//.test(path)) return path;
  return `${(API_URL || "").replace(/\/+$/, "")}/${String(path).replace(/^\/+/, "")}`;
};

const inputCls =
  "w-full h-11 px-3 text-sm border border-[#F1D9DF] rounded-xl bg-white text-[#17253a] focus:outline-none focus:border-[#D61F45] focus:ring-1 focus:ring-[#D61F45]";
const labelCls = "block mb-1 text-[12px] font-semibold text-[#17253a]";

const OfferBookingModal = ({ offer, userId, onClose }) => {
  const history = useHistory();
  const offerId = offer?._id;

  const [info, setInfo] = useState(null); // authoritative offer / property / owner details from the backend
  const [infoError, setInfoError] = useState("");
  const [propertyId, setPropertyId] = useState("");

  const [form, setForm] = useState({
    customer_name: "",
    customer_phone: "",
    customer_email: "",
    appointment_date: "",
    appointment_time: "",
    customer_message: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [booked, setBooked] = useState(null);

  const minDate = useMemo(() => toYmd(new Date()), []);
  const maxDate = useMemo(() => {
    const d = new Date();
    d.setDate(d.getDate() + 90);
    return toYmd(d);
  }, []);

  // Offer / property / owner details (no owner phone or e-mail is returned).
  useEffect(() => {
    let alive = true;
    const run = async () => {
      try {
        const fd = new FormData();
        fd.append("user_id", userId);
        fd.append("offer_id", offerId);
        const res = await axios.post(`${API_URL}/cust_api/get_offer_booking_info`, fd);
        if (!alive) return;
        setInfo(res.data.data);
        setPropertyId(res.data.data.properties?.[0]?.property_id || "");
      } catch (err) {
        if (!alive) return;
        setInfoError(
          err?.response?.data?.message || "Could not load this offer. Please try again.",
        );
      }
    };
    run();
    return () => {
      alive = false;
    };
  }, [offerId, userId]);

  // Pre-fill the customer's own details from their profile (still editable).
  useEffect(() => {
    let alive = true;
    const run = async () => {
      try {
        const fd = new FormData();
        fd.append("user_id", userId);
        const res = await axios.post(`${API_URL}/cust_api/get_profile`, fd);
        const u = res?.data?.data;
        if (!alive || !u) return;
        setForm((f) => ({
          ...f,
          customer_name: f.customer_name || u.full_name || "",
          customer_phone: f.customer_phone || String(u.mobile_number || "").replace(/^\+?91/, "").slice(-10),
          customer_email: f.customer_email || u.email || "",
        }));
      } catch (e) {
        /* the customer can type their details */
      }
    };
    run();
    return () => {
      alive = false;
    };
  }, [userId]);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const property = info?.properties?.find((p) => p.property_id === propertyId) || info?.properties?.[0];

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (!form.appointment_date || !form.appointment_time) {
      setError("Please choose an appointment date and time.");
      return;
    }
    setSubmitting(true);
    try {
      const fd = new FormData();
      fd.append("user_id", userId);
      fd.append("offer_id", offerId);
      fd.append("property_id", propertyId);
      Object.entries(form).forEach(([k, v]) => fd.append(k, v));
      const res = await axios.post(`${API_URL}/cust_api/create_offer_appointment`, fd);
      setBooked(res.data.data);
      toast.success("Appointment request sent.");
    } catch (err) {
      const msg =
        err?.response?.data?.message || "Could not book the appointment. Please try again.";
      setError(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const goToAppointments = () => {
    onClose();
    history.push({ pathname: "/dashboard", state: { page: "offerAppointments" } });
  };

  return (
    <div
      className="fixed inset-0 z-[1100] flex items-start sm:items-center justify-center px-3 py-6 overflow-y-auto bg-black bg-opacity-50"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        className="relative w-full max-w-2xl bg-white shadow-2xl rounded-3xl"
        role="dialog"
        aria-modal="true"
        aria-label="Book an appointment"
      >
        <button
          type="button"
          onClick={onClose}
          className="absolute z-10 flex items-center justify-center w-8 h-8 text-gray-400 rounded-full top-3 right-3 hover:bg-[#FDE8EC] hover:text-[#D61F45]"
          aria-label="Close"
        >
          <FaTimes size={14} />
        </button>

        {/* ------------------------------ success ------------------------------ */}
        {booked ? (
          <div className="p-6 text-center sm:p-8">
            <div className="flex items-center justify-center mx-auto mb-3 text-green-600 bg-green-100 rounded-full w-14 h-14">
              <FaCheckCircle size={30} />
            </div>
            <h2 className="m-0 text-xl font-bold text-[#17253a]">Appointment request sent</h2>
            <p className="mt-1 mb-4 text-sm text-gray-500">
              {booked.owner_name || "The owner"} will review your request. You will see the
              response in <b>Offer Appointments</b>.
            </p>
            <div className="p-4 mb-5 text-left border border-[#FDE8EC] rounded-2xl bg-[#FFF8FA] text-sm text-[#17253a]">
              <p className="m-0 mb-1">
                <span className="text-gray-500">Appointment ID: </span>
                <b>{booked.appointment_id}</b>
              </p>
              <p className="m-0 mb-1">
                <span className="text-gray-500">Offer: </span>
                {booked.offer_name} — {booked.property_name}
              </p>
              <p className="m-0 mb-1">
                <span className="text-gray-500">When: </span>
                {formatDate(booked.appointment_date)} at {formatTime12(booked.appointment_time)}
              </p>
              <p className="m-0">
                <span className="text-gray-500">Status: </span>
                <span className="px-2 py-0.5 text-xs font-semibold rounded-full bg-[#FFF4D6] text-[#A16207]">
                  Pending
                </span>
              </p>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={onClose}
                className="py-2.5 font-semibold bg-white border-[1.5px] rounded-xl border-[#D61F45] text-[#D61F45] hover:bg-[#FDE8EC] transition-colors"
              >
                Close
              </button>
              <button
                type="button"
                onClick={goToAppointments}
                className="py-2.5 font-semibold text-white bg-[#D61F45] rounded-xl hover:bg-[#B91C3C] transition-colors"
              >
                View My Appointments
              </button>
            </div>
          </div>
        ) : (
          /* ------------------------------ form ------------------------------ */
          <form onSubmit={submit} className="p-5 sm:p-7">
            <h2 className="m-0 mb-1 text-xl font-bold text-[#17253a] flex items-center gap-2">
              <FaRegCalendarCheck className="text-[#D61F45]" size={18} />
              Book an Appointment
            </h2>
            <p className="mt-0 mb-4 text-sm text-gray-500">
              Choose a date and time. The owner will accept, decline or propose another time.
            </p>

            {infoError ? (
              <div className="p-4 text-sm text-red-700 bg-red-50 rounded-2xl">{infoError}</div>
            ) : !info ? (
              <p className="py-10 text-sm text-center text-gray-500">Loading offer details...</p>
            ) : (
              <>
                {/* offer summary */}
                <div className="flex gap-3 p-3 mb-4 border border-[#FDE8EC] rounded-2xl bg-[#FFF8FA]">
                  <img
                    src={mediaUrl(property?.property_image || info.offer_image)}
                    alt={property?.property_name || info.offer_name}
                    className="object-cover w-24 h-24 rounded-xl flex-shrink-0"
                    onError={(e) => {
                      e.currentTarget.onerror = null;
                      e.currentTarget.src = "/image/property-search.jpg";
                    }}
                  />
                  <div className="min-w-0 text-sm">
                    <p className="m-0 font-bold text-[#17253a] truncate">{property?.property_name}</p>
                    <p className="m-0 mt-0.5 text-[#D61F45] font-semibold truncate">{info.offer_name}</p>
                    {info.offer_description && (
                      <p className="m-0 mt-0.5 text-gray-600 line-clamp-2">{info.offer_description}</p>
                    )}
                    {property?.property_location && (
                      <p className="flex items-center gap-1 m-0 mt-1 text-gray-500 truncate">
                        <FaMapMarkerAlt size={11} /> {property.property_location}
                      </p>
                    )}
                    <p className="flex items-center gap-1 m-0 mt-1 text-gray-500 truncate">
                      <FaUserTie size={11} />
                      {info.owner_name || "Owner"}
                      {info.owner_company ? ` · ${info.owner_company}` : ""}
                      {info.owner_type ? ` (${info.owner_type})` : ""}
                    </p>
                  </div>
                </div>

                {info.is_own_offer && (
                  <div className="p-3 mb-4 text-sm text-[#A16207] bg-[#FFF4D6] rounded-xl">
                    This is your own offer, so you cannot book an appointment on it.
                  </div>
                )}

                {info.properties.length > 1 && (
                  <div className="mb-4">
                    <label className={labelCls} htmlFor="ob-property">Property</label>
                    <select
                      id="ob-property"
                      className={inputCls}
                      value={propertyId}
                      onChange={(e) => setPropertyId(e.target.value)}
                    >
                      {info.properties.map((p) => (
                        <option key={p.property_id} value={p.property_id}>
                          {p.property_name}
                        </option>
                      ))}
                    </select>
                  </div>
                )}

                <div className="grid grid-cols-1 gap-3 mb-3 sm:grid-cols-2">
                  <div>
                    <label className={labelCls} htmlFor="ob-date">Appointment Date *</label>
                    <input
                      id="ob-date"
                      type="date"
                      className={inputCls}
                      min={minDate}
                      max={maxDate}
                      value={form.appointment_date}
                      onChange={set("appointment_date")}
                      required
                    />
                  </div>
                  <div>
                    <label className={labelCls} htmlFor="ob-time">Preferred Time *</label>
                    <select
                      id="ob-time"
                      className={inputCls}
                      value={form.appointment_time}
                      onChange={set("appointment_time")}
                      required
                    >
                      <option value="">Select a time</option>
                      {TIME_SLOTS.map((t) => (
                        <option key={t} value={t}>{formatTime12(t)}</option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className={labelCls} htmlFor="ob-name">Your Name *</label>
                    <input
                      id="ob-name"
                      className={inputCls}
                      value={form.customer_name}
                      onChange={set("customer_name")}
                      maxLength={100}
                      required
                    />
                  </div>
                  <div>
                    <label className={labelCls} htmlFor="ob-phone">Contact Number *</label>
                    <input
                      id="ob-phone"
                      className={inputCls}
                      inputMode="numeric"
                      value={form.customer_phone}
                      onChange={set("customer_phone")}
                      maxLength={15}
                      placeholder="10-digit mobile number"
                      required
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className={labelCls} htmlFor="ob-email">Email</label>
                    <input
                      id="ob-email"
                      type="email"
                      className={inputCls}
                      value={form.customer_email}
                      onChange={set("customer_email")}
                      maxLength={254}
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className={labelCls} htmlFor="ob-msg">Additional Message</label>
                    <textarea
                      id="ob-msg"
                      rows={3}
                      className={`${inputCls} h-auto py-2 resize-none`}
                      value={form.customer_message}
                      onChange={set("customer_message")}
                      maxLength={500}
                      placeholder="Anything the owner should know (optional)"
                    />
                  </div>
                </div>

                {error && (
                  <div className="p-3 mb-3 text-sm text-red-700 bg-red-50 rounded-xl" role="alert">
                    {error}
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={onClose}
                    className="py-2.5 font-semibold bg-white border-[1.5px] rounded-xl border-[#D61F45] text-[#D61F45] hover:bg-[#FDE8EC] transition-colors"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={submitting || info.is_own_offer}
                    className="py-2.5 font-semibold text-white bg-[#D61F45] rounded-xl hover:bg-[#B91C3C] transition-colors disabled:opacity-60 disabled:cursor-not-allowed"
                  >
                    {submitting ? "Sending..." : "Request Appointment"}
                  </button>
                </div>
              </>
            )}
          </form>
        )}
      </div>
    </div>
  );
};

export default OfferBookingModal;
