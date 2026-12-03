// Store badges, QR codes and the "Send Download Link" / "Notify Me" form. Every state comes from /cust_api/app_download,
// and success is shown only when the backend confirms it.
import React, { useMemo, useRef, useState } from "react";
import qrcode from "qrcode-generator";
import { AlertCircle, CalendarDays, CheckCircle2, Clock, Loader2, PauseCircle, Send, BellRing } from "lucide-react";
import { FaApple, FaGooglePlay } from "react-icons/fa";
import { getUserId } from "../../navfeatures/stores";

const API = process.env.REACT_APP_API_URL;

export const STORES = {
  android: { name: "Android", store: "Google Play", pre: "Get it on", icon: FaGooglePlay },
  ios: { name: "iOS", store: "App Store", pre: "Download on the", icon: FaApple },
};

export const StoreBadge = ({ platform, info, status }) => {
  const s = STORES[platform];
  const Icon = s.icon;
  const inner = (pre) => (<><Icon className="agd-store-icon" aria-hidden="true" /><span className="agd-store-text"><small>{pre}</small><strong data-no-translate="">{s.store}</strong></span></>);
  if (info?.available) return <a className="agd-store" href={info.url} target="_blank" rel="noopener noreferrer" data-testid={`store-${platform}`}>{inner(s.pre)}</a>;
  return <button type="button" className="agd-store is-off" disabled data-testid={`store-${platform}`}>{inner(status === "unavailable" ? "Unavailable" : "Coming soon on")}</button>;
};

export const QrCode = ({ url, label }) => {
  const { path, size } = useMemo(() => {
    const qr = qrcode(0, "M");
    qr.addData(url);
    qr.make();
    const n = qr.getModuleCount();
    let d = "";
    for (let r = 0; r < n; r += 1) for (let c = 0; c < n; c += 1) if (qr.isDark(r, c)) d += `M${c + 4} ${r + 4}h1v1h-1z`;
    return { path: d, size: n + 8 };           // 4 modules of quiet zone on every side
  }, [url]);
  return (
    <svg className="agd-qr" viewBox={`0 0 ${size} ${size}`} role="img" aria-label={label} shapeRendering="crispEdges" data-url={url}>
      <rect width={size} height={size} fill="#fff" />
      <path d={path} fill="#111827" />
    </svg>
  );
};

