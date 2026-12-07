// Legal links around the site, the sign-up consent text and the re-acceptance prompt.
import React, { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { PAGES, postJson } from "./legalApi";
import { useLegalText } from "./strings";
import "./legal.css";

const KEY = { listing_guidelines: "listing", builder_policy: "builder" };

// New tab: nothing typed into a form is lost.
export const LegalLink = ({ type, className = "lg-inline" }) => {
  const { s } = useLegalText();
  return <a href={PAGES[type]} target="_blank" rel="noopener noreferrer" className={className} title={s("opensNew")}>{s(KEY[type] || type)}</a>;
};

export const LegalLinks = ({ types, intro = "before", className = "" }) => {
  const { s } = useLegalText();
  return (
    <p className={`lg-linkline ${className}`} data-no-translate="true">
      {s(intro)}: {types.map((t, i) => <React.Fragment key={t}>{i > 0 && " · "}<LegalLink type={t} /></React.Fragment>)}
    </p>
  );
};

/** "I agree to ApnaGhar's Terms & Conditions and Privacy Policy." */
export const ConsentText = ({ required = [] }) => {
  const { s } = useLegalText();
  return (
    <span data-no-translate="true">
      {s("agreeStart")} <LegalLink type="terms" className="au-link" /> {s("and")} <LegalLink type="privacy" className="au-link" />{s("agreeEnd") ? ` ${s("agreeEnd")}.` : "."}
      {required.length > 0 && <small className="lg-versions">{required.map((r) => `${s(r.document_type)} ${s("versionShort")} ${r.version}`).join(" · ")}</small>}
    </span>
  );
};

const CONTEXT = [
  [/^\/(add_new_property|edit_property|post-property)/i, ["listing_guidelines", "safety", "terms"]],
  [/^\/(add_new_project|editproject)/i, ["builder_policy", "listing_guidelines", "terms"]],
  [/^\/(plan|plan-history|addoffer|add_new_offer)/i, ["terms", "refund", "cancellation"]],
  [/^\/(contact|inquiries)/i, ["grievance", "privacy", "safety"]],
  [/^\/(get-shedule|mytour|allschedules)/i, ["cancellation", "safety"]],
];

export const ContextLegalLinks = () => {
  const { pathname } = useLocation();
  const hit = CONTEXT.find(([rx]) => rx.test(pathname));
  return hit ? <LegalLinks types={hit[1]} className="lg-strip" /> : null;
};

const signedInId = () => sessionStorage.getItem("accessToken") || sessionStorage.getItem("AccessToken") || "";

/** Shown only when an administrator asked existing users to accept a materially changed Terms / Privacy version. */
export const Reacceptance = () => {
  const { s, lang } = useLegalText();
  const { pathname } = useLocation();
  const userId = signedInId();
  const [pending, setPending] = useState([]);
  const [agreed, setAgreed] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [later, setLater] = useState(false);

  useEffect(() => {
    if (!/^[0-9a-f]{24}$/i.test(userId)) { setPending([]); return undefined; }
    let alive = true;
    postJson("legal/pending", { user_id: userId, language: lang }).then((d) => alive && setPending(d.pending || [])).catch(() => {});
    return () => { alive = false; };
  }, [userId, lang]);

  // the documents themselves must stay readable while the prompt is open
  const reading = Object.values(PAGES).includes(pathname);
  if (!pending.length || later || reading) return null;
  const accept = () => {
    if (!agreed) { setError(s("reError")); return; }
    setBusy(true);
    postJson("legal/accept", { user_id: userId, language: lang, legal_acceptance: { accepted: true, versions: pending.map((p) => p.version_id) } })
      .then((d) => setPending(d.pending || []))
      .catch((e) => { setError(e.response?.data?.msg || s("error")); setAgreed(false); postJson("legal/pending", { user_id: userId, language: lang }).then((d) => setPending(d.pending || [])).catch(() => {}); })
      .finally(() => setBusy(false));
  };
  return (
    <div className="lg-overlay" data-no-translate="true">
      <div className="lg-card lg-dialog" role="dialog" aria-modal="true" aria-label={s("reTitle")}>
        <h2>{s("reTitle")}</h2>
        <p>{s("reText")}</p>
        <ul>{pending.map((p) => <li key={p.version_id}><LegalLink type={p.document_type} /> ({s("versionShort")} {p.version}){p.change_summary && <small>{s("whatChanged")}: {p.change_summary}</small>}</li>)}</ul>
        <label className="lg-agree"><input type="checkbox" checked={agreed} onChange={(e) => { setAgreed(e.target.checked); setError(""); }} /><span>{s("reAgree")}</span></label>
        {error && <p role="alert" className="lg-error">{error}</p>}
        <div className="lg-actions"><button type="button" className="lg-btn ghost" onClick={() => setLater(true)}>{s("later")}</button><button type="button" className="lg-btn" disabled={busy} onClick={accept}>{s("accept")}</button></div>
      </div>
    </div>
  );
};
