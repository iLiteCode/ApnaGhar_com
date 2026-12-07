import React, { useState, useEffect, useRef } from "react";
import { FiShield } from "react-icons/fi";
import { AuthModal } from "./AuthUI";
import { maskMobile } from "./AuthForm";
import axios from "axios";
import { useHistory } from "react-router-dom";
import { toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import Login1 from "./Login1";

const OtpVerification_Login = ({
  mobileNumber,
  countryCode,
  onClose,
  onSwitchToLogIn,
  otpLength = 4,
  resendAfter = 30,
}) => {
  const [otp, setOtp] = useState(() => Array(otpLength).fill(""));
  const [timer, setTimer] = useState(resendAfter);
  const [isError, setIsError] = useState(false);
  const [errorText, setErrorText] = useState("");
  const inputRefs = useRef([]);
  const history = useHistory();
  const [showLoginModal, setShowLoginModal] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [showOverlay, setShowOverlay] = useState(false);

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
        `${process.env.REACT_APP_API_URL}/cust_api/generate-login-otp`,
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
    try {
      const enteredOtp = otp.join("");
      setIsError(false);

      const loginResponse = await axios.post(
        `${process.env.REACT_APP_API_URL}/cust_api/user_login`,
        {
          country_code: countryCode,
          mobile_number: mobileNumber,
          otp: enteredOtp,
        },
      );

      if (loginResponse.status === 200 && loginResponse.data.status === 1) {
        const user = loginResponse.data.user;

        sessionStorage.setItem("accessToken", user?._id || "N/A");
        sessionStorage.setItem("Country_code", user.country_code || "N/A");
        sessionStorage.setItem("Mobile_Number", user.mobile_number || "N/A");
        sessionStorage.setItem("user_type", user.user_type || "N/A");
        sessionStorage.setItem("user_name", user.full_name || "N/A");
        sessionStorage.setItem("user_email", user.email || "N/A");

        onClose();
        setShowOverlay(true);

        setTimeout(() => {
          window.location.reload();
        });

        toast.success("Login successful!");
      }
    } catch (error) {
      const errorMsg = error.response?.data?.message;
      setIsError(true);
      setErrorText(errorMsg || "");

      if (
        errorMsg === "Mobile number is not verified. Please verify OTP first."
      ) {
        onClose();
        toast.error("You need to verify OTP first. Verify now...");
        history.push("/signup1");
      } else {
        toast.error(errorMsg || "Something went wrong during login.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  useEffect(() => {
    document.body.style.overflow =
      showLoginModal || onSwitchToLogIn ? "hidden" : "auto";
    return () => {
      document.body.style.overflow = "auto";
    };
  }, [showLoginModal, onSwitchToLogIn]);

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
      {showOverlay && (
        <div className="au-loading" role="status" aria-label="Loading"><span className="au-spin" /></div>
      )}

      {showLoginModal && (
        <Login1 isOpen={showLoginModal} onClose={() => setShowLoginModal(false)} />
      )}
      <AuthModal
        titleId="au-otp-title"
        icon={<FiShield />}
        title="Verify Your Account"
        subtitle="Enter the OTP sent to your mobile number"
        onClose={onClose}
        onBack={onSwitchToLogIn}
      >
        <p className="au-note">
          We have sent OTP to your mobile number <strong>{maskMobile(countryCode, mobileNumber)}</strong>{" "}
          <button type="button" className="au-link" onClick={onSwitchToLogIn}>Edit Mobile No.</button>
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

export default OtpVerification_Login;
