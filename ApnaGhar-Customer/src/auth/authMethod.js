// The authentication method ("email" | "mobile") the user chose is ONE shared value for the whole login / sign-up / verification flow.
// It used to live in each modal's own state, so any modal opened from somewhere else (navbar, other pages) fell back to "mobile" and the
// OTP went to SMS. It is now kept here (and in sessionStorage, so it survives modals closing / page changes) and is never reset to mobile
// by merely opening another modal.
import { useEffect, useState } from "react";

const KEY = "apnaghar_auth_method";
const listeners = new Set();

export const getAuthMethod = () => {
  try {
    return sessionStorage.getItem(KEY) === "email" ? "email" : "mobile";
  } catch (e) {
    return "mobile";
  }
};

export const setAuthMethod = (method) => {
  const m = method === "email" ? "email" : "mobile";
  try { sessionStorage.setItem(KEY, m); } catch (e) { /* storage unavailable: in-memory listeners still sync the open modals */ }
  listeners.forEach((fn) => fn(m));
};

export const useAuthMethod = () => {
  const [method, setMethod] = useState(getAuthMethod);
  useEffect(() => {
    listeners.add(setMethod);
    setMethod(getAuthMethod());
    return () => listeners.delete(setMethod);
  }, []);
  return [method, setAuthMethod];
};
