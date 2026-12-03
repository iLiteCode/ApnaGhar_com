// Dictionary loading + lookup for the DOM translation layer.
// Dictionaries live in src/i18n/locales/<lang>/*.json as { "English source text": "translation" } and are loaded
// lazily (one webpack chunk per language), so English users never download them.
import patterns from "./patterns";

const dicts = {}; // lang -> { exact: Map, lower: Map }
const loading = {};

const norm = (s) => s.replace(/\s+/g, " ").trim();

const load = {
  mr: () => Promise.all([
    import("./locales/mr/homeSearch.json"), import("./locales/mr/homeWhy.json"), import("./locales/mr/download.json"), import("./locales/mr/ui.json"), import("./locales/mr/amenities.json"), import("./locales/mr/nearby.json"),
    import("./locales/mr/values.json"), import("./locales/mr/validation.json"), import("./locales/mr/auth.json"), import("./locales/mr/search.json"), import("./locales/mr/signup.json"),
  ]),
  hi: () => Promise.all([
    import("./locales/hi/homeSearch.json"), import("./locales/hi/homeWhy.json"), import("./locales/hi/download.json"), import("./locales/hi/ui.json"), import("./locales/hi/amenities.json"), import("./locales/hi/nearby.json"),
    import("./locales/hi/values.json"), import("./locales/hi/validation.json"), import("./locales/hi/auth.json"), import("./locales/hi/search.json"), import("./locales/hi/signup.json"),
  ]),
};

export const buildDictionary = (lang) => {
  if (dicts[lang]) return Promise.resolve(dicts[lang]);
  if (!load[lang]) return Promise.resolve(null);
  if (!loading[lang]) {
    loading[lang] = load[lang]().then((mods) => {
      const exact = new Map();
      const lower = new Map();
      mods.forEach((m) => {
        const obj = m.default || m;
        Object.keys(obj).forEach((k) => {
          const v = obj[k];
          if (!v) return;
          exact.set(norm(k), v);
          lower.set(norm(k).toLowerCase(), v);
        });
      });
      dicts[lang] = { exact, lower };
      return dicts[lang];
    });
  }
  return loading[lang];
};

const NUM = /\d[\d,]*(?:\.\d+)?/g;

const lookup = (d, text) => {
  const direct = d.exact.get(text) || d.lower.get(text.toLowerCase());
  if (direct) return direct;
  return null;
};

// Returns the translation of a complete UI string, or null when it is not a known interface string.
export const translateText = (lang, raw) => {
  const d = dicts[lang];
  if (!d) return null;
  const text = norm(raw);
  if (text.length < 2 || text.length > 240) return null;
  let hit = lookup(d, text);
  if (hit) return hit;

  // trailing punctuation: "Name:" / "Name *" / "Loading..."
  const tail = text.match(/^(.*?)(\s*[:*.…]+|\s*\*)$/);
  if (tail && tail[1]) {
    hit = lookup(d, tail[1]);
    if (hit) return hit + tail[2];
  }

  // numbers: "10 Properties Found" -> "{n} Properties Found"
  if (/\d/.test(text)) {
    const nums = text.match(NUM) || [];
    const tpl = text.replace(NUM, "{n}");
    hit = lookup(d, tpl);
    if (hit) {
      let i = 0;
      return hit.replace(/\{n\}/g, () => nums[i++] || "");
    }
  }

  // generic "<prefix> {name}" patterns that are shared by many pages
  for (let i = 0; i < patterns.length; i += 1) {
    const p = patterns[i];
    const m = text.match(p.re);
    if (m && (!p.need || p.need.every((g) => translateText(lang, m[g])))) {
      const tr = d.exact.get(p.key);
      // captured parts that are themselves interface terms ("Apartment", "Rent", "1 BHK") are translated; names stay
      if (tr) return tr.replace(/\{(\d)\}/g, (_, g) => (m[+g] ? translateText(lang, m[+g]) || m[+g] : ""));
    }
  }
  return null;
};

export const dictionarySize = (lang) => (dicts[lang] ? dicts[lang].exact.size : 0);
