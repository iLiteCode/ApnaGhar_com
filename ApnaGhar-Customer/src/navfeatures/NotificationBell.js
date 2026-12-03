// Customer notification centre: unread badge, dropdown, full list, detail view and preferences.
// Every item and its read state belong to the signed-in customer only (server side, per recipient).
import React, { useCallback, useEffect, useState } from "react";
import ReactDOM from "react-dom";
import { useHistory } from "react-router-dom";
import axios from "axios";
import { toast } from "react-toastify";
import { FiBell, FiCalendar, FiCheck, FiChevronLeft, FiCreditCard, FiGift, FiHome, FiMessageSquare, FiSettings, FiShield, FiX } from "react-icons/fi";
import { IconBtn } from "./NavPanels";
import { useI18n } from "./i18n";
import { abs, fmtDateTime, useSite } from "../site/siteConfig";
import "./notifications.css";

const post = (path, body) => axios.post(`${process.env.REACT_APP_API_URL}/cust_api/${path}`, body).then((r) => r.data);
const me = () => sessionStorage.getItem("accessToken") || "";

// one shared inbox for both bell buttons; refreshed on demand and every minute while the tab is visible
let inbox = { user: "", items: [], unread: 0, enabled: true, loaded: false, error: false };
const listeners = new Set();
const publish = (patch) => { inbox = { ...inbox, ...patch }; listeners.forEach((l) => l(inbox)); };
let pending = null, lastLoad = 0, timer = null;
const refresh = (force) => {
  const user = me();
  if (user !== inbox.user) { lastLoad = 0; pending = null; publish({ user, items: [], unread: 0, loaded: false, error: false }); }
  if (!user || pending || (!force && Date.now() - lastLoad < 20000)) return;
  lastLoad = Date.now();
  pending = post("my_notifications", { user_id: user, all: true })
    .then((d) => user === me() && publish({ items: d.notifications || [], unread: d.unread || 0, enabled: d.enabled !== false, loaded: true, error: false }))
    .catch(() => publish({ loaded: true, error: true }))
    .finally(() => { pending = null; });
};
const useInbox = () => {
  const [state, setState] = useState(inbox);
  useEffect(() => {
    listeners.add(setState);
    refresh();
    if (!timer) timer = setInterval(() => document.visibilityState === "visible" && refresh(me() !== inbox.user || Date.now() - lastLoad > 55000), 5000);
    return () => { listeners.delete(setState); if (!listeners.size) { clearInterval(timer); timer = null; } };
  }, []);
  return state;
};
const markRead = (id, clicked) => {
  publish({ items: inbox.items.map((n) => (id === "all" || n.id === id ? { ...n, read: true } : n)), unread: id === "all" ? 0 : Math.max(0, inbox.unread - (inbox.items.find((n) => n.id === id && !n.read) ? 1 : 0)) });
  return post("my_notifications/read", { user_id: me(), ...(id === "all" ? { all: true } : { id, clicked: Boolean(clicked) }) })
    .then((d) => publish({ unread: d.unread })).catch(() => { toast.error("Could not update the notification."); refresh(true); });
};

const icon = (category) => {
  const c = (category || "").toLowerCase();
  if (/offer|discount/.test(c)) return FiGift;
  if (/subscription|payment/.test(c)) return FiCreditCard;
  if (/tour|visit|appointment/.test(c)) return FiCalendar;
  if (/propert|project/.test(c)) return FiHome;
  if (/security|account/.test(c)) return FiShield;
  if (/feedback|support|enquir/.test(c)) return FiMessageSquare;
  return FiBell;
};

const Row = ({ n, regional, onOpen }) => {
  const Icon = icon(n.category);
  return (
    <button type="button" className={`ag-note ${n.read ? "" : "is-unread"}`} onClick={() => onOpen(n)}>
      <span className="ng-thumb ng-thumb-sm"><Icon /></span>
      <span className="ag-note-body"><span className="ag-note-title">{n.title}</span><span className="ag-note-text">{n.message}</span><span className="ag-note-time">{fmtDateTime(n.time, regional)}</span></span>
      {!n.read && <span className="ag-note-dot" aria-label="Unread" />}
    </button>
  );
};

const Preferences = () => {
  const [p, setP] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { post("notification_preferences", { user_id: me() }).then((d) => setP(d.preferences)).catch(() => setError("Could not load your preferences.")); }, []);
  const change = (key, value) => {
    const next = { ...p, [key]: value };
    setP(next);
    post("notification_preferences", { user_id: me(), preferences: next }).then((d) => { setP(d.preferences); toast.success("Preferences saved", { toastId: "notif-pref" }); }).catch(() => { setP(p); toast.error("Could not save your preferences."); });
  };
  if (error) return <p role="alert">{error}</p>;
  if (!p) return <p>Loading…</p>;
  const row = (key, label, note) => <label key={key} className="ag-pref"><span><b>{label}</b>{note && <small>{note}</small>}</span><input type="checkbox" checked={Boolean(p[key])} onChange={(e) => change(key, e.target.checked)} /></label>;
  return (
    <div>
      {row("in_app_promotions", "Offers and promotions in this notification centre")}
      {row("promo_opt_in", "I agree to receive promotional messages", "Needed before any promotion is sent by e-mail, SMS or push.")}
      {row("email", "E-mail notifications")}{row("sms", "SMS notifications")}{row("push", "Push notifications")}
      <p className="ag-note-time">Important security messages about your account are always delivered.</p>
    </div>
  );
};

