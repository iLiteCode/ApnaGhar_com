import React, { useCallback, useEffect, useState } from "react";
import { cfgRequest, fmtDate } from "./configApi";
import { Banner, Field, SecretField, SettingsTabs, Spinner, StatusBadge, btn, inputCls } from "./configUi";

// Admin > Settings > Google Places Settings (Super Admin). The key used for "Nearby Connectivity" on property and project
// pages. It is typed here, sent once to the backend and never returned: the page only ever receives a masked tail.
const SOURCE = { admin: "Saved here", environment: "Server environment (.env)", none: "—" };

const PlacesSettings = () => {
  const [data, setData] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [msg, setMsg] = useState(null);
  const [busy, setBusy] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [form, setForm] = useState({ enabled: true, timeout_seconds: 6, max_results: 20 });

  const canEdit = !!data?.permissions?.can_edit;
  const applyData = useCallback((d) => {
    setData(d);
    setForm({ enabled: d.enabled, timeout_seconds: d.timeout_seconds, max_results: d.max_results });
    setApiKey("");
  }, []);

  const load = useCallback(async () => {
    const r = await cfgRequest("get", "places");
    if (!r.ok) return setLoadError(r.message);
    return applyData(r.data);
  }, [applyData]);
  useEffect(() => {
    load();
  }, [load]);

  const post = async (name, path, payload) => {
    setBusy(name);
    setMsg(null);
    const r = await cfgRequest("post", path, payload);
    setMsg({ kind: r.ok ? "success" : "error", text: r.ok ? r.data.message : r.message });
    if (r.ok && name === "save") applyData(r.data);
    if (name === "test") {
      const fresh = await cfgRequest("get", "places");
      if (fresh.ok) setData(fresh.data);
    }
    setBusy("");
  };

  const save = () => post("save", "places/save", { ...form, api_key: apiKey.trim() });

  const shell = (children) => (
    <div className="container-fluid mt-28 w-100">
      <SettingsTabs />
      {children}
    </div>
  );
  if (loadError) return shell(<Banner kind="error">{loadError}</Banner>);
  if (!data) return shell(<Spinner />);

  const google = data.status?.google || {};
  const osm = data.status?.osm || {};
  const failing = google.last_error_at && (!google.last_ok_at || google.last_error_at > google.last_ok_at);
  const connection = !data.has_api_key ? ["gray", "No key"] : !data.enabled ? ["red", "Switched off"] : failing ? ["red", "Failing"] : google.last_ok_at ? ["green", "Working"] : ["gray", "Not tested"];
  const Card = ({ label, children }) => (
    <div className="p-3 border rounded">
      <div className="text-xs text-gray-500">{label}</div>
      <div className="mt-1 text-sm font-semibold">{children}</div>
    </div>
  );

  return shell(
    <div className="p-4 bg-white border rounded shadow-lg">
      <h4 className="mb-3 text-lg font-bold text-gray-800">Google Places Settings</h4>
      {msg && <Banner kind={msg.kind} onClose={() => setMsg(null)}>{msg.text}</Banner>}
      {!data.encryption_configured && <Banner kind="error">The server has no encryption key (CONFIG_ENCRYPTION_KEY), so an API key cannot be saved here.</Banner>}
      {!data.has_api_key && <Banner kind="info">No Google Places key is configured, so Nearby Connectivity uses free OpenStreetMap servers, which are often slow or busy. Enter a server key with “Places API (New)” enabled and billing active.</Banner>}
      {failing && <Banner kind="error">The last Google request failed: {google.last_error_message} <span className="text-xs">({fmtDate(google.last_error_at)})</span></Banner>}

      <div className="grid grid-cols-1 gap-3 mb-4 md:grid-cols-4">
        <Card label="Google connection"><StatusBadge tone={connection[0]}>{connection[1]}</StatusBadge></Card>
        <Card label="Key source">{SOURCE[data.key_source]}</Card>
        <Card label="Last successful Google request">{google.last_ok_at ? fmtDate(google.last_ok_at) : "—"}</Card>
        <Card label="Last configuration update">{data.updated_at ? `${fmtDate(data.updated_at)} by ${data.updated_by || "—"}` : "—"}</Card>
      </div>

      <div className="p-4 mb-4 border rounded">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <SecretField label="Server API key" value={apiKey} onChange={setApiKey} savedMask={data.has_api_key ? data.api_key_masked : ""} disabled={!canEdit || !!busy}
            help="A server key (restrict it by API and by server IP, not by website). Stored encrypted and never shown again. Leave empty to keep the current key." />
          <Field label="Google Places">
            <select className={inputCls} value={form.enabled ? "on" : "off"} onChange={(e) => setForm({ ...form, enabled: e.target.value === "on" })} disabled={!canEdit || !!busy}>
              <option value="on">Use Google when a key is configured</option>
              <option value="off">Switched off (OpenStreetMap only)</option>
            </select>
          </Field>
          <Field label="Request timeout (seconds)" help="2 to 15">
            <input type="number" min={2} max={15} className={inputCls} value={form.timeout_seconds} onChange={(e) => setForm({ ...form, timeout_seconds: e.target.value })} disabled={!canEdit || !!busy} />
          </Field>
          <Field label="Maximum results per search" help="5 to 20">
            <input type="number" min={5} max={20} className={inputCls} value={form.max_results} onChange={(e) => setForm({ ...form, max_results: e.target.value })} disabled={!canEdit || !!busy} />
          </Field>
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-2">
        <button type="button" className={btn("blue")} disabled={!canEdit || !!busy} onClick={save}>{busy === "save" ? "Saving…" : "Save Configuration"}</button>
        <button type="button" className={btn("gray")} disabled={!canEdit || !!busy} onClick={() => post("test", "places/test", {})}>{busy === "test" ? "Testing…" : "Test Connection"}</button>
      </div>
      <p className="mb-1 text-xs text-gray-500">A new key is tried with Google before it is saved; if that fails nothing changes.</p>
      <p className="mb-0 text-xs text-gray-500">OpenStreetMap fallback: {osm.last_ok_at ? `last answered ${fmtDate(osm.last_ok_at)}` : "no answer recorded yet"}{osm.last_error_at ? `, last failure ${fmtDate(osm.last_error_at)}` : ""}.</p>
    </div>
  );
};

export default PlacesSettings;