const post = async (path, body) => {
  let res, data = {};
  try {
    res = await fetch(`${API}/cust_api/${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch (e) { throw { message: "Cannot reach the server. Check your connection and try again." }; }
  try { data = await res.json(); } catch (e) { /* non-JSON body */ }
  if (!res.ok || data.status !== 1) throw { message: data.msg || "The request could not be completed. Please try again.", errors: data.errors, code: data.code };
  return data;
};

const Field = ({ id, label, error, children }) => (
  <div className="agd-field">
    <label htmlFor={id}>{label}</label>
    {children}
    {error && <p className="agd-error" id={`${id}-error`}>{error}</p>}
  </div>
);

const LeadForm = ({ cfg, mode, onDone }) => {
  const notify = mode === "notify";
  const targets = notify ? cfg.notify.platforms : ["android", "ios"].filter((p) => cfg.platforms[p].available);
  const [channel, setChannel] = useState(cfg.send_link.sms || !cfg.send_link.email ? "sms" : "email");
  const [dial, setDial] = useState("+91");
  const [mobile, setMobile] = useState("");
  const [email, setEmail] = useState("");
  const [updates, setUpdates] = useState(false);
  const [consent, setConsent] = useState(false);
  const [picked, setPlatform] = useState("");
  const [errors, setErrors] = useState({});
  const [state, setState] = useState({ busy: false, ok: "", fail: "", code: "" });
  const sending = useRef(false);
  const country = cfg.countries.find((c) => c.dial === dial) || cfg.countries[0];
  const choices = notify && targets.length > 1 ? [...targets, "both"] : targets;
  const platform = choices.includes(picked) ? picked : notify && targets.length > 1 ? "both" : targets[0];
  const needMobile = notify || channel === "sms";
  const needEmail = notify || channel === "email";
  const channelReady = notify || cfg.send_link[channel];

  const check = () => {
    const e = {};
    if (needMobile && !new RegExp(country.pattern).test(mobile)) e.mobile = country.iso === "IN" ? "Enter a valid 10-digit Indian mobile number." : "Enter a valid mobile number for the selected country.";
    if (needEmail && (email || !notify || updates) && !/^[^\s@<>"]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$/.test(email.trim())) e.email = "Enter a valid e-mail address.";
    if (notify && !consent) e.consent = "Please agree to be contacted about the app launch.";
    return e;
  };

  const submit = async (ev) => {
    ev.preventDefault();
    if (sending.current) return;
    const found = check();
    setErrors(found);
    if (Object.keys(found).length) {
      document.getElementById(`agd-${Object.keys(found)[0]}`)?.focus();
      return;
    }
    sending.current = true;
    setState({ busy: true, ok: "", fail: "", code: "" });
    try {
      const d = notify
        ? await post("app_download/notify", { country_code: dial, mobile, email: email.trim(), email_updates: updates, platform, consent, user_id: getUserId() })
        : await post("app_download/send_link", { channel, platform, country_code: dial, mobile, email: email.trim() });
      setState({ busy: false, ok: d.msg, fail: "", code: "" });
      onDone?.();
    } catch (e) {
      setErrors(e.errors || {});
      setState({ busy: false, ok: "", fail: e.message, code: e.code || "" });
    } finally { sending.current = false; }
  };

  if (state.ok) {
    return (
      <div className="agd-result" role="status">
        <CheckCircle2 size={34} aria-hidden="true" />
        <p>{state.ok}</p>
        <button type="button" className="agd-link" onClick={() => { setMobile(""); setEmail(""); setConsent(false); setUpdates(false); setState({ busy: false, ok: "", fail: "", code: "" }); }}>Use another number</button>
      </div>
    );
  }

  const describe = (k) => (errors[k] ? { "aria-invalid": true, "aria-describedby": `agd-${k}-error` } : {});
  return (
    <form className="agd-form" onSubmit={submit} noValidate>
      {!notify && (
        <div className="agd-seg" role="group" aria-label="How should we send the link?">
          {[["sms", "SMS"], ["email", "E-mail"]].map(([k, text]) => (
            <button key={k} type="button" aria-pressed={channel === k} disabled={!cfg.send_link[k]} onClick={() => { setChannel(k); setErrors({}); setState((s) => ({ ...s, fail: "" })); }}>{text}</button>
          ))}
        </div>
      )}
      {!notify && !cfg.send_link.sms && <p className="agd-hint">Sending by SMS is not available at the moment.</p>}
      {needMobile && (
        <Field id="agd-mobile" label="Mobile number" error={errors.mobile || errors.country_code}>
          <div className="agd-phone-input">
            <select aria-label="Country code" value={dial} onChange={(e) => { setDial(e.target.value); setMobile(""); setErrors({}); }} data-no-translate="">
              {cfg.countries.map((c) => <option key={c.dial} value={c.dial}>{`${c.iso} ${c.dial}`}</option>)}
            </select>
            <input id="agd-mobile" type="tel" inputMode="numeric" autoComplete="tel-national" placeholder="Enter your mobile number" value={mobile} maxLength={20}
              onChange={(e) => {
                const raw = e.target.value.trim();
                let digits = raw.replace(/\D/g, "");
                const code = dial.slice(1);
                if (raw.startsWith("+") && digits.length > country.length && digits.startsWith(code)) digits = digits.slice(code.length);   // pasted with the country code
                setMobile(digits.slice(0, country.length));
                setErrors((x) => ({ ...x, mobile: undefined }));
              }} {...describe("mobile")} />
          </div>
        </Field>
      )}
      {needEmail && (
        <Field id="agd-email" label={notify ? "E-mail address (optional)" : "E-mail address"} error={errors.email}>
          <input id="agd-email" type="email" autoComplete="email" placeholder="you@example.com" value={email} maxLength={254}
            onChange={(e) => { setEmail(e.target.value); setErrors((x) => ({ ...x, email: undefined })); }} {...describe("email")} />
        </Field>
      )}
      {choices.length > 1 && (
        <fieldset className="agd-platforms">
          <legend>Preferred platform</legend>
          {choices.map((p) => <label key={p}><input type="radio" name={`agd-platform-${mode}`} checked={platform === p} onChange={() => setPlatform(p)} /><span>{p === "both" ? "Both" : STORES[p].name}</span></label>)}
        </fieldset>
      )}
      {errors.platform && <p className="agd-error">{errors.platform}</p>}
      {notify && cfg.notify.email_updates && (
        <label className="agd-check"><input type="checkbox" checked={updates} onChange={(e) => setUpdates(e.target.checked)} /><span>Also send me launch updates by e-mail</span></label>
      )}
      {notify && (<>
        <label className="agd-check"><input id="agd-consent" type="checkbox" checked={consent} onChange={(e) => { setConsent(e.target.checked); setErrors((x) => ({ ...x, consent: undefined })); }} {...describe("consent")} />
          <span>I agree that ApnaGhar may contact me about the app launch.</span></label>
        {errors.consent && <p className="agd-error" id="agd-consent-error">{errors.consent}</p>}
      </>)}
      {state.fail && (
        <div className={`agd-alert ${state.code === "already_registered" ? "is-info" : ""}`} role="alert"><AlertCircle size={16} aria-hidden="true" /><span>{state.fail}</span></div>
      )}
      <button type="submit" className="agd-btn agd-btn-primary agd-btn-block" disabled={state.busy || !channelReady}>
        {state.busy ? <Loader2 size={17} className="agd-spin" aria-hidden="true" /> : notify ? <BellRing size={17} aria-hidden="true" /> : <Send size={17} aria-hidden="true" />}
        <span>{state.busy ? "Please wait…" : state.fail && state.code !== "already_registered" ? "Try Again" : notify ? "Notify Me" : "Send Download Link"}</span>
      </button>
    </form>
  );
};

const fmtDay = (v, lang) => new Date(`${v}T12:00:00Z`).toLocaleDateString(lang === "en" ? "en-IN" : `${lang}-IN`, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

const DownloadCard = ({ cfg, error, onRetry, lang }) => {
  const [also, setAlso] = useState(false);
  if (!cfg) {
    return (
      <div className="agd-card" id="get-the-app">
        {error ? (
          <div className="agd-result is-error" role="alert"><AlertCircle size={30} aria-hidden="true" /><p>We could not check app availability.</p><button type="button" className="agd-btn agd-btn-primary" onClick={onRetry}>Retry</button></div>
        ) : <div className="agd-skeleton" role="status" aria-label="Loading"><i /><i /><i /></div>}
      </div>
    );
  }
  const { status } = cfg;
  const live = status === "live";
  const [Icon, title] = live ? [CheckCircle2, "Available now"] : status === "unavailable" ? [PauseCircle, "Temporarily Unavailable"] : [Clock, "Coming Soon"];
  return (
    <div className="agd-card" id="get-the-app" data-status={status}>
      <div className="agd-card-head">
        <span className={`agd-status is-${status}`}><Icon size={14} aria-hidden="true" /><span>{title}</span></span>
        {cfg.version && <span className="agd-meta"><span>Version</span> <span data-no-translate="">{cfg.version}</span></span>}
        {cfg.launch_date && <span className="agd-meta"><CalendarDays size={13} aria-hidden="true" /> <span>Expected launch:</span> <span data-no-translate="">{fmtDay(cfg.launch_date, lang)}</span></span>}
      </div>
      {status === "unavailable" && <p className="agd-lead">App downloads are temporarily unavailable. Please check back soon, and keep exploring properties on our website.</p>}
      {status === "coming_soon" && <p className="agd-lead">{cfg.message || "The ApnaGhar mobile app is not released yet. Downloads will open here after launch."}</p>}
      {live && cfg.message && <p className="agd-lead">{cfg.message}</p>}

      <div className="agd-stores">
        <StoreBadge platform="android" info={cfg.platforms.android} status={status} />
        <StoreBadge platform="ios" info={cfg.platforms.ios} status={status} />
      </div>

      {status === "coming_soon" && (cfg.notify.enabled
        ? <><h2 className="agd-card-title">Get a launch notification</h2><LeadForm key="notify" cfg={cfg} mode="notify" /></>
        : <p className="agd-hint">Launch notification sign-ups are closed at the moment.</p>)}

      {live && cfg.send_link.enabled && (cfg.send_link.sms || cfg.send_link.email
        ? <><h2 className="agd-card-title">Send the link to yourself</h2><LeadForm key="send" cfg={cfg} mode="send" /></>
        : <p className="agd-hint">{cfg.qr_enabled ? "Sending the link by message is not set up yet. Please use the store buttons or scan the QR code." : "Sending the link by message is not set up yet. Please use the store buttons."}</p>)}

      {live && cfg.notify.enabled && (
        <div className="agd-also">
          <button type="button" className="agd-link" aria-expanded={also} onClick={() => setAlso((v) => !v)}>
            {cfg.notify.platforms[0] === "ios" ? "Using an iPhone? Get notified when the iOS app arrives" : "Using Android? Get notified when the Android app arrives"}
          </button>
          {also && <LeadForm key="notify" cfg={cfg} mode="notify" />}
        </div>
      )}
    </div>
  );
};

export default DownloadCard;
