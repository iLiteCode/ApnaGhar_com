import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Bell, ChevronDown, LogOut, Lock, Menu, PanelLeftClose, PanelLeftOpen, Search, User, UserRound, X } from "lucide-react";
import { useNavAccess } from "../../NavAccess";
import { MENU, flatLeaves, isLeafActive, visibleMenu } from "./menuConfig";
import logoFull from "../../assets/brand/apnaghar-admin-logo.svg";
import logoIcon from "../../assets/brand/apnaghar-icon.svg";
import "./style.css";
import "./sidebar.css";

const EXPANDED = 260;
const COLLAPSED = 76;
const isMobile = () => typeof window !== "undefined" && window.innerWidth < 768;
const initials = (name) => (String(name || "?").trim().split(/\s+/).slice(0, 2).map((w) => w[0]).join("") || "?").toUpperCase();
const store = {
  get: (k, d) => { try { const v = localStorage.getItem(k); return v === null ? d : JSON.parse(v); } catch (e) { return d; } },
  set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage unavailable */ } },
};

const Badge = ({ n }) => (n > 0 ? <span className="ags-badge" aria-label={`${n} pending`}>{n > 99 ? "99+" : n}</span> : null);

const Sidebar = ({ collapsed, mobile, open, onToggle, onClose }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const { admin, counts, error, open: mayOpen, logout, loading } = useNavAccess();
  const [customLogo, setCustomLogo] = useState("");      // Admin > General Settings > Branding (blank = the standard logo)
  useEffect(() => {
    fetch(`${process.env.REACT_APP_API_BASE_URL}/cust_api/site_config`).then((r) => r.json())
      .then((d) => d.data?.branding?.admin_logo && setCustomLogo(`${process.env.REACT_APP_API_BASE_URL}${d.data.branding.admin_logo}`)).catch(() => {});
  }, []);
  const sections = useMemo(() => visibleMenu(mayOpen), [mayOpen]);
  const [openGroups, setOpenGroups] = useState(() => store.get("admin_sidebar_groups", {}));
  const [query, setQuery] = useState("");
  const [fly, setFly] = useState(null);
  const [meOpen, setMeOpen] = useState(false);
  const flyRef = useRef(null);
  const meRef = useRef(null);
  const searchRef = useRef(null);
  const slim = collapsed && !mobile; // icon-only mode (desktop / tablet)

  // the group that contains the current page is always open
  useEffect(() => {
    const g = {};
    sections.forEach((s) => s.items.forEach((it) => { if (it.children && it.children.some((c) => isLeafActive(c.href, location))) g[it.id] = true; }));
    if (Object.keys(g).length) setOpenGroups((p) => { const n = { ...p, ...g }; store.set("admin_sidebar_groups", n); return n; });
    setFly(null); setMeOpen(false);
  }, [location.pathname, location.search, sections]);

  useEffect(() => {
    const h = (e) => {
      if (flyRef.current && !flyRef.current.contains(e.target)) setFly(null);
      if (meRef.current && !meRef.current.contains(e.target)) setMeOpen(false);
    };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);

  const toggleGroup = (id) => setOpenGroups((p) => { const n = { ...p, [id]: !p[id] }; store.set("admin_sidebar_groups", n); return n; });
  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return null;
    return flatLeaves(sections).filter((l) => `${l.label} ${l.parent || ""}`.toLowerCase().includes(q));
  }, [query, sections]);
  const go = (href) => { setQuery(""); navigate(href); };

  const renderLeaf = (item, sub, inFly) => {
    const active = isLeafActive(item.href, location);
    const hide = slim && !inFly; // icon-only, except inside the collapsed-mode flyout where the text must show
    return (
      <Link key={item.id} to={item.href} className={`ags-link ${sub ? "ags-link-sub" : ""} ${active ? "ags-active" : ""}`} aria-current={active ? "page" : undefined}
        title={hide ? item.label : undefined} onClick={() => { setFly(null); }}>
        <item.icon size={sub ? 16 : 19} className="ags-ico" />
        {!hide && <span className="ags-label">{item.label}</span>}
        <Badge n={counts[item.badge]} />
      </Link>
    );
  };

  const renderGroup = (item) => {
    const anyActive = item.children.some((c) => isLeafActive(c.href, location));
    const isOpen = !!openGroups[item.id];
    const onClick = (e) => {
      if (slim) {
        const r = e.currentTarget.getBoundingClientRect();
        setFly((f) => (f && f.id === item.id ? null : { id: item.id, top: Math.max(8, Math.min(r.top, window.innerHeight - 60 - item.children.length * 38)), left: r.right + 8 }));
      } else toggleGroup(item.id);
    };
    return (
      <div key={item.id}>
        <button type="button" className={`ags-link ${anyActive ? "ags-parent-active" : ""}`} onClick={onClick} aria-expanded={slim ? !!(fly && fly.id === item.id) : isOpen} title={slim ? item.label : undefined}>
          <item.icon size={19} className="ags-ico" />
          {!slim && <span className="ags-label">{item.label}</span>}
          <Badge n={counts[item.badge]} />
          {!slim && <ChevronDown size={15} className={`ags-chev ${isOpen ? "ags-chev-open" : ""}`} />}
        </button>
        {!slim && (
          <div className={`ags-sub ${isOpen ? "ags-sub-open" : ""}`}>
            <div className="ags-sub-inner">{item.children.map((c) => renderLeaf(c, true))}</div>
          </div>
        )}
        {slim && fly && fly.id === item.id && (
          <div className="ags-fly" ref={flyRef} style={{ top: fly.top, left: fly.left, maxHeight: "calc(100vh - 16px)", overflowY: "auto" }} role="menu" aria-label={item.label}>
            <div className="ags-fly-title">{item.label}</div>
            {item.children.map((c) => renderLeaf(c, true, true))}
          </div>
        )}
      </div>
    );
  };

  const cls = `ags ${slim ? "ags-collapsed" : ""} ${mobile ? `ags-mobile ${open ? "ags-open" : ""}` : ""}`;
  return (
    <aside className={cls} aria-label="Main navigation" aria-hidden={mobile && !open ? "true" : undefined}>
      <div className="ags-head">
        <Link to="/admin" className="ags-logo" aria-label="ApnaGhar Admin Console - go to Dashboard" onClick={onClose}>
          {slim ? <img className="ags-icon" src={logoIcon} alt="ApnaGhar" /> : <img src={customLogo || logoFull} alt="ApnaGhar Admin Console" />}
        </Link>
        {mobile
          ? <button type="button" className="ags-iconbtn" onClick={onClose} aria-label="Close menu"><X size={20} /></button>
          : <button type="button" className="ags-iconbtn" onClick={onToggle} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} title={collapsed ? "Expand sidebar" : "Collapse sidebar"}>{collapsed ? <PanelLeftOpen size={19} /> : <PanelLeftClose size={19} />}</button>}
      </div>

      <div className="ags-search">
        {slim
          ? <button type="button" className="ags-iconbtn" title="Search menu" aria-label="Search menu" onClick={() => { onToggle(); setTimeout(() => searchRef.current && searchRef.current.focus(), 320); }}><Search size={18} /></button>
          : <>
              <Search size={16} />
              <input ref={searchRef} type="search" placeholder="Search menu..." value={query} aria-label="Search menu" onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter" && results && results[0]) go(results[0].href); if (e.key === "Escape") setQuery(""); }} />
            </>}
      </div>

      {error && !slim && <div className="ags-warn" role="status">{error}</div>}

      <nav className="ags-nav">
        {loading && !admin && !error && <div className="ags-heading">Loading menu…</div>}
        {results ? (
          <div role="list" aria-label="Search results">
            {results.length === 0 && <div className="ags-heading" style={{ textTransform: "none", letterSpacing: 0 }}>No menu item matches “{query}”.</div>}
            {results.map((r) => (
              <Link key={r.id} to={r.href} className={`ags-link ${isLeafActive(r.href, location) ? "ags-active" : ""}`} onClick={() => setQuery("")}>
                <r.icon size={18} className="ags-ico" />
                <span className="ags-label">{r.label}{r.parent ? <small style={{ display: "block", fontWeight: 400, opacity: 0.7 }}>{r.parent}</small> : null}</span>
              </Link>
            ))}
          </div>
        ) : sections.map((sec) => (
          <div className="ags-section" key={sec.heading}>
            <div className="ags-heading">{sec.heading}</div>
            {sec.items.map((it) => (it.children ? renderGroup(it) : renderLeaf(it)))}
          </div>
        ))}
      </nav>

      <div className="ags-foot" ref={meRef}>
        {meOpen && (
          <div className="ags-menu" role="menu">
            <Link to="/profile" className="ags-link" role="menuitem" onClick={() => { setMeOpen(false); if (mobile) onClose(); }}><User size={17} className="ags-ico" /><span className="ags-label">My Profile</span></Link>
            <Link to="/change-password" className="ags-link" role="menuitem" onClick={() => { setMeOpen(false); if (mobile) onClose(); }}><Lock size={17} className="ags-ico" /><span className="ags-label">Change Password</span></Link>
            <button type="button" className="ags-link" role="menuitem" onClick={logout}><LogOut size={17} className="ags-ico" /><span className="ags-label">Logout</span></button>
          </div>
        )}
        <button type="button" className="ags-me" onClick={() => setMeOpen((o) => !o)} aria-haspopup="menu" aria-expanded={meOpen} title={slim && admin ? `${admin.full_name} — ${admin.role}` : undefined}>
          <span className="ags-avatar" aria-hidden="true">{admin ? initials(admin.full_name || admin.username) : <UserRound size={18} />}</span>
          {!slim && (
            <span style={{ minWidth: 0 }}>
              <span className="ags-me-name">{admin ? admin.full_name || admin.username : "Admin"}</span>
              <span className="ags-role">{admin ? admin.role : loading ? "Loading…" : "Role unavailable"}</span>
            </span>
          )}
          {!slim && <ChevronDown size={15} className={`ags-chev ${meOpen ? "ags-chev-open" : ""}`} style={{ marginLeft: "auto" }} />}
        </button>
      </div>
    </aside>
  );
};

