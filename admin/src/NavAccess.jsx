import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { ShieldAlert } from "lucide-react";
import { REFUSED_EVENT } from "./apiAuth";
import { ANY, SUPER, requirementFor } from "./access";

// Who is signed in, what they may open and do, and the live sidebar counts. Everything comes from the backend
// (/cust_api/admin_nav/*); the browser never decides a role or a permission and keeps neither between page loads.
// Until the answer arrives nothing restricted is shown (fail closed). It is re-read on focus, every 30 seconds and
// whenever the server refuses a call, so a change made by a Super Admin shows up without signing in again.
const BASE = process.env.REACT_APP_API_BASE_URL;
const EMPTY = { loading: true, admin: null, modules: [], permissions: [], counts: {}, error: "" };
const NavAccessContext = createContext({ ...EMPTY, isSuper: false, can: () => false, allow: () => false, open: () => false, reload: () => {}, logout: () => {} });
export const useNavAccess = () => useContext(NavAccessContext);

const call = async (path, token, body = {}) => {
  const res = await fetch(`${BASE}/cust_api/admin_nav/${path}`, { method: "POST", headers: { Authorization: `Token ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(body) });
  let data = {};
  try { data = await res.json(); } catch (e) { /* non-JSON */ }
  if (!res.ok || data.status === 0) throw { http: res.status, message: data.message || `Request failed (${res.status}).` };
  return data;
};
const toLogin = () => { sessionStorage.removeItem("token"); window.location.assign(`${process.env.PUBLIC_URL || "/admin"}/`); };

export const NavAccessProvider = ({ children }) => {
  const [state, setState] = useState(EMPTY);
  const lastLoad = useRef(0);

  const logout = useCallback(async () => {
    const token = sessionStorage.getItem("token");
    try {
      if (token) await fetch(`${BASE}/api/logout/`, { method: "POST", headers: { Authorization: `Token ${token}` } }); // invalidates the token server-side
    } catch (e) { /* the local session is cleared regardless */ }
    toLogin();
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
    if (!token) { setState({ ...EMPTY, loading: false, error: "Your admin session has expired. Please log in again." }); return; }
    lastLoad.current = Date.now();
    try {
      const d = await call("me", token);
      const next = { loading: false, admin: d.admin, modules: d.modules || [], permissions: d.permissions || [], error: "" };
      // keep the same object when nothing changed, so open pages are not re-rendered by the periodic check
      setState((s) => (JSON.stringify(next) === JSON.stringify({ loading: s.loading, admin: s.admin, modules: s.modules, permissions: s.permissions, error: s.error }) ? s : { ...s, ...next }));
      if (!d.admin.must_change_password) loadCounts();
    } catch (e) {
      if (e.http === 401) { toLogin(); return; } // the token was revoked (blocked, deleted, password reset or signed out)
      if (e.http === 403) setState({ ...EMPTY, loading: false, error: "This account is not allowed to use the admin console." });
      else setState((s) => ({ ...s, loading: false, error: "Could not load your permissions. Check your connection and retry." }));
    }
  }, [loadCounts]);

  useEffect(() => { load(); }, [load]);
  useEffect(() => {
    const visible = () => document.visibilityState === "visible" && load();
    const refused = () => Date.now() - lastLoad.current > 2000 && load();
    const timer = setInterval(visible, 30000);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("focus", visible);
    window.addEventListener(REFUSED_EVENT, refused);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", visible);
      window.removeEventListener("focus", visible);
      window.removeEventListener(REFUSED_EVENT, refused);
    };
  }, [load]);

  const value = useMemo(() => {
    const isSuper = !!state.admin?.is_superuser;
    const held = new Set(state.permissions);
    const allow = (...perms) => isSuper || perms.some((p) => held.has(p));
    const open = (need) => !!state.admin && (need === ANY || isSuper || (need !== SUPER && allow(...need)));
    const can = (m) => !m || (!!state.admin && state.modules.includes(m));
    return { ...state, isSuper, allow, open, can, reload: load, logout };
  }, [state, load, logout]);
  return <NavAccessContext.Provider value={value}>{children}</NavAccessContext.Provider>;
};

// What the signed-in account may do inside one module, for hiding buttons: { view, create, edit, delete, approve, reject, export, isSuper }.
export const useModuleCan = (module) => {
  const { allow, isSuper } = useNavAccess();
  return useMemo(() => ({ isSuper, ...Object.fromEntries(["view", "create", "edit", "delete", "approve", "reject", "export"].map((a) => [a, allow(`${module}.${a}`)])) }), [allow, isSuper, module]);
};

// Renders its children only when the account holds one of the permissions (or is Super Admin).
export const Allowed = ({ need, children }) => {
  const { allow } = useNavAccess();
  return allow(...need) ? children : null;
};

const panel = { maxWidth: 520, margin: "0 auto", textAlign: "center", background: "#fff", border: "1px solid #E2E8F0", borderRadius: 20, padding: 36, boxShadow: "0 12px 32px rgba(32,29,77,.08)" };
const primary = { display: "inline-block", padding: "10px 20px", background: "#8B2CF5", border: 0, color: "#fff", borderRadius: 10, fontWeight: 600, textDecoration: "none" };
const Shell = ({ children }) => <div style={{ width: "100%", minHeight: "100vh", padding: "110px 20px 24px", background: "#F8FAFC", boxSizing: "border-box" }}><div style={panel}>{children}</div></div>;

export const AccessDenied = () => {
  const { admin } = useNavAccess();
  const { pathname, search } = useLocation();
  useEffect(() => { // the attempt is recorded in the audit log
    const token = sessionStorage.getItem("token");
    if (token) call("denied", token, { path: `${pathname}${search}` }).catch(() => {});
  }, [pathname, search]);
  return (
    <Shell>
      <span style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", width: 72, height: 72, borderRadius: "50%", background: "#FEF2F2", color: "#DC2626" }}><ShieldAlert size={34} /></span>
      <h2 style={{ margin: "16px 0 8px", fontSize: 24, fontWeight: 700, color: "#201D4D" }}>Access Denied</h2>
      <p style={{ margin: "0 0 6px", color: "#475569" }}>You do not have permission to open this page.</p>
      <p style={{ margin: "0 0 22px", color: "#64748B", fontSize: 14 }}>
        {admin && <>Signed in as <b>{admin.username}</b> ({admin.role}). </>}Ask a Super Admin if you need access.
      </p>
      <Link to="/admin" style={primary}>Return to Dashboard</Link>
    </Shell>
  );
};

// Wraps every signed-in page. A page the account may not open is never mounted, so it never requests its data.
export const RouteGuard = ({ children }) => {
  const { loading, admin, error, open, reload, logout } = useNavAccess();
  const { pathname, search } = useLocation();
  if (loading) return <div style={{ width: "100%", padding: "120px 24px", textAlign: "center", color: "#64748B" }}>Checking permissions…</div>;
  if (!admin) {
    return (
      <Shell>
        <p role="alert" style={{ margin: "0 0 18px", color: "#475569" }}>{error}</p>
        <button type="button" onClick={reload} style={primary}>Retry</button>{" "}
        <button type="button" onClick={logout} style={{ ...primary, background: "#201D4D" }}>Log in again</button>
      </Shell>
    );
  }
  if (admin.must_change_password && pathname !== "/change-password") return <Navigate to="/change-password" replace />;
  return open(requirementFor(pathname, search)) ? children : <AccessDenied />;
};
