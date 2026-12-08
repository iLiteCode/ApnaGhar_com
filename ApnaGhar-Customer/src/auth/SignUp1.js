import React, { useState, useEffect, useMemo, useRef } from "react";
import { FiUser, FiMail, FiMapPin, FiPhone, FiGlobe, FiHome, FiCheck, FiUserPlus } from "react-icons/fi";
import { HiOutlineOfficeBuilding } from "react-icons/hi";
import OtpVerification from "./OtpVerification";
import axios from "axios";
import { toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import Login1 from "../auth/Login1";
import { AuthModal, Field, FieldError, COUNTRY_CODES } from "./AuthUI";
import { PasswordInput, PasswordStrength, passwordProblem, post, useAuthConfig, explain } from "./AuthForm";
import EmailSignupOtp from "./EmailSignupOtp";
import DuplicateAccount, { DUPLICATE_CODES } from "./DuplicateAccount";
import { useAuthMethod } from "./authMethod";
import { isLegalRefusal, useSignupLegal } from "../legal/legalApi";
import { ConsentText, LegalLinks } from "../legal/LegalWidgets";

// Backend role values are unchanged: "Owner" (Buyer/Tenant/Owner) and "Builder/Developer".
const ROLE_OWNER = "Owner";
const ROLE_BUILDER = "Builder/Developer";

// Cities the site already supports (same list the search bar uses); the live list below adds any other city that has listings.
const BASE_CITIES = ["Ahmedabad", "Bengaluru", "Chennai", "Delhi", "Hyderabad", "Kolkata", "Mumbai", "Pune"];

const NAME_STRIP = /[^\p{L}\p{M}\s.'’-]/gu; // letters (any script incl. Devanagari), marks, space . ' -
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

const SignUp1 = ({ onClose, isOpen, defaultMobile, defaultMethod, defaultEmail }) => {
  const [userType, setUserType] = useState(ROLE_OWNER);
  const [name, setName] = useState("");
  const [mobile, setMobile] = useState(defaultMobile || "");
  const [countryCode, setCountryCode] = useState("+91");
  const [agreed, setAgreed] = useState(false);
  const [email, setEmail] = useState(defaultEmail || "");
  const [city, setCity] = useState(sessionStorage.getItem("cityName") || "");
  const [companyName, setCompanyName] = useState("");
  const authCfg = useAuthConfig();
  // authMethod is shared with Login and every other entry point (see authMethod.js): choosing Email anywhere keeps it Email here.
  // The Email option is never hidden or silently swapped for Mobile; if the e-mail service is unavailable the server says so on submit.
  const [sharedMethod, setSharedMethod] = useAuthMethod();
  const signupMethod = defaultMethod === "email" || defaultMethod === "mobile" ? defaultMethod : sharedMethod;
  const setSignupMethod = setSharedMethod;
  const [emailOtp, setEmailOtp] = useState(null); // { challengeId, otpLength, expiresIn, resendAfter } once the code has been sent
  const lastChallenge = useRef("");
  const legal = useSignupLegal(!!isOpen); // the published Terms / Privacy versions shown next to the checkbox
  const isEmailSignup = signupMethod === "email";
  const emailSignupAvailable = authCfg.email_otp_enabled !== false || isEmailSignup; // Admin can switch e-mail OTP off; never hide the tab the user is already on
  const usePassword = isEmailSignup || authCfg.email_password_login_enabled !== false; // Admin can switch e-mail + password login off
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [cities, setCities] = useState(BASE_CITIES);

  const [showOtpModal, setShowOtpModal] = useState(false);
  const [otpRules, setOtpRules] = useState({}); // code length and resend wait, as reported by the server
  const [showLoginModal, setShowLoginModal] = useState(false);
  const [loginView, setLoginView] = useState(""); // "forgot" opens password recovery directly
  const [duplicate, setDuplicate] = useState(""); // server message when an account already exists
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errors, setErrors] = useState({ name: "", mobile: "", email: "", city: "", companyName: "", agreed: "", password: "", confirmPassword: "" });

  const isBuilder = userType === ROLE_BUILDER;
  const clearErr = (k) => {
    setErrors((p) => (p[k] ? { ...p, [k]: "" } : p));
    if (k === "email" || k === "mobile") setDuplicate("");
  };

  // inline on the field the server named; the banner with Login / Forgot Password in every case
  const showDuplicate = (code, message) => {
    setShowOtpModal(false);
    setEmailOtp(null);
    if (code === "email_exists") setErrors((p) => ({ ...p, email: message }));
    if (code === "mobile_exists") setErrors((p) => ({ ...p, mobile: message }));
    setDuplicate(message);
    toast.error(message, { toastId: "signup-duplicate" });
  };

  // searchable city suggestions from existing data (supported cities + cities that currently have listings)
  useEffect(() => {
    if (!isOpen) return undefined;
    let alive = true;
    axios
      .get(`${process.env.REACT_APP_API_URL}/cust_api/get_citywise_property_count`)
      .then((r) => {
        const live = (r.data?.data || []).map((x) => String(x.city_name || "").trim()).filter(Boolean);
        if (alive) setCities(Array.from(new Set([...BASE_CITIES, ...live])).sort((a, b) => a.localeCompare(b)));
      })
      .catch(() => {});
    return () => { alive = false; };
  }, [isOpen]);

  const citySuggestions = useMemo(() => {
    const q = city.trim().toLowerCase();
    return cities.filter((c) => !q || c.toLowerCase().includes(q)).slice(0, 12);
  }, [cities, city]);

  if (!isOpen) return null;

  const validate = () => {
    const e = { name: "", mobile: "", email: "", city: "", companyName: "", agreed: "", password: "", confirmPassword: "" };
    const n = name.replace(/\s+/g, " ").trim();
    if (!n) e.name = "Full name is required";
    else if (n.length < 2 || !/[\p{L}]/u.test(n)) e.name = "Enter a valid name";

    if (isBuilder && !companyName.trim()) e.companyName = "Company name is required";

    const em = email.trim();
    if (!em) e.email = "Email address is required";
    else if (!EMAIL_RE.test(em)) e.email = "Enter a valid email address";

    if (!city.trim()) e.city = "City is required";

    const m = mobile.trim();
    if (!m) e.mobile = "Mobile number is required"; // mandatory for Email Sign Up too (collected; verified by e-mail OTP only)
    else if (m.length < 10) e.mobile = "Enter a valid 10-digit mobile number";
    else if (countryCode === "+91" && !/^[6-9]\d{9}$/.test(m)) e.mobile = "Enter a valid Indian mobile number (starts with 6-9)";

    if (usePassword) {
      e.password = passwordProblem(password);
      if (!confirmPassword) e.confirmPassword = "Please confirm your password";
      else if (confirmPassword !== password) e.confirmPassword = "Passwords do not match";
    }

    if (!agreed) e.agreed = "Please accept the Terms & Conditions and Privacy Policy to continue";
    return e;
  };

  const handleSignUp = async (ev) => {
    if (ev && ev.preventDefault) ev.preventDefault();
    if (isSubmitting) return; // no duplicate submissions
    const e = validate();
    setErrors(e);
    setDuplicate("");
    if (Object.values(e).some(Boolean)) return;

    if (isEmailSignup) {
      setIsSubmitting(true);
      try {
        const { data } = await post("auth/email-signup/start", {
          email: email.trim(), full_name: name.replace(/\s+/g, " ").trim(), user_type: userType, company_name: isBuilder ? companyName.trim() : "",
          city: city.trim(), password, mobile_number: mobile.trim(), country_code: countryCode, channel: "email",
          registration_method: "email", verification_channel: "email", previous_challenge_id: lastChallenge.current,
          legal_acceptance: legal.payload(agreed),
        });
        lastChallenge.current = data.challenge_id;
        setEmailOtp({ challengeId: data.challenge_id, otpLength: data.otp_length, expiresIn: data.expires_in, resendAfter: data.resend_after });
        toast.success("OTP sent to your email address.");
      } catch (err) {
        const x = explain(err);
        if (isLegalRefusal(x.code)) { setAgreed(false); legal.reload(); setErrors({ ...e, agreed: x.message }); }
        else if (DUPLICATE_CODES.includes(x.code)) showDuplicate(x.code, x.message);
        else if (x.code === "invalid_email") setErrors({ ...e, email: x.message });
        else if (x.code === "weak_password") setErrors({ ...e, password: x.message });
        else if (x.code === "invalid_mobile" || x.code === "mobile_required") setErrors({ ...e, mobile: x.message });
        else if (x.code === "company_required") setErrors({ ...e, companyName: x.message });
        else toast.error(x.message);
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    setIsSubmitting(true);
    try {
      // server-side password policy (Django validators) is checked BEFORE an OTP is sent
      try {
        if (usePassword) await post("auth/password-validate", { password, email: email.trim(), full_name: name.trim() });
      } catch (pwErr) {
        const d = pwErr.response && pwErr.response.data;
        if (d && d.code === "weak_password") {
          setErrors({ ...e, password: d.message });
          setIsSubmitting(false);
          return;
        }
        // any other failure here is not fatal: registration continues and the server re-checks when the password is saved
      }
      const response = await axios.post(`${process.env.REACT_APP_API_URL}/cust_api/generate-otp`, {
        mobile_number: mobile,
        country_code: countryCode,
        email: email.trim(),
        city: city.trim(),
        legal_acceptance: legal.payload(agreed),
      });
      const data = response.data;
      if (data.status === 1) {
        toast.success("OTP sent successfully!");
        setOtpRules({ otpLength: data.otp_length, resendAfter: data.resend_after });
        setShowOtpModal(true);
      } else {
        toast.error(data.message || "Something went wrong.");
      }
    } catch (error) {
      const msg = error.response && error.response.data && error.response.data.message;
      const fieldErrs = (error.response && error.response.data && error.response.data.errors) || {};
      if (isLegalRefusal(error.response?.data?.code)) {
        setAgreed(false);
        legal.reload();
        setErrors({ ...e, agreed: msg });
      } else if (DUPLICATE_CODES.includes(error.response?.data?.code)) {
        showDuplicate(error.response.data.code, msg);
      } else if (fieldErrs.email) {
        setErrors({ ...e, email: [].concat(fieldErrs.email)[0] });
      } else if (msg && /email/i.test(msg)) {
        setErrors({ ...e, email: msg });
      } else if (msg) {
        toast.error(msg);
      } else {
        toast.error("Error generating OTP. Please try again.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  if (emailOtp) {
    return (
      <EmailSignupOtp
        email={email.trim().toLowerCase()}
        challengeId={emailOtp.challengeId}
        otpLength={emailOtp.otpLength}
        expiresIn={emailOtp.expiresIn}
        resendAfter={emailOtp.resendAfter}
        onEditEmail={() => setEmailOtp(null)} // back to the form: edit the address, then Create Account sends a fresh code
        onDuplicate={showDuplicate}
        onClose={onClose}
      />
    );
  }
  if (showOtpModal) {
    return (
      <OtpVerification
        {...otpRules}
        mobileNumber={mobile}
        countryCode={countryCode}
        fullName={name.replace(/\s+/g, " ").trim()}
        companyName={isBuilder ? companyName.trim() : ""}
        userType={userType}
        email={email.trim()}
        city={city.trim()}
        password={usePassword ? password : ""}
        legalAcceptance={legal.payload(agreed)}
        onClose={onClose}
        onSwitchToSignUp={() => setShowOtpModal(false)}
        onDuplicate={showDuplicate}
      />
    );
  }
  if (showLoginModal) return <Login1 onClose={onClose} isOpen={true} defaultMobile={mobile} defaultEmail={email.trim()} defaultView={loginView} />;
  const openLogin = (view = "") => { setLoginView(view); setShowLoginModal(true); };

  const roles = [
    { value: ROLE_OWNER, name: "Buyer / Tenant / Owner", desc: "Find, rent, buy or list properties", Icon: FiHome },
    { value: ROLE_BUILDER, name: "Builder / Developer", desc: "List and manage real estate projects", Icon: HiOutlineOfficeBuilding },
  ];

  return (
    <AuthModal
      wide
      titleId="au-signup-title"
      icon={isBuilder ? <HiOutlineOfficeBuilding /> : <FiUserPlus />}
      title={isBuilder ? "Create Your Builder Account" : "Create Your Account"}
      subtitle={isBuilder ? "List your projects and connect with genuine buyers" : "Find, buy, rent and manage properties with ApnaGhar"}
      onClose={onClose}
      onBack={() => setShowLoginModal(true)}
    >
      <form onSubmit={handleSignUp} noValidate>
        {emailSignupAvailable && (
          <div className="au-tabs" role="tablist" aria-label="Sign up method">
            {[["mobile", "Mobile Sign Up"], ["email", "Email Sign Up"]].map(([id, label]) => (
              <button key={id} type="button" role="tab" aria-selected={signupMethod === id} className="au-tab" onClick={() => { setSignupMethod(id); setErrors((p) => ({ ...p, mobile: "", email: "" })); }}>
                <span>{label}</span>
              </button>
            ))}
          </div>
        )}
        <fieldset style={{ border: 0, padding: 0, margin: 0 }}>
          <legend className="au-label">
            I am<span className="au-req" aria-hidden="true">*</span>
          </legend>
          <div className="au-roles">
            {roles.map(({ value, name: rn, desc, Icon }) => {
              const on = userType === value;
              return (
                <label key={value} className={`au-role ${on ? "is-on" : ""}`}>
                  <input
                    type="radio"
                    name="userType"
                    value={value}
                    className="au-sr"
                    checked={on}
                    onChange={() => { setUserType(value); if (value === ROLE_OWNER) clearErr("companyName"); }}
                  />
                  <span className="au-role-ico"><Icon /></span>
                  <span className="au-role-text">
                    <span className="au-role-name">{rn}</span>
                    <span className="au-role-desc">{desc}</span>
                  </span>
                  <span className="au-role-check" aria-hidden="true"><FiCheck /></span>
                </label>
              );
            })}
          </div>
        </fieldset>

        <Field id="au-su-name" label="Full Name" required error={errors.name} icon={<FiUser />}>
          <input
            id="au-su-name" name="name" type="text" autoComplete="name" placeholder="Enter your full name" value={name}
            aria-required="true" aria-invalid={!!errors.name} aria-describedby={errors.name ? "au-su-name-err" : undefined}
            onChange={(e) => { setName(e.target.value.replace(NAME_STRIP, "")); clearErr("name"); }}
            className={`au-input ${errors.name ? "is-error" : ""}`}
          />
        </Field>

        {isBuilder && (
          <Field id="au-su-company" label="Company Name" required error={errors.companyName} icon={<HiOutlineOfficeBuilding />}>
            <input
              id="au-su-company" name="company" type="text" autoComplete="organization" placeholder="Enter your company name" value={companyName}
              aria-required="true" aria-invalid={!!errors.companyName} aria-describedby={errors.companyName ? "au-su-company-err" : undefined}
              onChange={(e) => { setCompanyName(e.target.value); clearErr("companyName"); }}
              className={`au-input ${errors.companyName ? "is-error" : ""}`}
            />
          </Field>
        )}

        <div className="au-grid2">
          <Field id="au-su-email" label="Email Address" required error={errors.email} icon={<FiMail />}>
            <input
              id="au-su-email" name="email" type="email" inputMode="email" autoComplete="email" placeholder="name@example.com" value={email}
              aria-required="true" aria-invalid={!!errors.email} aria-describedby={errors.email ? "au-su-email-err" : undefined}
              onChange={(e) => { setEmail(e.target.value); clearErr("email"); }}
              className={`au-input ${errors.email ? "is-error" : ""}`}
            />
          </Field>
          <Field id="au-su-city" label="City" required error={errors.city} icon={<FiMapPin />}>
            <input
              id="au-su-city" name="city" type="text" autoComplete="address-level2" placeholder="Search your city" value={city}
              list="au-city-list"
              aria-required="true" aria-invalid={!!errors.city} aria-describedby={errors.city ? "au-su-city-err" : undefined}
              onChange={(e) => { setCity(e.target.value); clearErr("city"); }}
              className={`au-input ${errors.city ? "is-error" : ""}`}
              readOnly={!!sessionStorage.getItem("cityName")}
            />
            <datalist id="au-city-list">
              {citySuggestions.map((c) => <option key={c} value={c} />)}
            </datalist>
          </Field>
        </div>

        <div className="au-phone">
          <div className="au-field" style={{ marginBottom: 0 }}>
            <label className="au-label" htmlFor="au-su-cc">Country Code</label>
            <div className="au-inputwrap">
              <span className="au-ico"><FiGlobe /></span>
              <select id="au-su-cc" name="country_code" className="au-input au-select" value={countryCode} autoComplete="tel-country-code" onChange={(e) => setCountryCode(e.target.value)}>
                {COUNTRY_CODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </div>
          </div>
          <div className="au-field" style={{ marginBottom: 0 }}>
            <label className="au-label" htmlFor="au-su-mobile">Mobile Number<span className="au-req" aria-hidden="true">*</span></label>
            <div className="au-inputwrap">
              <span className="au-ico"><FiPhone /></span>
              <input
                id="au-su-mobile" name="mobile" type="tel" inputMode="numeric" autoComplete="tel-national" maxLength={10} placeholder="Mobile number" value={mobile}
                aria-required="true" aria-invalid={!!errors.mobile} aria-describedby={errors.mobile ? "au-su-mobile-err" : undefined}
                onChange={(e) => { const v = e.target.value; if (/^\d{0,10}$/.test(v)) { setMobile(v); clearErr("mobile"); } }}
                className={`au-input ${errors.mobile ? "is-error" : ""}`}
              />
            </div>
          </div>
        </div>
        <FieldError id="au-su-mobile-err">{errors.mobile}</FieldError>

        {usePassword && (<>
        <PasswordInput
          id="au-su-pw" label="Create Password" value={password} autoComplete="new-password" placeholder="Create a password"
          onChange={(v) => { setPassword(v); clearErr("password"); }} error={errors.password}
        />
        <PasswordStrength value={password} />
        <PasswordInput
          id="au-su-pw2" label="Confirm Password" value={confirmPassword} autoComplete="new-password" placeholder="Re-enter your password"
          onChange={(v) => { setConfirmPassword(v); clearErr("confirmPassword"); }} error={errors.confirmPassword}
        />
        </>)}

        <label className={`au-consent ${errors.agreed ? "is-error" : ""}`} style={{ marginTop: 16 }}>
          <input
            type="checkbox" checked={agreed} aria-required="true" aria-invalid={!!errors.agreed}
            onChange={() => { setAgreed(!agreed); clearErr("agreed"); }}
          />
          <ConsentText required={legal.required} />
        </label>
        <FieldError id="au-su-agree-err">{errors.agreed}</FieldError>
        {isBuilder && <LegalLinks types={["builder_policy", "listing_guidelines"]} />}

        <button type="submit" className="au-btn au-sticky" disabled={isSubmitting}>
          {isSubmitting
            ? (<><span className="au-spin" aria-hidden="true" />{isEmailSignup ? "Sending code..." : "Sending OTP..."}</>)
            : isBuilder ? "Create Builder Account" : "Create Account"}
        </button>
        {duplicate && (
          <DuplicateAccount
            message={duplicate}
            onLogin={() => openLogin()}
            onForgot={authCfg.forgot_password_enabled !== false ? () => openLogin("forgot") : null}
          />
        )}

        <p className="au-foot">
          Already have an account?{" "}
          <button type="button" className="au-link" onClick={() => setShowLoginModal(true)}>Login</button>
        </p>
      </form>
    </AuthModal>
  );
};

export default SignUp1;
