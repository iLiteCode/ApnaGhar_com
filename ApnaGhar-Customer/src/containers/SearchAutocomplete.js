// Homepage Location autocomplete: fetching (debounced, cancellable, no duplicate requests) and the rows of the dropdown.
import React, { useEffect, useState } from "react";
import axios from "axios";
import { FaBuilding, FaHome } from "react-icons/fa";

export const MIN_CHARS = 3;
const DEBOUNCE_MS = 300;
const CACHE_MS = 30000;
const cache = new Map(); // typed text -> { items, at }: retyping or erasing a letter asks the server nothing new

const IDLE = { query: "", items: [], state: "idle" };

// -> { query, items, state: idle | loading | ok | error }. While loading, `items` are still those of `query`.
export const useAutocomplete = (text, attempt) => {
  const query = text.trim().replace(/\s+/g, " ").toLowerCase();
  const [result, setResult] = useState(IDLE);

  useEffect(() => {
    if (query.length < MIN_CHARS) {
      setResult(IDLE);
      return undefined;
    }
    const hit = cache.get(query);
    if (hit && Date.now() - hit.at < CACHE_MS) {
      setResult({ query, items: hit.items, state: "ok" });
      return undefined;
    }
    setResult((r) => ({ ...r, state: "loading" }));
    const control = new AbortController();
    const timer = setTimeout(() => {
      axios
        .post(`${process.env.REACT_APP_API_URL}/cust_api/search_options`, { autocomplete: 1, query }, { signal: control.signal, timeout: 10000 })
        .then((r) => {
          const items = r.data.suggestions || [];
          cache.set(query, { items, at: Date.now() });
          setResult({ query, items, state: "ok" });
        })
        .catch(() => {
          if (!control.signal.aborted) setResult({ query, items: [], state: "error" });
        });
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      control.abort(); // a newer keystroke: the older answer can never arrive after it
    };
  }, [query, attempt]);

  return result;
};

// the typed words in bold red wherever they start (or, from 3 letters, sit inside) a word of the label
const Highlighted = ({ text, query }) => {
  const terms = query.split(/[^a-z0-9.]+/i).filter(Boolean).sort((a, b) => b.length - a.length);
  if (!terms.length) return text;
  const escaped = terms.map((t) => `${t.length < 3 ? "\\b" : ""}${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`);
  return text.split(new RegExp(`(${escaped.join("|")})`, "ig")).map((part, i) => (i % 2 ? <mark key={i} className="hs-mark">{part}</mark> : part));
};

export const SuggestionRow = React.memo(({ item, query }) => {
  const project = item.entity === "project";
  const Icon = project ? FaBuilding : FaHome;
  return (
    <>
      <span className="hs-ac-main">
        <span className="hs-ac-icon" aria-hidden="true"><Icon size={12} /></span>
        <span className="hs-ac-text" data-no-translate="" title={item.label}><Highlighted text={item.label} query={query} /></span>
      </span>
      <small className="hs-ac-tag">{project ? "Project" : "Property"}</small>
    </>
  );
});
