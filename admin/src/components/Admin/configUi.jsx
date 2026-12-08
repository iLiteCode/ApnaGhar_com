// Small UI pieces shared by the Razorpay and Mobile OTP settings pages.
import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";

export const inputCls =
  "w-full px-3 py-2 text-sm border border-gray-300 rounded-md bg-white focus:outline-none focus:ring-2 focus:ring-blue-400 disabled:bg-gray-100 disabled:text-gray-500";
export const btn = (tone = "blue", extra = "") =>
  `px-4 py-2 text-sm font-semibold text-white rounded-md shadow-sm transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-wait ${
    {
      blue: "bg-blue-600 hover:bg-blue-700",
      green: "bg-green-600 hover:bg-green-700",
      red: "bg-red-600 hover:bg-red-700",
      gray: "bg-gray-600 hover:bg-gray-700",
      amber: "bg-amber-600 hover:bg-amber-700",
    }[tone]
  } ${extra}`;

const TABS = [
  { to: "/admin-settings/general-setting", label: "General Settings" },
  { to: "/admin-settings/razorpay-setting", label: "Razorpay Settings" },
  { to: "/admin-settings/otp-setting", label: "Mobile OTP Settings" },
  { to: "/admin-settings/ai-api-key-setting", label: "AI API Key Settings" },
  { to: "/admin-settings/google-places-settings", label: "Google Places" },
  { to: "/admin-settings/email-setting", label: "Email & Authentication" },
];

// Settings: General Settings | Razorpay Settings | Mobile OTP Settings
export const SettingsTabs = () => {
  const { pathname } = useLocation();
  return (
    <div className="flex flex-wrap gap-2 mb-4 border-b border-gray-200" role="tablist" aria-label="Settings">
      {TABS.map((t) => {
        const active = pathname === t.to;
        return (
          <Link
            key={t.to}
            to={t.to}
            role="tab"
            aria-selected={active}
            className={`px-4 py-2 text-sm font-semibold rounded-t-md no-underline transition-colors ${
              active ? "bg-blue-600 text-white" : "text-gray-700 bg-gray-100 hover:bg-gray-200"
            }`}
          >
            {t.label}
          </Link>
        );
      })}
    </div>
  );
};

export const Banner = ({ kind = "info", children, onClose }) => {
  const tone = {
    success: "bg-green-50 border-green-300 text-green-800",
    error: "bg-red-50 border-red-300 text-red-800",
    warn: "bg-amber-50 border-amber-300 text-amber-800",
    info: "bg-blue-50 border-blue-300 text-blue-800",
  }[kind];
  return (
    <div className={`flex items-start justify-between gap-3 px-4 py-3 mb-3 text-sm border rounded-md ${tone}`} role={kind === "error" ? "alert" : "status"}>
      <div>{children}</div>
      {onClose && (
        <button type="button" onClick={onClose} className="font-bold leading-none" aria-label="Dismiss">
          ×
        </button>
      )}
    </div>
  );
};

export const Field = ({ label, help, children, className = "" }) => (
  <div className={className}>
    <label className="block mb-1 text-sm font-semibold text-gray-700">{label}</label>
    {children}
    {help && <p className="mt-1 mb-0 text-xs text-gray-500">{help}</p>}
  </div>
);

// Secret input: hidden by default, Show/Hide applies only to what the admin types now. A saved secret is never shown;
// only its masked tail comes from the server.
export const SecretField = ({ label, value, onChange, savedMask, help, disabled, placeholder }) => {
  const [show, setShow] = useState(false);
  return (
    <Field label={label} help={help}>
      <div className="flex gap-2">
        <input
          type={show ? "text" : "password"}
          className={inputCls}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          disabled={disabled}
          autoComplete="new-password"
          placeholder={savedMask ? `${savedMask}  (saved — leave empty to keep)` : placeholder || "Enter value"}
          spellCheck={false}
        />
        <button type="button" onClick={() => setShow((s) => !s)} className="px-3 text-sm text-gray-700 bg-gray-100 border border-gray-300 rounded-md hover:bg-gray-200" disabled={disabled}>
          {show ? "Hide" : "Show"}
        </button>
      </div>
    </Field>
  );
};

export const StatusBadge = ({ tone, children }) => (
  <span
    className={`inline-block px-3 py-1 text-xs font-bold rounded-full ${
      { green: "bg-green-100 text-green-800", red: "bg-red-100 text-red-800", amber: "bg-amber-100 text-amber-800", gray: "bg-gray-200 text-gray-700", blue: "bg-blue-100 text-blue-800" }[tone]
    }`}
  >
    {children}
  </span>
);

export const ConfirmModal = ({ title, children, confirmLabel = "Confirm", tone = "blue", requireCheck, onConfirm, onCancel, busy }) => {
  const [checked, setChecked] = useState(false);
  return (
    <div className="fixed inset-0 z-[1100] flex items-center justify-center px-4 bg-black bg-opacity-50" onMouseDown={(e) => e.target === e.currentTarget && !busy && onCancel()}>
      <div className="w-full max-w-md p-6 bg-white rounded-lg shadow-2xl" role="dialog" aria-modal="true" aria-label={title}>
        <h3 className="mt-0 mb-3 text-lg font-bold text-gray-800">{title}</h3>
        <div className="mb-4 text-sm text-gray-600">{children}</div>
        {requireCheck && (
          <label className="flex items-start gap-2 mb-4 text-sm text-gray-700">
            <input type="checkbox" checked={checked} onChange={(e) => setChecked(e.target.checked)} className="mt-1" />
            <span>{requireCheck}</span>
          </label>
        )}
        <div className="flex justify-end gap-2">
          <button type="button" className={btn("gray")} onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button type="button" className={btn(tone)} onClick={onConfirm} disabled={busy || (requireCheck && !checked)}>
            {busy ? "Please wait…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};

export const Spinner = ({ text = "Loading…" }) => <div className="py-10 text-sm text-center text-gray-500">{text}</div>;