const Centre = ({ start, onClose }) => {
  const state = useInbox();
  const { config } = useSite();
  const history = useHistory();
  const [view, setView] = useState(start.view);
  const [openId, setOpenId] = useState(start.id || "");
  const [filter, setFilter] = useState("all");
  const note = state.items.find((n) => n.id === openId);
  useEffect(() => { const key = (e) => e.key === "Escape" && onClose(); document.addEventListener("keydown", key); return () => document.removeEventListener("keydown", key); }, [onClose]);
  const open = (n) => { setOpenId(n.id); setView("detail"); if (!n.read) markRead(n.id); };
  const act = () => {
    markRead(note.id, true);
    if (note.action_url.startsWith("/")) { onClose(); history.push(note.action_url); }
    else if (/^https:\/\//.test(note.action_url)) window.open(note.action_url, "_blank", "noopener,noreferrer");
  };
  const rows = state.items.filter((n) => filter === "all" || (filter === "unread" ? !n.read : n.read));
  return ReactDOM.createPortal(
    <div className="ng-overlay" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="ng-drawer" role="dialog" aria-modal="true" aria-label="Notifications">
        <div className="ng-drawer-head">
          <h2>{view !== "list" && <button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" aria-label="Back to all notifications" onClick={() => setView("list")}><FiChevronLeft /></button>}<FiBell />{view === "preferences" ? "Notification preferences" : "Notifications"}</h2>
          <button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" aria-label="Close" onClick={onClose}><FiX /></button>
        </div>
        <div className="ng-drawer-body">
          {view === "preferences" && <Preferences />}
          {view === "detail" && note && (
            <article className="ag-detail">
              <p className="ag-note-time">{note.category} · {fmtDateTime(note.time, config?.regional)}</p>
              <h3>{note.title}</h3><p className="ag-detail-text">{note.message}</p>
              {note.image && <img src={abs(note.image)} alt="" />}
              {note.action_text && note.action_url && <button type="button" className="ng-btn ng-btn-primary" onClick={act}>{note.action_text}</button>}
            </article>
          )}
          {view === "list" && (<>
            <div className="ag-filters">{[["all", "All"], ["unread", `Unread (${state.unread})`], ["read", "Read"]].map(([k, l]) => <button key={k} type="button" aria-pressed={filter === k} className={`ng-btn ng-btn-sm ${filter === k ? "ng-btn-primary" : "ng-btn-ghost"}`} onClick={() => setFilter(k)}>{l}</button>)}</div>
            {!state.loaded && <p>Loading…</p>}
            {state.error && <p role="alert">Could not load notifications. <button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" onClick={() => refresh(true)}>Retry</button></p>}
            {state.loaded && !state.error && rows.length === 0 && <div className="ng-state"><FiBell className="ng-state-ico" /><p><strong>Nothing here</strong></p></div>}
            {rows.map((n) => <Row key={n.id} n={n} regional={config?.regional} onOpen={open} />)}
          </>)}
        </div>
        <div className="ng-drawer-foot">
          <button type="button" className="ng-btn ng-btn-ghost" disabled={!state.unread} onClick={() => markRead("all")}><FiCheck /> Mark all as read</button>
          <button type="button" className="ng-btn ng-btn-ghost" onClick={() => setView("preferences")}><FiSettings /> Preferences</button>
        </div>
      </aside>
    </div>,
    document.body,
  );
};

const NotificationBell = ({ className, open, onToggle, onClose, isLoggedIn, onLogin }) => {
  const { t } = useI18n();
  const { config } = useSite();
  const state = useInbox();
  const [centre, setCentre] = useState(null);
  useEffect(() => { refresh(open); }, [open, isLoggedIn]);
  const close = useCallback(() => setCentre(null), []);
  const unread = isLoggedIn ? state.unread : 0;
  const show = (view, id) => { onClose(); setCentre({ view, id }); };
  return (
    <div className={`ng-wrap ${className}`} data-menu="bell">
      <IconBtn label={t("notifications")} badge={unread} active={open} onClick={onToggle} aria-haspopup="true" aria-expanded={open}><FiBell /></IconBtn>
      {open && (
        <div className="ng-pop ng-pop-wide ag-pop" role="dialog" aria-label={t("notifications")}>
          <div className="ng-pop-head"><span className="ng-pop-title"><FiBell /> {t("notifications")}</span>{unread > 0 && <span className="ng-count">{unread} {t("newCount")}</span>}</div>
          <div className="ng-scroll">
            {!isLoggedIn ? <div className="ng-state"><FiBell className="ng-state-ico" /><p><strong>{t("loginRequired")}</strong></p><button type="button" className="ng-btn ng-btn-primary ng-btn-sm" onClick={() => { onClose(); onLogin(); }}>{t("login")}</button></div>
              : !state.loaded ? <div className="ng-state"><span className="ng-spin" /><p>{t("loading")}</p></div>
              : state.error ? <div className="ng-state" role="alert"><p>{t("loadError")}</p><button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" onClick={() => refresh(true)}>{t("retry")}</button></div>
              : state.items.length === 0 ? <div className="ng-state"><FiBell className="ng-state-ico" /><p><strong>{t("noNotifications")}</strong></p><p>{t("notificationsHint")}</p></div>
              : state.items.slice(0, 6).map((n) => <Row key={n.id} n={n} regional={config?.regional} onOpen={(x) => { if (!x.read) markRead(x.id); show("detail", x.id); }} />)}
          </div>
          {isLoggedIn && <div className="ag-pop-foot"><button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" disabled={!unread} onClick={() => markRead("all")}>Mark all read</button><button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" onClick={() => show("preferences")}>Preferences</button><button type="button" className="ng-btn ng-btn-primary ng-btn-sm" onClick={() => show("list")}>View all</button></div>}
        </div>
      )}
      {centre && isLoggedIn && <Centre start={centre} onClose={close} />}
    </div>
  );
};

export default NotificationBell;
