// Public legal content. Only published versions are ever returned by these endpoints.
import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { useI18n } from "../navfeatures/i18n";

const API = () => `${process.env.REACT_APP_API_URL}/cust_api`;

export const PAGES = {
  terms: "/terms-conditions", privacy: "/privacy-policy", refund: "/refund-policy", cancellation: "/cancellation-policy", cookies: "/cookies-policy",
  disclaimer: "/disclaimer", listing_guidelines: "/listing-guidelines", builder_policy: "/builder-policy", safety: "/safety-guidelines",
  grievance: "/grievance-redressal", about: "/about-us", faq: "/faq",
};
export const ORDER = ["terms", "privacy", "refund", "cancellation", "cookies", "disclaimer", "listing_guidelines", "builder_policy", "safety", "grievance", "faq", "about"];
export const pathFor = (doc) => PAGES[doc.document_type] || `/legal/${doc.slug}`;

export const getJson = (path, params) => axios.get(`${API()}/${path}`, { params }).then((r) => r.data);
export const postJson = (path, body) => axios.post(`${API()}/${path}`, body).then((r) => r.data);

/** {data, error, loading, reload}; refetched when the key changes, stale answers ignored. */
export const useFetch = (path, params) => {
  const key = `${path}?${JSON.stringify(params || {})}`;
  const [state, setState] = useState({ key: "", data: null, error: null });
  const [n, setN] = useState(0);
  useEffect(() => {
    let alive = true;
    setState({ key: "", data: null, error: null });
    getJson(path, params)
      .then((data) => alive && setState({ key, data, error: null }))
      .catch((error) => alive && setState({ key, data: null, error }));
    return () => { alive = false; };
  }, [key, n]); // eslint-disable-line react-hooks/exhaustive-deps
  const current = state.key === key;
  return { data: current ? state.data : null, error: current ? state.error : null, loading: !current, reload: useCallback(() => setN((x) => x + 1), []) };
};

/** The published Terms / Privacy versions presented at sign up, in the selected language. */
export const useSignupLegal = (enabled = true) => {
  const { lang } = useI18n();
  const [required, setRequired] = useState([]);
  const load = useCallback(
    () => getJson("legal/signup-requirements", { language: lang }).then((d) => { setRequired(d.required || []); return d.required || []; }).catch(() => []),
    [lang],
  );
  useEffect(() => { if (enabled) load(); }, [enabled, load]);
  const payload = (accepted) => ({ accepted: !!accepted, versions: required.map((r) => r.version_id), language: lang });
  return { required, payload, reload: load };
};
export const isLegalRefusal = (code) => code === "legal_version_changed" || code === "legal_acceptance_required";
