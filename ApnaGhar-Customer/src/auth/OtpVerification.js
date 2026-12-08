import React, { useState, useEffect, useRef } from "react";
import { FiShield } from "react-icons/fi";
import { AuthModal } from "./AuthUI";
import { maskMobile } from "./AuthForm";
import axios from "axios";
import { toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { useHistory } from "react-router-dom";

const OtpVerification = ({
  mobileNumber,
  countryCode,
  fullName,
  companyName,
  userType,
  email,
  city,
  password,
  legalAcceptance,
  onClose,
  onSwitchToSignUp,
  onDuplicate,
  otpLength = 4,
  resendAfter = 30,
}) => {
  const [otp, setOtp] = useState(() => Array(otpLength).fill(""));
  const [timer, setTimer] = useState(resendAfter);
  const [isError, setIsError] = useState(false);
  const [errorText, setErrorText] = useState("");
  const verifiedCode = useRef(""); // a code works once: after it is accepted, a retry of the later steps must not verify it again
  const inputRefs = useRef([]);
  const history = useHistory();
  // Inside your component
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (timer > 0) {
      const interval = setInterval(() => setTimer((prev) => prev - 1), 1000);
      return () => clearInterval(interval);
    }
  }, [timer]);

  const handleChange = (index, value) => {
    if (/^\d?$/.test(value)) {
      const newOtp = [...otp];
      newOtp[index] = value;
      setOtp(newOtp);

      if (value && index < otp.length - 1) {
        inputRefs.current[index + 1]?.focus();
      }
    }
  };

  const handleResendOtp = async () => {
    setTimer(resendAfter);
    setOtp(Array(otp.length).fill(""));
    setIsError(false);

    try {
      const response = await fetch(
        `${process.env.REACT_APP_API_URL}/cust_api/generate-otp`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            mobile_number: mobileNumber,
            country_code: countryCode,
          }),
        },
      );

      const data = await response.json();

      if (response.ok && data.status === 1) {
        if (data.otp_length) setOtp(Array(data.otp_length).fill(""));
        if (data.resend_after) setTimer(data.resend_after);
        toast.success("New OTP sent successfully!");
      } else {
        toast.error(data.message || "Failed to resend OTP.");
      }
    } catch (err) {
      toast.error("Something went wrong while resending OTP.");
    }
  };

  const handleVerify = async () => {
    setIsSubmitting(true);
    let stage = "verify";
    try {
      /* ---------- 1 Verify OTP ---------- */

      const enteredOtp = otp.join("").trim();
      if (enteredOtp.length !== otp.length) {
        toast.error(`Please enter the ${otp.length}-digit OTP.`);
        return;
      }

      if (verifiedCode.current !== enteredOtp) {
        const { data: verifyData } = await axios.post(
          `${process.env.REACT_APP_API_URL}/cust_api/verify-otp`,
          {
            country_code: countryCode,
            mobile_number: mobileNumber,
            otp: enteredOtp,
          },
        );

        if (verifyData?.status !== 1) {
          setIsError(true);
          setErrorText(verifyData?.message || "");
          toast.error(verifyData?.message || "OTP verification failed.");
          return;
        }
        verifiedCode.current = enteredOtp;
      }

      stage = "register";
      setIsError(false);
      /* ---------- 2 Register user ---------- */
      const { data: registerData } = await axios.post(
        `${process.env.REACT_APP_API_URL}/cust_api/register_user`,
        {
          full_name: fullName,
          country_code: countryCode,
          mobile_number: mobileNumber,
          user_type: userType,
          email: email,
          city: city,
          legal_acceptance: legalAcceptance,
          // company name is only sent for Builder / Developer accounts
          ...(userType === "Builder/Developer" && companyName ? { company_name: companyName } : {}),
        },
      );

      if (registerData?.status !== 1) {
        toast.error(registerData?.message || "Registration failed.");
        return;
      }

      const user = registerData.data;

      /* ---------- 2b Save the password chosen at sign-up (proved with the same, still-valid mobile OTP) ---------- */
      if (password) {
        try {
          await axios.post(`${process.env.REACT_APP_API_URL}/cust_api/auth/password-set`, {
            country_code: countryCode,
            mobile_number: mobileNumber,
            otp: enteredOtp,
            password,
            registration: true,
            language: (() => { try { return localStorage.getItem("apnaghar_lang") || "en"; } catch (e) { return "en"; } })(),
          });
        } catch (pwErr) {
          const m = pwErr.response && pwErr.response.data && pwErr.response.data.message;
          toast.warning(`Your account was created, but the password could not be saved${m ? `: ${m}` : ""}. You can set it later from Login.`);
        }
      }

      // Safely get userId depending on response shape
      const userId = user?._id || user?.user?._id;
      console.log("User ID: ", userId);

      // Store basic user info
      sessionStorage.setItem("accessToken", user?._id ?? "");
      sessionStorage.setItem("User_Type", user?.user_type ?? "");
      sessionStorage.setItem("Country_code", user?.country_code ?? "");
      sessionStorage.setItem("Mobile_Number", user?.mobile_number ?? "");
      sessionStorage.setItem("user_name", user?.full_name ?? "");
      sessionStorage.setItem("user_email", user?.email ?? email ?? "");
      sessionStorage.setItem("city", user?.city ?? city ?? "");

      /* ---------- 3 Fetch Global Settings ---------- */
      let freeViewCount = "0";
      let freePostCount = "0";

      try {
        const { data: settingsData } = await axios.get(
          `${process.env.REACT_APP_API_URL}/cust_api/get_setting`,
        );

        if (
          settingsData?.status === 1 &&
          Array.isArray(settingsData.data) &&
          settingsData.data.length
        ) {
          const setting = settingsData.data[0];
          freeViewCount = setting?.free_view_count ?? "0";
          freePostCount = setting?.free_post_count ?? "0";
        } else {
          toast.warning("Invalid settings received.");
        }
      } catch (settingsErr) {
        console.error("Failed to fetch settings:", settingsErr);
        toast.warning("Could not fetch free-view / free-post limits.");
      }

      /* ---------- 4 Add Count ---------- */

      const formData = new FormData();
      formData.append("user_id", userId);
      formData.append("free_view_count", freeViewCount);
      formData.append("free_post_count", freePostCount);

      const { data: addCountData } = await axios.post(
        `${process.env.REACT_APP_API_URL}/cust_api/add_count`,
        formData,
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        },
      );

      /* ----------  Done ---------- */
      setTimeout(() => {
        window.location.reload();
      });

      toast.success("Registration successful!");

      // fetchHomeData();
    } catch (err) {
      console.error(err);
      if (stage === "verify" && err.response?.status === 400) { setIsError(true); setErrorText(err.response?.data?.message || "");setIsSubmitting(false); toast.error(err.response?.data?.message || "OTP verification failed."); return; }
      if (err.response?.status === 409 && onDuplicate) { onDuplicate(err.response.data.code, err.response.data.message); return; }
      onClose();
      toast.error(
        err.response?.data?.message ||
          "Something went wrong. Please try again.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const onKeyDown = (index, e) => {
    if (e.key === "Backspace" && !otp[index] && index > 0) inputRefs.current[index - 1]?.focus();
    if (e.key === "ArrowLeft" && index > 0) inputRefs.current[index - 1]?.focus();
    if (e.key === "ArrowRight" && index < otp.length - 1) inputRefs.current[index + 1]?.focus();
  };
  const onPaste = (e) => {
    const digits = (e.clipboardData.getData("text") || "").replace(/\D/g, "").slice(0, otp.length);
    if (!digits) return;
    e.preventDefault();
    const next = Array(otp.length).fill("");
    digits.split("").forEach((d, i) => { next[i] = d; });
    setOtp(next);
    inputRefs.current[Math.min(digits.length, otp.length - 1)]?.focus();
  };

  return (
    <>
      
      <AuthModal
        titleId="au-otp-title"
        icon={<FiShield />}
        title="Verify Your Account"
        subtitle="Enter the OTP sent to your mobile number"
        onClose={onClose}
        onBack={onSwitchToSignUp}
      >
        <p className="au-note">
          We have sent OTP to your mobile number <strong>{maskMobile(countryCode, mobileNumber)}</strong>{" "}
          <button type="button" className="au-link" onClick={onSwitchToSignUp}>Edit Mobile No.</button>
        </p>

        <div className="au-otp" role="group" aria-label="Enter OTP">
          {otp.map((digit, index) => (
            <input
              key={index}
              ref={(el) => (inputRefs.current[index] = el)}
              type="text"
              inputMode="numeric"
              autoComplete={index === 0 ? "one-time-code" : "off"}
              aria-label={`OTP digit ${index + 1}`}
              value={digit}
              maxLength={1}
              onChange={(e) => handleChange(index, e.target.value)}
              onKeyDown={(e) => onKeyDown(index, e)}
              onPaste={onPaste}
              className={isError ? "is-error" : ""}
            />
          ))}
        </div>

        {isError && <p className="au-err" role="alert" style={{ justifyContent: "center" }}>{errorText && errorText !== "Invalid OTP" ? errorText : "Oops! Seems Like You've Entered a Wrong OTP."}</p>}

        <div className="au-otp-meta">
          <button type="button" onClick={handleResendOtp} className="au-link" disabled={timer > 0}>Resend OTP</button>
          <span aria-live="polite">{timer} Sec</span>
        </div>

        <button type="button" onClick={handleVerify} className="au-btn" disabled={isSubmitting}>
          {isSubmitting ? (<><span className="au-spin" aria-hidden="true" />Verifying...</>) : "Verify"}
        </button>
      </AuthModal>
    </>
  );
};

export default OtpVerification;
