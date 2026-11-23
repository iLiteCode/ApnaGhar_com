import React, { useCallback, useEffect, useState } from "react";
import { cfgRequest, fmtDate } from "./configApi";
import { Banner, ConfirmModal, Field, SecretField, SettingsTabs, Spinner, StatusBadge, btn, inputCls } from "./configUi";

// Admin > Settings > AI API Key Settings. The key is typed here, sent once to the backend over the admin token and never
// returned: the page only ever receives a masked tail. Buttons are disabled only while a request is running; when an action
// cannot be done the page says why.
const AiSettings = () => {
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");
  const [confirm, setConfirm] = useState(null);
  const [provider, setProvider] = useState("openai");
  const [model, setModel] = useState("");
  const [apiKey, setApiKey] = useState("");

  const canEdit = !!data?.permissions?.can_edit;
  const configured = !!data?.configured;
  const enabled = !!data?.enabled;

  const applyData = useCallback((d) => {
    setData(d);
    setProvider(d.provider || d.providers?.[0]?.name || "openai");
    setModel(d.model || "");
    setApiKey("");
  }, []);

  const load = useCallback(async () => {
    const r = await cfgRequest("get", "ai");
    if (!r.ok) return setLoadError(r.message);
    return applyData(r.data);
  }, [applyData]);

  useEffect(() => {
    load();
  }, [load]);

  // Re-reads only the status (not the form fields), so the "customers are getting errors" banner follows Test Connection.
  const refreshStatus = useCallback(async () => {
    const r = await cfgRequest("get", "ai");
    if (r.ok) setData(r.data);
  }, []);

  const warn = (text) => setMsg({ kind: "warn", text });
  const noEdit = () => warn("Your account can view this page but is not allowed to change AI settings. Ask a superuser administrator.");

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

  const post = (name, path, payload, okKind = "success") =>
    run(name, async () => {
      const r = await cfgRequest("post", path, payload);
      if (r.ok) {
        if (r.data.api_key_masked !== undefined || r.data.configured !== undefined) applyData(r.data);
        setMsg({ kind: okKind, text: r.data.message });
      } else setMsg({ kind: "error", text: r.message });
      if (path === "ai/test" || path === "ai/verify" || path === "ai/state") await refreshStatus();
    });

  const defaultModel = (data?.providers || []).find((p) => p.name === provider)?.default_model || "";

  const save = (needKey) => {
    if (!canEdit) return noEdit();
    const providerChanged = configured && data.provider !== provider;
    if ((needKey || !configured || providerChanged) && !apiKey.trim())
      return warn(needKey ? "Type the new API key first." : "Enter the API key for this provider, then press Save Configuration.");
    if (apiKey.trim() && /\s/.test(apiKey.trim())) return warn("An API key cannot contain spaces.");
    return post("save", "ai/save", { provider, model: model.trim() || defaultModel, api_key: apiKey.trim() });
  };

  const verify = () => {
    if (!canEdit) return noEdit();
    if (!configured) return warn("Nothing is saved yet. Enter the API key and press Save Configuration first.");
    return post("verify", "ai/verify", {});
  };

  const testConnection = () => {
    if (!canEdit) return noEdit();
    if (!configured) return warn("Nothing is saved yet. Enter the API key and press Save Configuration first.");
    return post("test", "ai/test", {});
  };

  const toggle = () => {
    if (!canEdit) return noEdit();
    if (!configured) return warn("Save a valid API key first; then you can enable AI integration.");
    if (enabled)
      return setConfirm({
        title: "Disable AI integration?",
        body: "“Generate with AI” on Add New Property will stop working until it is enabled again. Nothing else is affected.",
        label: "Disable",
        tone: "red",
        run: () => post("state", "ai/state", { enabled: false }),
      });
    return post("state", "ai/state", { enabled: true });
  };

  const shell = (children) => (
    <div className="container-fluid mt-28 w-100">
      <SettingsTabs />
      {children}
    </div>
  );

  if (loadError) return shell(<Banner kind="error">{loadError}</Banner>);
  if (!data) return shell(<Spinner />);

  const label = (name, text, busyText) => (busy === name ? busyText : text);
  const providerLabel = (data.providers.find((p) => p.name === (configured ? data.provider : provider)) || {}).label || "—";

  return shell(
    <div className="p-4 bg-white border rounded shadow-lg">
      <h4 className="mb-3 text-lg font-bold text-gray-800">AI API Key Settings</h4>

      {msg && <Banner kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Banner>}
      {!data.encryption_configured && <Banner kind="error">The server has no encryption key (CONFIG_ENCRYPTION_KEY), so the API key cannot be saved. Ask your administrator to set it.</Banner>}
      {!canEdit && <Banner kind="warn">You can view this page but your account is not allowed to change AI settings.</Banner>}
      {configured && data.last_error && (
        <Banner kind="error">
          <b>“Generate with AI” is currently failing for customers.</b> {data.last_error.message}{" "}
          <span className="text-xs">(last seen {fmtDate(data.last_error.at)}; press Test Connection to re-check after fixing it)</span>
        </Banner>
      )}
      {!configured && <Banner kind="info">No AI API key is saved yet, so “Generate with AI” on Add New Property is unavailable. Choose a provider, enter the key, press Save Configuration, then Enable AI Integration.</Banner>}

      <div className="grid grid-cols-1 gap-3 mb-4 md:grid-cols-4">
        <div className="p-3 border rounded"><div className="text-xs text-gray-500">Configuration Status</div><div className="mt-1">{!configured ? <StatusBadge tone="gray">Not configured</StatusBadge> : enabled ? <StatusBadge tone="green">Enabled</StatusBadge> : <StatusBadge tone="red">Saved, disabled</StatusBadge>}</div></div>
        <div className="p-3 border rounded"><div className="text-xs text-gray-500">Active AI Provider</div><div className="mt-1 text-sm font-semibold">{enabled ? providerLabel : "None active"}</div></div>
        <div className="p-3 border rounded"><div className="text-xs text-gray-500">Last Updated</div><div className="mt-1 text-sm font-semibold">{configured ? fmtDate(data.updated_at) : "—"}</div></div>
        <div className="p-3 border rounded"><div className="text-xs text-gray-500">Last Updated By</div><div className="mt-1 text-sm font-semibold">{(configured && data.updated_by) || "—"}</div></div>
      </div>

      <div className="p-4 mb-5 border rounded">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <Field label="AI Provider">
            <select className={inputCls} value={provider} onChange={(e) => { setProvider(e.target.value); setModel(""); }} disabled={!canEdit || !!busy}>
              {data.providers.map((p) => <option key={p.name} value={p.name}>{p.label}</option>)}
            </select>
          </Field>
          <Field label="Model" help={`Leave empty to use the default (${defaultModel}).`}>
            <input className={inputCls} value={model} onChange={(e) => setModel(e.target.value)} placeholder={defaultModel} disabled={!canEdit || !!busy} />
          </Field>
          <SecretField
            label="API Key"
            value={apiKey}
            onChange={setApiKey}
            savedMask={configured && data.provider === provider && data.has_api_key ? data.api_key_masked : ""}
            disabled={!canEdit || !!busy}
            help="Stored encrypted on the server and never shown again. Leave empty to keep the saved key."
          />
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-2">
        <button type="button" className={btn("blue")} disabled={!!busy} onClick={() => save(false)}>{label("save", "Save Configuration", "Saving…")}</button>
        <button type="button" className={btn("green")} disabled={!!busy} onClick={() => save(true)}>{label("save", "Update API Key", "Updating…")}</button>
        <button type="button" className={btn("amber")} disabled={!!busy} onClick={verify}>{label("verify", "Verify API Key", "Verifying…")}</button>
        <button type="button" className={btn("gray")} disabled={!!busy} onClick={testConnection}>{label("test", "Test Connection", "Testing…")}</button>
        <button type="button" className={btn(enabled ? "red" : "green")} disabled={!!busy} onClick={toggle}>{label("state", enabled ? "Disable AI Integration" : "Enable AI Integration", "Please wait…")}</button>
      </div>
      <p className="mb-0 text-xs text-gray-500">Saving checks the key with the provider first; if the check fails the previous working configuration stays active.</p>

      {confirm && (
        <ConfirmModal title={confirm.title} confirmLabel={confirm.label} tone={confirm.tone} busy={!!busy} onCancel={() => setConfirm(null)} onConfirm={confirm.run}>
          {confirm.body}
        </ConfirmModal>
      )}
    </div>
  );
};

export default AiSettings;
