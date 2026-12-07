import axios from "axios";
import { sessionToken } from "../auth/customerSession";

const API = process.env.REACT_APP_API_URL;

export const RELOGIN = "For your security, please log out and log in again to continue.";

export const paymentPost = (path, body = {}, config) => axios.post(`${API}/cust_api/${path}`, { ...body, session_token: sessionToken() }, config);

export const errorMessage = (e, fallback) => e?.response?.data?.msg || fallback;

export const inr = (minor) =>
  minor === null || minor === undefined ? "—" : `₹${(Number(minor) / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const day = (value) => {
  if (!value) return "—";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : d.toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "numeric" });
};

export async function downloadReceipt(transactionId, filename) {
  try {
    const res = await paymentPost("receipt/download", { transaction_id: transactionId }, { responseType: "blob" });
    const url = URL.createObjectURL(res.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || "ApnaGhar-Receipt.pdf";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  } catch (e) {
    let msg = "The receipt could not be downloaded.";
    try {
      msg = JSON.parse(await e.response.data.text()).msg || msg;
    } catch (ignored) {
      /* not a JSON answer */
    }
    throw new Error(msg);
  }
}

// What may honestly be said about the receipt e-mail: "sent" only after the mail server accepted it.
export const emailMessage = (status) => {
  if (status === "sent") return "Receipt email sent to your registered email address.";
  if (["held", "disabled", "no_address", "unconfirmed"].includes(status)) return "Your payment is successful. The receipt email has not been sent — you can download your receipt here.";
  return "Your payment is successful. Your receipt email is being processed.";
};
