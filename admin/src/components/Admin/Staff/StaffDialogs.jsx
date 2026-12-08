import React, { useCallback, useState } from "react";
import { Copy, Eye, EyeOff } from "lucide-react";
import { makeApi, useLoad, when, Pill, Failed } from "../../shared/adminKit";
import { Btn, Check, ErrBox, Field, Modal, Note, Spinner, inputCls, useCall } from "../../VirtualTours/tourUi";
import PermissionEditor, { PermissionSummary, sensitiveOf } from "./PermissionEditor";

export const api = makeApi("admin_staff");
const CUSTOM = "Custom Department";
const USERNAME = /^[A-Za-z0-9_.-]{3,30}$/;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const MOBILE = /^((\+91)?[6-9]\d{9}|\+(?!91)\d{10,15})$/;
const strong = (p) => p.length >= 10 && /[A-Z]/.test(p) && /[a-z]/.test(p) && /\d/.test(p) && /[^A-Za-z0-9]/.test(p);
const PASSWORD_HELP = "At least 10 characters with upper and lower case, a number and a symbol.";
export const statusPill = (s) => <Pill tone={s === "active" ? "green" : "red"}>{s === "active" ? "Active" : "Blocked"}</Pill>;

const PasswordFields = ({ v, set, errors }) => {
  const [show, setShow] = useState(false);
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-3">
      <Field label="Password" required error={errors.password} help={PASSWORD_HELP}>
        <span className="flex gap-1">
          <input name="password" type={show ? "text" : "password"} autoComplete="new-password" className={inputCls} maxLength={128} value={v.password} onChange={(e) => set("password", e.target.value)} />
          <button type="button" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)} className="px-2 bg-white border rounded-lg border-[#E2E8F0] text-[#64748B]">{show ? <EyeOff size={16} /> : <Eye size={16} />}</button>
        </span>
      </Field>
      <Field label="Confirm password" required error={errors.confirm_password}>
        <input name="confirm_password" type={show ? "text" : "password"} autoComplete="new-password" className={inputCls} maxLength={128} value={v.confirm_password} onChange={(e) => set("confirm_password", e.target.value)} />
      </Field>
    </div>
  );
};

