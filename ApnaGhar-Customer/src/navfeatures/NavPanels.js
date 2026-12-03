// Navbar feature panels: Shortlist, Compare (drawer), Recently Viewed (drawer), Language, Theme, My Account menu.
// All styling lives in navfeatures.css (theme-aware via CSS variables). All labels come from i18n.
import React, { Suspense, useCallback, useEffect, useRef, useState } from "react";
import ReactDOM from "react-dom";
import { Link, useHistory, useLocation } from "react-router-dom";
import { toast } from "react-toastify";
import {
  FiHeart, FiGlobe, FiSun, FiMoon, FiMonitor, FiUser, FiHome, FiBriefcase, FiClock, FiSearch, FiMessageSquare,
  FiCalendar, FiCreditCard, FiDollarSign, FiSettings, FiHelpCircle, FiLogOut, FiChevronRight, FiX, FiTrash2,
  FiCheck, FiPlus, FiChevronDown, FiAlertCircle, FiRefreshCw,
} from "react-icons/fi";
import { MdCompareArrows } from "react-icons/md";
import { useI18n, LANGUAGES } from "./i18n";
import { useTheme } from "./theme";
import { useSite } from "../site/siteConfig";
import {
  useShortlist, removeShortlisted, refreshShortlist, useCompare, addToCompare, removeFromCompare, clearCompare,
  useRecent, clearRecent, fetchListing, fetchListingIndex, COMPARE_MAX,
} from "./stores";

const CompareTable = React.lazy(() => import("./CompareTable"));

const Badge = ({ n }) => (n > 0 ? <span className="ng-badge">{n > 99 ? "99+" : n}</span> : null);

// A round icon button with tooltip (title + aria-label).
export const IconBtn = React.forwardRef(({ label, children, badge, active, className = "", ...rest }, ref) => (
  <button
    ref={ref}
    type="button"
    title={label}
    aria-label={label}
    className={`ng-iconbtn ${active ? "is-active" : ""} ${className}`}
    {...rest}
  >
    {children}
    <Badge n={badge} />
  </button>
));

const Spinner = ({ text }) => (
  <div className="ng-state" role="status">
    <span className="ng-spin" />
    <p>{text}</p>
  </div>
);

const ErrorState = ({ t, onRetry }) => (
  <div className="ng-state" role="alert">
    <FiAlertCircle className="ng-state-ico" />
    <p>{t("loadError")}</p>
    <button type="button" className="ng-btn ng-btn-ghost" onClick={onRetry}>
      <FiRefreshCw /> {t("retry")}
    </button>
  </div>
);

