// When an administrator blocks or removes an account, the server answers every call for that account with HTTP 403
// (code account_blocked / account_unavailable). This signs the browser out and says why, instead of leaving a half-working session.
// It does the same when this tab's signed session is missing or has expired (HTTP 401, code session_required): log in again.
import axios from "axios";
import { toast } from "react-toastify";

const KEYS = ["accessToken", "Country_code", "Mobile_Number", "user_type", "user_name", "user_email", "sessionToken"];
let handling = false;

const onBlocked = (data) => {
  if (handling || !sessionStorage.getItem("accessToken")) return; // nobody signed in here: login screens show their own message
  handling = true;
  KEYS.forEach((k) => sessionStorage.removeItem(k));
  toast.error((data && data.message) || "Your account is not available. Please contact support.", { autoClose: 6000 });
  setTimeout(() => { window.location.href = "/"; }, 2500);
};

const isGuardCode = (d) => d && (d.code === "account_blocked" || d.code === "account_unavailable" || d.code === "session_required");
const isGuarded = (status) => status === 401 || status === 403;

axios.interceptors.response.use(
  (r) => r,
  (err) => {
    const r = err && err.response;
    if (r && isGuarded(r.status) && isGuardCode(r.data)) onBlocked(r.data);
    return Promise.reject(err);
  }
);

const nativeFetch = window.fetch.bind(window);
window.fetch = (...args) =>
  nativeFetch(...args).then((res) => {
    if (isGuarded(res.status)) {
      res.clone().json().then((d) => { if (isGuardCode(d)) onBlocked(d); }).catch(() => {});
    }
    return res;
  });
