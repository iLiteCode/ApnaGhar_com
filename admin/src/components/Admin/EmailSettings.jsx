import React, { useCallback, useEffect, useMemo, useState } from "react";
import { cfgRequest, fmtDate } from "./configApi";
import { Banner, ConfirmModal, Field, SettingsTabs, Spinner, StatusBadge, btn, inputCls } from "./configUi";

// Email & Authentication Settings. Mirrors the Mobile OTP page (status cards -> actions -> grouped sections), adds tabs because of its size.
// Every value shown comes from the backend; credentials are never returned (only a masked tail + "configured").

const TABS = [
  ["overview", "Overview"], ["provider", "Email Provider"], ["sender", "Sender"], ["auth", "Authentication Controls"],
  ["otp", "Email OTP Rules"], ["reset", "Password Reset Rules"], ["templates", "Email Templates"], ["test", "Test Email"],
  ["logs", "Delivery Logs"], ["audit", "Audit History"],
];
const STATUS = {
  enabled: ["green", "Enabled"], disabled: ["gray", "Disabled"], not_configured: ["amber", "Not Configured"],
  configuration_invalid: ["red", "Configuration Invalid"], connection_failed: ["red", "Connection Failed"],
};
const LOG_STATUS = { accepted: "green", failed: "red", pending: "amber", delivered: "green", bounced: "red", rejected: "red" };
const ENVS = [["development", "Development"], ["testing", "Testing"], ["production", "Production"]];

const Toggle = ({ label, checked, onChange, disabled, help }) => (
  <label className="flex items-start gap-2 text-sm text-gray-700">
    <input type="checkbox" className="mt-1" checked={!!checked} onChange={(e) => onChange(e.target.checked)} disabled={disabled} />
    <span>
      {label}
      {help && <span className="block text-xs text-gray-500">{help}</span>}
    </span>
  </label>
);

const Card = ({ title, children, className = "" }) => (
  <div className={`p-4 mb-5 border rounded ${className}`}>
    {title && <h5 className="mb-3 text-base font-bold text-gray-700">{title}</h5>}
    {children}
  </div>
);

const Stat = ({ label, children }) => (
  <div className="p-3 border rounded">
    <div className="text-xs text-gray-500">{label}</div>
    <div className="mt-1 text-sm font-semibold break-words">{children}</div>
  </div>
);

// Credential input: hidden by default; Show/Hide only for what is typed now; saved value shown masked with a Configured badge.
const CredentialField = ({ label, value, onChange, configured, masked, remove, onRemove, disabled, help }) => {
  const [show, setShow] = useState(false);
  return (
    <Field label={label} help={help}>
      {configured && !remove && (
        <div className="flex items-center gap-2 mb-2 text-xs">
          <StatusBadge tone="green">Configured</StatusBadge>
          <span className="font-mono text-gray-600">{masked}</span>
          <button type="button" className="text-red-700 underline" onClick={onRemove} disabled={disabled}>Remove credential</button>
        </div>
      )}
      {remove && <div className="mb-2 text-xs text-red-700">The saved credential will be removed when you save. <button type="button" className="underline" onClick={onRemove}>Undo</button></div>}
      <div className="flex gap-2">
        <input type={show ? "text" : "password"} className={inputCls} value={value} onChange={(e) => onChange(e.target.value)} disabled={disabled || remove}
          autoComplete="new-password" spellCheck={false} placeholder={configured ? "Type a new value to replace — leave empty to keep" : "Enter value"} />
        <button type="button" className="px-3 text-sm text-gray-700 bg-gray-100 border border-gray-300 rounded-md hover:bg-gray-200" onClick={() => setShow((s) => !s)} disabled={disabled || remove}>{show ? "Hide" : "Show"}</button>
      </div>
    </Field>
  );
};

const PasswordPrompt = ({ title, body, onCancel, onConfirm, busy }) => {
  const [pw, setPw] = useState("");
  return (
    <ConfirmModal title={title} confirmLabel="Confirm" tone="blue" busy={busy} onCancel={onCancel} onConfirm={() => pw && onConfirm(pw)}>
      <p className="mb-3">{body}</p>
      <input type="password" className={inputCls} placeholder="Your admin password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete="current-password" autoFocus />
    </ConfirmModal>
  );
};

