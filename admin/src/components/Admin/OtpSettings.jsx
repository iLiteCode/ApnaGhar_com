import React, { useCallback, useEffect, useState } from "react";
import { CheckCircle2, MessageSquare, RefreshCw, ShieldCheck, Smartphone, XCircle } from "lucide-react";
import { cfgRequest, fmtDate } from "./configApi";
import { Banner, ConfirmModal, Field, SecretField, SettingsTabs, Spinner, StatusBadge, inputCls } from "./configUi";

// ApnaGhar console colours (indigo / navy), used by this page only
const btn = (tone = "indigo") =>
  `px-4 py-2 text-sm font-semibold rounded-lg shadow-sm transition-all duration-150 hover:shadow-md hover:-translate-y-px cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:translate-y-0 ${
    {
      indigo: "text-white bg-indigo-600 hover:bg-indigo-700",
      navy: "text-white bg-slate-800 hover:bg-slate-900",
      green: "text-white bg-emerald-600 hover:bg-emerald-700",
      red: "text-white bg-red-600 hover:bg-red-700",
      light: "text-indigo-700 bg-indigo-50 border border-indigo-200 hover:bg-indigo-100",
    }[tone]
  }`;
const TWOFACTOR_DEFAULTS = { environment: "sandbox", country_code: "+91", otp_length: 6, expiry_seconds: 300, max_attempts: 5, resend_cooldown_seconds: 60, daily_limit: 5 };

const EMPTY_SECRETS = { api_key: "", api_secret: "", account_sid: "", auth_token: "", twofactor_api_key: "" };
const NUMERIC = ["expiry_seconds", "max_attempts", "resend_cooldown_seconds", "daily_limit"];
const RULES = [
  ["expiry_seconds", "OTP Expiry Time (seconds)", 60, 3600],
  ["max_attempts", "Maximum OTP Attempts", 1, 10],
  ["resend_cooldown_seconds", "Resend Cooldown (seconds)", 30, 600],
  ["daily_limit", "Daily OTP Limit (per number)", 1, 100],
];
const STATUS_TONE = { sent: "green", verified: "green", failed: "red", rejected: "red", locked: "red", blocked: "red", expired: "amber", error: "amber" };
const STATUS_TEXT = { sent: "Accepted by provider", verified: "Verified", failed: "Send failed", rejected: "Wrong code", locked: "Locked", blocked: "Blocked", expired: "Expired / used", error: "Provider error" };
const PURPOSE = { register: "Sign up", login: "Login", password_set: "Set password", admin_test: "Admin test" };

const Card = ({ title, icon: Icon, action, children }) => (
  <section className="mb-4 bg-white border border-indigo-100 rounded-xl shadow-sm transition-shadow hover:shadow-md">
    <header className="flex flex-wrap items-center justify-between gap-2 px-5 py-3 border-b border-gray-100">
      <h5 className="flex items-center gap-2 m-0 text-base font-bold text-slate-800">
        {Icon && <Icon size={18} className="text-indigo-600" aria-hidden="true" />}
        {title}
      </h5>
      {action}
    </header>
    <div className="p-5">{children}</div>
  </section>
);

const Tile = ({ label, children, hint }) => (
  <div className="p-4 bg-white border border-indigo-100 rounded-xl shadow-sm transition-all hover:shadow-md hover:-translate-y-px">
    <div className="text-xs font-semibold tracking-wide text-gray-500 uppercase">{label}</div>
    <div className="mt-2 text-lg font-bold text-slate-800 break-words">{children}</div>
    {hint && <div className="mt-1 text-xs text-gray-500">{hint}</div>}
  </div>
);

