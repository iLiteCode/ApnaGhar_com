import React, { useState, useEffect } from "react";
import { FiPhone, FiGlobe, FiUser, FiMail } from "react-icons/fi";
import OtpVerification_Login from "./OtpVerification_Login";
import SignUp1 from "../auth/SignUp1";
import EnterPassword from "./EnterPassword";
import CompleteProfile from "./CompleteProfile";
import ForgotPassword from "./ForgotPassword";
import SetPassword from "./SetPassword";
import axios from "axios";
import { toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { AuthModal, Field, FieldError, COUNTRY_CODES } from "./AuthUI";
import { EMAIL_RE, Notice, useAuthConfig, saveSession } from "./AuthForm";
import { useAuthMethod } from "./authMethod";
import { LegalLinks } from "../legal/LegalWidgets";

const Login1 = ({ onClose, isOpen, defaultMobile, defaultMethod, defaultEmail, defaultView }) => {
  const [sharedMethod, setSharedMethod] = useAuthMethod(); // authMethod: shared with Sign Up and the OTP popups, persisted
  const method = defaultMethod === "email" || defaultMethod === "mobile" ? defaultMethod : sharedMethod;
  const setMethod = setSharedMethod;
  const [view, setView] = useState("login"); // login | otp | password | forgot | setpw | signup
  const [mobile, setMobile] = useState(defaultMobile || "");
  const [countryCode, setCountryCode] = useState("+91");
  const [email, setEmail] = useState(defaultEmail || "");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errors, setErrors] = useState({ mobile: "", email: "" });
  const [info, setInfo] = useState("");
  const [loggedIn, setLoggedIn] = useState(false);
  const [otpRules, setOtpRules] = useState({}); // code length and resend wait, as reported by the server
  const [profileUser, setProfileUser] = useState(null); // email-login account that still needs its mandatory contact number
  const authCfg = useAuthConfig();

  const resetForm = () => {
    setMobile(defaultMobile || "");
    setCountryCode("+91");
    setEmail(defaultEmail || "");
    setView("login"); // the authentication method is NOT reset here: it is shared state (authMethod.js)
    setInfo("");
    setErrors({ mobile: "", email: "" });
  };

  useEffect(() => {
    if (isOpen) {
      resetForm();
      if (defaultView) setView(defaultView);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  // Admin-controlled: show only the enabled login methods, starting with the configured default.
  useEffect(() => {
    if (!authCfg.loaded) return;
    const mobileOn = authCfg.mobile_otp_login_enabled;
    const emailOn = authCfg.email_password_login_enabled;
    const next = method === "mobile" && !mobileOn && emailOn ? "email" : method === "email" && !emailOn && mobileOn ? "mobile" : method;
    if (next !== method) setMethod(next);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authCfg]);

  useEffect(() => {
    // the Admin's default login method only applies until the customer has chosen one themselves
    let chosen = null;
    try { chosen = sessionStorage.getItem("apnaghar_auth_method"); } catch (e) { /* ignore */ }
    if (isOpen && authCfg.loaded && !chosen && authCfg.default_login_method === "email" && authCfg.email_password_login_enabled && !defaultMobile) setMethod("email");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, authCfg.loaded]);

  if (!isOpen) return null;

  const close = () => { resetForm(); onClose(); };

  const validateMobile = () => {
    const m = mobile.trim();
    if (!m) return "Mobile number is required";
    // existing rule (kept): at least 10 digits — Login must never be stricter than before so existing users can still sign in
    if (m.length < 10) return "Enter a valid 10-digit mobile number";
    return "";
  };

  const handleLogin = async (e) => {
    if (e && e.preventDefault) e.preventDefault();
    if (isSubmitting) return; // no duplicate submissions
    const msg = validateMobile();
    setErrors({ mobile: msg, email: "" });
    if (msg) return;

    setIsSubmitting(true);
    try {
      const response = await axios.post(`${process.env.REACT_APP_API_URL}/cust_api/generate-login-otp`, {
        mobile_number: mobile,
        country_code: countryCode,
      });
      const data = response.data;
      if (data.status === 1) {
        toast.success("OTP sent successfully!");
        setOtpRules({ otpLength: data.otp_length, resendAfter: data.resend_after });
        setView("otp");
      } else {
        toast.error("User not found. Please Sign Up First");
      }
    } catch (error) {
      if (error.response && error.response.data && error.response.data.message) {
        toast.error(error.response.data.message);
      } else {
        toast.error("Something went wrong. Please try again.");
      }
      console.error("Login OTP Error:", error);
    } finally {
      setIsSubmitting(false);
    }
  };

  // Email step: format check only. No account lookup is made here, so nothing about existing accounts is revealed.
  const handleEmailContinue = (e) => {
    if (e && e.preventDefault) e.preventDefault();
    const v = email.trim();
    const msg = !v ? "Email address is required" : !EMAIL_RE.test(v) ? "Enter a valid email address" : "";
    setErrors({ mobile: "", email: msg });
    if (msg) return;
    setEmail(v);
    setInfo("");
    setView("password");
  };

  const onEmailLoginSuccess = () => {
    setLoggedIn(true);
    toast.success("Login successful!");
    onClose();
    setTimeout(() => window.location.reload());
  };

  if (view === "signup") {
    return (
      <SignUp1
        isOpen={true}
        onClose={() => { setView("login"); onClose(); }}
        onSwitchToLogin={() => setView("login")}
        defaultMobile={mobile}
        defaultMethod={method}
        defaultEmail={email.trim()}
      />
    );
  }

  if (view === "otp") {
    return (
      <OtpVerification_Login
        {...otpRules}
        mobileNumber={mobile}
        countryCode={countryCode}
        fullName={""}
        userType={"customer"}
        onClose={() => { setView("login"); onClose(); }}
        onSwitchToLogIn={() => setView("login")}
      />
    );
  }

  if (profileUser) {
    return (
      <CompleteProfile
        user={profileUser}
        onClose={close}
        onDone={(u) => { saveSession(u); setProfileUser(null); onEmailLoginSuccess(); }}
      />
    );
  }

  if (view === "password") {
    return (
      <>
        {loggedIn && <div className="au-loading" role="status" aria-label="Loading"><span className="au-spin" /></div>}
        <EnterPassword
          email={email}
          onEditEmail={() => { setView("login"); setMethod("email"); }}
          onForgot={authCfg.forgot_password_enabled ? () => setView("forgot") : null}
          onSignUp={() => { setMethod("email"); setView("signup"); }}
          onClose={close}
          onSuccess={onEmailLoginSuccess}
          onNeedMobile={(u) => setProfileUser(u)}
        />
      </>
    );
  }

  if (view === "forgot") {
    return (
      <ForgotPassword
        defaultEmail={email}
        onBack={() => setView(email ? "password" : "login")}
        onClose={close}
        onDone={(em) => {
          setEmail(em || email);
          setMethod("email");
          setInfo("Your password has been reset. Please log in with your new password.");
          setView("login");
        }}
      />
    );
  }

  if (view === "setpw") {
    return (
      <SetPassword
        defaultMobile={mobile}
        defaultCountry={countryCode}
        onBack={() => setView("login")}
        onClose={close}
        onDone={(em) => {
          if (em) setEmail(em);
          setMethod("email");
          setInfo("");
          setView("login");
        }}
      />
    );
  }

  const tabs = [
    authCfg.mobile_otp_login_enabled && { id: "mobile", label: "Mobile Number", Icon: FiPhone },
    authCfg.email_password_login_enabled && { id: "email", label: "Email Address", Icon: FiMail },
  ].filter(Boolean);

  return (
    <AuthModal
      titleId="au-login-title"
      icon={<FiUser />}
      title="Welcome Back!"
      subtitle="Login to your ApnaGhar account"
      onClose={close}
    >
      {tabs.length > 1 && <div className="au-tabs" role="tablist" aria-label="Login method">
        {tabs.map(({ id, label, Icon }) => (
          <button
            key={id} type="button" role="tab" id={`au-tab-${id}`} aria-selected={method === id} aria-controls={`au-panel-${id}`}
            tabIndex={method === id ? 0 : -1} className="au-tab"
            onClick={() => { setMethod(id); setErrors({ mobile: "", email: "" }); }}
            onKeyDown={(ev) => {
              if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") { ev.preventDefault(); setMethod(method === "mobile" ? "email" : "mobile"); }
            }}
          >
            <Icon aria-hidden="true" />
            <span>{label}</span>
          </button>
        ))}
      </div>}

      <Notice kind="success">{info}</Notice>

      {method === "mobile" ? (
        <form onSubmit={handleLogin} noValidate role="tabpanel" id="au-panel-mobile" aria-labelledby="au-tab-mobile">
          <div className="au-phone">
            <div className="au-field" style={{ marginBottom: 0 }}>
              <label className="au-label" htmlFor="au-login-cc">Country Code</label>
              <div className="au-inputwrap">
                <span className="au-ico"><FiGlobe /></span>
                <select
                  id="au-login-cc"
                  name="country_code"
                  className="au-input au-select"
                  value={countryCode}
                  onChange={(e) => setCountryCode(e.target.value)}
                  autoComplete="tel-country-code"
                >
                  {COUNTRY_CODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                </select>
              </div>
            </div>
            <div className="au-field" style={{ marginBottom: 0 }}>
              <label className="au-label" htmlFor="au-login-mobile">
                Mobile Number<span className="au-req" aria-hidden="true">*</span>
              </label>
              <div className="au-inputwrap">
                <span className="au-ico"><FiPhone /></span>
                <input
                  id="au-login-mobile"
                  name="mobile"
                  type="tel"
                  inputMode="numeric"
                  autoComplete="tel-national"
                  maxLength={10}
                  placeholder="Mobile number"
                  value={mobile}
                  aria-required="true"
                  aria-invalid={!!errors.mobile}
                  aria-describedby={errors.mobile ? "au-login-mobile-err" : undefined}
                  onChange={(e) => {
                    const value = e.target.value;
                    if (/^\d{0,10}$/.test(value)) {
                      setMobile(value);
                      if (errors.mobile) setErrors({ mobile: "", email: "" });
                    }
                  }}
                  className={`au-input ${errors.mobile ? "is-error" : ""}`}
                />
              </div>
            </div>
          </div>
          <FieldError id="au-login-mobile-err">{errors.mobile}</FieldError>

          <button type="submit" className="au-btn" disabled={isSubmitting}>
            {isSubmitting ? (<><span className="au-spin" aria-hidden="true" />Sending OTP...</>) : "Get OTP"}
          </button>
        </form>
      ) : (
        <form onSubmit={handleEmailContinue} noValidate role="tabpanel" id="au-panel-email" aria-labelledby="au-tab-email">
          <Field id="au-login-email" label="Email Address" required error={errors.email} icon={<FiMail />}>
            <input
              id="au-login-email" name="email" type="email" inputMode="email" autoComplete="username" placeholder="name@example.com" value={email}
              aria-required="true" aria-invalid={!!errors.email} aria-describedby={errors.email ? "au-login-email-err" : undefined}
              onChange={(e) => { setEmail(e.target.value); if (errors.email) setErrors({ mobile: "", email: "" }); }}
              className={`au-input ${errors.email ? "is-error" : ""}`}
            />
          </Field>
          <button type="submit" className="au-btn">Continue</button>
          {authCfg.mobile_otp_login_enabled && (
            <p className="au-sep">
              <button type="button" className="au-link" onClick={() => setMethod("mobile")}>Login with Mobile Number instead</button>
            </p>
          )}
          <p className="au-sep" style={{ marginTop: 8 }}>
            Registered with mobile only?{" "}
            <button type="button" className="au-link" onClick={() => setView("setpw")}>Set a password</button>
          </p>
        </form>
      )}

      <p className="au-foot">
        Don't have an account?{" "}
        <button type="button" className="au-link" onClick={() => setView("signup")}>Sign Up</button>
      </p>
      <LegalLinks types={["terms", "privacy", "safety"]} />
    </AuthModal>
  );
};

export default Login1;
