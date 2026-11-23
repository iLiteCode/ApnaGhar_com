import React, { useCallback, useEffect, useState } from "react";
import { cfgRequest, fmtDate } from "./configApi";
import { Banner, ConfirmModal, Field, SecretField, SettingsTabs, Spinner, StatusBadge, btn, inputCls } from "./configUi";

const NUMERIC = ["expiry_seconds", "max_attempts", "resend_cooldown_seconds", "daily_limit"];
const RANGES = { expiry_seconds: [60, 3600], max_attempts: [1, 10], resend_cooldown_seconds: [0, 600], daily_limit: [1, 100] };

const Toggle = ({ label, checked, onChange, disabled, warn }) => (
  <label className="flex items-start gap-2 text-sm text-gray-700">
    <input type="checkbox" className="mt-1" checked={!!checked} onChange={(e) => onChange(e.target.checked)} disabled={disabled} />
    <span>
      {label}
      {warn && checked && <span className="block text-xs text-amber-700">{warn}</span>}
    </span>
  </label>
);

const OtpSettings = () => {
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");
  const [confirm, setConfirm] = useState(null);
  const [form, setForm] = useState(null);
  const [secrets, setSecrets] = useState({ api_key: "", api_secret: "" });
  const [testMobile, setTestMobile] = useState("");

  const canEdit = !!data?.permissions?.can_edit;
  const configured = !!data?.configured;

  const applyData = useCallback((d) => {
    setData(d);
    setForm({ ...(d.configured ? d.config : d.defaults) });
    setSecrets({ api_key: "", api_secret: "" });
  }, []);

  const load = useCallback(async () => {
    const r = await cfgRequest("get", "otp");
    if (!r.ok) return setLoadError(r.message);
    return applyData(r.data);
  }, [applyData]);

  useEffect(() => {
    load();
  }, [load]);

  const set = (k) => (v) => setForm((f) => ({ ...f, [k]: v }));

  const run = async (name, fn) => {
    setBusy(name);
    setMsg(null);
    try {
      await fn();
    } finally {
      setBusy("");
      setConfirm(null);
    }
  };

  const validate = (needKey) => {
    if (!form.template_id?.trim()) return "Template ID (the provider's flow template) is required.";
    if ((needKey || !configured) && !secrets.api_key.trim()) return "API key is required.";
    if (!/^https:\/\//.test(form.base_url || "")) return "API Base URL must start with https://";
    for (const k of NUMERIC) {
      const v = Number(form[k]);
      const [lo, hi] = RANGES[k];
      if (!Number.isInteger(v) || v < lo || v > hi) return `${k.replace(/_/g, " ")} must be a whole number between ${lo} and ${hi}.`;
    }
    return "";
  };

  const save = (needKey) => {
    const problem = validate(needKey);
    if (problem) return setMsg({ kind: "error", text: problem });
    return run("save", async () => {
      const payload = { ...form, api_key: secrets.api_key.trim(), api_secret: secrets.api_secret.trim() };
      NUMERIC.forEach((k) => (payload[k] = Number(payload[k])));
      const r = await cfgRequest("post", "otp/save", payload);
      if (r.ok) {
        applyData(r.data);
        setMsg({ kind: "success", text: r.data.message });
      } else setMsg({ kind: "error", text: r.message });
    });
  };

  const check = (label) =>
    run("check", async () => {
      const r = await cfgRequest("post", "otp/test");
      setMsg({ kind: r.ok ? "success" : "error", text: r.ok ? `${label}: ${r.data.message}` : r.message });
    });

  const sendTest = () => {
    if (!/^\d{10}$/.test(testMobile.trim())) return setMsg({ kind: "error", text: "Enter a valid 10-digit mobile number." });
    return setConfirm({
      title: "Send a real test OTP?",
      body: `One real SMS will be sent through the saved provider settings to ${testMobile.trim()}. This may be charged by the provider.`,
      label: "Send test OTP",
      tone: "amber",
      run: () =>
        run("send", async () => {
          const r = await cfgRequest("post", "otp/send_test", { mobile_number: testMobile.trim(), country_code: "+91" });
          setMsg({ kind: r.ok ? "success" : "error", text: r.ok ? r.data.message : r.message });
        }),
    });
  };

  const setEnabled = (enabled) =>
    run("state", async () => {
      const r = await cfgRequest("post", "otp/state", { enabled });
      if (r.ok) {
        applyData(r.data);
        setMsg({ kind: "success", text: r.data.message });
      } else setMsg({ kind: "error", text: r.message });
    });

  if (loadError)
    return (
      <div className="container-fluid mt-28 w-100">
        <SettingsTabs />
        <Banner kind="error">{loadError}</Banner>
      </div>
    );
  if (!data || !form)
    return (
      <div className="container-fluid mt-28 w-100">
        <SettingsTabs />
        <Spinner />
      </div>
    );

  return (
    <div className="container-fluid mt-28 w-100">
      <SettingsTabs />
      <div className="p-4 bg-white border rounded shadow-lg">
        <h4 className="mb-3 text-lg font-bold text-gray-800">Mobile OTP Configuration</h4>

        {msg && <Banner kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Banner>}
        {!data.encryption_configured && <Banner kind="error">The server has no encryption key (CONFIG_ENCRYPTION_KEY), so credentials cannot be saved. Ask your administrator to set it.</Banner>}
        {!canEdit && <Banner kind="warn">You can view this page but only a superuser can change OTP settings.</Banner>}
        {!configured && <Banner kind="info">OTP messages are currently sent with the provider settings built into the server. Save a configuration below to manage them from here; the saved settings take over immediately and the OTP limits below start to apply.</Banner>}

        <div className="grid grid-cols-1 gap-3 mb-4 md:grid-cols-4">
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Provider Status</div><div className="mt-1">{configured ? <StatusBadge tone={data.provider_status === "enabled" ? "green" : "red"}>{data.provider_status === "enabled" ? "Enabled" : "Disabled"}</StatusBadge> : <StatusBadge tone="blue">Server default (legacy)</StatusBadge>}</div></div>
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Provider</div><div className="mt-1 text-sm font-semibold">{(data.providers.find((p) => p.name === form.provider) || {}).label || form.provider}</div></div>
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Last Updated</div><div className="mt-1 text-sm font-semibold">{configured ? fmtDate(data.updated_at) : "—"}</div></div>
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Last Updated By</div><div className="mt-1 text-sm font-semibold">{(configured && data.updated_by) || "—"}</div></div>
        </div>

        <div className="flex flex-wrap gap-2 mb-5">
          <button type="button" className={btn(form.enabled ? "red" : "green")} disabled={!canEdit || !!busy || !configured} onClick={() => (data.provider_status === "enabled" ? setConfirm({ title: "Disable the OTP service?", body: "Customers will not be able to receive OTPs (registration and login) until it is enabled again.", label: "Disable OTP service", tone: "red", run: () => setEnabled(false) }) : setEnabled(true))}>
            {configured && data.provider_status === "enabled" ? "Disable OTP Service" : "Enable OTP Service"}
          </button>
          <button type="button" className={btn("gray")} disabled={!canEdit || !!busy || !configured} onClick={() => check("Test SMS connection")}>Test SMS Connection</button>
          <button type="button" className={btn("amber")} disabled={!canEdit || !!busy || !configured} onClick={() => check("Verify configuration")}>Verify Configuration</button>
        </div>

        <div className="p-4 mb-5 border rounded">
          <h5 className="mb-3 text-base font-bold text-gray-700">Provider</h5>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="SMS Provider Name">
              <select className={inputCls} value={form.provider} onChange={(e) => set("provider")(e.target.value)} disabled={!canEdit}>
                {data.providers.map((p) => <option key={p.name} value={p.name}>{p.label}</option>)}
              </select>
            </Field>
            <Field label="Provider Environment">
              <select className={inputCls} value={form.environment} onChange={(e) => set("environment")(e.target.value)} disabled={!canEdit}>
                <option value="production">Production</option>
                <option value="sandbox">Sandbox</option>
              </select>
            </Field>
            <SecretField label="API Key (authkey)" value={secrets.api_key} onChange={(v) => setSecrets((s) => ({ ...s, api_key: v }))} savedMask={data.has_api_key ? data.api_key_masked : ""} disabled={!canEdit} help="Never shown again after saving." />
            <SecretField label="API Secret (if your provider uses one)" value={secrets.api_secret} onChange={(v) => setSecrets((s) => ({ ...s, api_secret: v }))} savedMask={data.has_api_secret ? data.api_secret_masked : ""} disabled={!canEdit} />
            <Field label="Template ID" help="The provider's flow template used for OTP messages."><input className={inputCls} value={form.template_id} onChange={(e) => set("template_id")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="Template variable name" help="The variable in the template that receives the OTP (MSG91 default: var)."><input className={inputCls} value={form.template_variable} onChange={(e) => set("template_variable")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="API Base URL"><input className={inputCls} value={form.base_url} onChange={(e) => set("base_url")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="Sender ID" help="Stored for reference; MSG91 flow templates carry sender details configured in the MSG91 dashboard."><input className={inputCls} value={form.sender_id} onChange={(e) => set("sender_id")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="DLT Entity ID"><input className={inputCls} value={form.dlt_entity_id} onChange={(e) => set("dlt_entity_id")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="DLT Template ID"><input className={inputCls} value={form.dlt_template_id} onChange={(e) => set("dlt_template_id")(e.target.value)} disabled={!canEdit} /></Field>
          </div>
        </div>

        <div className="p-4 mb-5 border rounded">
          <h5 className="mb-3 text-base font-bold text-gray-700">OTP rules</h5>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <Field label="OTP Expiry Time (seconds)" help="60 – 3600"><input type="number" className={inputCls} value={form.expiry_seconds} onChange={(e) => set("expiry_seconds")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="OTP Length" help="The customer app currently supports 4 digits.">
              <select className={inputCls} value={form.otp_length} onChange={(e) => set("otp_length")(Number(e.target.value))} disabled={!canEdit}>
                <option value={4}>4 digits</option>
                <option value={5} disabled>5 digits (not supported yet)</option>
                <option value={6} disabled>6 digits (not supported yet)</option>
              </select>
            </Field>
            <Field label="Maximum OTP Attempts" help="1 – 10 wrong tries per OTP"><input type="number" className={inputCls} value={form.max_attempts} onChange={(e) => set("max_attempts")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="Resend OTP Cooldown (seconds)" help="0 – 600"><input type="number" className={inputCls} value={form.resend_cooldown_seconds} onChange={(e) => set("resend_cooldown_seconds")(e.target.value)} disabled={!canEdit} /></Field>
            <Field label="Daily OTP Limit (per mobile number)" help="1 – 100"><input type="number" className={inputCls} value={form.daily_limit} onChange={(e) => set("daily_limit")(e.target.value)} disabled={!canEdit} /></Field>
          </div>
          <div className="grid grid-cols-1 gap-3 mt-4 md:grid-cols-2">
            <Toggle label="Return the OTP in the API response (testing only)" checked={form.return_otp_in_response} onChange={set("return_otp_in_response")} disabled={!canEdit} warn="Insecure: anyone calling the API can read the code. Switch off for production if no client depends on it." />
            <Toggle label="Accept the built-in test code 0001" checked={form.allow_test_otp_bypass} onChange={set("allow_test_otp_bypass")} disabled={!canEdit} warn="Insecure: lets anyone log in or verify any number with 0001. Switch off for production." />
          </div>
        </div>

        <div className="flex flex-wrap gap-2 mb-5">
          <button type="button" className={btn("blue")} disabled={!canEdit || !!busy} onClick={() => save(false)}>{busy === "save" ? "Saving…" : "Save Configuration"}</button>
          <button type="button" className={btn("green")} disabled={!canEdit || !!busy || !secrets.api_key.trim()} onClick={() => save(true)} title="Type a new API key above first">Update API Credentials</button>
        </div>

        <div className="p-4 border rounded">
          <h5 className="mb-2 text-base font-bold text-gray-700">Send Test OTP</h5>
          <p className="mb-3 text-xs text-gray-500">Sends one real SMS through the SAVED settings. This is the only way to prove the key and template work end to end.</p>
          <div className="flex flex-wrap gap-2">
            <input className={`${inputCls} max-w-xs`} placeholder="10-digit mobile number" value={testMobile} onChange={(e) => setTestMobile(e.target.value.replace(/\D/g, "").slice(0, 10))} disabled={!canEdit || !configured} inputMode="numeric" />
            <button type="button" className={btn("amber")} disabled={!canEdit || !!busy || !configured} onClick={sendTest}>{busy === "send" ? "Sending…" : "Send Test OTP"}</button>
          </div>
        </div>
      </div>

      {confirm && (
        <ConfirmModal title={confirm.title} confirmLabel={confirm.label} tone={confirm.tone} busy={!!busy} onCancel={() => setConfirm(null)} onConfirm={confirm.run}>
          {confirm.body}
        </ConfirmModal>
      )}
    </div>
  );
};

export default OtpSettings;