const OtpSettings = () => {
  const [data, setData] = useState(null);
  const [form, setForm] = useState(null);
  const [numbers, setNumbers] = useState("");
  const [secrets, setSecrets] = useState(EMPTY_SECRETS);
  const [loadError, setLoadError] = useState("");
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");
  const [confirm, setConfirm] = useState(null);
  const [checks, setChecks] = useState(null);
  const [testMobile, setTestMobile] = useState("");
  const [testCode, setTestCode] = useState("");
  const [quickKey, setQuickKey] = useState("");
  const [sendResult, setSendResult] = useState(null);
  const [verifyResult, setVerifyResult] = useState(null);
  const [log, setLog] = useState({ data: [], total: 0, page: 1, page_size: 15, error: "" });

  const canEdit = !!data?.permissions?.can_edit;
  const configured = !!data?.configured;

  const applyData = useCallback((d) => {
    setData(d);
    setForm({ ...d.config });
    setNumbers((d.config.test_numbers || []).join(", "));
    setSecrets(EMPTY_SECRETS);
    if (d.config.provider === "2factor") setTestMobile((m) => m || (d.config.test_numbers?.[0] || "").replace(/^\+91/, ""));
  }, []);

  const load = useCallback(async () => {
    const r = await cfgRequest("get", "otp");
    if (!r.ok) return setLoadError(r.message);
    return applyData(r.data);
  }, [applyData]);

  const loadLogs = useCallback(async (page = 1) => {
    const r = await cfgRequest("get", `otp/logs?page=${page}`);
    if (!r.ok) return setLog((l) => ({ ...l, error: r.message }));
    setData((d) => (d ? { ...d, stats: r.data.stats } : d));
    return setLog({ ...r.data, error: "" });
  }, []);

  useEffect(() => {
    load().then(() => loadLogs(1));
  }, [load, loadLogs]);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const setSecret = (k) => (v) => setSecrets((s) => ({ ...s, [k]: v }));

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

  const chooseProvider = (e) => {
    const provider = e.target.value;
    setChecks(null);
    if (provider === "2factor" && data.config.provider !== "2factor") {
      setForm((f) => ({ ...f, ...TWOFACTOR_DEFAULTS, provider, template_name: f.template_name || data.twofactor.template_name, sender_id: data.twofactor.sender_id }));
      return;
    }
    setForm((f) => ({
      ...f,
      provider,
      environment: provider === "msg91" ? f.environment : "sandbox",
      expiry_seconds: provider === "twilio" ? Math.min(Number(f.expiry_seconds), 600) : f.expiry_seconds,
      max_attempts: provider === "twilio" ? Math.min(Number(f.max_attempts), 5) : f.max_attempts,
      otp_length: provider === "twilio" ? 6 : [4, 6].includes(Number(f.otp_length)) ? f.otp_length : 4,
    }));
  };

  const save = () =>
    run("save", async () => {
      const payload = { ...form, test_numbers: numbers };
      delete payload.account_type;
      delete payload.enabled; // only the Enable / Activate / Disable buttons change this
      NUMERIC.forEach((k) => (payload[k] = Number(payload[k])));
      payload.otp_length = Number(payload.otp_length);
      Object.entries(secrets).forEach(([k, v]) => v.trim() && (payload[k] = v.trim()));
      const r = await cfgRequest("post", "otp/save", payload);
      if (!r.ok) return setMsg({ kind: "error", text: r.message });
      applyData(r.data);
      setChecks(null);
      return setMsg({ kind: "success", text: r.data.message });
    });

  const testConnection = () =>
    run("test", async () => {
      const r = await cfgRequest("post", "otp/test");
      setMsg({ kind: r.ok ? "success" : "error", text: r.ok ? r.data.message : r.message });
      await load();
    });

  const verifyConfig = () =>
    run("verify", async () => {
      const r = await cfgRequest("post", "otp/verify_config");
      if (!r.ok) return setMsg({ kind: "error", text: r.message });
      setChecks(r.data);
      return load();
    });

  const setEnabled = (enabled) =>
    run("state", async () => {
      const r = await cfgRequest("post", "otp/state", { enabled });
      if (!r.ok) return setMsg({ kind: "error", text: r.message });
      applyData(r.data);
      setChecks(null); // the checklist described the previous state
      return setMsg({ kind: "success", text: r.data.message });
    });

  const sendTest = () => {
    if (!/^\d{10}$/.test(testMobile)) return setMsg({ kind: "error", text: "Enter a valid 10-digit mobile number." });
    const mock = data.config.provider === "mock";
    return setConfirm({
      title: mock ? "Create a mock OTP?" : "Send a real test OTP?",
      body: mock
        ? "No SMS is sent. The code appears in the delivery log, visible to Super Admins only."
        : `One real SMS will be requested for ${data.config.country_code} ${testMobile}. It uses your provider's trial balance or is charged by the provider.`,
      label: mock ? "Create mock OTP" : "Send test OTP",
      run: () =>
        run("send", async () => {
          setSendResult(null);
          setVerifyResult(null);
          const r = await cfgRequest("post", "otp/send_test", { mobile_number: testMobile });
          setTestCode("");
          setSendResult({ ok: r.ok, text: r.ok ? r.data.message : r.message });
          await loadLogs(1);
        }),
    });
  };

  // One step for 2Factor: authorise the number, save, activate and send. Uses the same APIs as the buttons below.
  const quickSend = () => {
    if (!/^[6-9]\d{9}$/.test(testMobile)) return setMsg({ kind: "error", text: "Enter a valid 10-digit mobile number." });
    const isTwofactor = data.config.provider === "2factor";
    const numberList = isTwofactor ? data.config.test_numbers || [] : [];
    const full = `+91${testMobile}`;
    const ready = isTwofactor && data.config.enabled && numberList.includes(full);
    return setConfirm({
      title: ready ? "Send a real test OTP?" : "Enable 2Factor and send a real OTP?",
      body: `${ready ? "" : `2Factor will be switched on for customers, limited to authorised test numbers (+91 ${testMobile} is included). `}One real SMS will be requested for +91 ${testMobile}. It uses your 2Factor SMS balance.`,
      label: ready ? "Send test OTP" : "Enable and send",
      run: () =>
        run("send", async () => {
          setSendResult(null);
          setVerifyResult(null);
          setTestCode("");
          const failed = (text) => setSendResult({ ok: false, text });
          if (!ready) {
            const payload = {
              ...(isTwofactor ? {} : { ...TWOFACTOR_DEFAULTS, template_name: data.twofactor.template_name, sender_id: data.twofactor.sender_id }),
              provider: "2factor",
              test_numbers: [...new Set([...numberList, full])],
              ...(quickKey.trim() ? { twofactor_api_key: quickKey.trim() } : {}),
            };
            let r = await cfgRequest("post", "otp/save", payload);
            if (!r.ok) return failed(r.message);
            setQuickKey("");
            if (!r.data.config.enabled) {
              r = await cfgRequest("post", "otp/state", { enabled: true });
              if (!r.ok) return failed(r.message);
            }
            applyData(r.data);
            setChecks(null);
          }
          const sent = await cfgRequest("post", "otp/send_test", { mobile_number: testMobile });
          setSendResult({ ok: sent.ok, text: sent.ok ? sent.data.message : sent.message });
          return loadLogs(1);
        }),
    });
  };

  const verifyTest = () =>
    run("check", async () => {
      const r = await cfgRequest("post", "otp/verify_test", { mobile_number: testMobile, otp: testCode });
      setVerifyResult({ ok: r.ok, text: r.ok ? r.data.message : r.message });
      await loadLogs(1);
    });

  const refreshBalance = () =>
    run("balance", async () => {
      const r = await cfgRequest("post", "otp/balance");
      if (!r.ok) return setMsg({ kind: "error", text: r.message });
      setData((d) => ({ ...d, balance: r.data.balance }));
      return setMsg({ kind: "success", text: r.data.message });
    });

  if (loadError || !data || !form)
    return (
      <div className="container-fluid mt-28 w-100">
        <SettingsTabs />
        {loadError ? <Banner kind="error">{loadError}</Banner> : <Spinner />}
      </div>
    );

  const saved = data.config;
  const providerLabel = (name) => (data.providers.find((p) => p.name === name) || {}).label || name;
  const twilio = form.provider === "twilio";
  const msg91 = form.provider === "msg91";
  const mock = form.provider === "mock";
  const twofactor = form.provider === "2factor";
  const savedTwofactor = saved.provider === "2factor";
  const allowlist = mock || twofactor || (twilio && (form.environment === "sandbox" || saved.account_type === "Trial"));
  const serviceOn = configured && saved.enabled;
  const conn = data.connection;
  const pages = Math.max(1, Math.ceil(log.total / log.page_size));
  const locked = !canEdit || !!busy;
  // the one-step panel: only where 2Factor may run, and never over another provider the admin has saved
  const easy = data.twofactor.allowed && (!configured || savedTwofactor);
  const hasKey = !!data.secrets.twofactor_api_key || data.twofactor.key_from_environment;

  const testCard = (
    <Card
    title="Live SMS Test"
    icon={MessageSquare}
    action={easy && <StatusBadge tone={savedTwofactor && saved.enabled ? "green" : "red"}>{savedTwofactor && saved.enabled ? "2Factor is ON" : "2Factor is OFF"}</StatusBadge>}
  >
      <p className="mb-3 text-sm text-gray-500">
        {easy
          ? "Type your mobile number and press the button. When the SMS arrives, type the code below and verify it."
          : "Uses the saved settings. A provider accepting the request is not proof of delivery: check the phone, then verify the code here."}
      </p>
      {easy && !hasKey && (
        <input type="password" autoComplete="off" className={`${inputCls} max-w-md mb-2`} aria-label="API key for quick setup" placeholder="Paste your 2Factor API key" value={quickKey} onChange={(e) => setQuickKey(e.target.value)} disabled={!canEdit} />
      )}
      <div className="flex flex-wrap gap-2 mb-2">
        <input className="w-20 px-3 py-2 text-sm text-gray-500 bg-gray-100 border border-gray-300 rounded-md" aria-label="Country code" value={easy ? "+91" : saved.country_code} disabled />
        <input className={`${inputCls} max-w-xs`} aria-label="Test mobile number" placeholder="10-digit mobile number" inputMode="numeric" value={testMobile} onChange={(e) => setTestMobile(e.target.value.replace(/\D/g, "").slice(0, 10))} disabled={!canEdit || (!configured && !easy)} />
        <button type="button" className={btn("indigo")} disabled={locked || (!configured && !easy)} onClick={easy ? quickSend : sendTest}>
          {busy === "send" ? "Sending…" : easy && !(savedTwofactor && saved.enabled) ? "Enable 2Factor & Send OTP" : "Send Test OTP"}
        </button>
      </div>
      <div className="flex flex-wrap gap-2 mb-3">
        <input className={`${inputCls} max-w-xs`} aria-label="Code received" placeholder="Code received" inputMode="numeric" value={testCode} onChange={(e) => setTestCode(e.target.value.replace(/\D/g, "").slice(0, 8))} disabled={!canEdit || (!configured && !easy)} />
        <button type="button" className={btn("navy")} disabled={locked || !configured || testCode.length < 4 || testMobile.length !== 10} onClick={verifyTest}>{busy === "check" ? "Verifying…" : "Verify Test OTP"}</button>
      </div>
      <dl className="m-0 text-sm">
        {[["SMS request status", sendResult], ["Verification result", verifyResult]].map(([label, result]) => (
          <div key={label} className="flex flex-wrap gap-2 py-1">
            <dt className="font-semibold text-slate-700">{label}:</dt>
            <dd className={`m-0 ${!result ? "text-gray-400" : result.ok ? "text-emerald-700" : "text-red-700"}`} role="status">{result ? result.text : "Not tried yet"}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );

  return (
    <div className="container-fluid mt-28 w-100">
      <SettingsTabs />
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <h4 className="m-0 text-xl font-bold text-slate-800">Mobile OTP Settings</h4>
          <p className="m-0 text-sm text-gray-500">SMS verification for customer sign up and login.</p>
        </div>
        <button
          type="button"
          className={btn(serviceOn ? "red" : "green")}
          disabled={locked || !configured}
          onClick={() =>
            serviceOn
              ? setConfirm({ title: "Disable the OTP service?", body: "Customers will not be able to receive OTPs until it is enabled again.", label: "Disable OTP service", tone: "red", run: () => setEnabled(false) })
              : setEnabled(true)
          }
        >
          {serviceOn ? "Disable OTP Service" : savedTwofactor ? "Activate 2Factor" : "Enable OTP Service"}
        </button>
      </div>

      {msg && <Banner kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Banner>}
      {!data.encryption_configured && <Banner kind="error">The server has no encryption key (CONFIG_ENCRYPTION_KEY), so credentials cannot be saved.</Banner>}
      {!canEdit && <Banner kind="warn">You can view this page, but only a Super Admin can change or test OTP settings.</Banner>}
      {!configured && <Banner kind="info">Nothing is saved yet: OTPs use the MSG91 key built into the server. Save a configuration to manage them here.</Banner>}
      {configured && data.allowlist_only && (
        <Banner kind="warn">
          <strong>Testing mode:</strong> mobile OTP works only for the {saved.test_numbers.length} authorised test number(s). Other customers cannot sign up or log in by mobile; e-mail sign in is not affected.
        </Banner>
      )}

      {easy && testCard}

      <h5 className="mb-2 text-sm font-bold tracking-wide text-indigo-700 uppercase">Provider Overview</h5>
      <div className="grid grid-cols-1 gap-3 mb-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile label="Active Provider">{providerLabel(saved.provider)}</Tile>
        <Tile label="OTP Service Status">
          {!configured ? <StatusBadge tone="blue">Server default</StatusBadge> : <StatusBadge tone={serviceOn ? "green" : "red"}>{serviceOn ? "Enabled" : "Disabled"}</StatusBadge>}
        </Tile>
        <Tile label="Connection Status" hint={conn ? fmtDate(conn.at) : "Press Test Connection"}>
          <StatusBadge tone={!conn ? "gray" : conn.ok ? "green" : "red"}>{!conn ? "Not tested" : conn.ok ? (["twilio", "2factor"].includes(saved.provider) ? "Connected" : "Configured") : "Failed"}</StatusBadge>
        </Tile>
        <Tile label="Approved Template Name" hint={savedTwofactor ? `Sender ${saved.sender_id}` : undefined}>{savedTwofactor ? saved.template_name : saved.provider === "msg91" ? saved.template_id || "—" : "—"}</Tile>
        <Tile label="SMS Balance" hint={data.balance ? `Checked ${fmtDate(data.balance.at)}` : savedTwofactor ? "Press Refresh Balance" : "2Factor only"}>{data.balance ? data.balance.value : "—"}</Tile>
        <Tile label="Environment" hint={data.development ? "Server: local development" : "Server: production"}>
          {saved.provider === "mock" ? "Mock (local)" : savedTwofactor ? "Local Testing" : saved.environment === "sandbox" ? "Sandbox / Trial" : "Production"}
        </Tile>
        <Tile label="Last Updated">{configured ? fmtDate(data.updated_at) : "—"}</Tile>
        <Tile label="Updated By">{(configured && data.updated_by) || "—"}</Tile>
      </div>
      <div className="grid grid-cols-1 gap-3 mb-4 sm:grid-cols-3">
        <Tile label="SMS Sent Count" hint={`${data.stats.sms_sent.today} today · ${data.stats.send_failed.total} failed sends · ${data.stats.mock_sent.total} mock`}>{data.stats.sms_sent.total}</Tile>
        <Tile label="Successful Verifications" hint={`${data.stats.verified.today} today`}>{data.stats.verified.total}</Tile>
        <Tile label="Failed Verifications" hint={`${data.stats.verify_failed.today} today`}>{data.stats.verify_failed.total}</Tile>
      </div>

      <Card title="API Configuration" icon={Smartphone}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="SMS Provider">
            <select className={inputCls} value={form.provider} onChange={chooseProvider} disabled={!canEdit}>
              {data.providers.map((p) => <option key={p.name} value={p.name} disabled={!p.available}>{p.label}</option>)}
            </select>
          </Field>
          <Field label="Provider Environment" help={twilio ? "Sandbox / Trial sends only to the authorised test numbers." : twofactor ? "Real SMS, authorised test numbers only. Production is disabled." : undefined}>
            <select className={inputCls} value={form.environment} onChange={set("environment")} disabled={!canEdit || mock || twofactor}>
              <option value="sandbox">{twofactor ? "Local Testing" : "Sandbox / Trial"}</option>
              <option value="production">Production</option>
            </select>
          </Field>

          {twilio && (
            <>
              <SecretField label="Account SID" value={secrets.account_sid} onChange={setSecret("account_sid")} savedMask={data.secrets.twilio_account_sid} disabled={!canEdit} placeholder="AC…" />
              <SecretField label="Auth Token" value={secrets.auth_token} onChange={setSecret("auth_token")} savedMask={data.secrets.twilio_auth_token} disabled={!canEdit} help="Encrypted on the server and never shown again." />
              <Field label="Verify Service SID" help="Twilio Console > Verify > Services">
                <input className={inputCls} value={form.verify_service_sid} onChange={set("verify_service_sid")} disabled={!canEdit} placeholder="VA…" spellCheck={false} />
              </Field>
            </>
          )}
          {twofactor && (
            <>
              <SecretField
                label="2Factor API Key"
                value={secrets.twofactor_api_key}
                onChange={setSecret("twofactor_api_key")}
                savedMask={data.secrets.twofactor_api_key}
                disabled={!canEdit}
                help={data.twofactor.key_from_environment ? "A key is set in the server environment. A key typed here replaces it." : "Encrypted on the server and never shown again."}
              />
              <Field label="API Base URL" help="Fixed: requests go only to the official 2Factor host."><input className={inputCls} value={data.twofactor.base_url} disabled /></Field>
              <Field label="Template Name" help="The approved OTP template in your 2Factor account."><input className={inputCls} value={form.template_name} onChange={set("template_name")} disabled={!canEdit} spellCheck={false} /></Field>
              <Field label="Sender ID" help="The approved header. 2Factor applies it through the template."><input className={inputCls} value={form.sender_id} onChange={set("sender_id")} disabled={!canEdit} maxLength={6} /></Field>
            </>
          )}
          {msg91 && (
            <>
              <SecretField label="API Key (authkey)" value={secrets.api_key} onChange={setSecret("api_key")} savedMask={data.secrets.api_key} disabled={!canEdit} help="Never shown again after saving." />
              <SecretField label="API Secret (optional)" value={secrets.api_secret} onChange={setSecret("api_secret")} savedMask={data.secrets.api_secret} disabled={!canEdit} />
              <Field label="Template ID"><input className={inputCls} value={form.template_id} onChange={set("template_id")} disabled={!canEdit} /></Field>
              <Field label="Template variable name"><input className={inputCls} value={form.template_variable} onChange={set("template_variable")} disabled={!canEdit} /></Field>
              <Field label="API Base URL"><input className={inputCls} value={form.base_url} onChange={set("base_url")} disabled={!canEdit} /></Field>
              <Field label="Sender ID"><input className={inputCls} value={form.sender_id} onChange={set("sender_id")} disabled={!canEdit} /></Field>
              <Field label="DLT Entity ID"><input className={inputCls} value={form.dlt_entity_id} onChange={set("dlt_entity_id")} disabled={!canEdit} /></Field>
              <Field label="DLT Template ID"><input className={inputCls} value={form.dlt_template_id} onChange={set("dlt_template_id")} disabled={!canEdit} /></Field>
            </>
          )}

          <Field label="Country Code"><input className={inputCls} value={form.country_code} onChange={set("country_code")} disabled={!canEdit || twofactor} /></Field>
          <Field label="OTP Length" help={twilio ? "Read from your Twilio Verify service when you save." : twofactor ? "Must match the SMS you receive: 2Factor AUTOGEN sends 6 digits, AUTOGEN3 sends 4." : undefined}>
            {twilio ? (
              <input className={inputCls} value={`${form.otp_length} digits`} disabled />
            ) : (
              <select className={inputCls} value={form.otp_length} onChange={set("otp_length")} disabled={!canEdit}>
                <option value={4}>4 digits</option>
                <option value={6}>6 digits</option>
              </select>
            )}
          </Field>
          {allowlist && (
            <Field className="md:col-span-2" label="Authorised test mobile numbers" help={twilio ? "Comma separated. Each must also be a Verified Caller ID in your Twilio trial account." : twofactor ? "Comma separated. Real SMS are sent only to these numbers." : "Comma separated. Use test accounts only."}>
              <input className={inputCls} value={numbers} onChange={(e) => setNumbers(e.target.value)} disabled={!canEdit} placeholder="9876543210, 9812345678" />
            </Field>
          )}
        </div>
        {twilio && (
          <p className="mt-3 mb-0 text-xs text-gray-500">
            A Twilio free trial is for testing: it has a limited credit and sends only to verified numbers. SMS is not unlimited or free. ApnaGhar never upgrades the account, buys credit or switches to a paid fallback.
          </p>
        )}
      </Card>

      <Card title="OTP Security Rules" icon={ShieldCheck}>
        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          {RULES.map(([k, label, lo, hi]) => {
            const max = twilio && k === "expiry_seconds" ? 600 : twilio && k === "max_attempts" ? 5 : hi;
            return (
              <Field key={k} label={label} help={`${lo} – ${max}`}>
                <input type="number" min={lo} max={max} className={inputCls} value={form[k]} onChange={set(k)} disabled={!canEdit} />
              </Field>
            );
          })}
        </div>
        <p className="mt-3 mb-0 text-xs text-gray-500">Always on: each code works once, codes are never returned by the API, there is no universal test code, and requests are limited per number and per network.</p>
      </Card>

      {configured && form.provider !== saved.provider && <Banner kind="info">Save Configuration first: the buttons below still use the saved provider ({providerLabel(saved.provider)}).</Banner>}
      <div className="flex flex-wrap gap-2 mb-4">
        <button type="button" className={btn("indigo")} disabled={locked} onClick={save}>{busy === "save" ? "Saving…" : "Save Configuration"}</button>
        <button type="button" className={btn("navy")} disabled={locked || !Object.values(secrets).some((v) => v.trim())} onClick={save} title="Type the new credentials above first">{twofactor ? "Update API Key" : "Update API Credentials"}</button>
        <button type="button" className={btn("light")} disabled={locked || !configured} onClick={verifyConfig}>{busy === "verify" ? "Checking…" : "Verify Configuration"}</button>
        <button type="button" className={btn("light")} disabled={locked || !configured} onClick={testConnection}>{busy === "test" ? "Testing…" : "Test Connection"}</button>
        {savedTwofactor && <button type="button" className={btn("light")} disabled={locked} onClick={refreshBalance}>{busy === "balance" ? "Reading…" : "Refresh Balance"}</button>}
        {configured && !serviceOn && <button type="button" className={btn("green")} disabled={locked} onClick={() => setEnabled(true)}>{savedTwofactor ? "Activate 2Factor" : "Activate Provider"}</button>}
      </div>

      {checks && (
        <Card title={checks.all_ok ? "Configuration verified" : "Configuration needs attention"} icon={CheckCircle2}>
          <ul className="pl-0 mb-2 list-none">
            {checks.checks.map((c) => (
              <li key={c.name} className="flex items-center gap-2 py-1 text-sm text-gray-700">
                {c.ok ? <CheckCircle2 size={16} className="text-green-600" aria-label="Passed" /> : <XCircle size={16} className="text-red-600" aria-label="Failed" />}
                {c.name}
              </li>
            ))}
          </ul>
          <p className="m-0 text-xs text-gray-500">{checks.detail}</p>
        </Card>
      )}

      {!easy && testCard}

      <Card
        title="OTP Delivery Logs"
        icon={MessageSquare}
        action={
          <button type="button" className="flex items-center gap-1 px-3 py-1 text-sm text-gray-700 bg-gray-100 border border-gray-300 rounded-md hover:bg-gray-200" onClick={() => loadLogs(log.page)}>
            <RefreshCw size={14} aria-hidden="true" /> Refresh
          </button>
        }
      >
        {log.error && <Banner kind="error">{log.error}</Banner>}
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead>
              <tr className="text-xs text-gray-500 uppercase border-b">
                {["Time", "Mobile", "Action", "Purpose", "Provider", "Status", "Details"].map((h) => <th key={h} className="px-2 py-2 whitespace-nowrap">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {log.data.length === 0 && <tr><td colSpan={7} className="px-2 py-6 text-center text-gray-500">No OTP activity yet.</td></tr>}
              {log.data.map((r, i) => (
                <tr key={`${r.at}-${i}`} className="border-b border-gray-100">
                  <td className="px-2 py-2 whitespace-nowrap">{fmtDate(r.at)}</td>
                  <td className="px-2 py-2 whitespace-nowrap">{r.to}</td>
                  <td className="px-2 py-2">{r.event === "send" ? "Send" : "Verify"}</td>
                  <td className="px-2 py-2 whitespace-nowrap">{PURPOSE[r.purpose] || r.purpose}</td>
                  <td className="px-2 py-2">{r.provider}</td>
                  <td className="px-2 py-2 whitespace-nowrap"><StatusBadge tone={STATUS_TONE[r.status] || "gray"}>{STATUS_TEXT[r.status] || r.status}</StatusBadge></td>
                  <td className="px-2 py-2 text-xs text-gray-600 break-all">{r.mock_code ? `Mock code: ${r.mock_code}` : r.error || r.reference}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="flex items-center justify-between mt-3 text-sm text-gray-600">
          <span>{log.total} entries · page {log.page} of {pages}</span>
          <span className="flex gap-2">
            <button type="button" className={btn("light")} disabled={log.page <= 1} onClick={() => loadLogs(log.page - 1)}>Previous</button>
            <button type="button" className={btn("light")} disabled={log.page >= pages} onClick={() => loadLogs(log.page + 1)}>Next</button>
          </span>
        </div>
      </Card>

      {confirm && (
        <ConfirmModal title={confirm.title} confirmLabel={confirm.label} tone={confirm.tone || "amber"} busy={!!busy} onCancel={() => setConfirm(null)} onConfirm={confirm.run}>
          {confirm.body}
        </ConfirmModal>
      )}
    </div>
  );
};

export default OtpSettings;
