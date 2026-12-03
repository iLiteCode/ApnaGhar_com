import React, { useState } from "react";
import { FiMail, FiShield, FiLock, FiCheckCircle } from "react-icons/fi";
import { toast } from "react-toastify";
import { AuthModal, Field } from "./AuthUI";
import { PasswordInput, PasswordStrength, Notice, CodeInput, EMAIL_RE, explain, post, passwordProblem, useCountdown } from "./AuthForm";

// Forgot Password -> e-mailed 6-digit code -> Create New Password -> success.
// The API answers identically whether or not an account exists, so this screen never reveals that either.
const ForgotPassword = ({ defaultEmail = "", onBack, onClose, onDone }) => {
  const [step, setStep] = useState("email"); // email | code | new | done
  const [email, setEmail] = useState(defaultEmail);
  const [code, setCode] = useState("");
  const [token, setToken] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [errs, setErrs] = useState({});
  const [banner, setBanner] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [left, restart] = useCountdown(30);

  const em = email.trim().toLowerCase();

  const sendCode = async (ev) => {
    if (ev) ev.preventDefault();
    if (busy) return;
    setBanner("");
    if (!em) { setErrs({ email: "Email address is required" }); return; }
    if (!EMAIL_RE.test(em)) { setErrs({ email: "Enter a valid email address" }); return; }
    setErrs({});
    setBusy(true);
    try {
      await post("auth/password-reset/request", { email: em });
      setNotice("If an account exists for this email, password reset instructions have been sent.");
      setCode("");
      restart();
      setStep("code");
    } catch (err) {
      const e = explain(err);
      if (e.code === "resend_wait") { setNotice("A code was requested a moment ago. Please check your inbox, or wait before requesting another."); setStep("code"); }
      else setBanner(e.message);
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    if (busy || left > 0) return;
    setBusy(true);
    setBanner("");
    try {
      await post("auth/password-reset/request", { email: em });
      restart();
      toast.success("If an account exists for this email, a new code has been sent.");
    } catch (err) {
      setBanner(explain(err).message);
    } finally {
      setBusy(false);
    }
  };

  const verify = async (ev) => {
    if (ev) ev.preventDefault();
    if (busy) return;
    if (code.length !== 6) { setErrs({ code: "Enter the 6-digit code" }); return; }
    setErrs({});
    setBanner("");
    setBusy(true);
    try {
      const { data } = await post("auth/password-reset/verify", { email: em, code });
      setToken(data.reset_token);
      setStep("new");
    } catch (err) {
      const e = explain(err);
      if (e.code === "invalid_code") setErrs({ code: "The code is incorrect or has expired." });
      else setBanner(e.message);
    } finally {
      setBusy(false);
    }
  };

  const reset = async (ev) => {
    if (ev) ev.preventDefault();
    if (busy) return;
    const e = {};
    const problem = passwordProblem(pw);
    if (problem) e.pw = problem;
    if (!pw2) e.pw2 = "Please confirm your new password";
    else if (pw !== pw2) e.pw2 = "Passwords do not match";
    setErrs(e);
    setBanner("");
    if (Object.keys(e).length) return;
    setBusy(true);
    try {
      await post("auth/password-reset/confirm", { email: em, reset_token: token, new_password: pw });
      setPw(""); setPw2(""); setToken("");
      setStep("done");
    } catch (err) {
      const x = explain(err);
      if (x.code === "weak_password") setErrs({ pw: x.message });
      else if (x.code === "invalid_token") { setBanner("This reset session has expired or was already used. Please request a new code."); setStep("email"); }
      else setBanner(x.message);
    } finally {
      setBusy(false);
    }
  };

  if (step === "done") {
    return (
      <AuthModal titleId="au-fp-title" icon={<FiCheckCircle />} title="Password Reset Successful" subtitle="You can now log in with your new password" onClose={onClose}>
        <div className="au-success">
          <Notice kind="success">Your password has been reset. Please log in with your new password.</Notice>
          <button type="button" className="au-btn" onClick={() => onDone(em)}>Back to Login</button>
        </div>
      </AuthModal>
    );
  }

  if (step === "new") {
    return (
      <AuthModal titleId="au-fp-title" icon={<FiLock />} title="Create New Password" subtitle="Choose a strong password you don't use elsewhere" onClose={onClose}>
        <form onSubmit={reset} noValidate>
          <Notice>{banner}</Notice>
          <PasswordInput id="au-rp-new" label="New Password" value={pw} autoComplete="new-password" placeholder="Enter new password" autoFocus
            onChange={(v) => { setPw(v); setErrs((p) => ({ ...p, pw: "" })); }} error={errs.pw} />
          <PasswordStrength value={pw} />
          <PasswordInput id="au-rp-confirm" label="Confirm New Password" value={pw2} autoComplete="new-password" placeholder="Re-enter new password"
            onChange={(v) => { setPw2(v); setErrs((p) => ({ ...p, pw2: "" })); }} error={errs.pw2} />
          <button type="submit" className="au-btn" disabled={busy}>
            {busy ? (<><span className="au-spin" aria-hidden="true" />Resetting...</>) : "Reset Password"}
          </button>
        </form>
      </AuthModal>
    );
  }

  if (step === "code") {
    return (
      <AuthModal titleId="au-fp-title" icon={<FiShield />} title="Check your email" subtitle="Enter the 6-digit code to continue" onClose={onClose}
        onBack={() => { setStep("email"); setErrs({}); setBanner(""); }}>
        <form onSubmit={verify} noValidate>
          <Notice kind="success">{notice}</Notice>
          <Notice>{banner}</Notice>
          <div className="au-selected-email"><div><small>Code sent to</small><strong>{em}</strong></div></div>
          <CodeInput id="au-fp-code" label="Verification code" value={code} onChange={(v) => { setCode(v); setErrs({}); }} error={errs.code} />
          <button type="submit" className="au-btn" disabled={busy || code.length !== 6}>
            {busy ? (<><span className="au-spin" aria-hidden="true" />Verifying...</>) : "Verify Code"}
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
    <AuthModal titleId="au-fp-title" icon={<FiLock />} title="Forgot Password?" subtitle="Reset your ApnaGhar account password" onClose={onClose} onBack={onBack}>
      <form onSubmit={sendCode} noValidate>
        <Notice>{banner}</Notice>
        <Field id="au-fp-email" label="Registered Email Address" required error={errs.email} icon={<FiMail />}>
          <input
            id="au-fp-email" name="email" type="email" inputMode="email" autoComplete="email" placeholder="name@example.com" value={email} autoFocus
            aria-required="true" aria-invalid={!!errs.email} aria-describedby={errs.email ? "au-fp-email-err" : undefined}
            onChange={(e) => { setEmail(e.target.value); setErrs({}); }}
            className={`au-input ${errs.email ? "is-error" : ""}`}
          />
        </Field>
        <p className="au-hint" style={{ marginTop: -4 }}>We will email you a 6-digit code to reset your password.</p>
        <button type="submit" className="au-btn" disabled={busy}>
          {busy ? (<><span className="au-spin" aria-hidden="true" />Sending...</>) : "Send Reset Code"}
        </button>
      </form>
    </AuthModal>
  );
};

export default ForgotPassword;
