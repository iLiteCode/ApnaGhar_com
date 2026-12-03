// Shared helpers for the e-mail / password screens (Login, Enter Password, Forgot / Reset / Set Password, Sign Up).
// Passwords only ever live in component state - never in web storage, URLs or logs.
import React, { useState } from "react";
import { FiLock, FiEye, FiEyeOff, FiAlertCircle, FiCheckCircle } from "react-icons/fi";
import axios from "axios";
import { FieldError } from "./AuthUI";
import "./authForm.css";

export const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
export const API = () => `${process.env.REACT_APP_API_URL}/cust_api`;
// The customer's selected language travels with every request so e-mails are written in it.
const lang = () => { try { return localStorage.getItem("apnaghar_lang") || "en"; } catch (e) { return "en"; } };
export const post = (path, body) => axios.post(`${API()}/${path}`, { language: lang(), ...body });

// Capability flags from the Admin "Email & Authentication Settings" (public, no secrets). Fail-open: if the call fails the screens
// behave exactly as before; the backend enforces every switch regardless.
const DEFAULT_CFG = { mobile_otp_login_enabled: true, email_password_login_enabled: true, forgot_password_enabled: true, default_login_method: "mobile", loaded: false };
let cfgCache = null;
export const useAuthConfig = () => {
  const [cfg, setCfg] = useState(cfgCache || DEFAULT_CFG);
  React.useEffect(() => {
    let alive = true;
    axios.get(`${API()}/auth/config`).then((r) => {
      cfgCache = { ...DEFAULT_CFG, ...r.data, loaded: true };
      if (alive) setCfg(cfgCache);
    }).catch(() => {});
    return () => { alive = false; };
  }, []);
  return cfg;
};

// "Show / hide password" field.
export const PasswordInput = ({ id, label, value, onChange, error, autoComplete, placeholder, required = true, autoFocus }) => {
  const [show, setShow] = useState(false);
  return (
    <div className="au-field">
      <label className="au-label" htmlFor={id}>
        {label}
        {required && <span className="au-req" aria-hidden="true">*</span>}
      </label>
      <div className="au-inputwrap">
        <span className="au-ico"><FiLock /></span>
        <input
          id={id} name={id} type={show ? "text" : "password"} value={value} autoComplete={autoComplete} placeholder={placeholder}
          autoFocus={autoFocus} spellCheck={false} autoCapitalize="off" autoCorrect="off" maxLength={128}
          aria-required={required} aria-invalid={!!error} aria-describedby={error ? `${id}-err` : undefined}
          onChange={(e) => onChange(e.target.value)}
          className={`au-input au-input-pw ${error ? "is-error" : ""}`}
        />
        <button type="button" className="au-eye" onClick={() => setShow((v) => !v)} aria-pressed={show} aria-label={show ? "Hide password" : "Show password"} title={show ? "Hide password" : "Show password"}>
          {show ? <FiEyeOff /> : <FiEye />}
        </button>
      </div>
      <FieldError id={`${id}-err`}>{error}</FieldError>
    </div>
  );
};

// Client-side hint only; the server applies Django's configured validators and has the final say.
export const passwordScore = (pw) => {
  if (!pw) return 0;
  let n = 0;
  if (pw.length >= 8) n += 1;
  if (pw.length >= 12) n += 1;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) n += 1;
  if (/\d/.test(pw) && /\D/.test(pw)) n += 1;
  if (/[^A-Za-z0-9]/.test(pw)) n += 1;
  if (/^\d+$/.test(pw)) return 1;
  return Math.min(4, Math.max(1, n));
};
const STRENGTH = ["", "Weak", "Fair", "Good", "Strong"];
export const PasswordStrength = ({ value }) => {
  const score = passwordScore(value);
  return (
    <div className="au-strength">
      <div className="au-strength-bars" aria-hidden="true">
        {[1, 2, 3, 4].map((i) => <span key={i} className={i <= score ? `is-on s${score}` : ""} />)}
      </div>
      {value ? (
        <p className="au-hint" aria-live="polite"><span>Password strength:</span> <strong className={`au-str-${score}`}>{STRENGTH[score]}</strong></p>
      ) : (
        <p className="au-hint"><span>Use at least 8 characters. Passphrases and password managers are welcome.</span></p>
      )}
    </div>
  );
};

// Cheap local rules (length, not only digits). Common-password / similarity checks happen on the server.
export const passwordProblem = (pw) => {
  if (!pw) return "Password is required";
  if (pw.length < 8) return "Password must be at least 8 characters";
  if (pw.length > 128) return "Password must be at most 128 characters";
  if (/^\d+$/.test(pw)) return "Password cannot be only numbers";
  return "";
};

export const Notice = ({ kind = "error", children }) =>
  children ? (
    <div className={`au-notice is-${kind}`} role={kind === "error" ? "alert" : "status"}>
      {kind === "error" ? <FiAlertCircle /> : <FiCheckCircle />}
      <span>{children}</span>
    </div>
  ) : null;

// Turns any failed request into a safe, translatable message plus the backend's machine code.
export const explain = (err) => {
  const res = err && err.response;
  if (!res) return { code: "network", message: "Network error. Please check your connection and try again." };
  const d = res.data || {};
  if (res.status === 429) {
    return { code: d.code || "too_many_attempts", message: d.code === "resend_wait" ? "Please wait a little before requesting another code." : "Too many attempts. Please try again after some time.", data: d };
  }
  if (res.status >= 500) return { code: "server", message: "Something went wrong on our side. Please try again in a moment." };
  if (res.status === 401 && d.code === "session_expired") return { code: d.code, message: "Your session has expired. Please log in again." };
  return { code: d.code || "error", message: d.message || "Something went wrong. Please try again.", data: d };
};

export const maskMobile = (cc, m) => `${cc} ${"•".repeat(Math.max(0, String(m).length - 4))}${String(m).slice(-4)}`;

// Same session keys the OTP login has always written, so the Navbar and every page keep working unchanged.
export const saveSession = (user) => {
  sessionStorage.setItem("accessToken", user?._id || "N/A");
  sessionStorage.setItem("Country_code", user?.country_code || "N/A");
  sessionStorage.setItem("Mobile_Number", user?.mobile_number || "N/A");
  sessionStorage.setItem("user_type", user?.user_type || "N/A");
  sessionStorage.setItem("user_name", user?.full_name || "N/A");
  sessionStorage.setItem("user_email", user?.email || "N/A");
};

// A 6-digit e-mail code box (single input so paste and OS autofill "one-time-code" work).
export const CodeInput = ({ id, value, onChange, error, label }) => (
  <div className="au-field">
    <label className="au-label" htmlFor={id}>{label}<span className="au-req" aria-hidden="true">*</span></label>
    <input
      id={id} name={id} type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="••••••" value={value}
      aria-required="true" aria-invalid={!!error} aria-describedby={error ? `${id}-err` : undefined}
      onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 6))}
      className={`au-input au-code ${error ? "is-error" : ""}`}
    />
    <FieldError id={`${id}-err`}>{error}</FieldError>
  </div>
);

// Resend countdown (seconds). restart() starts it again.
export const useCountdown = (initial = 30) => {
  const [left, setLeft] = React.useState(initial);
  React.useEffect(() => {
    if (left <= 0) return undefined;
    const t = window.setTimeout(() => setLeft((v) => v - 1), 1000);
    return () => window.clearTimeout(t);
  }, [left]);
  return [left, () => setLeft(initial)];
};
