// API client for the Admin-panel configuration endpoints (Razorpay + Mobile OTP).
// The admin token is sent on every call; the BACKEND decides whether this account may view or change anything.
import axios from "axios";

const base = () => `${process.env.REACT_APP_API_BASE_URL}/cust_api/admin_config`;

export const cfgRequest = async (method, path, data) => {
  const token = sessionStorage.getItem("token");
  try {
    const res = await axios({
      method,
      url: `${base()}/${path}`,
      data,
      headers: { Authorization: `Token ${token}` },
      timeout: 30000,
    });
    return { ok: true, status: res.status, data: res.data };
  } catch (err) {
    const r = err.response;
    const message =
      r?.data?.message ||
      (r?.status === 401
        ? "Your session has expired. Please log in again."
        : r?.status === 403
          ? "You do not have permission to do this."
          : "Could not reach the server. Please try again.");
    return { ok: false, status: r?.status, data: r?.data || {}, message };
  }
};

export const webhookUrl = () => `${process.env.REACT_APP_API_BASE_URL}/cust_api/razorpay_webhook`;

export const fmtDate = (iso) =>
  iso
    ? new Date(iso).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
