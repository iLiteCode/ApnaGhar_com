// Shared building blocks for the Login / Sign Up / OTP modals: accessible modal shell (focus trap, Escape,
// scroll lock, focus restore), labelled field, error line, ApnaGhar logo mark.
import React, { useEffect, useRef } from "react";
import { FiX, FiArrowLeft, FiAlertCircle } from "react-icons/fi";
import "./auth.css";

// one shared scroll lock so stacked/switching modals never leave the page scrollable or stuck
let lockCount = 0;
let prevOverflow = "";
const lockScroll = () => {
  if (lockCount === 0) {
    prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
  }
  lockCount += 1;
};
const unlockScroll = () => {
  lockCount = Math.max(0, lockCount - 1);
  if (lockCount === 0) document.body.style.overflow = prevOverflow === "hidden" ? "auto" : prevOverflow || "auto";
};

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]):not([type="hidden"]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export const LogoMark = () => (
  <svg viewBox="0 0 48 48" width="30" height="30" aria-hidden="true">
    <path d="M24 5 3 23h6v18a2 2 0 0 0 2 2h26a2 2 0 0 0 2-2V23h6L24 5Z" fill="currentColor" />
    <rect x="15" y="27" width="6.5" height="6.5" rx="1.4" fill="#fff" />
    <rect x="26.5" y="27" width="6.5" height="6.5" rx="1.4" fill="#fff" />
    <rect x="15" y="36" width="6.5" height="6.5" rx="1.4" fill="#fff" />
    <rect x="26.5" y="36" width="6.5" height="6.5" rx="1.4" fill="#fff" />
  </svg>
);

export const AuthModal = ({ titleId, icon, title, subtitle, onClose, onBack, wide, children }) => {
  const ref = useRef(null);

  useEffect(() => {
    const previouslyFocused = document.activeElement;
    lockScroll();
    const node = ref.current;
    // focus the first form control (or the dialog itself)
    const first = node && node.querySelector(".au-body input:not([type=radio]):not([type=checkbox]), .au-body select, .au-body input");
    window.setTimeout(() => (first || node) && (first || node).focus(), 30);

    const onKey = (e) => {
      if (e.key === "Escape") {
        e.stopPropagation();
        onClose && onClose();
        return;
      }
      if (e.key !== "Tab" || !node) return;
      const items = Array.from(node.querySelectorAll(FOCUSABLE)).filter((el) => el.offsetParent !== null || el === document.activeElement);
      if (!items.length) return;
      const a = items[0];
      const z = items[items.length - 1];
      if (e.shiftKey && (document.activeElement === a || document.activeElement === node)) { e.preventDefault(); z.focus(); }
      else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
    };
    document.addEventListener("keydown", onKey, true);
    return () => {
      document.removeEventListener("keydown", onKey, true);
      unlockScroll();
      if (previouslyFocused && previouslyFocused.focus && document.contains(previouslyFocused)) previouslyFocused.focus();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="au-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose && onClose()}>
      <div className={`au-modal ${wide ? "is-wide" : ""}`} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} ref={ref}>
        <div className="au-head">
          <div className="au-head-bar">
            {onBack ? (
              <button type="button" className="au-iconbtn" onClick={onBack} aria-label="Back" title="Back"><FiArrowLeft /></button>
            ) : <span />}
            {onClose ? (
              <button type="button" className="au-iconbtn" onClick={onClose} aria-label="Close" title="Close"><FiX /></button>
            ) : <span />}
          </div>
          <span className="au-badge">{icon}</span>
          <h2 className="au-title" id={titleId}>{title}</h2>
          {subtitle && <p className="au-sub">{subtitle}</p>}
        </div>
        <div className="au-body">{children}</div>
      </div>
    </div>
  );
};

export const FieldError = ({ id, children }) =>
  children ? (
    <p className="au-err" id={id} role="alert">
      <FiAlertCircle size={14} />
      <span>{children}</span>
    </p>
  ) : null;

export const Field = ({ id, label, required, error, icon, children }) => (
  <div className="au-field">
    <label className="au-label" htmlFor={id}>
      {label}
      {required && <span className="au-req" aria-hidden="true">*</span>}
    </label>
    <div className="au-inputwrap">
      {icon && <span className="au-ico">{icon}</span>}
      {children}
    </div>
    <FieldError id={`${id}-err`}>{error}</FieldError>
  </div>
);

export const COUNTRY_CODES = [
  ["+91", "IN +91"], ["+1", "US +1"], ["+44", "UK +44"], ["+61", "AU +61"], ["+81", "JP +81"],
  ["+49", "DE +49"], ["+971", "AE +971"], ["+7", "RU +7"], ["+27", "ZA +27"],
];