// A generated password is returned by the server once and is not stored anywhere the console can read again.
export const TemporaryPassword = ({ username, password, onClose }) => {
  const [copied, setCopied] = useState(false);
  const copy = () => navigator.clipboard?.writeText(password).then(() => setCopied(true)).catch(() => {});
  return (
    <Modal title="Temporary password" subtitle={username} onClose={onClose} footer={<Btn onClick={onClose}>I have saved it</Btn>}>
      <Note>This is shown only once. Give it to the staff member privately; they must change it at their first sign-in.</Note>
      <div className="flex items-center gap-2">
        <code data-testid="temporary-password" className="flex-1 px-3 py-2 text-base font-bold break-all rounded-lg bg-slate-100 text-[#201D4D]">{password}</code>
        <Btn tone="light" onClick={copy}><Copy size={14} />{copied ? "Copied" : "Copy"}</Btn>
      </div>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ create / edit
export const StaffForm = ({ staff, choices, onClose, onDone }) => {
  const editing = !!staff;
  const custom = editing && staff.department && !choices.includes(staff.department);
  const [v, setV] = useState(() => ({
    first_name: staff?.first_name || "", last_name: staff?.last_name || "", username: staff?.username || "", email: staff?.email || "", mobile: staff?.mobile || "",
    department: custom ? CUSTOM : staff?.department || "", custom_department: custom ? staff.department : "", designation: staff?.designation || "",
    password: "", confirm_password: "", generate_password: false, must_change_password: true, status: "active",
  }));
  const [permissions, setPermissions] = useState([]);
  const [local, setLocal] = useState({});
  const [confirming, setConfirming] = useState(null);
  const { busy, err, fieldErr, run } = useCall();
  const catalog = useLoad(() => (editing ? Promise.resolve({ catalog: [] }) : api("permissions")), "catalog");
  const errors = { ...fieldErr, ...local };
  const set = (k, value) => { setV((p) => ({ ...p, [k]: value })); setLocal((p) => ({ ...p, [k]: undefined })); };

  const validate = () => {
    const e = {};
    if (v.first_name.trim().length < 2) e.first_name = "First name is required.";
    if (!v.last_name.trim()) e.last_name = "Last name is required.";
    if (!editing && !USERNAME.test(v.username.trim())) e.username = "3-30 characters: letters, numbers, dot, dash or underscore.";
    if (!EMAIL.test(v.email.trim())) e.email = "Enter a valid e-mail address.";
    if (!MOBILE.test(v.mobile.replace(/[\s\-()]/g, ""))) e.mobile = "Enter a valid 10-digit mobile number (or +country code).";
    if (!v.department) e.department = "Choose a department.";
    if (v.department === CUSTOM && v.custom_department.trim().length < 2) e.custom_department = "Name the department.";
    if (v.designation.trim().length < 2) e.designation = "Designation is required.";
    if (!editing && !v.generate_password) {
      if (!strong(v.password)) e.password = PASSWORD_HELP;
      if (v.password !== v.confirm_password) e.confirm_password = "The passwords do not match.";
    }
    setLocal(e);
    return !Object.keys(e).length;
  };
  const send = () => run(
    () => (editing
      ? api("update", { id: staff.id, first_name: v.first_name, last_name: v.last_name, email: v.email, mobile: v.mobile, department: v.department, custom_department: v.custom_department, designation: v.designation })
      : api("create", { ...v, permissions })),
    onDone,
  );
  const submit = () => {
    if (!validate()) return;
    const risky = editing ? [] : sensitiveOf(catalog.data?.catalog || [], permissions);
    if (risky.length) setConfirming(risky); else send();
  };
  const input = (name, label, props = {}) => (
    <Field label={label} required error={errors[name]}><input name={name} className={inputCls} value={v[name]} onChange={(e) => set(name, e.target.value)} {...props} /></Field>
  );

  return (
    <Modal size="xl" title={editing ? "Edit Staff Admin" : "Add Staff Admin"} subtitle={editing ? `${staff.staff_id} · ${staff.username}` : "Role: Staff Admin. A department does not grant any permission."} onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn disabled={busy} onClick={submit}>{busy ? "Saving…" : editing ? "Save Changes" : "Create Staff Admin"}</Btn></>}>
      <form onSubmit={(e) => { e.preventDefault(); submit(); }} autoComplete="off" noValidate>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-3">
          {input("first_name", "First name", { maxLength: 150 })}
          {input("last_name", "Last name", { maxLength: 150 })}
          {editing ? <Field label="Username"><input className={inputCls} value={staff.username} disabled /></Field> : input("username", "Username", { maxLength: 30, autoComplete: "off" })}
          {input("email", "Email address", { type: "email", maxLength: 254 })}
          {input("mobile", "Mobile number", { inputMode: "tel", maxLength: 16 })}
          <Field label="Department" required error={errors.department}>
            <select name="department" className={inputCls} value={v.department} onChange={(e) => set("department", e.target.value)}>
              <option value="">Choose a department</option>{choices.map((c) => <option key={c}>{c}</option>)}
            </select>
          </Field>
          {v.department === CUSTOM && input("custom_department", "Department name", { maxLength: 60 })}
          {input("designation", "Designation", { maxLength: 80 })}
          {!editing && (
            <Field label="Account status" error={errors.status}>
              <select name="status" className={inputCls} value={v.status} onChange={(e) => set("status", e.target.value)}><option value="active">Active</option><option value="blocked">Blocked</option></select>
            </Field>
          )}
          <Field label="Role"><input className={inputCls} value="Staff Admin" disabled /></Field>
        </div>
        {!editing && (
          <>
            <Check label="Generate a temporary password for me" checked={v.generate_password} onChange={(x) => set("generate_password", x)} note="Shown once after the account is created." />
            {!v.generate_password && <PasswordFields v={v} set={set} errors={errors} />}
            <Check label="Require a new password at first sign-in" checked={v.generate_password || v.must_change_password} disabled={v.generate_password} onChange={(x) => set("must_change_password", x)} />
            <h4 className="mt-3 mb-2 text-sm font-bold text-[#201D4D]">Permissions</h4>
            {catalog.loading ? <Spinner /> : catalog.error ? <Failed error={catalog.error} onRetry={catalog.reload} /> : (
              <>
                <PermissionEditor catalog={catalog.data.catalog} selected={permissions} onChange={setPermissions} />
                <PermissionSummary catalog={catalog.data.catalog} selected={permissions} />
              </>
            )}
          </>
        )}
        <button type="submit" className="hidden" aria-hidden="true" tabIndex={-1} />
      </form>
      <div className="mt-3"><ErrBox>{err}</ErrBox></div>
      {confirming && <ConfirmSensitive items={confirming} busy={busy} onClose={() => setConfirming(null)} onConfirm={() => { setConfirming(null); send(); }} />}
    </Modal>
  );
};

const ConfirmSensitive = ({ items, busy, onClose, onConfirm }) => (
  <Modal title="Grant sensitive permissions?" onClose={onClose} footer={<><Btn tone="light" onClick={onClose}>Go back</Btn><Btn disabled={busy} onClick={onConfirm}>Yes, grant them</Btn></>}>
    <p className="mt-0 text-sm">This account will be able to change, remove or extract records:</p>
    <ul className="pl-5 text-sm">{items.map((i) => <li key={i}>{i}</li>)}</ul>
  </Modal>
);

// ------------------------------------------------------------------------------------------------ permissions
export const PermissionsDialog = ({ staff, onClose, onDone }) => {
  const [saved, setSaved] = useState(staff.permissions);
  const [selected, setSelected] = useState(staff.permissions);
  const [confirming, setConfirming] = useState(null);
  const { busy, err, run } = useCall();
  const load = useCallback(async () => {
    const d = await api("permissions", { id: staff.id });
    setSaved(d.staff.permissions); setSelected(d.staff.permissions);
    return d;
  }, [staff.id]);
  const catalog = useLoad(load, staff.id);
  const dirty = saved.length !== selected.length || selected.some((k) => !saved.includes(k));
  const send = () => run(() => api("permissions/save", { id: staff.id, permissions: selected }), onDone);
  const submit = () => {
    const risky = sensitiveOf(catalog.data.catalog, selected.filter((k) => !saved.includes(k)));
    if (risky.length) setConfirming(risky); else send();
  };
  const close = () => { if (!dirty || window.confirm("Discard the unsaved permission changes?")) onClose(); };
  return (
    <Modal size="xl" title="Manage Permissions" subtitle={`${staff.full_name} (${staff.username})`} onClose={close}
      footer={<>
        {dirty && <span className="self-center mr-auto text-xs font-semibold text-amber-700">Unsaved changes</span>}
        <Btn tone="light" disabled={!dirty || busy} onClick={() => setSelected(saved)}>Reset Unsaved Changes</Btn>
        <Btn tone="light" onClick={close}>Close</Btn>
        <Btn disabled={!dirty || busy} onClick={submit}>{busy ? "Saving…" : "Save Permissions"}</Btn>
      </>}>
      {catalog.loading ? <Spinner /> : catalog.error ? <Failed error={catalog.error} onRetry={catalog.reload} /> : (
        <>
          <PermissionEditor catalog={catalog.data.catalog} selected={selected} onChange={setSelected} />
          <PermissionSummary catalog={catalog.data.catalog} selected={selected} />
        </>
      )}
      <div className="mt-3"><ErrBox>{err}</ErrBox></div>
      {confirming && <ConfirmSensitive items={confirming} busy={busy} onClose={() => setConfirming(null)} onConfirm={() => { setConfirming(null); send(); }} />}
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ password reset, block, delete ...
export const ResetPasswordDialog = ({ staff, onClose, onDone }) => {
  const [v, setV] = useState({ generate_password: true, password: "", confirm_password: "" });
  const { busy, err, fieldErr, run } = useCall();
  const set = (k, value) => setV((p) => ({ ...p, [k]: value }));
  return (
    <Modal title="Reset Password" subtitle={staff.username} onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone="red" disabled={busy} onClick={() => run(() => api("reset-password", { id: staff.id, ...v }), onDone)}>{busy ? "Please wait…" : "Reset Password"}</Btn></>}>
      <Note>The current password stops working, every session is signed out and a new password must be chosen at the next sign-in.</Note>
      <Check label="Generate a temporary password" checked={v.generate_password} onChange={(x) => set("generate_password", x)} />
      {!v.generate_password && <PasswordFields v={v} set={set} errors={fieldErr} />}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

const CONFIRMS = {
  activate: ["Activate Account", "green", "The account can sign in again with its current permissions."],
  block: ["Block Account", "red", "The account is signed out at once and cannot sign in until it is activated again."],
  "revoke-sessions": ["Revoke Active Sessions", "red", "The account is signed out on every device. It can sign in again with its password."],
  delete: ["Delete Staff Account", "red", "The account can never sign in again and loses every permission. Its activity history is kept and the username stays reserved."],
};
export const ConfirmDialog = ({ kind, staff, onClose, onDone }) => {
  const [title, tone, text] = CONFIRMS[kind];
  const [reason, setReason] = useState("");
  const [username, setUsername] = useState("");
  const { busy, err, run } = useCall();
  const body = { id: staff.id, ...(kind === "block" ? { reason } : {}), ...(kind === "delete" ? { confirm_username: username } : {}) };
  return (
    <Modal title={title} subtitle={`${staff.full_name} (${staff.username})`} onClose={onClose}
      footer={<><Btn tone="light" onClick={onClose}>Cancel</Btn><Btn tone={tone} disabled={busy || (kind === "delete" && username !== staff.username)} onClick={() => run(() => api(kind, body), onDone)}>{busy ? "Please wait…" : title}</Btn></>}>
      <p className="mt-0 text-sm text-[#172033]">{text}</p>
      {kind === "block" && <Field label="Reason (optional, kept in the audit log)"><input className={inputCls} maxLength={200} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>}
      {kind === "delete" && <Field label={`Type "${staff.username}" to confirm`}><input name="confirm_username" className={inputCls} value={username} autoComplete="off" onChange={(e) => setUsername(e.target.value)} /></Field>}
      <ErrBox>{err}</ErrBox>
    </Modal>
  );
};

// ------------------------------------------------------------------------------------------------ details
export const DetailsDialog = ({ staff, onClose, onAct }) => {
  const d = useLoad(() => api("detail", { id: staff.id }), staff.id);
  const s = d.data?.staff;
  return (
    <Modal size="lg" title="Staff Details" subtitle={`${staff.staff_id} · ${staff.username}`} onClose={onClose}
      footer={<><Btn tone="light" onClick={() => onAct("edit", s || staff)}>Edit Staff</Btn><Btn tone="soft" onClick={() => onAct("permissions", s || staff)}>Manage Permissions</Btn><Btn onClick={onClose}>Close</Btn></>}>
      {d.loading ? <Spinner /> : d.error ? <Failed error={d.error} onRetry={d.reload} /> : (
        <>
          <dl className="grid grid-cols-1 m-0 text-sm sm:grid-cols-2 gap-x-4">
            {[["Full name", s.full_name], ["Email", s.email], ["Mobile", s.mobile], ["Department", s.department], ["Designation", s.designation], ["Role", s.role],
              ["Account status", statusPill(s.status)], ["Signed in now", s.has_active_session ? "Yes" : "No"], ["Password change pending", s.must_change_password ? "Yes" : "No"],
              ["Last login", s.last_login ? when(s.last_login) : "Never"], ["Created", `${when(s.created_at)}${s.created_by ? ` by ${s.created_by}` : ""}`], ["Last updated", s.updated_at ? `${when(s.updated_at)}${s.updated_by ? ` by ${s.updated_by}` : ""}` : "—"],
            ].map(([k, value]) => <div key={k} className="mb-2"><dt className="text-xs font-normal text-[#64748B]">{k}</dt><dd className="m-0 font-semibold break-words text-[#172033]">{value || "—"}</dd></div>)}
          </dl>
          <h4 className="mt-2 text-sm font-bold text-[#201D4D]">Permitted modules</h4>
          <div className="flex flex-wrap gap-1.5 mb-3">{s.permission_modules.length ? s.permission_modules.map((m) => <Pill key={m} tone="purple">{m}</Pill>) : <span className="text-sm text-[#64748B]">None</span>}</div>
          <h4 className="text-sm font-bold text-[#201D4D]">Recent activity</h4>
          {d.data.activity.length === 0 ? <div className="text-sm text-[#64748B]">Nothing recorded yet.</div> : (
            <ul className="pl-0 m-0 text-xs list-none">{d.data.activity.map((a, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2 py-1.5 border-b border-slate-100">
                <span className="text-[#64748B] whitespace-nowrap">{when(a.at)}</span><b>{a.action}</b><span>by {a.by}</span>{!a.ok && <Pill tone="red">Refused</Pill>}<span className="text-[#64748B] break-all">{a.detail}</span>
              </li>))}</ul>
          )}
        </>
      )}
    </Modal>
  );
};
