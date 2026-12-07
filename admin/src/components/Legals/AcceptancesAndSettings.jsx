import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Settings, UserCheck } from "lucide-react";
import { Empty, Pager, Panel, Pill, SearchBox, Skeleton, TableShell, Td, when, useDebounced, useLoad } from "../shared/adminKit";
import { Btn, Check, ErrBox, Field, Note, inputCls, useCall } from "../VirtualTours/tourUi";
import { LANGS, LegalShell, Loaded, PAGES, api, notify } from "./legalKit";

const METHODS = { email_signup: "Email sign up", mobile_signup: "Mobile sign up", reacceptance_prompt: "Re-acceptance prompt" };
const typeName = (t) => PAGES.find((p) => p.type === t)?.title || t;

export const PolicyAcceptance = () => {
  const [q, setQ] = useState({ search: "", document_type: "", method: "", language: "", page: 1 });
  const search = useDebounced(q.search);
  const body = { ...q, search };
  const state = useLoad(() => api("acceptances", body), JSON.stringify(body));
  const set = (k) => (e) => setQ((p) => ({ ...p, [k]: e.target ? e.target.value : e, page: 1 }));
  return (
    <LegalShell title="User Policy Acceptance" icon={UserCheck} subtitle="Evidence of which exact version each user accepted. Users without a record are never assumed to have accepted.">
      <div className="grid gap-2 mb-3 sm:grid-cols-2 lg:grid-cols-5">
        <SearchBox value={q.search} onChange={set("search")} placeholder="Name, email, mobile or user ID…" />
        <select aria-label="Policy" className={inputCls} value={q.document_type} onChange={set("document_type")}><option value="">All policies</option><option value="terms">Terms &amp; Conditions</option><option value="privacy">Privacy Policy</option></select>
        <select aria-label="Method" className={inputCls} value={q.method} onChange={set("method")}><option value="">All methods</option>{Object.entries(METHODS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select aria-label="Language" className={inputCls} value={q.language} onChange={set("language")}><option value="">All languages</option>{Object.entries(LANGS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </div>
      <Loaded state={state}>
        {({ acceptances, meta }) => (state.loading ? <Skeleton /> : acceptances.length === 0 ? <Empty icon={UserCheck} title="No acceptance records" text="Records appear when users sign up or re-accept after Terms or the Privacy Policy are published." /> : (
          <>
            <TableShell minWidth={900} columns={["User", "Policy", "Version", "Language", "Method", "Accepted at"]}>
              {acceptances.map((a) => (
                <tr key={a.id}>
                  <Td><b>{a.user_name}</b><div className="text-xs text-[#64748B]">{a.contact} · {a.user_id}</div></Td>
                  <Td>{typeName(a.document_type)}</Td><Td>v{a.version}</Td><Td>{LANGS[a.language]}</Td><Td><Pill tone="purple">{METHODS[a.method] || a.method}</Pill></Td><Td>{when(a.accepted_at)}</Td>
                </tr>
              ))}
            </TableShell>
            <Pager meta={meta} onPage={(page) => setQ((p) => ({ ...p, page }))} />
          </>
        ))}
      </Loaded>
    </LegalShell>
  );
};

const BUSINESS = [["business_name", "Registered business name"], ["registration_info", "Registration information"], ["gst_number", "GST number"], ["office_address", "Office address"], ["address", "Address"], ["city", "City"], ["state", "State"], ["pin_code", "PIN code"], ["contact", "Contact number"], ["emaild_id", "Support e-mail"]];
const PERM_LABEL = { "legal.view": "View", "legal.create": "Create", "legal.edit": "Edit", "legal.publish": "Publish", "legal.archive": "Archive", "legal.restore": "Restore", "legal.view_acceptance": "View acceptances", "legal.manage_settings": "Manage settings" };

const StaffRow = ({ person, onSaved }) => {
  const [perms, setPerms] = useState(person.permissions);
  const call = useCall();
  const changed = [...perms].sort().join() !== [...person.permissions].sort().join();
  return (
    <tr>
      <Td><b>{person.name}</b><div className="text-xs text-[#64748B]">{person.is_superuser ? "Super Admin" : "Staff"}{!person.is_active && " · inactive"}</div></Td>
      {Object.keys(PERM_LABEL).map((p) => (
        <Td key={p} className="text-center"><input type="checkbox" aria-label={`${person.name}: ${PERM_LABEL[p]}`} checked={perms.includes(p)} disabled={person.is_superuser} className="accent-[#7C3AED]"
          onChange={(e) => setPerms((x) => (e.target.checked ? [...new Set([...x, "legal.view", p])] : x.filter((y) => y !== p && p !== "legal.view")))} /></Td>
      ))}
      <Td actions>{person.is_superuser ? <span className="text-xs text-[#64748B]">All</span> : <Btn small disabled={!changed || call.busy} onClick={() => call.run(() => api("permissions/save", { admin_id: person.id, permissions: perms }), (r) => { notify.ok(r.message); onSaved(); })}>Save</Btn>}<ErrBox>{call.err}</ErrBox></Td>
    </tr>
  );
};

const AuditTrail = () => {
  const [page, setPage] = useState(1);
  const state = useLoad(() => api("audit", { page }), page);
  return (
    <Panel title="Legal audit log">
      <Loaded state={state}>
        {({ logs, meta }) => (logs.length === 0 ? <p className="text-sm text-[#64748B]">No actions recorded yet.</p> : (
          <>
            <TableShell minWidth={760} columns={["When", "Administrator", "Action", "Document", "Detail"]}>
              {logs.map((l) => <tr key={l.id}><Td>{when(l.at)}</Td><Td>{l.actor || "—"}</Td><Td><Pill tone={l.ok ? "slate" : "red"}>{l.action}</Pill></Td><Td>{l.document_type ? `${typeName(l.document_type)} (${l.language})` : "—"}</Td><Td>{l.detail}</Td></tr>)}
            </TableShell>
            <Pager meta={meta} onPage={setPage} />
          </>
        ))}
      </Loaded>
    </Panel>
  );
};

const SettingsBody = ({ data, reload }) => {
  const [f, setF] = useState(data.settings);
  useEffect(() => setF(data.settings), [data]);
  const call = useCall();
  const save = () => call.run(() => api("settings/save", f), (r) => { notify.ok(r.message); reload(); });
  return (
    <>
      <div className="grid gap-3 mb-3 lg:grid-cols-2">
        <Panel title="Sign-up acceptance and reviews">
          <ErrBox>{call.err}</ErrBox>
          <Check label="Require acceptance of the published Terms and Privacy Policy at sign up" note="Checked by the server for both e-mail and mobile sign up. Applies only once those documents are published. Older mobile app builds that do not send acceptance will be refused while this is on."
            checked={f.enforce_signup_acceptance} onChange={(v) => setF((p) => ({ ...p, enforce_signup_acceptance: v }))} />
          <Field label="Flag documents this many days before their review date" error={call.fieldErr.review_reminder_days}><input type="number" min={1} max={365} className={inputCls} value={f.review_reminder_days} onChange={(e) => setF((p) => ({ ...p, review_reminder_days: e.target.value }))} /></Field>
          <Btn onClick={save} disabled={call.busy}>Save settings</Btn>
        </Panel>
        <Panel title="Business information (from General Settings)">
          <dl className="grid grid-cols-[auto,1fr] gap-x-4 gap-y-1 m-0 text-sm">
            {BUSINESS.map(([k, label]) => <React.Fragment key={k}><dt className="text-[#64748B] font-normal">{label}</dt><dd className="m-0">{data.business[k] || <Pill tone="orange">Not recorded</Pill>}</dd></React.Fragment>)}
          </dl>
          <p className="mt-2 mb-0 text-xs text-[#64748B]">Please verify these before publishing. <Link to="/admin-settings/general-setting">Open General Settings</Link></p>
        </Panel>
      </div>
      <Panel title="Staff permissions" className="mb-3">
        {data.staff.length === 0 ? <Note>Only a Super Admin can view and assign Legal Management permissions.</Note> : (
          <TableShell minWidth={880} columns={["Administrator", ...Object.values(PERM_LABEL), "Actions"]}>
            {data.staff.map((p) => <StaffRow key={`${p.id}:${p.permissions.join()}`} person={p} onSaved={reload} />)}
          </TableShell>
        )}
      </Panel>
      <AuditTrail />
    </>
  );
};

export const LegalSettings = () => {
  const state = useLoad(() => api("settings"), "settings");
  return (
    <LegalShell title="Legal Settings" icon={Settings} subtitle="Acceptance rules, permissions and the audit trail.">
      <Loaded state={state}>{(data) => <SettingsBody data={data} reload={state.reload} />}</Loaded>
    </LegalShell>
  );
};
