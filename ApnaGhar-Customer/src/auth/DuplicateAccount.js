import React, { useEffect, useRef } from "react";
import { Notice } from "./AuthForm";

export const DUPLICATE_CODES = ["account_exists", "mobile_exists", "email_exists"];

// Shown when sign up is refused because the number or e-mail already has an account. The message comes from the server, which only
// names the field once the customer has proven ownership of something.
const DuplicateAccount = ({ message, onLogin, onForgot }) => {
  const box = useRef(null);
  // the form scrolls inside the popup: bring the notice and its buttons into view
  useEffect(() => { box.current?.scrollIntoView({ block: "end", behavior: "smooth" }); }, [message]);
  return (
  <div ref={box} style={{ marginTop: 12 }}>
    <Notice>{message}</Notice>
    <button type="button" className="au-btn" onClick={onLogin}>Login</button>
    {onForgot && (
      <p className="au-foot">
        <button type="button" className="au-link" onClick={onForgot}>Forgot Password?</button>
      </p>
    )}
  </div>
  );
};

export default DuplicateAccount;
