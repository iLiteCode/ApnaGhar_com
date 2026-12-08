import React, { useEffect, useRef, useState } from "react";
import { FiShield } from "react-icons/fi";
import { toast } from "react-toastify";
import { AuthModal } from "./AuthUI";
import { Notice, explain, post, saveSession } from "./AuthForm";

// us******@gmail.com : first two characters, the rest hidden (always at least 4 stars so the length is not revealed)
const maskEmail = (e) => {
  const [n, d] = String(e).split("@");
  return d ? `${n.slice(0, 2)}${"*".repeat(Math.max(4, n.length - 2))}@${d}` : e;
};
const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

// "Verify Your Account" popup for Email Sign Up. Email OTP is the ONLY way to finish: the account is created by the server only
// after it has verified this code. The mobile number the user typed is never shown here and no SMS is sent.
const EmailSignupOtp = ({ email, challengeId, otpLength = 6, expiresIn = 300, resendAfter = 60, onEditEmail, onDuplicate,onClose }) => {
  const [digits, setDigits] = useState(Array(otpLength).fill(""));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [expiry, setExpiry] = useState(expiresIn);
  const [cooldown, setCooldown] = useState(Math.min(resendAfter, 60));
  const refs = useRef([]);
  const code = digits.join("");
  const complete = code.length === otpLength && digits.every(Boolean);
  const expired = expiry <= 0;

  useEffect(() => {
    if (expiry <= 0) return undefined;
    const t = window.setTimeout(() => setExpiry((v) => v - 1), 1000);
    return () => window.clearTimeout(t);
  }, [expiry]);
  useEffect(() => {
    if (cooldown <= 0) return undefined;
    const t = window.setTimeout(() => setCooldown((v) => v - 1), 1000);
    return () => window.clearTimeout(t);
  }, [cooldown]);

  const setAt = (i, v) => {
    if (!/^\d?$/.test(v)) return;
    setDigits((d) => d.map((x, k) => (k === i ? v : x)));
    setError("");
    if (v && i < otpLength - 1) refs.current[i + 1]?.focus();
  };
  const onKeyDown = (i, e) => {
    if (e.key === "Backspace" && !digits[i] && i > 0) refs.current[i - 1]?.focus();
    if (e.key === "ArrowLeft" && i > 0) refs.current[i - 1]?.focus();
    if (e.key === "ArrowRight" && i < otpLength - 1) refs.current[i + 1]?.focus();
    if (e.key === "Enter" && complete) verify();
  };
  const onPaste = (e) => {
    const pasted = (e.clipboardData.getData("text") || "").replace(/\D/g, "").slice(0, otpLength);
    if (!pasted) return;
    e.preventDefault();
    const next = Array(otpLength).fill("");
    pasted.split("").forEach((c, i) => { next[i] = c; });
    setDigits(next);
    refs.current[Math.min(pasted.length, otpLength - 1)]?.focus();
  };

  const verify = async () => {
    if (busy || !complete || expired) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await post("auth/email-signup/verify", { email, code, channel: "email", challenge_id: challengeId });
      saveSession(data.user);
      toast.success("Registration successful!");
      onClose();
      setTimeout(() => window.location.reload());
    } catch (err) {
      const x = explain(err);
      if (x.code === "invalid_code") setError("The code is incorrect or has expired.");
      else if (["account_exists", "mobile_exists", "email_exists"].includes(x.code) && onDuplicate) { onDuplicate(x.code, x.message); return; }
      else if (x.code === "signup_expired") setError("Your sign up session has expired. Please start again.");
      else setError(x.message);
      setDigits(Array(otpLength).fill(""));
      refs.current[0]?.focus();
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    if (busy || cooldown > 0) return;
    setBusy(true);
    setError("");
    try {
      const { data } = await post("auth/email-signup/resend", { email, channel: "email", challenge_id: challengeId });
      setDigits(Array(otpLength).fill(""));
      setExpiry(data.expires_in || expiresIn);
      setCooldown(Math.min(data.resend_after || resendAfter, 60));
      refs.current[0]?.focus();
      toast.success("A new code has been sent.");
    } catch (err) {
      const x = explain(err);
      const wait = err.response && err.response.data && err.response.data.retry_in;
      if (x.code === "resend_wait" && wait) setCooldown(Math.min(wait, 60));
      setError(x.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthModal titleId="au-esu-title" icon={<FiShield />} title="Verify Your Account" subtitle="Enter the OTP sent to your email address" onClose={onClose} onBack={onEditEmail}>
      <p className="au-note">
        We have sent an OTP to your email address: <strong>{maskEmail(email)}</strong>{" "}
        <button type="button" className="au-link" onClick={onEditEmail}>Edit Email Address</button>
      </p>

      <Notice>{error}</Notice>
      {expired && !error && <Notice>The code has expired. Request a new one.</Notice>}

      <div className="au-otp" role="group" aria-label="Enter OTP">
        {digits.map((d, i) => (
          <input
            key={i} ref={(el) => (refs.current[i] = el)} type="text" inputMode="numeric" autoComplete={i === 0 ? "one-time-code" : "off"}
            aria-label={`OTP digit ${i + 1}`} value={d} maxLength={1} autoFocus={i === 0} disabled={expired}
            onChange={(e) => setAt(i, e.target.value)} onKeyDown={(e) => onKeyDown(i, e)} onPaste={onPaste}
            className={error ? "is-error" : ""} style={otpLength > 4 ? { width: 44, height: 52 } : undefined}
          />
        ))}
      </div>

      <div className="au-otp-meta">
        <button type="button" onClick={resend} className="au-link" disabled={cooldown > 0 || busy}>Resend OTP</button>
        <span aria-live="polite">{cooldown > 0 ? `${cooldown} Sec` : ""}</span>
      </div>
      <p className="au-hint" style={{ textAlign: "center" }} aria-live="off">
        {expired ? <span>Code expired</span> : <><span>Code expires in</span> {mmss(expiry)}</>}
      </p>

      <button type="button" onClick={verify} className="au-btn" disabled={!complete || busy || expired}>
        {busy ? (<><span className="au-spin" aria-hidden="true" />Verifying...</>) : "Verify"}
      </button>
    </AuthModal>
  );
};

export default EmailSignupOtp;
