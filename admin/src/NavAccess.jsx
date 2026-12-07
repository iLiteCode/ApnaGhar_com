import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

// Who is signed in, which modules they may open, and the live sidebar counts. Everything comes from the backend
// (/cust_api/admin_nav/*); the browser never decides a role. Until the answer arrives only the modules every staff account has
// are shown, so a restricted page is never flashed to an account that may not open it (fail closed).
const BASE = process.env.REACT_APP_API_BASE_URL;
const NavAccessContext = createContext({ loading: true, admin: null, modules: [], counts: {}, error: "", can: () => false, reload: () => {}, logout: () => {} });
export const useNavAccess = () => useContext(NavAccessContext);

const call = async (path, token) => {
  const res = await fetch(`${BASE}/cust_api/admin_nav/${path}`, { method: "POST", headers: { Authorization: `Token ${token}`, "Content-Type": "application/json" }, body: "{}" });
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON */ }
  if (!res.ok || data.status === 0) throw { http: res.status, message: data.message || `Request failed (${res.status}).` };
  return data;
};

export const NavAccessProvider = ({ children }) => {
  const [state, setState] = useState({ loading: true, admin: null, modules: [], counts: {}, error: "" });
  const timer = useRef(null);

  const logout = useCallback(async () => {
    const token = sessionStorage.getItem("token");
    try {
      if (token) await fetch(`${BASE}/api/logout/`, { method: "POST", headers: { Authorization: `Token ${token}` } }); // invalidates the token server-side
    } catch (e) { /* the local session is cleared regardless */ }
    sessionStorage.removeItem("token");
    window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`);
  }, []);

  const loadCounts = useCallback(async () => {
    const token = sessionStorage.getItem("token");
    if (!token) return;
    try {
      const d = await call("counts", token);
      setState((s) => ({ ...s, counts: { ...d.counts, pending_listings: (d.counts.pending_properties || 0) + (d.counts.pending_projects || 0) } }));
    } catch (e) { /* badges simply stay hidden when counts are unavailable */ }
  }, []);

  const load = useCallback(async () => {
    const token = sessionStorage.getItem("token");
    if (!token) { setState({ loading: false, admin: null, modules: [], counts: {}, error: "Your admin session has expired. Please log in again." }); return; }
    try {
      const d = await call("me", token);
      setState((s) => ({ ...s, loading: false, admin: d.admin, modules: d.modules, error: "" }));
      loadCounts();
    } catch (e) {
      if (e.http === 401) { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); return; } // the token is no longer valid
      setState((s) => ({ ...s, loading: false, error: e.http === 403 ? "This account is not allowed to use the admin console." : "Could not load your permissions. Showing the basic menu only." }));
    }
  }, [loadCounts]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    timer.current = setInterval(loadCounts, 60000);
    const onFocus = () => document.visibilityState === "visible" && loadCounts();
    document.addEventListener("visibilitychange", onFocus);
    return () => { clearInterval(timer.current); document.removeEventListener("visibilitychange", onFocus); };
  }, [loadCounts]);

  // A module the server did not grant is never visible. The "basic" set is what every signed-in staff account has.
  const BASIC = useMemo(() => ["dashboard", "properties", "projects", "amenities", "users", "enquiries", "virtual_tours", "feedback", "plans", "notifications", "offers", "settings"], []);
  const can = useCallback((m) => !m || (state.admin ? state.modules.includes(m) : state.error ? BASIC.includes(m) : false), [state, BASIC]);
  const value = useMemo(() => ({ ...state, can, reload: load, logout }), [state, can, load, logout]);
  return <NavAccessContext.Provider value={value}>{children}</NavAccessContext.Provider>;
};

export const AccessDenied = ({ module }) => {
  const { admin } = useNavAccess();
  return (
    <div style={{ width: "100%", padding: "110px 24px 24px" }}>
      <div style={{ maxWidth: 520, margin: "0 auto", textAlign: "center", background: "#fff", border: "1px solid #e5e7eb", borderRadius: 16, padding: 32, boxShadow: "0 4px 18px rgba(0,0,0,.06)" }}>
        <div style={{ fontSize: 42 }} aria-hidden="true">🔒</div>
        <h2 style={{ margin: "8px 0", fontSize: 22, fontWeight: 700, color: "#1f2937" }}>Access restricted</h2>
        <p style={{ margin: "0 0 16px", color: "#6b7280" }}>
          {admin ? <>You are signed in as <b>{admin.username}</b> ({admin.role}). {module === "legal" ? "Ask a Super Admin to grant you Legal Management permission." : "This page needs a superuser account."}</> : "You do not have access to this page."}
        </p>
        <Link to="/admin" style={{ display: "inline-block", padding: "10px 18px", background: "#7c3aed", color: "#fff", borderRadius: 10, fontWeight: 600, textDecoration: "none" }}>Back to Dashboard</Link>
      </div>
    </div>
  );
};

export const RequireModule = ({ module, children }) => {
  const { loading, can } = useNavAccess();
  if (loading) return <div style={{ width: "100%", padding: "120px 24px", textAlign: "center", color: "#6b7280" }}>Checking permissions…</div>;
  return can(module) ? children : <AccessDenied module={module} />;
};
