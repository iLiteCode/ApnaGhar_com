import React, { useState } from "react";
import { FiPhone, FiGlobe, FiUser } from "react-icons/fi";
import { AuthModal, Field, FieldError, COUNTRY_CODES } from "./AuthUI";
import { post, explain } from "./AuthForm";

// Shown after a successful Email + Password login when the account has no mobile contact number yet.
// The number is saved as contact information only (no SMS, not verified, never used as a login identity).
const CompleteProfile = ({ user, onDone, onClose }) => {
  const [countryCode, setCountryCode] = useState(user?.country_code || "+91");
  const [mobile, setMobile] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const validate = () => {
    const m = mobile.trim();
    if (!m) return "Mobile number is required";
    if (m.length < 10) return "Enter a valid 10-digit mobile number";
    if (countryCode === "+91" && !/^[6-9]\d{9}$/.test(m)) return "Enter a valid Indian mobile number (starts with 6-9)";
    return "";
  };

  const submit = async (ev) => {
    if (ev && ev.preventDefault) ev.preventDefault();
    if (busy) return;
    const msg = validate();
    setError(msg);
    if (msg) return;
    setBusy(true);
    try {
      const { data } = await post("auth/contact-mobile", { user_id: user._id, country_code: countryCode, mobile_number: mobile.trim() });
      onDone(data.user || user);
    } catch (err) {
      setError(explain(err).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <AuthModal titleId="au-profile-title" icon={<FiUser />} title="Complete Your Profile" subtitle="Please add your mobile number to complete your ApnaGhar account." onClose={onClose}>
      <form onSubmit={submit} noValidate>
        <div className="au-phone">
          <div className="au-field" style={{ marginBottom: 0 }}>
            <label className="au-label" htmlFor="au-cp-cc">Country Code</label>
            <div className="au-inputwrap">
              <span className="au-ico"><FiGlobe /></span>
              <select id="au-cp-cc" className="au-input au-select" value={countryCode} onChange={(e) => setCountryCode(e.target.value)}>
                {COUNTRY_CODES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </div>
          </div>
          <Field id="au-cp-mobile" label="Mobile Number" required error="" icon={<FiPhone />}>
            <input
              id="au-cp-mobile" name="mobile" type="tel" inputMode="numeric" autoComplete="tel-national" maxLength={10} placeholder="Mobile number" value={mobile} autoFocus
              aria-required="true" aria-invalid={!!error} aria-describedby={error ? "au-cp-err" : undefined}
              onChange={(e) => { const v = e.target.value; if (/^\d{0,10}$/.test(v)) { setMobile(v); setError(""); } }}
              className={`au-input ${error ? "is-error" : ""}`}
            />
          </Field>
        </div>
        <FieldError id="au-cp-err">{error}</FieldError>
        <button type="submit" className="au-btn" disabled={busy}>
          {busy ? (<><span className="au-spin" aria-hidden="true" />Saving...</>) : "Save & Continue"}
        </button>
      </form>
    </AuthModal>
  );
};

export default CompleteProfile;
