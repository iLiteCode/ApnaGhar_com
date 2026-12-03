// Application-wide interface translation (Marathi / Hindi) for every customer page.
//
// The customer app has ~150 files with thousands of hard-coded English labels. Instead of rewriting each component,
// this layer translates the rendered interface from LOCAL dictionaries (src/i18n/locales/<lang>/*.json), keyed by the
// English source text. It runs for the language chosen in the existing Navbar dropdown (single source of truth:
// navfeatures/i18n.js), needs no external service, and is presentation-only:
//   * only text nodes and the placeholder/title/aria-label/alt attributes are changed — never React state, API
//     values, <option value>, input values, ids, class names, or anything sent to the backend;
//   * a text node is only changed when its COMPLETE text equals a dictionary entry (so property names, addresses,
//     prices, phone numbers and user-entered text are never touched);
//   * the original text is remembered per node, so switching back to English restores it exactly.
import { useEffect } from "react";
import { useI18n } from "../navfeatures/i18n";
import { buildDictionary, translateText } from "./translate";
import "./devanagari.css";

const SKIP_TAGS = new Set(["SCRIPT", "STYLE", "NOSCRIPT", "CODE", "PRE", "SVG", "CANVAS"]);
const ATTRS = ["placeholder", "title", "aria-label", "alt"];
const SKIP_SELECTOR = "[data-no-translate], .notranslate, .gm-style, .leaflet-container";

const textStore = new WeakMap(); // Text node -> { orig, out }
const attrStore = new WeakMap(); // Element -> { [attr]: { orig, out } }

const skipped = (el) => !el || SKIP_TAGS.has(el.tagName) || (el.closest && el.closest(SKIP_SELECTOR));

const applyText = (node, lang) => {
  const el = node.parentElement;
  if (skipped(el) || el.tagName === "TEXTAREA") return; // a textarea's text is the user's typed value
  const cur = node.nodeValue;
  const info = textStore.get(node);
  if (info && info.out === cur) return; // already translated by us
  const m = cur.match(/^(\s*)([\s\S]*?)(\s*)$/);
  if (!m[2]) return;
  const tr = translateText(lang, m[2]);
  if (tr && tr !== m[2]) {
    const out = m[1] + tr + m[3];
    textStore.set(node, { orig: cur, out });
    node.nodeValue = out;
  } else if (info) {
    textStore.delete(node);
  }
};

const attrSkipped = (el) => !el || (el.closest && el.closest(SKIP_SELECTOR)); // textarea/input placeholders ARE translated

const applyAttrs = (el, lang) => {
  if (!el.getAttribute || attrSkipped(el)) return;
  let rec = attrStore.get(el);
  ATTRS.forEach((a) => {
    const cur = el.getAttribute(a);
    if (!cur) return;
    const info = rec && rec[a];
    if (info && info.out === cur) return;
    const tr = translateText(lang, cur);
    if (tr && tr !== cur) {
      if (!rec) { rec = {}; attrStore.set(el, rec); }
      rec[a] = { orig: cur, out: tr };
      el.setAttribute(a, tr);
    }
  });
};

const FILTER = { acceptNode: (n) => (n.nodeType === 1 && skipped(n) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) };

const walk = (root, lang) => {
  if (root.nodeType === 3) return applyText(root, lang);
  if (root.nodeType !== 1 || skipped(root)) return undefined;
  applyAttrs(root, lang);
  const tw = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, FILTER);
  let n = tw.nextNode();
  while (n) {
    if (n.nodeType === 3) applyText(n, lang);
    else applyAttrs(n, lang);
    n = tw.nextNode();
  }
  return undefined;
};

const restore = (root) => {
  const tw = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  let n = tw.currentNode;
  while (n) {
    if (n.nodeType === 3) {
      const info = textStore.get(n);
      if (info && info.out === n.nodeValue) n.nodeValue = info.orig;
      textStore.delete(n);
    } else if (n.nodeType === 1) {
      const rec = attrStore.get(n);
      if (rec) {
        Object.keys(rec).forEach((a) => { if (n.getAttribute(a) === rec[a].out) n.setAttribute(a, rec[a].orig); });
        attrStore.delete(n);
      }
    }
    n = tw.nextNode();
  }
};

let titleOrig = null;
const translateTitle = (lang) => {
  const cur = document.title;
  if (titleOrig && cur === titleOrig.out) return;
  const tr = translateText(lang, cur);
  if (tr && tr !== cur) { titleOrig = { orig: cur, out: tr }; document.title = tr; }
};

const DomTranslator = () => {
  const { lang } = useI18n();

  useEffect(() => {
    // always start from the English originals: switching mr -> hi must not keep the earlier Marathi output
    restore(document.body);
    if (titleOrig && document.title === titleOrig.out) document.title = titleOrig.orig;
    titleOrig = null;
    if (lang === "en") {
      if (titleOrig && document.title === titleOrig.out) document.title = titleOrig.orig;
      titleOrig = null;
      return undefined;
    }
    let cancelled = false;
    let observer;
    let raf = 0;
    const pending = new Set();

    const flush = () => {
      raf = 0;
      if (cancelled) return;
      const items = Array.from(pending);
      pending.clear();
      items.forEach((n) => { if (n.isConnected !== false) walk(n, lang); });
      translateTitle(lang);
    };
    const schedule = (n) => {
      pending.add(n);
      if (!raf) raf = requestAnimationFrame(flush);
    };

    buildDictionary(lang).then(() => {
      if (cancelled) return;
      walk(document.body, lang);
      translateTitle(lang);
      observer = new MutationObserver((muts) => {
        muts.forEach((m) => {
          if (m.type === "childList") m.addedNodes.forEach((n) => schedule(n));
          else if (m.type === "characterData") schedule(m.target);
          else if (m.type === "attributes") schedule(m.target);
        });
        if (document.title !== (titleOrig && titleOrig.out)) schedule(document.body.firstChild || document.body);
      });
      observer.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
      const t = document.querySelector("title");
      if (t) observer.observe(t, { childList: true, characterData: true, subtree: true });
    });

    // native dialogs are not part of the DOM: translate their message too
    const nativeAlert = window.alert;
    const nativeConfirm = window.confirm;
    window.alert = (msg) => nativeAlert.call(window, typeof msg === "string" ? translateText(lang, msg) || msg : msg);
    window.confirm = (msg) => nativeConfirm.call(window, typeof msg === "string" ? translateText(lang, msg) || msg : msg);

    return () => {
      cancelled = true;
      if (observer) observer.disconnect();
      if (raf) cancelAnimationFrame(raf);
      window.alert = nativeAlert;
      window.confirm = nativeConfirm;
    };
  }, [lang]);

  return null;
};

export default DomTranslator;
