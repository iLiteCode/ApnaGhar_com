import React, { useState } from "react";
import { FiLock, FiEdit2, FiShield } from "react-icons/fi";
import { FaWhatsapp } from "react-icons/fa";
import { toast } from "react-toastify";
import { AuthModal } from "./AuthUI";
import { PasswordInput, Notice, CodeInput, explain, post, saveSession, useCountdown } from "./AuthForm";

// Step 2 of e-mail login: password (and, the first time an address is used, the e-mailed 6-digit ownership code).
const EnterPassword = ({ email, onEditEmail, onForgot, onSignUp, onClose, onSuccess, onNeedMobile }) => {
  const [password, setPassword] = useState("");
  const [whatsapp, setWhatsapp] = useState(false); // optional, unchecked by default, never required
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [fieldError, setFieldError] = useState("");
  const [needCode, setNeedCode] = useState(false);
  const [code, setCode] = useState("");
  const [codeError, setCodeError] = useState("");
  const [mailInfo, setMailInfo] = useState(""); // delivery state shown on the code step
  const [left, restart] = useCountdown(30);

  const finish = (data) => {
    if (data.user && data.user.needs_mobile && onNeedMobile) { setPassword(""); onNeedMobile(data.user); return; } // session is saved once the contact number is
    saveSession(data.user);
    setPassword("");
    onSuccess(data.user);
  };

  const submit = async (ev) => {
    if (ev) ev.preventDefault();
    if (busy) return; // no duplicate submissions
    setError("");
    if (!password) { setFieldError("Password is required"); return; }
    setFieldError("");
    setBusy(true);
    try {
      const { data } = await post("auth/email-login", { email, password, whatsapp_consent: whatsapp });
      finish(data);
    } catch (err) {
      const e = explain(err);
      if (e.code === "email_not_verified") {
        setNeedCode(true);
        restart();
        const d = (err.response && err.response.data) || {};
        setMailInfo(!d.email_service ? "unavailable" : d.code_sent ? "sent" : "wait");
      } else if (e.code === "invalid_credentials") {
        setError("Invalid email or password.");
      } else {
        setError(e.message);
      }
    } finally {
      setBusy(false);
    }
  };

  const verify = async (ev) => {
    if (ev) ev.preventDefault();
    if (busy) return;
    if (code.length !== 6) { setCodeError("Enter the 6-digit code"); return; }
    setCodeError("");
    setError("");
    setBusy(true);
    try {
      const { data } = await post("auth/email-verify", { email, password, code });
      if (whatsapp) {
        // the consent checkbox was ticked on this screen: record it now that the login is proven
        post("auth/email-login", { email, password, whatsapp_consent: true }).catch(() => {});
      }
      finish(data);
    } catch (err) {
      const e = explain(err);
      if (e.code === "invalid_code") setCodeError("The code is incorrect or has expired.");
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    if (busy || left > 0) return;
    setBusy(true);
    setError("");
    try {
      await post("auth/email-login", { email, password });
    } catch (err) {
      const d = (err.response && err.response.data) || {};
      if (d.code === "email_not_verified") {
        restart();
        setMailInfo(!d.email_service ? "unavailable" : d.code_sent ? "sent" : "wait");
        if (d.code_sent) toast.success("A new code has been sent.");
      } else {
        setError(explain(err).message);
      }
    } finally {
      setBusy(false);
    }
  };

  if (needCode) {
    return (
      <AuthModal
        titleId="au-pw-title" icon={<FiShield />} title="Verify your email" subtitle="Confirm that this email address belongs to you"
        onClose={onClose} onBack={() => { setNeedCode(false); setCode(""); setCodeError(""); setError(""); }}
      >
        <form onSubmit={verify} noValidate>
          {mailInfo === "unavailable" ? (
            <Notice>Email service is not available right now. Please log in with your mobile number instead, or try again later.</Notice>
          ) : mailInfo === "sent" ? (
            <p className="au-note">We have sent a 6-digit code to</p>
          ) : (
            <p className="au-note">Enter the 6-digit code we emailed to</p>
          )}
          <div className="au-selected-email">
            <div><strong>{email}</strong></div>
          </div>
          <Notice>{error}</Notice>
          <CodeInput id="au-ev-code" label="Verification code" value={code} onChange={(v) => { setCode(v); setCodeError(""); }} error={codeError} />
          <button type="submit" className="au-btn" disabled={busy || code.length !== 6}>
            {busy ? (<><span className="au-spin" aria-hidden="true" />Verifying...</>) : "Verify & Login"}
          </button>
          <div className="au-otp-meta">
            <button type="button" className="au-link" onClick={resend} disabled={left > 0 || busy}>Resend code</button>
            <span aria-live="polite">{left} Sec</span>
          </div>
        </form>
      </AuthModal>
    );
  }

  return (
    <AuthModal
      titleId="au-pw-title" icon={<FiLock />} title="Enter Password" subtitle="Enter your ApnaGhar account password"
      onClose={onClose} onBack={onEditEmail}
    >
      <form onSubmit={submit} noValidate>
        <div className="au-selected-email">
          <div>
            <small>Your password for</small>
            <strong>{email}</strong>
          </div>
          <button type="button" className="au-iconbtn" onClick={onEditEmail} aria-label="Edit email" title="Edit email"><FiEdit2 /></button>
        </div>

        <Notice>{error}</Notice>
        <PasswordInput
          id="au-ep-pw" label="Password" value={password} autoComplete="current-password" placeholder="Enter your password" autoFocus
          onChange={(v) => { setPassword(v); setFieldError(""); setError(""); }} error={fieldError}
        />
        {onForgot && (
          <div className="au-row-end">
            <button type="button" className="au-link" onClick={onForgot}>Forgot Password?</button>
          </div>
        )}

        <label className="au-optin">
          <input type="checkbox" checked={whatsapp} onChange={(e) => setWhatsapp(e.target.checked)} />
          <span>
            <FaWhatsapp aria-hidden="true" /> Get property updates via WhatsApp <em>(optional)</em>
          </span>
        </label>

        <button type="submit" className="au-btn" disabled={busy || !password}>
          {busy ? (<><span className="au-spin" aria-hidden="true" />Logging in...</>) : "Login"}
        </button>
        <p className="au-sep">
          <button type="button" className="au-link" onClick={onEditEmail}>Use a different email</button>
        </p>
        {onSignUp && (
          <p className="au-sep" style={{ marginTop: 8 }}>
            Don't have an account? <button type="button" className="au-link" onClick={onSignUp}>Sign Up</button>
          </p>
        )}
      </form>
    </AuthModal>
  );
};

export default EnterPassword;
