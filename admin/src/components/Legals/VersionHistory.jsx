import React, { useState } from "react";
import { Link } from "react-router-dom";
import { Eye, GitCompare, History, RotateCcw } from "lucide-react";
import { Empty, Pager, Panel, Pill, Skeleton, TableShell, Td, when, useLoad } from "../shared/adminKit";
import { Btn, Modal, inputCls } from "../VirtualTours/tourUi";
import { Html, LANGS, LegalShell, Loaded, PAGES, api, pathOf } from "./legalKit";

const blocksOf = (html) => {
  const doc = new DOMParser().parseFromString(html || "", "text/html");
  return [...doc.body.querySelectorAll("h1,h2,h3,h4,h5,h6,p,li,tr,pre")]
    .filter((n) => !(n.tagName === "LI" && n.querySelector("p")))
    .map((n) => n.textContent.replace(/\s+/g, " ").trim()).filter(Boolean);
};
// longest common subsequence over text blocks
export const diffBlocks = (a, b) => {
  const x = blocksOf(a), y = blocksOf(b);
  const t = Array.from({ length: x.length + 1 }, () => new Array(y.length + 1).fill(0));
  for (let i = x.length - 1; i >= 0; i--) for (let j = y.length - 1; j >= 0; j--) t[i][j] = x[i] === y[j] ? t[i + 1][j + 1] + 1 : Math.max(t[i + 1][j], t[i][j + 1]);
  const out = [];
  let i = 0, j = 0;
  while (i < x.length || j < y.length) {
    if (i < x.length && j < y.length && x[i] === y[j]) { out.push(["same", x[i]]); i++; j++; }
    else if (j >= y.length || (i < x.length && t[i + 1][j] >= t[i][j + 1])) out.push(["del", x[i++]]);
    else out.push(["add", y[j++]]);
  }
  return out;
};

const Compare = ({ a, b, onClose }) => {
  const [older, newer] = a.version <= b.version ? [a, b] : [b, a];
  const state = useLoad(() => Promise.all([api("version", { version_id: older.id }), api("version", { version_id: newer.id })]).then(([x, y]) => ({ rows: diffBlocks(x.version.content, y.version.content) })), `${a.id}:${b.id}`);
  return (
    <Modal size="xl" title={`Compare version ${older.version} → ${newer.version}`} subtitle={`${newer.title} · ${LANGS[newer.language]}`} onClose={onClose}>
      <Loaded state={state}>
        {({ rows }) => (
          <div className="text-sm">
            <p className="text-xs text-[#64748B]">{rows.filter((r) => r[0] === "add").length} added and {rows.filter((r) => r[0] === "del").length} removed paragraphs (text comparison).</p>
            {rows.map(([kind, text], i) => <p key={i} className={`px-3 py-1 mb-1 rounded ${kind === "add" ? "legal-diff-add" : kind === "del" ? "legal-diff-del" : "text-[#475569]"}`}>{kind !== "same" && <span className="sr-only">{kind === "add" ? "Added: " : "Removed: "}</span>}{text}</p>)}
          </div>
        )}
      </Loaded>
    </Modal>
  );
};

const One = ({ id, onClose, footer }) => {
  const state = useLoad(() => api("version", { version_id: id }), id);
  const v = state.data?.version;
  return (
    <Modal size="xl" title={v ? `${v.title} — version ${v.version}` : "Version"} subtitle={v ? `Published ${when(v.created_at)} by ${v.created_by} · effective ${v.effective_date}` : ""} onClose={onClose} footer={v && footer?.(v)}>
      <Loaded state={state}>{(d) => <Html html={d.version.content} />}</Loaded>
    </Modal>
  );
};