const EmailSettings = () => {
  const [tab, setTab] = useState("overview");
  const [env, setEnv] = useState(null);
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [form, setForm] = useState(null);
  const [newPw, setNewPw] = useState("");
  const [removePw, setRemovePw] = useState(false);
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");
  const [prompt, setPrompt] = useState(null);
  const [confirm, setConfirm] = useState(null);
  const [auth, setAuth] = useState(null);
  const [authForm, setAuthForm] = useState(null);
  const [templates, setTemplates] = useState([]);
  const [test, setTest] = useState({ to: "", subject: "", template_key: "email_verification_otp", language: "en", message: "" });

  const canEdit = !!data?.permissions?.can_edit;

  const applyData = useCallback((d) => {
    setData(d);
    setForm({ ...d.config });
    setNewPw("");
    setRemovePw(false);
  }, []);

  const loadEmail = useCallback(async (e) => {
    const r = await cfgRequest("get", `email${e ? `?environment=${e}` : ""}`);
    if (!r.ok) return setLoadError(r.message);
    setEnv(r.data.environment);
    return applyData(r.data);
  }, [applyData]);

  const loadAuth = useCallback(async () => {
    const r = await cfgRequest("get", "email/auth-settings");
    if (r.ok) { setAuth(r.data); setAuthForm({ ...r.data.settings }); }
  }, []);

  const loadTemplates = useCallback(async () => {
    const r = await cfgRequest("get", "email/templates");
    if (r.ok) setTemplates(r.data.data);
  }, []);

  useEffect(() => { loadEmail(); loadAuth(); loadTemplates(); }, [loadEmail, loadAuth, loadTemplates]);

  const run = async (name, fn) => {
    setBusy(name); setMsg(null);
    try { await fn(); } finally { setBusy(""); setConfirm(null); setPrompt(null); }
  };
  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }));
  const setA = (k) => (v) => setAuthForm((f) => ({ ...f, [k]: v }));
  const provider = useMemo(() => data?.providers.find((p) => p.name === form?.provider), [data, form]);

  const result = (r, okText) => {
    if (r.ok) {
      if (r.data.environment !== undefined) applyData(r.data);
      else if (r.data.overview) applyData({ ...data, ...r.data.overview, permissions: data.permissions });
      setMsg({ kind: "success", text: okText || r.data.message });
    } else {
      if (r.data?.overview) applyData({ ...data, ...r.data.overview, permissions: data.permissions });
      setMsg({ kind: "error", text: r.message });
    }
  };

  const validateForm = () => {
    const email = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (!email.test((form.from_email || "").trim())) return "From Email Address is required and must be valid.";
    for (const k of ["reply_to", "support_email", "no_reply_email"]) if (form[k] && !email.test(form[k].trim())) return `${k.replace(/_/g, " ")} is not a valid e-mail address.`;
    if (!/^[A-Za-z0-9.-]+$/.test((form.host || "").trim())) return "SMTP Host is not valid.";
    const port = Number(form.port);
    if (!Number.isInteger(port) || port < 1 || port > 65535) return "SMTP Port must be between 1 and 65535.";
    if (form.auth_method === "login" && !(form.username || "").trim()) return "SMTP Username is required when authentication is enabled.";
    if (form.auth_method === "login" && !data.has_password && !newPw) return "SMTP password / app password is required.";
    return "";
  };

  const doSave = (adminPassword) =>
    run("save", async () => {
      const payload = { ...form, environment: env, port: Number(form.port), timeout: Number(form.timeout), retry_attempts: Number(form.retry_attempts), retry_delay: Number(form.retry_delay) };
      ["enabled", "configuration_status", "last_connection_status", "last_connection_test_at", "last_successful_connection_at", "last_error_code", "sender_verified_at"].forEach((k) => delete payload[k]);
      if (newPw) payload.smtp_password = newPw;
      if (removePw) payload.remove_password = true;
      if (adminPassword) payload.admin_password = adminPassword;
      const r = await cfgRequest("post", "email/save", payload);
      result(r);
    });

  const save = () => {
    const problem = validateForm();
    if (problem) return setMsg({ kind: "error", text: problem });
    if (newPw || removePw) return setPrompt({ title: "Confirm credential change", body: "Enter your admin password to change or remove the e-mail credential.", run: (pw) => doSave(pw) });
    return doSave();
  };

  const post = (name, path, extra = {}, okText) => run(name, async () => result(await cfgRequest("post", path, { environment: env, ...extra }), okText));

  const setEnabled = (enabled) => {
    if (!enabled) return setConfirm({ title: "Disable the e-mail service?", body: "No verification codes, password-reset or notification e-mails will be sent for this environment until it is enabled again. Customers will see password recovery as unavailable.", label: "Disable e-mail service", tone: "red", run: () => post("state", "email/state", { enabled: false }) });
    return setPrompt({ title: "Enable the e-mail service", body: "Enter your admin password to enable e-mail for this environment.", run: (pw) => post("state", "email/state", { enabled: true, admin_password: pw }) });
  };
  const makeActive = () => setPrompt({ title: `Use ${env} as the active environment`, body: "Customer e-mails will be sent with this environment's settings. Enter your admin password to confirm.", run: (pw) => post("state", "email/state", { make_active: true, admin_password: pw }) });

  const saveAuth = () =>
    run("auth", async () => {
      const r = await cfgRequest("post", "email/auth-settings/save", authForm);
      if (r.ok) { setAuth(r.data); setAuthForm({ ...r.data.settings }); setMsg({ kind: "success", text: r.data.message }); } else setMsg({ kind: "error", text: r.message });
    });

  if (loadError) return <div className="container-fluid mt-28 w-100"><SettingsTabs /><Banner kind="error">{loadError}</Banner></div>;
  if (!data || !form || !authForm) return <div className="container-fluid mt-28 w-100"><SettingsTabs /><Spinner /></div>;

  const [tone, label] = STATUS[data.status] || ["gray", data.status];
  const enabled = data.status !== "not_configured" && data.config.enabled;
  const configured = data.configured;
  const dis = !canEdit || !!busy;

  const actionBar = (
    <div className="flex flex-wrap gap-2 mb-5">
      <button type="button" className={btn("green")} disabled={dis || !configured || enabled} onClick={() => setEnabled(true)}>Enable Email Service</button>
      <button type="button" className={btn("red")} disabled={dis || !configured || !enabled} onClick={() => setEnabled(false)}>Disable Email Service</button>
      <button type="button" className={btn("gray")} disabled={dis || !configured} onClick={() => post("conn", "email/test-connection")}>{busy === "conn" ? "Testing…" : "Test Email Connection"}</button>
      <button type="button" className={btn("amber")} disabled={dis || !configured} onClick={() => post("verify", "email/verify")}>{busy === "verify" ? "Verifying…" : "Verify Configuration"}</button>
      <button type="button" className={btn("blue")} disabled={dis} onClick={save}>{busy === "save" ? "Saving…" : "Save Configuration"}</button>
    </div>
  );

  return (
    <div className="container-fluid mt-28 w-100">
      <SettingsTabs />
      <div className="p-4 bg-white border rounded shadow-lg">
        <h4 className="mb-3 text-lg font-bold text-gray-800">Email &amp; Authentication Settings</h4>
        {msg && <Banner kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Banner>}
        {!data.encryption_configured && <Banner kind="error">The server has no encryption key (CONFIG_ENCRYPTION_KEY), so credentials cannot be saved.</Banner>}
        {!canEdit && <Banner kind="warn">You can view this page but you do not have permission to change these settings.</Banner>}
        {!data.effective && data.bootstrap_env_present && <Banner kind="info">E-mail is currently sent with the server's bootstrap environment variables. Saving and enabling a configuration here replaces them.</Banner>}
        {!data.effective && !data.bootstrap_env_present && <Banner kind="warn">No e-mail provider is active, so verification codes and password-reset e-mails cannot be sent. Configure a provider below, test it, then enable it.</Banner>}
        {data.duplicate_email_accounts > 0 && <Banner kind="warn">{data.duplicate_email_accounts} e-mail address(es) are used by more than one customer account. Those accounts cannot use e-mail login until the duplicates are resolved. Accounts are never merged automatically.</Banner>}

        <div className="flex flex-wrap gap-1 mb-4 border-b" role="tablist" aria-label="Email settings sections">
          {TABS.map(([id, text]) => (
            <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)}
              className={`px-3 py-2 text-sm font-semibold rounded-t-md ${tab === id ? "bg-blue-600 text-white" : "text-gray-700 bg-gray-100 hover:bg-gray-200"}`}>{text}</button>
          ))}
        </div>

        {tab === "overview" && (
          <>
            <div className="grid grid-cols-1 gap-3 mb-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Email Service Status"><StatusBadge tone={tone}>{label}</StatusBadge></Stat>
              <Stat label="Active Email Provider">{data.effective ? `${(data.providers.find((p) => p.name === data.effective.provider) || {}).label || data.effective.provider} (${data.effective.environment}${data.effective.source === "environment" ? ", bootstrap env" : ""})` : "None active"}</Stat>
              <Stat label="Sender Email Address">{data.config.from_email || "—"}</Stat>
              <Stat label="Configuration Status">{configured ? (data.config.configuration_status === "valid" ? "Validated" : data.config.configuration_status === "invalid" ? "Invalid" : "Not validated yet") : "—"}</Stat>
              <Stat label="Last Successful Connection">{data.config.last_successful_connection_at ? fmtDate(data.config.last_successful_connection_at) : "Never"}</Stat>
              <Stat label="Emails Accepted Today">{data.sent_today}</Stat>
              <Stat label="Failed Emails Today">{data.failed_today}</Stat>
              <Stat label="Last Configuration Update">{configured ? `${fmtDate(data.updated_at)}${data.updated_by ? ` by ${data.updated_by}` : ""}` : "—"}</Stat>
            </div>
            <div className="mb-3 text-sm text-gray-600">Viewing environment: <b>{env}</b> · Active environment: <b>{data.active_environment}</b>
              {env !== data.active_environment && <button type="button" className="ml-3 text-blue-700 underline" disabled={dis || !enabled} onClick={makeActive}>Make {env} the active environment</button>}
            </div>
            <div className="grid grid-cols-1 gap-2 mb-4 sm:grid-cols-3">
              {data.environments.map((e) => <Stat key={e.environment} label={`${e.environment[0].toUpperCase()}${e.environment.slice(1)} environment`}><StatusBadge tone={(STATUS[e.status] || ["gray"])[0]}>{(STATUS[e.status] || [0, e.status])[1]}</StatusBadge></Stat>)}
            </div>
            {actionBar}
            <Card title="Effective customer authentication"><div className="grid gap-2 text-sm md:grid-cols-2">
              {Object.entries(auth?.effective_public || {}).map(([k, v]) => <div key={k}><span className="text-gray-500">{k.replace(/_/g, " ")}:</span> <b>{String(v)}</b></div>)}
            </div></Card>
          </>
        )}

        {tab === "provider" && (
          <>
            {actionBar}
            <Card title="Email provider">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <Field label="Environment" help="Separate settings are kept for each environment. Customers use the ACTIVE one.">
                  <select className={inputCls} value={env} onChange={(e) => { setEnv(e.target.value); loadEmail(e.target.value); }} disabled={!!busy}>
                    {ENVS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
                  </select>
                </Field>
                <Field label="Email Provider" help={provider ? `Delivery type: ${provider.type}` : ""}>
                  <select className={inputCls} value={form.provider} disabled={!canEdit} onChange={(e) => {
                    const p = data.providers.find((x) => x.name === e.target.value);
                    setForm((f) => ({ ...f, provider: p.name, host: p.host || f.host, port: p.port, encryption: p.encryption }));
                  }}>
                    {data.providers.map((p) => <option key={p.name} value={p.name}>{p.label} — {p.type}</option>)}
                  </select>
                </Field>
              </div>
              {provider && <div className="p-3 mt-3 text-xs text-blue-800 border border-blue-200 rounded bg-blue-50">{provider.help}</div>}
              <p className="mt-2 mb-0 text-xs text-gray-500">All providers are delivered over SMTP. API-based sending (e.g. a provider's HTTP API) and OAuth are not implemented.</p>
            </Card>
            <Card title="SMTP settings">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                <Field label="SMTP Host"><input className={inputCls} value={form.host} onChange={(e) => set("host")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="SMTP Port" help="STARTTLS 587 · SSL/TLS 465"><input type="number" className={inputCls} value={form.port} onChange={(e) => set("port")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Encryption Type" help={env === "development" ? "None is allowed in Development only." : "Production-grade transport is required in this environment."}>
                  <select className={inputCls} value={form.encryption} onChange={(e) => set("encryption")(e.target.value)} disabled={!canEdit}>
                    <option value="starttls">STARTTLS</option><option value="ssl">SSL/TLS</option>
                    <option value="none" disabled={env !== "development"}>None (local development only)</option>
                  </select>
                </Field>
                <Field label="Authentication Method">
                  <select className={inputCls} value={form.auth_method} onChange={(e) => set("auth_method")(e.target.value)} disabled={!canEdit}>
                    <option value="login">SMTP authentication (username + password)</option><option value="none">No authentication</option>
                  </select>
                </Field>
                <Field label="SMTP Username" help={provider?.username_hint ? `Usually ${provider.username_hint}` : ""}><input className={inputCls} value={form.username} onChange={(e) => set("username")(e.target.value)} disabled={!canEdit || form.auth_method !== "login"} autoComplete="off" /></Field>
                <CredentialField label="SMTP Password / App Password" value={newPw} onChange={setNewPw} configured={data.has_password} masked={data.password_masked} remove={removePw} onRemove={() => setRemovePw((v) => !v)} disabled={!canEdit || form.auth_method !== "login"} help="Never use a normal mailbox password. Stored encrypted; never shown again." />
                <Field label="Connection Timeout (seconds)"><input type="number" className={inputCls} value={form.timeout} onChange={(e) => set("timeout")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Maximum Retry Attempts" help="0 – 5, transient errors only"><input type="number" className={inputCls} value={form.retry_attempts} onChange={(e) => set("retry_attempts")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Retry Delay (seconds)"><input type="number" className={inputCls} value={form.retry_delay} onChange={(e) => set("retry_delay")(e.target.value)} disabled={!canEdit} /></Field>
              </div>
            </Card>
          </>
        )}

        {tab === "sender" && (
          <>
            {actionBar}
            <Card title="Sender configuration">
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                <Field label="Sender Display Name"><input className={inputCls} value={form.sender_name} onChange={(e) => set("sender_name")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="From Email Address" help="Must be a sender your provider has verified."><input className={inputCls} value={form.from_email} onChange={(e) => set("from_email")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Reply-To Email Address"><input className={inputCls} value={form.reply_to} onChange={(e) => set("reply_to")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Support Email Address" help="Shown in e-mails."><input className={inputCls} value={form.support_email} onChange={(e) => set("support_email")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="No-Reply Email Address"><input className={inputCls} value={form.no_reply_email} onChange={(e) => set("no_reply_email")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Company Name"><input className={inputCls} value={form.company_name} onChange={(e) => set("company_name")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Website URL" help="Trusted origin used in e-mails (never taken from a request header)."><input className={inputCls} value={form.website_url} onChange={(e) => set("website_url")(e.target.value)} disabled={!canEdit} /></Field>
                <Field label="Company Logo URL"><input className={inputCls} value={form.logo_url} onChange={(e) => set("logo_url")(e.target.value)} disabled={!canEdit} /></Field>
              </div>
              <div className="flex flex-wrap gap-2 mt-4">
                <button type="button" className={btn("blue")} disabled={dis} onClick={save}>Save Sender Configuration</button>
                <button type="button" className={btn("amber")} disabled={dis || !configured} onClick={() => post("verify", "email/verify")}>Verify Sender</button>
                <button type="button" className={btn("gray")} onClick={() => setConfirm({ title: "Sender preview", body: `${form.sender_name || "ApnaGhar"} <${form.from_email || "not set"}>${form.reply_to ? `  ·  Reply-To: ${form.reply_to}` : ""}`, label: "Close", tone: "gray", run: () => setConfirm(null) })}>Preview Sender Details</button>
              </div>
              <p className="mt-3 mb-0 text-xs text-gray-500">"Verify Sender" checks the address format and the saved configuration only. Whether your provider has verified this address is confirmed by sending a test e-mail. SPF, DKIM and DMARC records are set in your domain's DNS and are not checked here — ask your provider for the exact records and confirm them with a DNS lookup tool.</p>
            </Card>
          </>
        )}

        {tab === "auth" && (
          <Card title="Authentication controls">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              <Toggle label="Enable Mobile OTP Login" checked={authForm.mobile_otp_login_enabled} onChange={setA("mobile_otp_login_enabled")} disabled={!canEdit} help="SMS provider settings stay in Mobile OTP Settings. Cannot be turned off while existing accounts have no e-mail login." />
              <Toggle label="Enable Email and Password Login" checked={authForm.email_password_login_enabled} onChange={setA("email_password_login_enabled")} disabled={!canEdit} />
              <Toggle label="Enable Email Verification" checked={authForm.email_verification_enabled} onChange={setA("email_verification_enabled")} disabled={!canEdit} help="Required while e-mail login is on: an unverified e-mail can never log in." />
              <Toggle label="Enable Email OTP Verification" checked={authForm.email_otp_enabled} onChange={setA("email_otp_enabled")} disabled={!canEdit} />
              <Toggle label="Enable Forgot Password" checked={authForm.forgot_password_enabled} onChange={setA("forgot_password_enabled")} disabled={!canEdit} />
              <Toggle label="Enable Reset Password" checked={authForm.password_reset_enabled} onChange={setA("password_reset_enabled")} disabled={!canEdit} />
              <Toggle label="Enable Welcome Email" checked={authForm.welcome_email_enabled} onChange={setA("welcome_email_enabled")} disabled={!canEdit} />
              <Toggle label="Enable Password Changed Notification" checked={authForm.password_changed_notification_enabled} onChange={setA("password_changed_notification_enabled")} disabled help="Essential safety message — always on." />
              <Toggle label="Enable Account Security Notification" checked={authForm.security_notification_enabled} onChange={setA("security_notification_enabled")} disabled help="Essential safety message — always on." />
            </div>
            <div className="mt-4 md:w-1/2">
              <Field label="Default Login Method">
                <select className={inputCls} value={authForm.default_login_method} onChange={(e) => setA("default_login_method")(e.target.value)} disabled={!canEdit}>
                  <option value="mobile">Mobile Number</option><option value="email">Email Address</option>
                </select>
              </Field>
            </div>
            <div className="mt-4"><button type="button" className={btn("blue")} disabled={dis} onClick={saveAuth}>{busy === "auth" ? "Saving…" : "Save Authentication Settings"}</button></div>
          </Card>
        )}

        {tab === "otp" && (
          <Card title="Email OTP rules">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              {[["email_otp_length", "OTP Length (digits)", "4 – 8"], ["email_otp_expiry_seconds", "OTP Expiry Time (seconds)", "60 – 1800"], ["maximum_otp_attempts", "Maximum Verification Attempts", "1 – 10"],
                ["otp_resend_cooldown", "Resend Cooldown (seconds)", "0 – 600"], ["maximum_otp_resends", "Maximum Resends per code lifetime", "0 – 10"], ["hourly_otp_request_limit", "Hourly Request Limit (per address)", "1 – 50"]].map(([k, l, h]) => (
                <Field key={k} label={l} help={h}><input type="number" className={inputCls} value={authForm[k]} onChange={(e) => setA(k)(e.target.value)} disabled={!canEdit} /></Field>
              ))}
            </div>
            <p className="mt-3 text-xs text-gray-500">Codes are generated with a cryptographically secure generator, stored only as a keyed digest, single use, and limited per address and per IP. Mobile OTP rules are managed in Mobile OTP Settings.</p>
            <button type="button" className={btn("blue")} disabled={dis} onClick={saveAuth}>{busy === "auth" ? "Saving…" : "Save Email OTP Rules"}</button>
          </Card>
        )}

        {tab === "reset" && (
          <Card title="Password reset rules">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
              <Field label="Reset Method" help="The e-mailed reset link is not implemented yet.">
                <select className={inputCls} value="email_otp" disabled><option value="email_otp">Email OTP Verification</option><option value="link" disabled>Secure Email Reset Link (not available)</option></select>
              </Field>
              <Field label="Reset Token Expiry (seconds)" help="300 – 3600 (15 minutes = 900)"><input type="number" className={inputCls} value={authForm.password_reset_expiry_seconds} onChange={(e) => setA("password_reset_expiry_seconds")(e.target.value)} disabled={!canEdit} /></Field>
              <Field label="Maximum Reset Requests per hour" help="1 – 50"><input type="number" className={inputCls} value={authForm.password_reset_request_limit} onChange={(e) => setA("password_reset_request_limit")(e.target.value)} disabled={!canEdit} /></Field>
              <Field label="Reset Request Cooldown (seconds)" help="0 – 600"><input type="number" className={inputCls} value={authForm.password_reset_cooldown} onChange={(e) => setA("password_reset_cooldown")(e.target.value)} disabled={!canEdit} /></Field>
              <Field label="Password Minimum Length" help="8 – 64. Django's validators (common / numeric / similarity) always apply too."><input type="number" className={inputCls} value={authForm.minimum_password_length} onChange={(e) => setA("minimum_password_length")(e.target.value)} disabled={!canEdit} /></Field>
            </div>
            <div className="grid grid-cols-1 gap-3 mt-4 md:grid-cols-2">
              <Toggle label="Enable Password Reset" checked={authForm.password_reset_enabled} onChange={setA("password_reset_enabled")} disabled={!canEdit} />
              <Toggle label="Send Password Changed Notification" checked disabled help="Always on (essential safety message)." />
              <Toggle label="Invalidate Existing Sessions After Reset" checked={false} disabled help="Not available: customer sessions are not server-side, so there is nothing to revoke. Needs a token-based session system." />
            </div>
            <div className="mt-4"><button type="button" className={btn("blue")} disabled={dis} onClick={saveAuth}>{busy === "auth" ? "Saving…" : "Save Password Reset Rules"}</button></div>
          </Card>
        )}

        {tab === "templates" && <Templates templates={templates} reload={loadTemplates} canEdit={canEdit} setMsg={setMsg} />}

        {tab === "test" && (
          <Card title="Test e-mail connection">
            <p className="text-xs text-gray-500">Uses the SAVED settings of the <b>{env}</b> environment. Templates are filled with dummy values — a test never contains a real OTP. Addresses that belong to customer accounts are refused.</p>
            <div className="flex flex-wrap gap-2 mb-4">
              <button type="button" className={btn("amber")} disabled={dis || !configured} onClick={() => post("verify", "email/verify")}>Verify Configuration</button>
              <button type="button" className={btn("gray")} disabled={dis || !configured} onClick={() => post("conn", "email/test-connection")}>Test SMTP Connection</button>
            </div>
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <Field label="Test Recipient Email Address"><input className={inputCls} value={test.to} onChange={(e) => setTest({ ...test, to: e.target.value })} disabled={!canEdit} placeholder="your own or a dedicated test mailbox" /></Field>
              <Field label="Email Subject (optional prefix)"><input className={inputCls} value={test.subject} onChange={(e) => setTest({ ...test, subject: e.target.value })} disabled={!canEdit} placeholder="[TEST]" /></Field>
              <Field label="Test Template"><select className={inputCls} value={test.template_key} onChange={(e) => setTest({ ...test, template_key: e.target.value })} disabled={!canEdit}>
                {[...new Set(templates.map((t) => t.template_key))].map((k) => <option key={k} value={k}>{templates.find((t) => t.template_key === k).template_name}</option>)}</select></Field>
              <Field label="Language"><select className={inputCls} value={test.language} onChange={(e) => setTest({ ...test, language: e.target.value })} disabled={!canEdit}><option value="en">English</option><option value="mr">मराठी</option><option value="hi">हिंदी</option></select></Field>
              <Field label="Optional test message (shown as the recipient name)" className="md:col-span-2"><input className={inputCls} maxLength={60} value={test.message} onChange={(e) => setTest({ ...test, message: e.target.value })} disabled={!canEdit} /></Field>
            </div>
            <div className="mt-4"><button type="button" className={btn("blue")} disabled={dis || !configured || !test.to} onClick={() => post("send", "email/send-test", test)}>{busy === "send" ? "Sending…" : "Send Test Email"}</button></div>
            <ul className="mt-4 mb-0 text-xs text-gray-500">
              <li><b>Configuration Validated</b> — fields and destination policy are acceptable.</li>
              <li><b>Provider Connected</b> — the server was reached, TLS was applied as configured and the login was accepted.</li>
              <li><b>Email Accepted by Provider</b> — the provider took the message. SMTP cannot prove inbox delivery, so ApnaGhar never reports "Delivered" without provider evidence.</li>
            </ul>
          </Card>
        )}

        {tab === "logs" && <Logs setMsg={setMsg} />}
        {tab === "audit" && <Audit />}
      </div>

      {prompt && <PasswordPrompt title={prompt.title} body={prompt.body} busy={!!busy} onCancel={() => setPrompt(null)} onConfirm={prompt.run} />}
      {confirm && <ConfirmModal title={confirm.title} confirmLabel={confirm.label} tone={confirm.tone} busy={!!busy} onCancel={() => setConfirm(null)} onConfirm={confirm.run}>{confirm.body}</ConfirmModal>}
    </div>
  );
};

// ---------------------------------------------------------------------------------------------------------------------------
const Templates = ({ templates, reload, canEdit, setMsg }) => {
  const [lang, setLang] = useState("en");
  const [sel, setSel] = useState(null);
  const [edit, setEdit] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState("");
  const rows = templates.filter((t) => t.language === lang);

  const open = (t) => { setSel(t.template_key); setEdit({ ...t }); setPreview(null); };
  const act = async (name, path, payload, after) => {
    setBusy(name);
    const r = await cfgRequest("post", path, payload);
    setBusy("");
    if (!r.ok) return setMsg({ kind: "error", text: r.message });
    after && after(r.data);
  };
  const payload = () => ({ template_key: edit.template_key, language: edit.language, subject: edit.subject, html_body: edit.html_body, text_body: edit.text_body, is_enabled: edit.is_enabled });

  return (
    <Card title="Email templates">
      <div className="flex gap-2 mb-3">
        {[["en", "English"], ["mr", "मराठी"], ["hi", "हिंदी"]].map(([v, l]) => (
          <button key={v} type="button" onClick={() => { setLang(v); setSel(null); setEdit(null); }} className={`px-3 py-1 text-sm rounded ${lang === v ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-700"}`}>{l}</button>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-2 mb-4 md:grid-cols-5">
        {rows.map((t) => (
          <button key={t.template_key} type="button" onClick={() => open(t)} className={`p-3 text-left border rounded ${sel === t.template_key ? "border-blue-600 bg-blue-50" : "hover:bg-gray-50"}`}>
            <div className="text-sm font-semibold">{t.template_name}</div>
            <div className="mt-1 text-xs text-gray-500">{t.is_customized ? `Customized (v${t.version})` : "Default"}{!t.is_enabled ? " · disabled" : ""}</div>
          </button>
        ))}
      </div>
      <p className="text-xs text-gray-500">Verification-link and reset-link templates are not provided: ApnaGhar currently verifies and recovers with e-mailed codes.</p>
      {edit && (
        <div className="mt-3">
          <div className="grid grid-cols-1 gap-4">
            <Field label="Template Name"><input className={inputCls} value={edit.template_name} disabled /></Field>
            <Field label="Email Subject"><input className={inputCls} value={edit.subject} onChange={(e) => setEdit({ ...edit, subject: e.target.value })} disabled={!canEdit} /></Field>
            <Field label="HTML Content" help={`Allowed variables: ${edit.allowed_variables.map((v) => `{{${v}}}`).join(", ")}. Scripts, forms, iframes and event handlers are rejected.`}>
              <textarea className={`${inputCls} font-mono`} rows={10} value={edit.html_body} onChange={(e) => setEdit({ ...edit, html_body: e.target.value })} disabled={!canEdit} />
            </Field>
            <Field label="Plain Text Content"><textarea className={`${inputCls} font-mono`} rows={6} value={edit.text_body} onChange={(e) => setEdit({ ...edit, text_body: e.target.value })} disabled={!canEdit} /></Field>
            {edit.can_disable && <Toggle label="Template enabled" checked={edit.is_enabled} onChange={(v) => setEdit({ ...edit, is_enabled: v })} disabled={!canEdit} />}
          </div>
          <div className="flex flex-wrap gap-2 mt-3">
            <button type="button" className={btn("blue")} disabled={!canEdit || !!busy} onClick={() => act("save", "email/templates/save", payload(), () => { setMsg({ kind: "success", text: "Template saved." }); reload(); })}>{busy === "save" ? "Saving…" : "Save Template"}</button>
            <button type="button" className={btn("gray")} disabled={!!busy} onClick={() => act("prev", "email/templates/preview", payload(), (d) => setPreview(d))}>Preview</button>
            <button type="button" className={btn("amber")} disabled={!canEdit || !!busy || !edit.is_customized} onClick={() => act("restore", "email/templates/restore", { template_key: edit.template_key, language: edit.language }, (d) => { setEdit({ ...d.template }); setMsg({ kind: "success", text: "Default template restored." }); reload(); })}>Restore Default Template</button>
          </div>
          {preview && (
            <div className="mt-4">
              <div className="mb-1 text-xs text-gray-500">Preview with dummy values · Subject: <b>{preview.subject}</b></div>
              <iframe title="Template preview" sandbox="" srcDoc={preview.html} className="w-full bg-white border rounded" style={{ height: 420 }} />
            </div>
          )}
        </div>
      )}
    </Card>
  );
};

const Logs = ({ setMsg }) => {
  const [f, setF] = useState({ q: "", status: "", email_type: "", provider: "", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const [res, setRes] = useState(null);
  const [detail, setDetail] = useState(null);
  const load = useCallback(async () => {
    const qs = new URLSearchParams({ ...Object.fromEntries(Object.entries(f).filter(([, v]) => v)), page, page_size: 15 }).toString();
    const r = await cfgRequest("get", `email/logs?${qs}`);
    if (r.ok) setRes(r.data); else setMsg({ kind: "error", text: r.message });
  }, [f, page, setMsg]);
  useEffect(() => { load(); }, [load]);
  const pages = res ? Math.max(1, Math.ceil(res.total / res.page_size)) : 1;
  return (
    <Card title="Email delivery logs">
      <div className="grid grid-cols-2 gap-2 mb-3 md:grid-cols-7">
        <input className={inputCls} placeholder="Search recipient" value={f.q} onChange={(e) => { setPage(1); setF({ ...f, q: e.target.value }); }} />
        <select className={inputCls} value={f.status} onChange={(e) => { setPage(1); setF({ ...f, status: e.target.value }); }}><option value="">All statuses</option>{["accepted", "failed", "pending"].map((s) => <option key={s}>{s}</option>)}</select>
        <select className={inputCls} value={f.email_type} onChange={(e) => { setPage(1); setF({ ...f, email_type: e.target.value }); }}><option value="">All types</option>{["verify_email", "reset_password", "welcome", "password_changed", "security_notification", "test"].map((s) => <option key={s}>{s}</option>)}</select>
        <input className={inputCls} placeholder="Provider" value={f.provider} onChange={(e) => { setPage(1); setF({ ...f, provider: e.target.value }); }} />
        <input type="date" className={inputCls} value={f.date_from} onChange={(e) => { setPage(1); setF({ ...f, date_from: e.target.value }); }} aria-label="From date" />
        <input type="date" className={inputCls} value={f.date_to} onChange={(e) => { setPage(1); setF({ ...f, date_to: e.target.value }); }} aria-label="To date" />
        <button type="button" className={btn("gray")} onClick={load}>Refresh</button>
      </div>
      {!res ? <Spinner /> : res.data.length === 0 ? <div className="py-8 text-sm text-center text-gray-500">No e-mails match. Logs appear here as soon as the platform sends mail.</div> : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="text-left text-gray-600 border-b"><th className="py-2 pr-3">Date &amp; Time</th><th className="pr-3">Recipient</th><th className="pr-3">Email Type</th><th className="pr-3">Provider</th><th className="pr-3">Status</th><th className="pr-3">Retries</th><th>Action</th></tr></thead>
            <tbody>{res.data.map((r) => (
              <tr key={r.id} className="border-b">
                <td className="py-2 pr-3 whitespace-nowrap">{fmtDate(r.created_at)}</td><td className="pr-3">{r.recipient}</td><td className="pr-3">{r.email_type}</td><td className="pr-3">{r.provider || "—"}</td>
                <td className="pr-3"><StatusBadge tone={LOG_STATUS[r.status] || "gray"}>{r.status}</StatusBadge></td><td className="pr-3">{r.retry_count}</td>
                <td><button type="button" className="text-blue-700 underline" onClick={async () => { const d = await cfgRequest("get", `email/logs/detail?id=${r.id}`); if (d.ok) setDetail(d.data.data); }}>View Details</button></td>
              </tr>))}</tbody>
          </table>
        </div>
      )}
      {res && <div className="flex items-center justify-between mt-3 text-sm"><span>{res.total} entries · kept {res.retention_days} days · recipients are masked, bodies/OTPs are never stored</span>
        <span className="flex items-center gap-2"><button type="button" className={btn("gray")} disabled={page <= 1} onClick={() => setPage(page - 1)}>Prev</button>Page {page} / {pages}<button type="button" className={btn("gray")} disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button></span></div>}
      {detail && (
        <ConfirmModal title="Delivery log details" confirmLabel="Close" tone="gray" onCancel={() => setDetail(null)} onConfirm={() => setDetail(null)}>
          <dl className="grid grid-cols-3 gap-1 text-xs">
            {[["Status", detail.status], ["Recipient", detail.recipient], ["Type", detail.email_type], ["Template", detail.template_key], ["Provider", detail.provider], ["Environment", detail.environment], ["Requested", fmtDate(detail.requested_at)], ["Accepted", fmtDate(detail.sent_at)], ["Failed", fmtDate(detail.failed_at)], ["Retries", detail.retry_count], ["Error code", detail.error_code || "—"], ["Error", detail.error_message || "—"]].map(([k, v]) => <React.Fragment key={k}><dt className="font-semibold text-gray-600">{k}</dt><dd className="col-span-2 mb-0 break-words">{String(v)}</dd></React.Fragment>)}
          </dl>
          <p className="mt-2 text-xs text-gray-500">{detail.note} Failed OTP / reset e-mails are not retried: a new code is generated when the customer asks again.</p>
        </ConfirmModal>
      )}
    </Card>
  );
};

const Audit = () => {
  const [cfg, setCfg] = useState(null);
  const [ev, setEv] = useState(null);
  useEffect(() => {
    cfgRequest("get", "email/audit").then((r) => r.ok && setCfg(r.data.data));
    cfgRequest("get", "email/auth-events").then((r) => r.ok && setEv(r.data.data));
  }, []);
  return (
    <>
      <Card title="Configuration audit history (field names only — never values or secrets)">
        {!cfg ? <Spinner /> : cfg.length === 0 ? <div className="py-6 text-sm text-center text-gray-500">No changes recorded yet.</div> : (
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-gray-600 border-b"><th className="py-2 pr-3">When</th><th className="pr-3">Admin</th><th className="pr-3">Action</th><th className="pr-3">Target</th><th className="pr-3">Fields</th><th>Result</th></tr></thead>
            <tbody>{cfg.map((r, i) => <tr key={i} className="border-b"><td className="py-2 pr-3 whitespace-nowrap">{fmtDate(r.when)}</td><td className="pr-3">{r.actor}</td><td className="pr-3">{r.action}</td><td className="pr-3">{r.target}</td><td className="pr-3">{(r.changed_fields || []).join(", ") || "—"}</td><td><StatusBadge tone={r.ok ? "green" : "red"}>{r.ok ? "OK" : "Failed"}</StatusBadge></td></tr>)}</tbody></table></div>
        )}
      </Card>
      <Card title="Customer authentication events">
        {!ev ? <Spinner /> : ev.length === 0 ? <div className="py-6 text-sm text-center text-gray-500">No events yet.</div> : (
          <div className="overflow-x-auto"><table className="w-full text-sm"><thead><tr className="text-left text-gray-600 border-b"><th className="py-2 pr-3">When</th><th className="pr-3">Event</th><th className="pr-3">Method</th><th className="pr-3">Result</th><th>Reason</th></tr></thead>
            <tbody>{ev.map((r, i) => <tr key={i} className="border-b"><td className="py-2 pr-3 whitespace-nowrap">{fmtDate(r.when)}</td><td className="pr-3">{r.event}</td><td className="pr-3">{r.method}</td><td className="pr-3"><StatusBadge tone={r.result === "ok" ? "green" : "red"}>{r.result}</StatusBadge></td><td>{r.reason || "—"}</td></tr>)}</tbody></table></div>
        )}
      </Card>
    </>
  );
};

export default EmailSettings;
