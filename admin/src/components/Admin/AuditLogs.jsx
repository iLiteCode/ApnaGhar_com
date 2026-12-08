import React, { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";

const BASE = process.env.REACT_APP_API_BASE_URL;
const fmt = (v) => (v ? new Date(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—");
const SOURCES = [["all", "All Activity"], ["users", "User Activity"], ["properties", "Property Activity"], ["projects", "Project Activity"], ["auth", "Authentication"], ["settings", "Settings Changes"], ["staff", "Staff & Access"]];
const TONE = { users: "bg-blue-100 text-blue-700", properties: "bg-purple-100 text-purple-700", projects: "bg-indigo-100 text-indigo-700", auth: "bg-amber-100 text-amber-700", settings: "bg-gray-200 text-gray-700", staff: "bg-pink-100 text-pink-700" };

// Read-only audit feed over the existing audit collections (who / what / when / why only). Superuser only, enforced by the API.
const AuditLogs = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const source = new URLSearchParams(location.search).get("source") || "all";
  const [search, setSearch] = useState("");
  const [debounced, setDebounced] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => { const t = setTimeout(() => { setDebounced(search); setPage(1); }, 350); return () => clearTimeout(t); }, [search]);
  useEffect(() => { setPage(1); }, [source]);
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const res = await fetch(`${BASE}/cust_api/admin_nav/audit`, { method: "POST", headers: { Authorization: `Token ${sessionStorage.getItem("token")}`, "Content-Type": "application/json" }, body: JSON.stringify({ source, search: debounced, page, page_size: 25 }) });
      const d = await res.json().catch(() => ({}));
      if (!res.ok || d.status === 0) throw new Error(res.status === 401 ? "Your admin session has expired. Please log in again." : res.status === 403 ? "Only a superuser can view the audit logs." : d.message || "Could not load the logs.");
      setData(d);
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  }, [source, debounced, page]);
  useEffect(() => { load(); }, [load]);

  return (
    <div className="w-full max-w-full min-w-0" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(14px, 2vw, 24px) 24px" }}>
      <h2 className="m-0 text-2xl font-bold text-gray-800">Activity and Audit Logs</h2>
      <p className="m-0 mt-1 mb-4 text-sm text-gray-500">Who did what, and when. Passwords, tokens and before/after values are never shown here.</p>
      <div className="flex flex-wrap gap-2 mb-3">
        {SOURCES.map(([k, l]) => <button key={k} type="button" aria-pressed={source === k} onClick={() => navigate(k === "all" ? "/audit-logs" : `/audit-logs?source=${k}`)} className={`px-4 py-1.5 text-sm font-semibold rounded-full ${source === k ? "bg-purple-600 text-white" : "bg-gray-100 text-gray-700 hover:bg-gray-200"}`}>{l}</button>)}
      </div>
      <input aria-label="Search logs" placeholder="Search action, admin, target or reason" value={search} onChange={(e) => setSearch(e.target.value)} className="w-full px-3 py-2 mb-3 text-sm bg-white border border-gray-300 rounded-lg sm:w-96 focus:outline-none focus:ring-2 focus:ring-purple-400" />
      <div className="overflow-hidden bg-white border border-gray-100 shadow-sm rounded-xl">
        {loading && <div className="px-4 py-10 text-center text-gray-500">Loading logs…</div>}
        {!loading && error && <div role="alert" className="px-4 py-10 text-center text-red-600">{error} <button type="button" className="ml-2 underline" onClick={load}>Retry</button></div>}
        {!loading && !error && data && (data.logs.length === 0 ? <div className="px-4 py-10 text-center text-gray-500">No log entries match.</div> : (
          <div className="overflow-x-auto"><table className="w-full text-sm text-left">
            <thead className="text-xs tracking-wide text-gray-600 uppercase bg-gray-50"><tr>{["When", "Area", "Action", "By", "Target", "Reason / detail", "Result"].map((h) => <th key={h} className="px-3 py-3 whitespace-nowrap">{h}</th>)}</tr></thead>
            <tbody>{data.logs.map((r, i) => (
              <tr key={i} className="border-t border-gray-100 hover:bg-purple-50/40">
                <td className="px-3 py-2.5 whitespace-nowrap">{fmt(r.created_at)}</td>
                <td className="px-3 py-2.5"><span className={`inline-block px-2 py-0.5 text-xs font-semibold rounded-full ${TONE[r.source]}`}>{r.source}</span></td>
                <td className="px-3 py-2.5 font-medium text-gray-800 capitalize">{String(r.action).replace(/_/g, " ")}</td><td className="px-3 py-2.5">{r.actor || "system"}</td>
                <td className="px-3 py-2.5"><span className="font-mono text-xs text-gray-500">{r.target ? (String(r.target).length > 12 ? `…${String(r.target).slice(-10)}` : r.target) : "—"}</span></td>
                <td className="px-3 py-2.5 text-gray-600">{r.reason || "—"}</td>
                <td className="px-3 py-2.5">{r.ok ? <span className="text-green-600">OK</span> : <span className="font-semibold text-red-600">Failed</span>}</td>
              </tr>))}</tbody></table></div>))}
        {data && !error && (
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm text-gray-600 border-t border-gray-100">
            <div>{data.total} entr{data.total === 1 ? "y" : "ies"}</div>
            <div className="flex items-center gap-2">
              <button type="button" disabled={data.page <= 1} onClick={() => setPage(data.page - 1)} className="px-3 py-1.5 bg-gray-100 border border-gray-200 rounded-lg disabled:opacity-50">Prev</button>
              <span>Page {data.page} / {data.pages}</span>
              <button type="button" disabled={data.page >= data.pages} onClick={() => setPage(data.page + 1)} className="px-3 py-1.5 bg-gray-100 border border-gray-200 rounded-lg disabled:opacity-50">Next</button>
            </div>
          </div>)}
      </div>
    </div>
  );
};
export default AuditLogs;