// ---------------------------------------------------------------------------------------- Shortlist
export const ShortlistMenu = ({ open, onToggle, onClose, isLoggedIn, onLogin }) => {
  const { t } = useI18n();
  const s = useShortlist();
  const [tab, setTab] = useState("property");
  const total = s.properties.length + s.projects.length;
  const list = tab === "property" ? s.properties : s.projects;

  const remove = async (item) => {
    const ok = await removeShortlisted(item);
    if (ok) toast.success(t("removed"));
    else toast.error(t("loadError"));
  };

  return (
    <div className="ng-wrap" data-menu="shortlist">
      <IconBtn label={t("shortlist")} badge={isLoggedIn ? total : 0} active={open} onClick={onToggle} aria-haspopup="true" aria-expanded={open}>
        <FiHeart />
      </IconBtn>
      {open && (
        <div className="ng-pop ng-pop-wide" role="dialog" aria-label={t("shortlist")}>
          <div className="ng-pop-head">
            <span className="ng-pop-title"><FiHeart /> {t("shortlist")}</span>
            <span className="ng-count">{total}</span>
          </div>
          {!isLoggedIn ? (
            <div className="ng-state">
              <FiHeart className="ng-state-ico" />
              <p>{t("loginToShortlist")}</p>
              <button type="button" className="ng-btn ng-btn-primary" onClick={() => { onClose(); onLogin(); }}>{t("login")}</button>
            </div>
          ) : (
            <>
              <div className="ng-tabs" role="tablist">
                <button type="button" role="tab" aria-selected={tab === "property"} className={tab === "property" ? "is-on" : ""} onClick={() => setTab("property")}>
                  {t("savedProperties")} <em>{s.properties.length}</em>
                </button>
                <button type="button" role="tab" aria-selected={tab === "project"} className={tab === "project" ? "is-on" : ""} onClick={() => setTab("project")}>
                  {t("savedProjects")} <em>{s.projects.length}</em>
                </button>
              </div>
              <div className="ng-scroll">
                {s.loading && !s.loaded ? (
                  <Spinner text={t("loading")} />
                ) : s.error && !s.loaded ? (
                  <ErrorState t={t} onRetry={() => refreshShortlist(true)} />
                ) : list.length === 0 ? (
                  <div className="ng-state">
                    <FiHeart className="ng-state-ico" />
                    <p><strong>{t(tab === "property" ? "noSavedProperties" : "noSavedProjects")}</strong></p>
                    <p>{t("noSavedHint")}</p>
                  </div>
                ) : (
                  list.map((it) => (
                    <div className="ng-item" key={`${it.type}-${it.id}`}>
                      <div className="ng-thumb">{it.image ? <img src={it.image} alt="" loading="lazy" /> : <FiHome />}</div>
                      <div className="ng-item-body">
                        <p className="ng-item-name" title={it.name}>{it.name}</p>
                        {it.location && <p className="ng-item-sub">{it.location}</p>}
                        <p className="ng-item-meta">
                          {it.price && <strong>{it.price}</strong>}
                          {it.price && it.config && " · "}
                          {it.config}
                        </p>
                        <div className="ng-item-actions">
                          <Link to={it.link} onClick={onClose} className="ng-btn ng-btn-primary ng-btn-sm">{t("viewDetails")}</Link>
                          <button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" onClick={() => remove(it)} aria-label={`${t("removeFromShortlist")}: ${it.name}`}>
                            <FiTrash2 /> {t("remove")}
                          </button>
                        </div>
                      </div>
                    </div>
                  ))
                )}
              </div>
              <Link to={{ pathname: "/dashboard", state: { page: "myFavourite" } }} onClick={onClose} className="ng-foot-link">
                {t("viewAllSaved")} <FiChevronRight />
              </Link>
            </>
          )}
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------------------------------- Drawer shell
const Drawer = ({ title, icon, onClose, children, footer, wide }) => {
  const ref = useRef(null);
  useEffect(() => {
    const prev = document.activeElement;
    ref.current && ref.current.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      prev && prev.focus && prev.focus();
    };
  }, [onClose]);
  const { t } = useI18n();
  return ReactDOM.createPortal(
    <div className="ng-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className={`ng-drawer ${wide ? "is-wide" : ""}`} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} ref={ref}>
        <header className="ng-drawer-head">
          <h2>{icon} {title}</h2>
          <button type="button" className="ng-iconbtn ng-iconbtn-sm" onClick={onClose} aria-label={t("close")} title={t("close")}><FiX /></button>
        </header>
        <div className="ng-drawer-body">{children}</div>
        {footer && <footer className="ng-drawer-foot">{footer}</footer>}
      </aside>
    </div>,
    document.body,
  );
};

// ---------------------------------------------------------------------------------------- Compare
const detailRoute = (pathname) => {
  let m = pathname.match(/^\/propertydetails\/([0-9a-f]{24})/i);
  if (m) return { type: "property", id: m[1] };
  m = pathname.match(/^\/projectdetail\/([0-9a-f]{24})/i);
  if (m) return { type: "project", id: m[1] };
  return null;
};

const CompareDrawer = ({ onClose }) => {
  const { t } = useI18n();
  const { items } = useCompare();
  const location = useLocation();
  const [view, setView] = useState("select");
  const [kind, setKind] = useState(items[0]?.type || "property");
  const [q, setQ] = useState("");
  const [index, setIndex] = useState({ list: [], loading: true, error: false });
  const [sel, setSel] = useState({});
  const current = detailRoute(location.pathname);

  const loadIndex = useCallback(() => {
    setIndex((x) => ({ ...x, loading: true, error: false }));
    fetchListingIndex(kind).then((list) => setIndex({ list, loading: false, error: false })).catch(() => setIndex({ list: [], loading: false, error: true }));
  }, [kind]);
  useEffect(loadIndex, [loadIndex]);

  // selected items' summary (image / name) – cached, de-duplicated detail fetches
  useEffect(() => {
    let alive = true;
    items.forEach((x) => {
      const k = `${x.type}:${x.id}`;
      if (!sel[k]) fetchListing(x.type, x.id).then((d) => alive && setSel((p) => ({ ...p, [k]: d }))).catch(() => {});
    });
    return () => { alive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items]);

  const add = (type, id) => {
    const err = addToCompare(type, id);
    if (err) toast.info(t(err));
  };

  const needle = q.trim().toLowerCase();
  const results = index.list
    .filter((x) => !needle || `${x.name} ${x.location} ${x.config}`.toLowerCase().includes(needle))
    .slice(0, 40);

  const footer = (
    <>
      <button type="button" className="ng-btn ng-btn-ghost" disabled={!items.length} onClick={clearCompare}>{t("clearAll")}</button>
      {view === "select" ? (
        <button
          type="button"
          className="ng-btn ng-btn-primary"
          onClick={() => (items.length >= 2 ? setView("table") : toast.info(t("compareMin")))}
        >
          <MdCompareArrows /> {t("compareNow")}
        </button>
      ) : (
        <button type="button" className="ng-btn ng-btn-primary" onClick={() => setView("select")}>{t("backToSelection")}</button>
      )}
    </>
  );

  useEffect(() => {
    if (view === "table" && items.length < 2) setView("select");
  }, [items, view]);

  return (
    <Drawer title={t("compare")} icon={<MdCompareArrows />} onClose={onClose} footer={footer} wide={view === "table"}>
      {view === "table" ? (
        <Suspense fallback={<Spinner text={t("loading")} />}>
          <CompareTable items={items} onRemove={removeFromCompare} onClose={onClose} />
        </Suspense>
      ) : (
        <>
          <p className="ng-hint">{t("compareHint")} <strong>{items.length}/{COMPARE_MAX} {t("selected")}</strong></p>

          {items.length === 0 ? (
            <div className="ng-state"><MdCompareArrows className="ng-state-ico" /><p>{t("noCompare")}</p></div>
          ) : (
            <div className="ng-chips">
              {items.map((x) => {
                const d = sel[`${x.type}:${x.id}`];
                return (
                  <div className="ng-chip" key={`${x.type}-${x.id}`}>
                    <div className="ng-thumb ng-thumb-sm">{d?.image ? <img src={d.image} alt="" /> : <FiHome />}</div>
                    <span title={d?.name}>{d?.name || "…"}</span>
                    <button type="button" aria-label={`${t("removeFromCompare")}: ${d?.name || ""}`} title={t("removeFromCompare")} onClick={() => removeFromCompare(x.type, x.id)}><FiX /></button>
                  </div>
                );
              })}
            </div>
          )}

          {current && !items.some((x) => x.type === current.type && x.id === current.id) && (
            <button type="button" className="ng-btn ng-btn-ghost ng-block" onClick={() => add(current.type, current.id)}>
              <FiPlus /> {t("addCurrent")}
            </button>
          )}

          <div className="ng-tabs" role="tablist">
            {["property", "project"].map((k) => (
              <button
                key={k}
                type="button"
                role="tab"
                aria-selected={kind === k}
                className={kind === k ? "is-on" : ""}
                disabled={items.length > 0 && items[0].type !== k}
                onClick={() => setKind(k)}
              >
                {t(k === "property" ? "properties" : "projects")}
              </button>
            ))}
          </div>
          <div className="ng-search">
            <FiSearch />
            <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("searchListings")} aria-label={t("searchListings")} />
          </div>

          {index.loading ? (
            <Spinner text={t("loading")} />
          ) : index.error ? (
            <ErrorState t={t} onRetry={loadIndex} />
          ) : results.length === 0 ? (
            <div className="ng-state"><p>{t("noResults")}</p></div>
          ) : (
            <ul className="ng-results">
              {results.map((x) => {
                const on = items.some((i) => i.type === x.type && i.id === x.id);
                return (
                  <li key={x.id} className="ng-item">
                    <div className="ng-thumb">{x.image ? <img src={x.image} alt="" loading="lazy" /> : <FiHome />}</div>
                    <div className="ng-item-body">
                      <p className="ng-item-name" title={x.name}>{x.name}</p>
                      {x.location && <p className="ng-item-sub">{x.location}</p>}
                      <p className="ng-item-meta">{x.price && <strong>{x.price}</strong>}{x.price && x.config && " · "}{x.config}</p>
                    </div>
                    <button
                      type="button"
                      className={`ng-btn ng-btn-sm ${on ? "ng-btn-ghost" : "ng-btn-primary"}`}
                      onClick={() => (on ? removeFromCompare(x.type, x.id) : add(x.type, x.id))}
                    >
                      {on ? <><FiCheck /> {t("added")}</> : <><FiPlus /> {t("add")}</>}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </>
      )}
    </Drawer>
  );
};

export const CompareMenu = ({ open, onToggle, onClose }) => {
  const { t } = useI18n();
  const { items } = useCompare();
  return (
    <div className="ng-wrap" data-menu="compare">
      <IconBtn label={t("compare")} badge={items.length} active={open} onClick={onToggle} aria-haspopup="dialog" aria-expanded={open}>
        <MdCompareArrows />
      </IconBtn>
      {open && <CompareDrawer onClose={onClose} />}
    </div>
  );
};

// ---------------------------------------------------------------------------------------- Recently viewed
export const RecentDrawer = ({ onClose }) => {
  const { t } = useI18n();
  const { items } = useRecent();
  const [data, setData] = useState({});
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    Promise.all(
      items.map((x) => fetchListing(x.type, x.id).then((d) => [`${x.type}:${x.id}`, d]).catch(() => [`${x.type}:${x.id}`, null])),
    ).then((pairs) => {
      if (!alive) return;
      setData(Object.fromEntries(pairs));
      setLoading(false);
    });
    return () => { alive = false; };
  }, [items]);

  const rows = items.map((x) => data[`${x.type}:${x.id}`]).filter(Boolean);
  return (
    <Drawer
      title={t("recentlyViewed")}
      icon={<FiClock />}
      onClose={onClose}
      footer={<button type="button" className="ng-btn ng-btn-ghost" disabled={!items.length} onClick={clearRecent}><FiTrash2 /> {t("clearHistory")}</button>}
    >
      {loading && items.length ? (
        <Spinner text={t("loading")} />
      ) : rows.length === 0 ? (
        <div className="ng-state"><FiClock className="ng-state-ico" /><p><strong>{t("noRecent")}</strong></p><p>{t("noRecentHint")}</p></div>
      ) : (
        <ul className="ng-results">
          {rows.map((x) => (
            <li key={`${x.type}-${x.id}`} className="ng-item">
              <div className="ng-thumb">{x.image ? <img src={x.image} alt="" loading="lazy" /> : <FiHome />}</div>
              <div className="ng-item-body">
                <p className="ng-item-name" title={x.name}>{x.name}</p>
                {x.location && <p className="ng-item-sub">{x.location}</p>}
                <p className="ng-item-meta">{x.price && <strong>{x.price}</strong>}{x.price && x.config && " · "}{x.config}</p>
                <div className="ng-item-actions">
                  <Link to={x.link} onClick={onClose} className="ng-btn ng-btn-primary ng-btn-sm">{t("viewDetails")}</Link>
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Drawer>
  );
};

// ---------------------------------------------------------------------------------------- Language
export const LanguageMenu = ({ open, onToggle, onClose }) => {
  const { t, lang, setLang } = useI18n();
  return (
    <div className="ng-wrap" data-menu="language">
      <IconBtn label={t("language")} active={open} onClick={onToggle} aria-haspopup="menu" aria-expanded={open}>
        <FiGlobe />
      </IconBtn>
      {open && (
        <div className="ng-pop ng-pop-sm" role="menu" aria-label={t("chooseLanguage")}>
          {LANGUAGES.map((l) => (
            <button key={l.code} type="button" role="menuitemradio" aria-checked={lang === l.code} className={`ng-opt ${lang === l.code ? "is-on" : ""}`}
              onClick={() => { setLang(l.code); onClose(); }}>
              <span lang={l.code}>{l.native}</span>
              {lang === l.code && <FiCheck />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------------------------------- Theme
export const ThemeMenu = ({ open, onToggle, onClose }) => {
  const { t } = useI18n();
  const { mode, resolved, setMode } = useTheme();
  const toDark = resolved !== "dark";
  const opts = [["light", FiSun, "light"], ["dark", FiMoon, "dark"], ["system", FiMonitor, "system"]];
  return (
    <div className="ng-wrap ng-split" data-menu="theme">
      <IconBtn label={toDark ? t("switchToDark") : t("switchToLight")} onClick={() => setMode(toDark ? "dark" : "light")}>
        {toDark ? <FiMoon /> : <FiSun />}
      </IconBtn>
      <button type="button" className="ng-caret" title={t("theme")} aria-label={t("theme")} aria-haspopup="menu" aria-expanded={open} onClick={onToggle}>
        <FiChevronDown />
      </button>
      {open && (
        <div className="ng-pop ng-pop-sm" role="menu" aria-label={t("theme")}>
          {opts.map(([m, Icon, key]) => (
            <button key={m} type="button" role="menuitemradio" aria-checked={mode === m} className={`ng-opt ${mode === m ? "is-on" : ""}`}
              onClick={() => { setMode(m); onClose(); }}>
              <span><Icon /> {t(key)}</span>
              {mode === m && <FiCheck />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
};

// ---------------------------------------------------------------------------------------- My Account
const dash = (page) => ({ pathname: "/dashboard", state: { page } });
export const ACCOUNT_ITEMS = [
  { id: "profile", key: "myProfile", icon: FiUser, to: dash("profile") },
  { id: "props", key: "myProperties", icon: FiHome, to: dash("myProperties") },
  { id: "projects", key: "myProjects", icon: FiBriefcase, to: dash("myProjects"), hideFor: "Owner" },
  { id: "saved", key: "savedProperties", icon: FiHeart, to: dash("myFavourite") },
  { id: "recent", key: "recentlyViewed", icon: FiClock, action: "recent" },
  { id: "searches", key: "savedSearches", icon: FiSearch, to: dash("saveSerches") },
  { id: "enquiries", key: "myEnquiries", icon: FiMessageSquare, to: dash("myLeads") },
  { id: "visits", key: "scheduledVisits", icon: FiCalendar, to: dash("myVirtualtour") },
  { id: "subscription", key: "mySubscription", icon: FiCreditCard, to: dash("mySubscriptions") },
  { id: "payments", key: "paymentHistory", icon: FiDollarSign, to: "/plan-history" },
  { id: "settings", key: "accountSettings", icon: FiSettings, to: "/changepassword" },
  { id: "help", key: "helpSupport", icon: FiHelpCircle, to: "/contact-us" },
];

export const ProfileMenu = ({ open, onToggle, onClose, isLoggedIn, profileImage, userName, userType, onLogin, onLogout, onRecent }) => {
  const { t } = useI18n();
  const { on } = useSite();
  const history = useHistory();
  const hidden = { saved: !on("saved_properties"), searches: !on("saved_searches") };
  const hasImg = profileImage && profileImage !== "null" && profileImage.trim() !== "";

  if (!isLoggedIn) {
    return (
      <div className="ng-wrap" data-menu="profile">
        <button type="button" className="ng-profile-btn" onClick={onLogin} aria-label={t("login")} title={t("login")}>
          <span className="ng-avatar"><FiUser /></span>
          <FiChevronDown className="ng-profile-caret" />
        </button>
      </div>
    );
  }

  const go = (item) => {
    onClose();
    if (item.action === "recent") onRecent();
    else history.push(item.to);
  };

  return (
    <div className="ng-wrap" data-menu="profile">
      <button type="button" className="ng-profile-btn" onClick={onToggle} aria-haspopup="menu" aria-expanded={open} aria-label={t("myAccount")} title={t("myAccount")}>
        {hasImg ? <img className="ng-avatar" src={profileImage} alt="" /> : <span className="ng-avatar"><FiUser /></span>}
        <FiChevronDown className={`ng-profile-caret ${open ? "is-open" : ""}`} />
      </button>
      {open && (
        <div className="ng-pop ng-pop-account" role="menu" aria-label={t("myAccount")}>
          <div className="ng-acc-head">
            {hasImg ? <img className="ng-avatar ng-avatar-lg" src={profileImage} alt="" /> : <span className="ng-avatar ng-avatar-lg"><FiUser /></span>}
            <div>
              <p className="ng-acc-title">{t("myAccount")}</p>
              {userName && <p className="ng-acc-name">{userName}</p>}
              <p className="ng-acc-sub">{t("manageAccount")}</p>
            </div>
          </div>
          <ul className="ng-acc-list">
            {ACCOUNT_ITEMS.filter((i) => i.hideFor !== userType && !hidden[i.id]).map((item) => {
              const Icon = item.icon;
              return (
                <li key={item.id} role="none">
                  <button type="button" role="menuitem" className="ng-acc-item" onClick={() => go(item)}>
                    <Icon className="ng-acc-ico" />
                    <span>{t(item.key)}</span>
                    <FiChevronRight className="ng-acc-chev" />
                  </button>
                </li>
              );
            })}
            <li role="none" className="ng-acc-sep" />
            <li role="none">
              <button type="button" role="menuitem" className="ng-acc-item ng-acc-logout" onClick={() => { onClose(); onLogout(); }}>
                <FiLogOut className="ng-acc-ico" />
                <span>{t("logout")}</span>
              </button>
            </li>
          </ul>
        </div>
      )}
    </div>
  );
};

export { detailRoute };
