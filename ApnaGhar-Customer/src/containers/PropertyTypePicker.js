// Category-wise, multi-select Property Type + BHK picker. Used as the home search popover (Search.js) and inline on the
// Search Results page. It only edits a { types: [keys], bhk: [keys] } value; searching is done by the caller's existing button.
import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { FiChevronDown, FiCheck } from "react-icons/fi";
import { TYPES, CATEGORIES, BHK_OPTIONS, EXTRAS, EXTRA_KEYS, allowedTypes, tabAllowsBhk, hasBhkType, prune, toggle, summarize, selected, describe, EMPTY } from "../utils/propertyTypes";
import "./propertyTypePicker.css";

// The panel content (chips + BHK + footer).
export const PropertyTypePanel = ({ tab, value, onApply, onClear, idPrefix = "pt" }) => {
  const [draft, setDraft] = useState(() => prune(value || EMPTY, tab));
  const [closed, setClosed] = useState({});
  const rootRef = useRef(null);
  const allowed = new Set(allowedTypes(tab));
  const showBhk = tabAllowsBhk(tab);
  const bhkOn = showBhk && hasBhkType(draft.types);

  useEffect(() => {
    const first = rootRef.current && rootRef.current.querySelector(".pt-chip");
    if (first) first.focus({ preventScroll: true });
  }, []);

  const pickType = (key) => setDraft((d) => prune({ ...d, types: toggle(d.types, key) }, tab));
  const pickExtra = (group, value) => setDraft((d) => ({ ...d, [group]: toggle(d[group], value) }));
  const pickBhk = (key) => bhkOn && setDraft((d) => ({ ...d, bhk: toggle(d.bhk, key) }));
  const count = selected(draft).length;

  return (
    <div className="pt-panel" ref={rootRef} role="group" aria-label={tab === "Projects" ? "Project type and status" : "Property type and filters"}>
      <div className="pt-scroll">
        {CATEGORIES.map((cat) => {
          const keys = cat.types.filter((k) => allowed.has(k));
          if (!keys.length) return null;
          const open = !closed[cat.key];
          const bodyId = `${idPrefix}-${cat.key}`;
          return (
            <section className="pt-cat" key={cat.key}>
              <button type="button" className="pt-cat-head" aria-expanded={open} aria-controls={bodyId} onClick={() => setClosed((c) => ({ ...c, [cat.key]: open }))}>
                <span>{cat.label}</span>
                <FiChevronDown className={`pt-chev ${open ? "is-open" : ""}`} size={16} aria-hidden="true" />
              </button>
              <div id={bodyId} className={`pt-body ${open ? "is-open" : ""}`} aria-hidden={!open}>
                <div className="pt-body-in">
                  <div className="pt-chips">
                    {keys.map((k) => {
                      const on = draft.types.includes(k);
                      return (
                        <button type="button" key={k} className={`pt-chip ${on ? "is-on" : ""}`} aria-pressed={on} tabIndex={open ? 0 : -1} onClick={() => pickType(k)}>
                          {on && <FiCheck size={13} aria-hidden="true" />}
                          <span>{TYPES[k].label}</span>
                        </button>
                      );
                    })}
                  </div>
                  {cat.key === "residential" && showBhk && (
                    <div className={`pt-bhk ${bhkOn ? "" : "is-off"}`}>
                      <div className="pt-bhk-title"><span>BHK Configuration</span></div>
                      <div className="pt-chips">
                        {BHK_OPTIONS.map((b) => {
                          const on = draft.bhk.includes(b.key);
                          return (
                            <button type="button" key={b.key} className={`pt-chip ${on ? "is-on" : ""}`} aria-pressed={on} aria-disabled={!bhkOn} disabled={!bhkOn} tabIndex={open ? 0 : -1} onClick={() => pickBhk(b.key)}>
                              {on && <FiCheck size={13} aria-hidden="true" />}
                              <span>{b.label}</span>
                            </button>
                          );
                        })}
                      </div>
                      {!bhkOn && <p className="pt-hint">Select Flat or House/Villa to choose BHK</p>}
                    </div>
                  )}
                </div>
              </div>
            </section>
          );
        })}
        {EXTRA_KEYS.filter((g) => EXTRAS[g].tabs.includes(tab)).map((g) => (
          <section className="pt-cat" key={g}>
            <div className="pt-cat-head" id={`${idPrefix}-${g}`}><span>{EXTRAS[g].title}</span></div>
            <div className="pt-body is-open">
              <div className="pt-body-in">
                <div className="pt-chips" role="group" aria-labelledby={`${idPrefix}-${g}`}>
                  {EXTRAS[g].options.map(([value, label]) => {
                    const on = draft[g].includes(value);
                    return (
                      <button type="button" key={value} className={`pt-chip ${on ? "is-on" : ""}`} aria-pressed={on} onClick={() => pickExtra(g, value)}>
                        {on && <FiCheck size={13} aria-hidden="true" />}
                        <span>{label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
          </section>
        ))}
      </div>
      <div className="pt-foot">
        <button type="button" className="pt-clear" onClick={() => { setDraft(EMPTY); onClear(); }} disabled={!count && !selected(value).length}>Clear All</button>
        <button type="button" className="pt-apply" onClick={() => onApply(prune(draft, tab))}>Apply Filters</button>
      </div>
    </div>
  );
};

// Text shown inside the search-bar field. Each translatable word is its own node so the DOM translator can replace it.
export const PropertyTypeSummary = ({ value, anyLabel = "Any Property Type" }) => {
  const sum = summarize(value || EMPTY);
  if (sum.kind === "any") return <span>{anyLabel}</span>;
  if (sum.kind === "count") return <><span>{sum.n}</span> <span>Filters Selected</span></>;
  return <>{sum.labels.map((t, i) => <React.Fragment key={t}>{i ? ", " : ""}<span>{t}</span></React.Fragment>)}</>;
};

export const describeSelection = describe;

// Popover under the field: portal into <body> (like the other hero dropdowns, so nothing can clip it); a bottom sheet on phones.
export const PropertyTypePopover = ({ anchorRef, panelRef, tab, value, onApply, onClear }) => {
  const [style, setStyle] = useState(null);

  useLayoutEffect(() => {
    const place = () => {
      const el = anchorRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      const vw = window.innerWidth;
      if (vw < 640) {
        setStyle({ position: "fixed", zIndex: 2147483000, left: 8, right: 8, bottom: 8, maxHeight: "82vh", sheet: true });
        return;
      }
      const header = document.querySelector("[data-fixed-header]");
      const headerBottom = header ? header.getBoundingClientRect().bottom : 0;
      const width = Math.min(600, vw - 16);
      const below = window.innerHeight - r.bottom - 8;
      const above = r.top - 8 - headerBottom;
      const flip = below < 360 && above > below;
      const next = { position: "fixed", zIndex: 2147483000, width, left: Math.max(8, Math.min(r.left, vw - width - 8)), maxHeight: Math.max(280, Math.min(640, flip ? above : below)) };
      if (flip) next.bottom = window.innerHeight - r.top + 8; else next.top = r.bottom + 8;
      setStyle(next);
    };
    place();
    window.addEventListener("resize", place);
    return () => window.removeEventListener("resize", place);
  }, [anchorRef]);

  if (!style) return null;
  const { sheet, ...css } = style;
  return createPortal(
    <div ref={panelRef} className={`pt-pop ${sheet ? "is-sheet" : ""}`} style={css} role="dialog" aria-label="Property type">
      <PropertyTypePanel tab={tab} value={value} onApply={onApply} onClear={onClear} idPrefix="pt-home" />
    </div>,
    document.body,
  );
};