/** Versions of one document, opened from the editor. */
export const VersionViewer = ({ doc, canRestore, onRestore, onClose }) => {
  const state = useLoad(() => api("versions", { id: doc.id, page_size: 100 }), doc.id);
  const [open, setOpen] = useState(null);
  const [pick, setPick] = useState([]);
  const [compare, setCompare] = useState(null);
  const toggle = (v) => setPick((p) => (p.some((x) => x.id === v.id) ? p.filter((x) => x.id !== v.id) : [...p.slice(-1), v]));
  if (compare) return <Compare a={compare[0]} b={compare[1]} onClose={() => setCompare(null)} />;
  if (open) return <One id={open} onClose={() => setOpen(null)} footer={(v) => canRestore && <Btn onClick={() => onRestore(v)}><RotateCcw size={14} />Restore as new draft</Btn>} />;
  return (
    <Modal size="lg" title="Version history" subtitle="Published versions are permanent. Restoring copies one into a new draft." onClose={onClose}
      footer={<Btn disabled={pick.length !== 2} onClick={() => setCompare(pick)}><GitCompare size={14} />Compare selected</Btn>}>
      <Loaded state={state}>
        {({ versions }) => (versions.length === 0 ? <p className="text-sm text-[#64748B]">Nothing has been published yet.</p> : (
          <ul className="p-0 m-0 list-none">
            {versions.map((v) => (
              <li key={v.id} className="flex items-start gap-3 py-2.5 border-b border-slate-100">
                <input type="checkbox" className="mt-1 accent-[#7C3AED]" aria-label={`Select version ${v.version} for comparison`} checked={pick.some((x) => x.id === v.id)} onChange={() => toggle(v)} />
                <div className="flex-1 min-w-0 text-sm"><b>Version {v.version}</b> {v.is_live && <Pill tone="green">Live</Pill>}<div className="text-xs text-[#64748B]">{when(v.created_at)} · {v.created_by}</div><div>{v.change_summary}</div></div>
                <Btn small tone="light" onClick={() => setOpen(v.id)}><Eye size={13} />View</Btn>
                {canRestore && <Btn small tone="soft" onClick={() => onRestore(v)}><RotateCcw size={13} />Restore</Btn>}
              </li>
            ))}
          </ul>
        ))}
      </Loaded>
    </Modal>
  );
};

const VersionHistory = () => {
  const [q, setQ] = useState({ document_type: "", language: "", page: 1 });
  const state = useLoad(() => api("versions", q), JSON.stringify(q));
  const [open, setOpen] = useState(null);
  const [pick, setPick] = useState([]);
  const [compare, setCompare] = useState(null);
  const set = (k) => (e) => { setPick([]); setQ((p) => ({ ...p, [k]: e.target.value, page: 1 })); };
  const toggle = (v) => setPick((p) => (p.some((x) => x.id === v.id) ? p.filter((x) => x.id !== v.id) : [...p.filter((x) => x.document_id === v.document_id).slice(-1), v]));
  return (
    <LegalShell title="Policy Version History" icon={History} subtitle="Every published version, kept permanently. Select two versions of the same document to compare them."
      actions={<Btn disabled={pick.length !== 2} onClick={() => setCompare(pick)}><GitCompare size={15} />Compare selected</Btn>}>
      <Panel className="mb-3"><div className="grid gap-2 sm:grid-cols-2">
        <select aria-label="Document" className={inputCls} value={q.document_type} onChange={set("document_type")}><option value="">All documents</option>{PAGES.map((p) => <option key={p.type} value={p.type}>{p.title}</option>)}</select>
        <select aria-label="Language" className={inputCls} value={q.language} onChange={set("language")}><option value="">All languages</option>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div></Panel>
      <Loaded state={state}>
        {({ versions, meta }) => (state.loading ? <Skeleton /> : versions.length === 0 ? <Empty icon={History} title="No published versions yet" text="A version is recorded each time a reviewed document is published." /> : (
          <>
            <TableShell minWidth={900} columns={["", "Document", "Version", "Language", "Published", "By", "Change summary", "Actions"]}>
              {versions.map((v) => (
                <tr key={v.id} className="group">
                  <Td><input type="checkbox" aria-label={`Select ${v.title} version ${v.version}`} checked={pick.some((x) => x.id === v.id)} onChange={() => toggle(v)} /></Td>
                  <Td><Link to={pathOf({ ...v, id: v.document_id })} className="font-semibold text-[#201D4D] no-underline hover:text-[#7C3AED]">{v.title}</Link></Td>
                  <Td>v{v.version} {v.is_live && <Pill tone="green">Live</Pill>}</Td><Td>{LANGS[v.language]}</Td>
                  <Td>{when(v.created_at)}<div className="text-xs text-[#64748B]">effective {v.effective_date}</div></Td><Td>{v.created_by}</Td>
                  <Td>{v.change_summary}{v.legal_reviewer && <div className="text-xs text-[#64748B]">Reviewed by {v.legal_reviewer}</div>}</Td>
                  <Td actions><Btn small tone="light" onClick={() => setOpen(v.id)}><Eye size={13} />View</Btn></Td>
                </tr>
              ))}
            </TableShell>
            <Pager meta={meta} onPage={(page) => setQ((p) => ({ ...p, page }))} />
          </>
        ))}
      </Loaded>
      {open && <One id={open} onClose={() => setOpen(null)} />}
      {compare && <Compare a={compare[0]} b={compare[1]} onClose={() => setCompare(null)} />}
    </LegalShell>
  );
};

export default VersionHistory;
