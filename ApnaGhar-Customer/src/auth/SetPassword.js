import React, { useState } from "react";
import { FiKey, FiPhone, FiGlobe, FiMail, FiShield, FiCheckCircle } from "react-icons/fi";
import { toast } from "react-toastify";
import { AuthModal, Field, FieldError, COUNTRY_CODES } from "./AuthUI";
import { PasswordInput, PasswordStrength, Notice, EMAIL_RE, explain, post, passwordProblem, useCountdown, maskMobile } from "./AuthForm";

// For existing accounts that were created with a mobile number only: prove ownership with a fresh mobile OTP (the existing OTP
// service), then create a password. Never overwrites an existing password and never creates a second account.
const SetPassword = ({ defaultMobile = "", defaultCountry = "+91", onBack, onClose, onDone }) => {
  const [step, setStep] = useState("mobile"); // mobile | form | done
  const [cc, setCc] = useState(defaultCountry);
  const [mobile, setMobile] = useState(defaultMobile);
  const [otp, setOtp] = useState("");
  const [email, setEmail] = useState("");
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [errs, setErrs] = useState({});
  const [banner, setBanner] = useState("");
  const [busy, setBusy] = useState(false);
  const [doneEmail, setDoneEmail] = useState("");
  const [left, restart] = useCountdown(30);

  const sendOtp = async (ev) => {
    if (ev) ev.preventDefault();
    if (busy) return;
    setBanner("");
    const m = mobile.trim();
    if (m.length < 10) { setErrs({ mobile: m ? "Enter a valid 10-digit mobile number" : "Mobile number is required" }); return; }
    setErrs({});
    setBusy(true);
    try {
      const { data } = await post("generate-login-otp", { mobile_number: m, country_code: cc });
      if (data.status === 1) {
        restart();
        setOtp("");
        setStep("form");
        toast.success("OTP sent successfully!");
      } else {
        setBanner("No account found for this mobile number. Please Sign Up first.");
      }
    } catch (err) {
      const d = err.response && err.response.data;
      setBanner(d && d.message ? d.message : explain(err).message);
    } finally {
      setBusy(false);
    }
  };

  const resend = async () => {
    if (busy || left > 0) return;
    setBusy(true);
    try {
      await post("generate-login-otp", { mobile_number: mobile.trim(), country_code: cc });
      restart();
      toast.success("New OTP sent successfully!");
    } catch (err) {
      const d = err.response && err.response.data;
      setBanner(d && d.message ? d.message : explain(err).message);
    } finally {
      setBusy(false);
    }
  };

  const submit = async (ev) => {
    if (ev) ev.preventDefault();
    if (busy) return;
    const e = {};
    if (!/^\d{4,8}$/.test(otp)) e.otp = "Enter the OTP sent to your mobile number";
    if (email.trim() && !EMAIL_RE.test(email.trim())) e.email = "Enter a valid email address";
    const problem = passwordProblem(pw);
    if (problem) e.pw = problem;
    if (!pw2) e.pw2 = "Please confirm your password";
    else if (pw !== pw2) e.pw2 = "Passwords do not match";
    setErrs(e);
    setBanner("");
    if (Object.keys(e).length) return;
    setBusy(true);
    try {
      const { data } = await post("auth/password-set", {
        country_code: cc, mobile_number: mobile.trim(), otp, password: pw, email: email.trim(),
      });
      setDoneEmail(data.email || email.trim());
      setPw(""); setPw2(""); setOtp("");
      setStep("done");
    } catch (err) {
      const x = explain(err);
      if (x.code === "invalid_otp") setErrs({ otp: "The OTP is incorrect or has expired." });
      else if (x.code === "weak_password") setErrs({ pw: x.message });
      else if (x.code === "password_exists") setBanner("A password already exists for this account. Use Forgot Password to change it.");
      else if (x.code === "email_mismatch") setErrs({ email: "This account is registered with a different email address. Use the email you registered with." });
      else if (x.code === "email_unavailable") setErrs({ email: "This email address cannot be used for this account." });
      else if (x.code === "invalid_email") setErrs({ email: "Enter a valid email address" });
      else setBanner(x.message);
    } finally {
      setBusy(false);
    }
  };

  if (step === "done") {
    return (
      <AuthModal titleId="au-sp-title" icon={<FiCheckCircle />} title="Password Created" subtitle="You can now log in with your email and password" onClose={onClose}>
        <div className="au-success">
          <Notice kind="success">Password created. You can now log in with your email and password.</Notice>
          <p className="au-hint" style={{ marginBottom: 6 }}>The first time you use email login we will send a code to confirm your email address.</p>
          <button type="button" className="au-btn" onClick={() => onDone(doneEmail)}>Continue to Login</button>
        </div>
      </AuthModal>
    );
  }

  if (step === "form") {
    return (
      <AuthModal titleId="au-sp-title" icon={<FiShield />} title="Create Your Password" subtitle="Verify your mobile number and choose a password"
        onClose={onClose} onBack={() => { setStep("mobile"); setBanner(""); setErrs({}); }}>
        <form onSubmit={submit} noValidate>
          <p className="au-note">We have sent an OTP to <strong>{maskMobile(cc, mobile.trim())}</strong></p>
          <Notice>{banner}</Notice>
          <Field id="au-sp-otp" label="OTP" required error={errs.otp} icon={<FiShield />}>
            <input id="au-sp-otp" name="otp" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={8} placeholder="Enter OTP" value={otp} autoFocus
              aria-required="true" aria-invalid={!!errs.otp} aria-describedby={errs.otp ? "au-sp-otp-err" : undefined}
              onChange={(e) => { setOtp(e.target.value.replace(/\D/g, "").slice(0, 8)); setErrs((p) => ({ ...p, otp: "" })); }}
              className={`au-input ${errs.otp ? "is-error" : ""}`} />
          </Field>
          <div className="au-otp-meta" style={{ marginTop: -6, marginBottom: 14 }}>
            <button type="button" className="au-link" onClick={resend} disabled={left > 0 || busy}>Resend OTP</button>
            <span aria-live="polite">{left} Sec</span>
          </div>
          <Field id="au-sp-email" label="Email Address" error={errs.email} icon={<FiMail />}>
            <input id="au-sp-email" name="email" type="email" inputMode="email" autoComplete="email" placeholder="Only needed if your account has no email" value={email}
              aria-invalid={!!errs.email} aria-describedby={errs.email ? "au-sp-email-err" : undefined}
              onChange={(e) => { setEmail(e.target.value); setErrs((p) => ({ ...p, email: "" })); }}
              className={`au-input ${errs.email ? "is-error" : ""}`} />
          </Field>
          <PasswordInput id="au-sp-pw" label="Create Password" value={pw} autoComplete="new-password" placeholder="Create a password"
            onChange={(v) => { setPw(v); setErrs((p) => ({ ...p, pw: "" })); }} error={errs.pw} />
          <PasswordStrength value={pw} />
          <PasswordInput id="au-sp-pw2" label="Confirm Password" value={pw2} autoComplete="new-password" placeholder="Re-enter password"
            onChange={(v) => { setPw2(v); setErrs((p) => ({ ...p, pw2: "" })); }} error={errs.pw2} />
          <button type="submit" className="au-btn" disabled={busy}>
            {busy ? (<><span className="au-spin" aria-hidden="true" />Saving...</>) : "Create Password"}
          </button>
        </form>
      </AuthModal>
    );
  }

  return (
    <AuthModal titleId="au-sp-title" icon={<FiKey />} title="Set Your Password" subtitle="For accounts created with a mobile number" onClose={onClose} onBack={onBack}>
      <form onSubmit={sendOtp} noValidate>
        <Notice>{banner}</Notice>
        <div className="au-phone">
          <div className="au-field" style={{ marginBottom: 0 }}>
            <label className="au-label" htmlFor="au-sp-cc">Country Code</label>
            <div className="au-inputwrap">
              <span className="au-ico"><FiGlobe /></span>
              <select id="au-sp-cc" name="country_code" className="au-input au-select" value={cc} autoComplete="tel-country-code" onChange={(e) => setCc(e.target.value)}>
                {COUNTRY_CODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </div>
          </div>
          <div className="au-field" style={{ marginBottom: 0 }}>
            <label className="au-label" htmlFor="au-sp-mobile">Mobile Number<span className="au-req" aria-hidden="true">*</span></label>
            <div className="au-inputwrap">
              <span className="au-ico"><FiPhone /></span>
              <input id="au-sp-mobile" name="mobile" type="tel" inputMode="numeric" autoComplete="tel-national" maxLength={10} placeholder="Mobile number" value={mobile} autoFocus
                aria-required="true" aria-invalid={!!errs.mobile} aria-describedby={errs.mobile ? "au-sp-mobile-err" : undefined}
                onChange={(e) => { if (/^\d{0,10}$/.test(e.target.value)) { setMobile(e.target.value); setErrs({}); } }}
                className={`au-input ${errs.mobile ? "is-error" : ""}`} />
            </div>
          </div>
        </div>
        <FieldError id="au-sp-mobile-err">{errs.mobile}</FieldError>
        <p className="au-hint">We will send an OTP to verify that this mobile number is yours.</p>
        <button type="submit" className="au-btn" disabled={busy}>
          {busy ? (<><span className="au-spin" aria-hidden="true" />Sending OTP...</>) : "Get OTP"}
        </button>
      </form>
    </AuthModal>
  );
};

export default SetPassword;
