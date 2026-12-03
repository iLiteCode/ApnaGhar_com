// Public website configuration managed in Admin > General Settings: contact details, socials, apps, branding, SEO,
// feature switches, maintenance mode and regional preferences.
import React, { createContext, useContext, useEffect, useState } from "react";
import axios from "axios";
import { toast } from "react-toastify";

const API = process.env.REACT_APP_API_URL;
const CACHE = "ag_site_config";
const CODES = ["maintenance", "feature_disabled", "limit_reached"];

export const abs = (src) => (!src ? "" : /^(https?:|data:|blob:)/.test(src) ? src : `${API}${src}`);

const readCache = () => { try { return JSON.parse(sessionStorage.getItem(CACHE)) || null; } catch (e) { return null; } };
const Ctx = createContext({ config: null, on: () => true });
export const useSite = () => useContext(Ctx);

// A refused write (feature off, maintenance, usage limit) is always explained, whichever page made the call.
const explain = (body) => { if (body && CODES.includes(body.code)) toast.error(body.msg, { toastId: body.code }); };
axios.interceptors.response.use((r) => r, (error) => { explain(error.response?.data); return Promise.reject(error); });
const nativeFetch = window.fetch.bind(window);
window.fetch = async (...args) => {
  const res = await nativeFetch(...args);
  if ((res.status === 403 || res.status === 503) && String(args[0]?.url || args[0]).includes("/cust_api/")) res.clone().json().then(explain).catch(() => {});
  return res;
};

const isPrivateHost = (h) => /^(localhost|127\.|0\.0\.0\.0|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|\[?::1)/.test(h) || h.endsWith(".local") || !h.includes(".");

const meta = (attr, name, content) => {
  if (!content) return;
  let els = [...document.head.querySelectorAll(`meta[${attr}="${name}"]:not([data-react-helmet])`)];
  if (!els.length) { const el = document.createElement("meta"); el.setAttribute(attr, name); document.head.appendChild(el); els = [el]; }
  els.forEach((el) => el.setAttribute("content", content));
};
const link = (rel, href) => {
  if (!href) return;
  let el = document.head.querySelector(`link[rel="${rel}"]`);
  if (!el) { el = document.createElement("link"); el.rel = rel; document.head.appendChild(el); }
  el.href = href;
};
const applyHead = (c) => {
  const indexable = !isPrivateHost(window.location.hostname) && (c ? c.seo.allow_indexing : true);
  meta("name", "robots", indexable ? "index, follow" : "noindex, nofollow");
  if (!c) return;
  const s = c.seo;
  if (s.meta_title && (document.title === "ApnaGhar" || !document.title)) document.title = s.meta_title;
  meta("name", "title", s.meta_title); meta("name", "description", s.meta_description); meta("name", "keywords", s.meta_keywords);
  meta("property", "og:title", s.og_title); meta("property", "og:description", s.og_description); meta("property", "og:image", abs(s.og_image));
  meta("property", "twitter:title", s.og_title); meta("property", "twitter:description", s.og_description);
  if (s.canonical_url) { link("canonical", s.canonical_url); meta("property", "og:url", s.canonical_url); }
  link("icon", abs(c.branding.favicon));
};

export const SiteProvider = ({ children }) => {
  const [config, setConfig] = useState(readCache);

  useEffect(() => {
    let alive = true, last = 0;
    const load = () => {
      if (Date.now() - last < 15000) return;
      last = Date.now();
      nativeFetch(`${API}/cust_api/site_config`, { cache: "no-store" }).then((r) => r.json()).then((d) => {
        if (!alive || !d.data) return;
        try { sessionStorage.setItem(CACHE, JSON.stringify(d.data)); } catch (e) { /* ignore */ }
        setConfig(d.data);
      }).catch(() => { last = 0; });          // the site keeps working with what it has
    };
    load();
    const timer = setInterval(() => document.visibilityState === "visible" && load(), 60000);
    const seen = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", seen);
    window.addEventListener("focus", seen);
    return () => { alive = false; clearInterval(timer); document.removeEventListener("visibilitychange", seen); window.removeEventListener("focus", seen); };
  }, []);

  useEffect(() => applyHead(config), [config]);

  // a feature counts as on until the configuration says otherwise
  const on = (name) => config?.features?.[name] !== false;
  return <Ctx.Provider value={{ config, on }}>{children}</Ctx.Provider>;
};

export const fmtDateTime = (value, regional) => {
  if (!value) return "";
  const d = new Date(value);
  const parts = Object.fromEntries(new Intl.DateTimeFormat("en-GB", { timeZone: "Asia/Kolkata", day: "2-digit", month: "2-digit", year: "numeric" }).formatToParts(d).map((p) => [p.type, p.value]));
  const format = regional?.date_format || "DD MMM YYYY";
  const date = format === "DD/MM/YYYY" ? `${parts.day}/${parts.month}/${parts.year}` : format === "YYYY-MM-DD" ? `${parts.year}-${parts.month}-${parts.day}`
    : d.toLocaleDateString("en-GB", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric" });
  return `${date}, ${d.toLocaleTimeString("en-US", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit", hour12: regional?.time_format !== "24h" })}`;
};

export const Unavailable = ({ title, text }) => (
  <div className="px-4 py-20 text-center">
    <h1 className="text-2xl font-bold" style={{ color: "var(--ng-text)" }}>{title}</h1>
    <p className="mt-2" style={{ color: "var(--ng-muted)" }}>{text}</p>
    <a href="/" className="inline-block px-5 py-2 mt-4 font-semibold text-white no-underline rounded-lg bg-[#D61F45]">Back to Home</a>
  </div>
);

// Wraps a route so a switched-off feature shows a clear notice instead of a form the server would refuse.
export const featureRoute = (feature, label, Component) => function Gated(props) {
  const { on } = useSite();
  return on(feature) ? <Component {...props} /> : <Unavailable title={`${label} is currently unavailable`} text="This feature has been switched off for now. Please check back later." />;
};

export const MaintenanceScreen = () => {
  const { config } = useSite();
  const c = config.contact;
  return (
    <div role="alert" className="flex flex-col items-center justify-center min-h-screen px-4 text-center bg-white">
      <div className="text-3xl font-bold text-[#17253a]" style={{ fontFamily: "Georgia, serif" }}>Apna<span className="text-[#D61F45]">Ghar</span></div>
      <h1 className="mt-6 text-2xl font-bold text-gray-800">We’ll be right back</h1>
      <p className="max-w-md mt-2 text-gray-600">{config.features.maintenance_message || "ApnaGhar is under maintenance. Please try again shortly."}</p>
      <p className="mt-4 text-sm text-gray-500">{c.contact && <a href={`tel:${c.contact}`} className="text-[#D61F45]">{c.contact}</a>}{c.contact && c.emaild_id && " · "}{c.emaild_id && <a href={`mailto:${c.emaild_id}`} className="text-[#D61F45]">{c.emaild_id}</a>}</p>
    </div>
  );
};
