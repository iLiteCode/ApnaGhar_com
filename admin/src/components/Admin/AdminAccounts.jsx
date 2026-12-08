import React, { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import StaffAccounts from "./Staff/StaffAccounts";

const BASE = process.env.REACT_APP_API_BASE_URL;
const fmt = (v) => (v ? new Date(v).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "Never");
const chip = (tone, text) => <span className={`inline-block px-2 py-0.5 text-xs font-semibold rounded-full ${tone}`}>{text}</span>;

// Admin-panel accounts (Django auth). Super Admin only: the endpoints refuse everyone else, whatever the sidebar shows.
// The "All" and "Super Admins" views are read-only; "Staff Accounts" is where Staff Admins are managed.
const AdminAccounts = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const role = new URLSearchParams(location.search).get("role") || "all";
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true); setError("");
    try {
      const res = await fetch(`${BASE}/cust_api/admin_nav/accounts`, { method: "POST", headers: { Authorization: `Token ${sessionStorage.getItem("token")}`, "Content-Type": "application/json" }, body: JSON.stringify({ role }) });
      const d = await res.json().catch(() => ({}));
      if (!res.ok || d.status === 0) throw new Error(res.status === 401 ? "Your admin session has expired. Please log in again." : res.status === 403 ? "Only a superuser can view admin accounts." : d.message || "Could not load admin accounts.");
      setData(d);
    } catch (e) { setError(e.message); } finally { setLoading(false); }
  }, [role]);
  useEffect(() => { if (role !== "staff") load(); }, [load, role]);

  const tabs = [["all", "All Admin Accounts"], ["super", "Super Admins"], ["staff", "Staff Accounts"]];
  const tabBar = (
    <div className="flex flex-wrap gap-2 mb-4">
      {tabs.map(([k, l]) => (
        <button key={k} type="button" onClick={() => navigate(k === "all" ? "/admin-accounts" : `/admin-accounts?role=${k}`)} aria-pressed={role === k}
          className={`px-4 py-1.5 text-sm font-semibold rounded-full ${role === k ? "bg-purple-600 text-white" : "bg-gray-100 text-gray-700 hover:bg-gray-200"}`}>
          {l}{data && role !== "staff" ? ` (${data.counts[k]})` : ""}
        </button>))}
    </div>
  );
  if (role === "staff") return <StaffAccounts tabs={tabBar} />;
  return (
    <div className="w-full max-w-full min-w-0" style={{ boxSizing: "border-box", overflowX: "hidden", padding: "84px clamp(14px, 2vw, 24px) 24px" }}>
      <h2 className="m-0 text-2xl font-bold text-gray-800">Admin Accounts</h2>
      <p className="m-0 mt-1 mb-4 text-sm text-gray-500">Accounts that can sign in to this admin console, with their role. Staff Admins are managed on the Staff Accounts tab; passwords and tokens are never shown.</p>
      {tabBar}
      <div className="overflow-hidden bg-white border border-gray-100 shadow-sm rounded-xl">
        {loading && <div className="px-4 py-10 text-center text-gray-500">Loading admin accounts…</div>}
        {!loading && error && <div role="alert" className="px-4 py-10 text-center text-red-600">{error} <button type="button" className="ml-2 underline" onClick={load}>Retry</button></div>}
        {!loading && !error && data && (data.accounts.length === 0 ? <div className="px-4 py-10 text-center text-gray-500">No accounts in this group.</div> : (
          <div className="overflow-x-auto"><table className="w-full text-sm text-left">
            <thead className="text-xs tracking-wide text-gray-600 uppercase bg-gray-50"><tr>{["ID", "Username", "Name", "Email", "Role", "Status", "Signed in now", "Last login", "Created"].map((h) => <th key={h} className="px-3 py-3 whitespace-nowrap">{h}</th>)}</tr></thead>
            <tbody>{data.accounts.map((a) => (
              <tr key={a.id} className="border-t border-gray-100 hover:bg-purple-50/40">
                <td className="px-3 py-3">{a.id}</td><td className="px-3 py-3 font-semibold text-gray-800">{a.username}</td><td className="px-3 py-3">{a.full_name || "—"}</td><td className="px-3 py-3">{a.email || "—"}</td>
                <td className="px-3 py-3">{a.is_superuser ? chip("bg-purple-100 text-purple-700", "Super Admin") : chip("bg-blue-100 text-blue-700", "Staff Admin")}</td>
                <td className="px-3 py-3">{a.is_active ? chip("bg-green-100 text-green-700", "Active") : chip("bg-gray-200 text-gray-600", "Disabled")}</td>
                <td className="px-3 py-3">{a.has_active_session ? chip("bg-green-100 text-green-700", "Yes") : <span className="text-gray-400">No</span>}</td>
                <td className="px-3 py-3 whitespace-nowrap">{fmt(a.last_login)}</td><td className="px-3 py-3 whitespace-nowrap">{fmt(a.date_joined)}</td>
              </tr>))}</tbody></table></div>))}
      </div>
    </div>
  );
};
export default AdminAccounts;
