import React, { useState } from "react";
import { Link } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { BellRing, CheckCircle2, Clock, Download, RefreshCw, Smartphone, Trash2, XCircle } from "lucide-react";
import { Btn, inputCls, Note, Spinner } from "../VirtualTours/tourUi";
import { csv, Empty, Failed, makeApi, Page, Pager, Pill, SearchBox, Skeleton, Stats, TableShell, Td, useDebounced, useLoad, when } from "../shared/adminKit";
import { useModuleCan } from "../../NavAccess";

const api = makeApi("admin_app_launch");
const PLATFORM = { android: "Android", ios: "iOS", both: "Android + iOS" };
const STATUS = { pending: ["Pending", "amber"], sending: ["Sending", "slate"], notified: ["Notified", "green"], failed: ["Failed", "red"] };
const EMPTY = { search: "", platform: "", status: "", account: "", date_from: "", date_to: "" };

const AppLaunchRegistrations = () => {
  const may = useModuleCan("notifications");
  const [filters, setFilters] = useState(EMPTY);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(25);
  const [picked, setPicked] = useState([]);
  const [busy, setBusy] = useState("");
  const search = useDebounced(filters.search);
  const query = { ...filters, search, page, page_size: size };
  const { data: d, error, loading, reload } = useLoad(() => api("list", query), JSON.stringify(query));

  const set = (k, v) => { setFilters((f) => ({ ...f, [k]: v })); setPage(1); setPicked([]); };
  const run = (key, work) => { setBusy(key); work().catch((e) => toast.error(e.message)).finally(() => setBusy("")); };
  const exportRows = () => run("export", () => api("export", { ...filters, search }).then((r) => csv("app-launch-registrations",
    ["Country code", "Mobile", "Email", "Email updates", "Platform", "Customer ID", "Consent", "Registered", "Status", "Notified platforms", "Notified at", "Last error"],
    r.registrations.map((x) => [x.country_code, x.mobile, x.email, x.email_updates ? "Yes" : "No", PLATFORM[x.platform], x.user_id, x.consent ? "Yes" : "No", when(x.created_at), STATUS[x.status]?.[0] || x.status, x.notified_platforms.join(" "), x.notified_at ? when(x.notified_at) : "", x.last_error]))));
  const act = (action) => {
    const text = action === "delete" ? `Permanently delete ${picked.length} registration(s)?`
      : `Send the launch notice to ${picked.length ? `the ${picked.length} selected` : "all waiting"} consenting registrant(s)? This sends real messages (up to 50 per run).`;
    if (!window.confirm(text)) return;
    run(action, () => api("action", { action, ids: picked }).then((r) => { toast.success(r.message); setPicked([]); reload(); }));
  };

  const rows = d?.registrations || [];
  const allPicked = rows.length > 0 && rows.every((r) => picked.includes(r.id));
  const live = d?.delivery.status === "live";

  return (
    <Page title="App Launch Registrations" subtitle="People who asked to be told when the ApnaGhar mobile app is available."
      actions={<>
        <Btn tone="light" onClick={reload}><RefreshCw size={15} />Refresh</Btn>
        {may.export && <Btn tone="light" disabled={!d?.total || busy === "export"} onClick={exportRows}><Download size={15} />{busy === "export" ? "Exporting…" : "Export CSV"}</Btn>}
        {may.edit && <Btn disabled={!live || !d?.counts.all || busy === "notify"} onClick={() => act("notify")}><BellRing size={15} />{busy === "notify" ? "Sending…" : picked.length ? "Notify selected" : "Send launch notice"}</Btn>}
      </>}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      <Stats cards={[["", "Registrations", d?.counts.all, Smartphone, "bg-purple-50 text-[#8B2CF5]"], ["pending", "Pending", d?.counts.pending, Clock, "bg-amber-50 text-amber-700"],
        ["notified", "Notified", d?.counts.notified, CheckCircle2, "bg-green-50 text-green-700"], ["failed", "Failed", d?.counts.failed, XCircle, "bg-red-50 text-red-600"]]} active={filters.status} onPick={(k) => set("status", k)} />
      {d && <Note>{live ? `The app is live for: ${d.delivery.platforms.map((p) => PLATFORM[p]).join(", ")}.` : "The app is not live yet, so launch notices cannot be sent."}{" "}
        E-mail: {d.delivery.email ? "configured" : "not configured"}. SMS: {d.delivery.sms ? "configured." : d.delivery.sms_reason} Registered customers also receive an in-app notification.{" "}
        {may.isSuper && <Link to="/admin-settings/general-setting?section=apps">Mobile application settings</Link>}</Note>}
      <div className="grid grid-cols-1 gap-2 my-3 sm:grid-cols-2 lg:grid-cols-6">
        <SearchBox value={filters.search} onChange={(v) => set("search", v)} placeholder="Search mobile, e-mail or customer ID" label="Search registrations" />
        <select aria-label="Platform" className={inputCls} value={filters.platform} onChange={(e) => set("platform", e.target.value)}><option value="">All platforms</option>{Object.entries(PLATFORM).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <select aria-label="Account type" className={inputCls} value={filters.account} onChange={(e) => set("account", e.target.value)}><option value="">Customers and guests</option><option value="customer">Linked customers</option><option value="guest">Guests</option></select>
        <input aria-label="Registered from" type="date" className={inputCls} value={filters.date_from} onChange={(e) => set("date_from", e.target.value)} />
        <input aria-label="Registered to" type="date" className={inputCls} value={filters.date_to} onChange={(e) => set("date_to", e.target.value)} />
      </div>
      {error && <Failed error={error} onRetry={reload} />}
      {loading && !d && <Skeleton />}
      {d && !error && rows.length === 0 && <Empty icon={BellRing} title="No registrations found" text="Sign-ups from the website's Download App page appear here." />}
      {d && !error && rows.length > 0 && (<>
        {may.delete && picked.length > 0 && <div className="flex items-center gap-2 mb-2"><span className="text-sm">{picked.length} selected</span><Btn small tone="red" disabled={busy === "delete"} onClick={() => act("delete")}><Trash2 size={13} />Delete</Btn></div>}
        <TableShell columns={["Select", "Mobile", "Email", "Platform", "Customer", "Consent", "Registered", "Status"]} minWidth={980}>
          {rows.map((r) => (
            <tr key={r.id} className="group">
              <Td><input type="checkbox" aria-label={`Select ${r.mobile}`} checked={picked.includes(r.id)} onChange={(e) => setPicked((p) => (e.target.checked ? [...p, r.id] : p.filter((x) => x !== r.id)))} /></Td>
              <Td><span className="whitespace-nowrap">{r.country_code} {r.mobile}</span></Td>
              <Td><span className="break-all">{r.email || "—"}</span>{r.email && <div className="text-xs text-[#64748B]">{r.email_updates ? "Wants e-mail updates" : "No e-mail updates"}</div>}</Td>
              <Td>{PLATFORM[r.platform]}</Td>
              <Td>{r.user_id ? <span className="text-xs break-all">{r.user_id}</span> : "Guest"}</Td>
              <Td>{r.consent ? "Yes" : "No"}</Td>
              <Td>{when(r.created_at)}</Td>
              <Td><Pill tone={STATUS[r.status]?.[1] || "slate"}>{STATUS[r.status]?.[0] || r.status}</Pill>{r.notified_at && <div className="text-xs text-[#64748B]">{when(r.notified_at)}</div>}{r.last_error && <div className="text-xs text-red-600">{r.last_error}</div>}</Td>
            </tr>
          ))}
        </TableShell>
        <label className="flex items-center gap-2 mt-2 text-sm text-[#64748B]"><input type="checkbox" checked={allPicked} onChange={(e) => setPicked(e.target.checked ? rows.map((r) => r.id) : [])} />Select everything on this page</label>
        <Pager meta={d} onPage={setPage} onSize={(n) => { setSize(n); setPage(1); }} />
      </>)}
      {loading && d && <Spinner />}
    </Page>
  );
};

export default AppLaunchRegistrations;