// ---- shell: sidebar + top bar + content offset ----
const App = () => {
  const [mobile, setMobile] = useState(isMobile());
  const [collapsed, setCollapsed] = useState(() => store.get("admin_sidebar_collapsed", typeof window !== "undefined" && window.innerWidth < 1024));
  const [drawer, setDrawer] = useState(false);
  const [isUserMenuOpen, setIsUserMenuOpen] = useState(false);
  const location = useLocation();
  const { logout, admin, allow } = useNavAccess();
  const menuRef = useRef(null);

  const toggleCollapsed = useCallback(() => setCollapsed((c) => { store.set("admin_sidebar_collapsed", !c); return !c; }), []);

  useEffect(() => {
    const onResize = () => setMobile(isMobile());
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  useEffect(() => { setDrawer(false); setIsUserMenuOpen(false); }, [location.pathname, location.search]);
  useEffect(() => {
    if (!isUserMenuOpen) return undefined;
    const onDown = (e) => menuRef.current && !menuRef.current.contains(e.target) && setIsUserMenuOpen(false);
    const onKey = (e) => e.key === "Escape" && setIsUserMenuOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [isUserMenuOpen]);
  useEffect(() => { // Escape closes the mobile drawer
    if (!drawer) return undefined;
    const k = (e) => e.key === "Escape" && setDrawer(false);
    document.addEventListener("keydown", k);
    return () => document.removeEventListener("keydown", k);
  }, [drawer]);

  const width = mobile ? 0 : collapsed ? COLLAPSED : EXPANDED;
  return (
    <div className="flex h-screen">
      <Sidebar collapsed={collapsed} mobile={mobile} open={drawer} onToggle={toggleCollapsed} onClose={() => setDrawer(false)} />
      {mobile && drawer && <div className="ags-backdrop" onClick={() => setDrawer(false)} aria-hidden="true" />}

      <div className="flex-grow bg-gray-800 pt-16" style={{ marginLeft: width, transition: "margin-left 0.25s ease" }}>
        <nav className={`agd-nav ${mobile ? "agd-nav-m" : ""}`} style={mobile ? undefined : { left: width, transition: "left 0.25s ease" }}>
          <button onClick={() => setDrawer(true)} className="agd-nav-btn md:hidden" aria-label="Open menu"><Menu size={22} /></button>
          <div className="agd-nav-right">
            {allow("notifications.view") && <Link to="/notificationsList" className="agd-nav-btn" aria-label="Notifications" title="Notifications"><Bell size={20} /></Link>}
            <div className="agd-profile" ref={menuRef}>
              <button onClick={() => setIsUserMenuOpen((o) => !o)} className="agd-avatar" aria-haspopup="menu" aria-expanded={isUserMenuOpen} aria-label="Profile menu" title={admin ? `${admin.username} (${admin.role})` : undefined}>
                <User size={20} /><ChevronDown size={14} className={`agd-chev ${isUserMenuOpen ? "agd-chev-open" : ""}`} />
              </button>
              <div className={`agd-dropdown ${isUserMenuOpen ? "agd-dropdown-open" : ""}`} role="menu">
                <ul>
                  <li><Link to="/profile" role="menuitem" tabIndex={isUserMenuOpen ? 0 : -1}><User size={16} />Profile</Link></li>
                  <li><Link to="/change-password" role="menuitem" tabIndex={isUserMenuOpen ? 0 : -1}><Lock size={16} />Change Password</Link></li>
                  <li><button type="button" role="menuitem" onClick={logout} tabIndex={isUserMenuOpen ? 0 : -1}><LogOut size={16} />Logout</button></li>
                </ul>
              </div>
            </div>
          </div>
        </nav>
        <div className="pt-16" />
      </div>
    </div>
  );
};

export default App;
export { MENU };
