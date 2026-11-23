import React, { useCallback, useEffect, useState } from "react";
import { cfgRequest, fmtDate, webhookUrl } from "./configApi";
import { Banner, ConfirmModal, Field, SecretField, SettingsTabs, Spinner, StatusBadge, btn, inputCls } from "./configUi";

const STATUS = {
  active: { tone: "green", label: "Active" },
  disabled: { tone: "red", label: "Disabled" },
  not_configured: { tone: "amber", label: "Not configured" },
  legacy_settings: { tone: "blue", label: "Using server settings (legacy)" },
};

const RazorpaySettings = () => {
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [msg, setMsg] = useState(null); // {kind, text}
  const [busy, setBusy] = useState("");
  const [confirm, setConfirm] = useState(null); // {title, body, label, tone, requireCheck, run}
  const [verify, setVerify] = useState(null);
  const [form, setForm] = useState({ environment: "test", key_id: "", key_secret: "", webhook_secret: "", currency: "INR", activate: false });

  const canEdit = !!data?.permissions?.can_edit;
  const envInfo = data?.environments?.[form.environment] || { configured: false };
  const state = data?.state;

  const applyData = useCallback((d, keepEnv) => {
    setData(d);
    setForm((f) => {
      const env = keepEnv || f.environment;
      return { ...f, environment: env, key_id: d.environments?.[env]?.key_id || "", key_secret: "", webhook_secret: "", currency: d.state?.currency || "INR", activate: false };
    });
  }, []);

  const load = useCallback(async () => {
    const r = await cfgRequest("get", "razorpay");
    if (!r.ok) {
      setLoadError(r.message);
      return;
    }
    applyData(r.data);
  }, [applyData]);

  useEffect(() => {
    load();
  }, [load]);

  const switchEnv = (env) =>
    setForm((f) => ({ ...f, environment: env, key_id: data?.environments?.[env]?.key_id || "", key_secret: "", webhook_secret: "", activate: false }));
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

  const validateForm = (needSecret) => {
    if (!form.key_id.trim()) return "Razorpay Key ID is required.";
    if (!/^rzp_(test|live)_/.test(form.key_id.trim())) return "Key ID must start with rzp_test_ or rzp_live_.";
    if (!form.key_id.trim().startsWith(`rzp_${form.environment}_`)) return `A ${form.environment} Key ID must start with rzp_${form.environment}_.`;
    const changedId = form.key_id.trim() !== (envInfo.key_id || "");
    if ((needSecret || changedId || !envInfo.configured) && !form.key_secret.trim()) return "Key Secret is required (a new or changed Key ID needs its secret).";
    if (!/^[A-Za-z]{3}$/.test(form.currency.trim())) return "Currency must be a 3-letter code such as INR.";
    return "";
  };

  const doSave = (confirmLive) =>
    run("save", async () => {
      const r = await cfgRequest("post", "razorpay/save", { ...form, key_id: form.key_id.trim(), key_secret: form.key_secret.trim(), webhook_secret: form.webhook_secret.trim(), confirm_live: confirmLive });
      if (r.ok) {
        applyData(r.data, form.environment);
        setMsg({ kind: "success", text: r.data.message });
      } else setMsg({ kind: "error", text: r.message });
    });

  const save = (needSecret) => {
    const problem = validateForm(needSecret);
    if (problem) return setMsg({ kind: "error", text: problem });
    if (form.environment === "live") {
      return setConfirm({
        title: "Change LIVE Razorpay credentials?",
        body: "These credentials process real customer payments. They are checked with Razorpay first; if Razorpay rejects them nothing is changed.",
        label: "Save live credentials",
        tone: "red",
        requireCheck: "I understand this affects real payments.",
        run: () => doSave(true),
      });
    }
    return doSave(false);
  };

  const testConnection = () =>
    run("test", async () => {
      const typed = form.key_id.trim() && form.key_secret.trim();
      const r = await cfgRequest("post", "razorpay/test", typed ? { key_id: form.key_id.trim(), key_secret: form.key_secret.trim(), environment: form.environment } : { environment: form.environment });
      setMsg({ kind: r.ok ? "success" : "error", text: r.ok ? `${r.data.message} (${typed ? "the values you typed" : `stored ${form.environment} credentials`}; nothing was saved)` : r.message });
    });

  const setEnabled = (enabled) =>
    run("state", async () => {
      const r = await cfgRequest("post", "razorpay/state", { enabled });
      if (r.ok) {
        applyData(r.data, form.environment);
        setMsg({ kind: "success", text: r.data.message });
      } else setMsg({ kind: "error", text: r.message });
    });

  const useEnvironment = (env, confirmLive) =>
    run("state", async () => {
      const r = await cfgRequest("post", "razorpay/state", { active_environment: env, confirm_live: confirmLive });
      if (r.ok) {
        applyData(r.data, form.environment);
        setMsg({ kind: "success", text: `New payments now use the ${env} credentials.` });
      } else setMsg({ kind: "error", text: r.message });
    });

  const askUse = (env) =>
    env === "live"
      ? setConfirm({ title: "Switch new payments to LIVE?", body: "From now on new payment orders are created with the live credentials and charge real money. Orders already created keep verifying.", label: "Use live", tone: "red", requireCheck: "I understand customers will be charged real money.", run: () => useEnvironment("live", true) })
      : useEnvironment(env, false);

  const verifyConfig = () =>
    run("verify", async () => {
      const r = await cfgRequest("post", "razorpay/verify");
      if (r.ok) setVerify(r.data);
      else setMsg({ kind: "error", text: r.message });
    });

  // ---- explanations instead of silent grey buttons ----
  const warn = (text) => setMsg({ kind: "warn", text });
  const legacy = !!state?.using_legacy_settings;
  const roleHint = data?.viewer
    ? `You are logged in as "${data.viewer.username}" (${data.viewer.is_superuser ? "superuser" : data.viewer.is_staff ? "staff" : "no admin role"}).`
    : "";
  const noEdit = () =>
    warn(
      `${roleHint} This account can view the payment settings but cannot change them` +
        `${data?.viewer?.editor_policy === "superuser" ? " (the server only lets superusers change them)" : ""}. Log in with an administrator account that is allowed to edit.`,
    );
  const label = (name, text, busyText) => (busy === name ? `\u23F3 ${busyText}` : text);
  const look = (extra = "") => `${!canEdit ? "opacity-60 " : ""}${extra}`;

  const toggleEnabled = () => {
    if (!canEdit) return noEdit();
    if (legacy)
      return warn(
        "Payments currently use the keys built into the server, so there is nothing to enable or disable from here yet. Save Test or Live credentials first (Save Configuration); after that this button enables or disables Razorpay.",
      );
    if (state.enabled)
      return setConfirm({ title: "Disable Razorpay?", body: "New online payments will be refused until it is enabled again. Existing payment records are not changed.", label: "Disable Razorpay", tone: "red", run: () => setEnabled(false) });
    return setEnabled(true);
  };

  const useCredentials = (env) => {
    if (!canEdit) return noEdit();
    if (!data.environments[env].configured) {
      switchEnv(env);
      return warn(`No ${env} credentials are saved yet. Enter the ${env} Key ID, Key Secret and Webhook Secret in the form below and press Save Configuration. After that this button activates them for new payments.`);
    }
    if (!legacy && state.active_environment === env) return setMsg({ kind: "info", text: `The ${env} credentials are already the ones used for new payments.` });
    return askUse(env);
  };

  const updateCurrency = () => {
    if (!canEdit) return noEdit();
    if (!/^[A-Za-z]{3}$/.test(form.currency.trim())) return setMsg({ kind: "error", text: "Currency must be a 3-letter code such as INR." });
    if (legacy) return warn("Save Test or Live credentials first; the currency is part of the saved payment configuration.");
    return run("currency", async () => {
      const r = await cfgRequest("post", "razorpay/state", { currency: form.currency.trim().toUpperCase() });
      if (r.ok) {
        applyData(r.data, form.environment);
        setMsg({ kind: "success", text: `Currency updated to ${r.data.state.currency}.` });
      } else setMsg({ kind: "error", text: r.message });
    });
  };

  const doSaveWebhook = (confirmLive) =>
    run("webhook", async () => {
      const r = await cfgRequest("post", "razorpay/save", { environment: form.environment, webhook_only: true, webhook_secret: form.webhook_secret.trim(), confirm_live: confirmLive });
      if (r.ok) {
        applyData(r.data, form.environment);
        setMsg({ kind: "success", text: r.data.message });
      } else setMsg({ kind: "error", text: r.message });
    });

  const saveWebhook = () => {
    if (!canEdit) return noEdit();
    if (!form.webhook_secret.trim()) return setMsg({ kind: "error", text: "Enter the webhook secret first." });
    if (!envInfo.configured) return warn(`Save the ${form.environment} Key ID and Key Secret first; then the webhook secret can be saved on its own.`);
    if (form.environment === "live")
      return setConfirm({ title: "Change the LIVE webhook secret?", body: "Razorpay will call your server with this secret for live events. A wrong secret makes live webhooks fail verification.", label: "Save webhook secret", tone: "red", requireCheck: "I understand this affects live payments.", run: () => doSaveWebhook(true) });
    return doSaveWebhook(false);
  };

  if (loadError)
    return (
      <div className="container-fluid mt-28 w-100">
        <SettingsTabs />
        <Banner kind="error">{loadError}</Banner>
      </div>
    );
  if (!data)
    return (
      <div className="container-fluid mt-28 w-100">
        <SettingsTabs />
        <Spinner />
      </div>
    );

  const st = STATUS[state.gateway_status] || STATUS.not_configured;

  return (
    <div className="container-fluid mt-28 w-100">
      <SettingsTabs />
      <div className="p-4 bg-white border rounded shadow-lg">
        <h4 className="mb-3 text-lg font-bold text-gray-800">Razorpay Configuration</h4>

        {msg && <Banner kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Banner>}
        {!data.encryption_configured && <Banner kind="error">The server has no encryption key (CONFIG_ENCRYPTION_KEY), so credentials cannot be saved. Ask your administrator to set it.</Banner>}
        {!canEdit && (
          <Banner kind="warn">
            {roleHint} You can view this page but cannot change payment settings with this account
            {data.viewer?.editor_policy === "superuser" ? " (the server only lets superusers change them)." : "."} Verify Configuration still works; click any other button to see why it is unavailable.
          </Banner>
        )}
        {state.using_legacy_settings && <Banner kind="info">Payments currently use the keys configured on the server. Save credentials below to manage them from here; the saved ones then take over immediately.</Banner>}

        {/* status */}
        <div className="grid grid-cols-1 gap-3 mb-4 md:grid-cols-4">
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Payment Gateway Status</div><div className="mt-1"><StatusBadge tone={st.tone}>{st.label}</StatusBadge></div></div>
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Active environment</div><div className="mt-1 font-semibold">{state.active_environment === "live" ? "Live" : "Test"}</div></div>
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Last Updated</div><div className="mt-1 text-sm font-semibold">{fmtDate(state.last_updated)}</div></div>
          <div className="p-3 border rounded"><div className="text-xs text-gray-500">Last Updated By</div><div className="mt-1 text-sm font-semibold">{state.last_updated_by || "—"}</div></div>
        </div>
        <div className="flex flex-wrap gap-2 mb-5">
          <button type="button" className={btn(!legacy && state.enabled ? "red" : "green", look())} disabled={!!busy} onClick={toggleEnabled}>
            {label("state", !legacy && state.enabled ? "Disable Razorpay" : "Enable Razorpay", "Working…")}
          </button>
          {["test", "live"].map((e) => {
            const active = !legacy && state.active_environment === e;
            return (
              <button key={e} type="button" className={btn(active ? "green" : "gray", look())} disabled={!!busy} onClick={() => useCredentials(e)} title={active ? "Already active" : data.environments[e].configured ? `Activate the ${e} credentials` : `No ${e} credentials saved yet`}>
                {active ? "\u2714 " : ""}Use {e === "live" ? "Live" : "Test"} credentials for new payments
              </button>
            );
          })}
          <button type="button" className={btn("amber")} disabled={!!busy} onClick={verifyConfig}>{label("verify", "Verify Configuration", "Verifying…")}</button>
        </div>

        {verify && (
          <div className="p-3 mb-5 border rounded bg-gray-50">
            <div className="mb-2 text-sm font-bold text-gray-700">Verification ({verify.environment}, source: {verify.source})</div>
            <ul className="pl-0 mb-0 list-none">
              {verify.checks.map((c) => (
                <li key={c.name} className="text-sm"><span className={c.ok ? "text-green-600" : "text-red-600"}>{c.ok ? "✔" : "✘"}</span> {c.name}</li>
              ))}
            </ul>
          </div>
        )}

        {/* form */}
        <div className="p-4 border rounded">
          <div className="flex gap-2 mb-4">
            {["test", "live"].map((e) => (
              <button key={e} type="button" onClick={() => switchEnv(e)} className={`px-4 py-2 text-sm font-semibold rounded-md border ${form.environment === e ? "bg-blue-600 text-white border-blue-600" : "bg-white text-gray-700 border-gray-300"}`}>
                {e === "live" ? "Live" : "Test"} environment {data.environments[e].configured ? "✔" : ""}
              </button>
            ))}
          </div>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Field label="Razorpay Key ID" help={`Starts with rzp_${form.environment}_. The Key ID is public (used by the payment checkout). Grey example text such as YOUR_TEST_API_KEY is only a placeholder, not a working credential.`}>
              <input className={inputCls} value={form.key_id} onChange={(e) => set("key_id")(e.target.value)} disabled={!canEdit} spellCheck={false} placeholder={form.environment === "test" ? "YOUR_TEST_API_KEY" : `rzp_${form.environment}_…`} />
            </Field>
            <Field label="Currency" help="Applies to new payment orders.">
              <div className="flex gap-2">
                <input className={inputCls} value={form.currency} onChange={(e) => set("currency")(e.target.value.toUpperCase())} disabled={!canEdit} maxLength={3} />
                <button type="button" className={btn("gray", look("whitespace-nowrap"))} disabled={!!busy} onClick={updateCurrency}>{label("currency", "Update Currency", "Saving…")}</button>
              </div>
            </Field>
            <SecretField label="Razorpay Key Secret" placeholder={form.environment === "test" ? "YOUR_TEST_API_SECRET" : undefined} value={form.key_secret} onChange={set("key_secret")} savedMask={envInfo.configured ? envInfo.key_secret_masked : ""} disabled={!canEdit} help="Never shown again after saving." />
            <SecretField label="Razorpay Webhook Secret" value={form.webhook_secret} onChange={set("webhook_secret")} savedMask={envInfo.has_webhook_secret ? envInfo.webhook_secret_masked : ""} disabled={!canEdit} help="Used to verify the signature of Razorpay webhook calls." />
          </div>
          <Field label="Webhook URL (enter this in the Razorpay dashboard)" className="mt-4">
            <input className={inputCls} readOnly value={webhookUrl()} onFocus={(e) => e.target.select()} />
          </Field>
          <label className="flex items-center gap-2 mt-4 text-sm text-gray-700">
            <input type="checkbox" checked={form.activate} onChange={(e) => set("activate")(e.target.checked)} disabled={!canEdit} />
            Use this environment for new payments after saving
          </label>
          {envInfo.configured && <p className="mt-2 mb-0 text-xs text-gray-500">Stored {form.environment} credentials: validated {fmtDate(envInfo.validated_at)} · updated {fmtDate(envInfo.updated_at)} by {envInfo.updated_by || "—"}</p>}
          <div className="flex flex-wrap gap-2 mt-4">
            <button type="button" className={btn("blue", look())} disabled={!!busy} onClick={() => (canEdit ? save(false) : noEdit())}>{label("save", "Save Configuration", "Validating & saving…")}</button>
            <button type="button" className={btn("green", look())} disabled={!!busy} onClick={() => (canEdit ? save(true) : noEdit())}>Update API Keys</button>
            <button type="button" className={btn("gray", look())} disabled={!!busy} onClick={() => (canEdit ? testConnection() : noEdit())}>{label("test", "Test Connection", "Testing…")}</button>
            <button type="button" className={btn("gray", look())} disabled={!!busy} onClick={saveWebhook}>{label("webhook", "Save Webhook Configuration", "Saving…")}</button>
          </div>
          <p className="mt-3 mb-0 text-xs text-gray-500">Credentials are checked with Razorpay before they are saved. If Razorpay rejects them, the working credentials stay in place.</p>
        </div>
      </div>

      {confirm && (
        <ConfirmModal title={confirm.title} confirmLabel={confirm.label} tone={confirm.tone} requireCheck={confirm.requireCheck} busy={!!busy} onCancel={() => setConfirm(null)} onConfirm={confirm.run}>
          {confirm.body}
        </ConfirmModal>
      )}
    </div>
  );
};

export default RazorpaySettings;
