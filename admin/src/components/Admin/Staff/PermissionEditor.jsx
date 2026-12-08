import React, { useEffect, useRef, useState } from "react";
import { ChevronDown, ShieldCheck } from "lucide-react";
import { Btn, cx } from "../../VirtualTours/tourUi";

// The permission accordion used by "Add Staff Admin" and "Manage Permissions". The list of modules and actions comes from the
// server (it only contains what a Staff Admin can ever hold), so no Super Admin capability can appear here.

// Any action on a module needs View on it; removing View removes the other actions. The server applies the same rule.
export const toggle = (selected, module, key, on) => {
  const next = new Set(selected);
  const view = `${module.key}.view`;
  if (on) { next.add(key); next.add(view); } else if (key === view) module.actions.forEach((a) => next.delete(a.key)); else next.delete(key);
  return [...next];
};

// actions that remove data or change what the public sees: confirmed before saving
const SENSITIVE = ["delete", "approve", "reject", "export"];
export const sensitiveOf = (catalog, keys) => {
  const out = [];
  catalog.forEach((g) => g.modules.forEach((m) => m.actions.forEach((a) => {
    if (keys.includes(a.key) && (SENSITIVE.includes(a.action) || m.key === "users" || (m.key === "notifications" && a.action === "create"))) out.push(`${m.label}: ${a.label}`);
  })));
  return out;
};

const GroupBox = ({ checked, partial, onChange, label }) => {
  const ref = useRef(null);
  useEffect(() => { if (ref.current) ref.current.indeterminate = partial; }, [partial]);
  return <input ref={ref} type="checkbox" className="w-4 h-4 accent-[#8B2CF5]" aria-label={label} checked={checked} onChange={(e) => onChange(e.target.checked)} />;
};

export const PermissionSummary = ({ catalog, selected }) => {
  const rows = catalog.flatMap((g) => g.modules).map((m) => [m.label, m.actions.filter((a) => selected.includes(a.key)).map((a) => a.label)]).filter(([, a]) => a.length);
  return (
    <div className="p-3 border rounded-xl bg-purple-50/60 border-purple-100" aria-live="polite">
      <div className="flex items-center gap-2 mb-1 text-sm font-bold text-[#201D4D]"><ShieldCheck size={15} />Permission summary: {selected.length ? `${selected.length} in ${rows.length} module${rows.length === 1 ? "" : "s"}` : "none"}</div>
      {rows.length === 0 ? <div className="text-xs text-[#64748B]">This account can only open its own profile.</div>
        : <ul className="pl-4 m-0 text-xs text-[#475569]">{rows.map(([label, actions]) => <li key={label}><b>{label}</b>: {actions.join(", ")}</li>)}</ul>}
    </div>
  );
};

const PermissionEditor = ({ catalog, selected, onChange }) => {
  const [closed, setClosed] = useState({});
  const setModule = (module, on) => {
    const own = module.actions.map((a) => a.key);
    onChange(on ? [...new Set([...selected, ...own])] : selected.filter((k) => !own.includes(k)));
  };
  const all = catalog.flatMap((g) => g.modules);
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
        <span className="text-xs text-[#64748B]">Everything is off until you tick it.</span>
        <span className="flex gap-2">
          <Btn tone="light" small onClick={() => setClosed({})}>Expand all</Btn>
          <Btn tone="light" small onClick={() => setClosed(Object.fromEntries(catalog.map((g) => [g.group, true])))}>Collapse all</Btn>
          <Btn tone="light" small disabled={!all.some((m) => m.actions.some((a) => selected.includes(a.key)))} onClick={() => onChange([])}>Clear everything</Btn>
        </span>
      </div>
      {catalog.map((g) => {
        const count = g.modules.reduce((n, m) => n + m.actions.filter((a) => selected.includes(a.key)).length, 0);
        const isOpen = !closed[g.group];
        return (
          <section key={g.group} className="mb-2 overflow-hidden border rounded-xl border-[#E2E8F0]">
            <button type="button" aria-expanded={isOpen} onClick={() => setClosed((c) => ({ ...c, [g.group]: isOpen }))} className="flex items-center justify-between w-full gap-2 px-3 py-2.5 text-sm font-bold text-left border-0 text-[#201D4D] bg-[#F1F3F9] focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-purple-500">
              <span>{g.group}</span>
              <span className="flex items-center gap-2">{count > 0 && <span className="px-2 py-0.5 text-[11px] rounded-full bg-[#8B2CF5] text-white">{count}</span>}<ChevronDown size={16} className={cx("transition-transform", isOpen && "rotate-180")} /></span>
            </button>
            {isOpen && g.modules.map((m) => {
              const on = m.actions.filter((a) => selected.includes(a.key)).length;
              return (
                <fieldset key={m.key} data-testid={`module-${m.key}`} className="px-3 py-2.5 m-0 border-0 border-t border-solid border-slate-100">
                  <div className="flex items-center gap-2 mb-1.5">
                    <GroupBox label={`Select all ${m.label}`} checked={on === m.actions.length} partial={on > 0 && on < m.actions.length} onChange={(v) => setModule(m, v)} />
                    <span className="text-sm font-semibold text-[#172033]">{m.label}</span>
                    {on > 0 && <button type="button" onClick={() => setModule(m, false)} className="ml-auto text-xs font-semibold bg-transparent border-0 text-[#6d1fc9] hover:underline">Clear</button>}
                  </div>
                  <div className="flex flex-wrap gap-1.5 pl-6">
                    {m.actions.map((a) => {
                      const checked = selected.includes(a.key);
                      return (
                        <label key={a.key} className={cx("inline-flex items-center gap-1.5 px-2.5 py-1 m-0 text-xs font-semibold border rounded-full cursor-pointer focus-within:ring-2 focus-within:ring-purple-400", checked ? "border-[#8B2CF5] bg-purple-50 text-[#6d1fc9]" : "border-[#E2E8F0] text-[#64748B]")}>
                          <input type="checkbox" className="accent-[#8B2CF5]" checked={checked} aria-label={`${m.label}: ${a.label}`} onChange={(e) => onChange(toggle(selected, m, a.key, e.target.checked))} />{a.label}
                        </label>
                      );
                    })}
                  </div>
                  {m.note && <div className="pl-6 mt-1.5 text-[11px] text-[#64748B]">{m.note}</div>}
                </fieldset>
              );
            })}
          </section>
        );
      })}
    </div>
  );
};

export default PermissionEditor;
