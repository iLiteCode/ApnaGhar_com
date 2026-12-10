// Contact, WhatsApp and Call on every property / project card, details page and agent / builder profile go through here: one rule
// for all three buttons. The browser never decides access and never holds a protected number before the server allows it. Each
// click asks POST /cust_api/contact_access/reveal (signed customer session), which checks the Contact Details entitlement, charges
// one contact view for a NEW contact (atomically; the three buttons share it, so a contact is never charged twice) and only then
// answers with the number. Guests log in first and the click is resumed; customers without contact access go to the plans page.
import React, { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { useHistory, useLocation } from "react-router-dom";
import { toast } from "react-toastify";
import { sessionToken, SESSION_HEADER } from "../auth/customerSession";
import Login1 from "../auth/Login1";
import ContactDetails from "../containers/ContactDetails";

export const CONTACT = "contact";
export const WHATSAPP = "whatsapp";
export const CALL = "call";

export const PLANS_PAGE = { pathname: "/dashboard", state: { page: "mySubscriptions" } };
const API = process.env.REACT_APP_API_URL;
const PENDING = "contactAccess.pending"; // a guest's click, kept across the page reload that follows a login
const RETURN = "contactAccess.returnTo"; // the listing to offer going back to after a plan purchase
const PENDING_TTL = 10 * 60 * 1000;
const RETURN_TTL = 2 * 60 * 60 * 1000;
const DEFAULT_MESSAGE = "Hello, I am interested in your property";
const PLAN_CODES = ["no_subscription", "subscription_expired", "limit_exhausted"];
const TEXT = {
  login: "Please log in to view contact details.",
  relogin: "For your security, please log out and log in again to continue.",
  no_subscription: "Please purchase a subscription to access contact details.",
  subscription_expired: "Your subscription has expired.",
  limit_exhausted: "Your contact viewing limit has been reached.",
  contact_unavailable: "Contact number is currently unavailable.",
  not_found: "This listing is no longer available.",
  busy: "Your request is already being processed. Please try again in a moment.",
  failed: "Unable to verify subscription. Please try again.",
};

// What a button contacts. `message` is the WhatsApp text (the cards' existing greeting by default).
export const propertyContact = (property, message) => ({ kind: "property", id: property && property._id, message });
export const projectContact = (project, message) => ({ kind: "project", id: project && project._id, message });
export const profileContact = (userId) => ({ kind: "profile", id: userId });

const loggedIn = () => {
  const t = sessionStorage.getItem("accessToken");
  return !!t && t !== "N/A";
};
const onPhone = () =>
  (window.matchMedia && window.matchMedia("(pointer: coarse)").matches) || /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent);
const here = (location) => `${location.pathname}${location.search}`;
const read = (key) => {
  try {
    return JSON.parse(sessionStorage.getItem(key) || "null");
  } catch (e) {
    return null;
  }
};
const viewsLeft = (r) => {
  const n = ((r && r.free) || 0) + ((r && r.paid) || 0);
  return `Contact unlocked. ${n} contact view${n === 1 ? "" : "s"} left.`;
};

const Ctx = createContext(null);

export function ContactAccessProvider({ children }) {
  const history = useHistory();
  const location = useLocation();
  const where = useRef(location);
  where.current = location;
  const running = useRef(false);
  const [busy, setBusy] = useState(null);
  const [login, setLogin] = useState(false);
  const [card, setCard] = useState(null);

  const askLogin = useCallback((target, action, message) => {
    sessionStorage.setItem(
      PENDING,
      JSON.stringify({ kind: target.kind, id: target.id, message: target.message || "", action, path: here(where.current), at: Date.now() }),
    );
    toast.info(message || TEXT.login, { toastId: "contact-login" });
    setLogin(true);
  }, []);

  const toPlans = useCallback(
    (code, message) => {
      sessionStorage.setItem(RETURN, JSON.stringify({ path: here(where.current), at: Date.now() }));
      toast.info(message || TEXT[code] || TEXT.no_subscription, { toastId: "contact-plans" });
      history.push(PLANS_PAGE);
    },
    [history],
  );

  // Only ever called with a number the server has just authorised. `resumed`: after a login reload there is no click to open a
  // tab or the dialler with, so the customer taps a notice instead.
  const open = useCallback((action, data, target, resumed) => {
    if (action === WHATSAPP) {
      const url = `https://wa.me/${data.whatsapp}?text=${encodeURIComponent(target.message || DEFAULT_MESSAGE)}`;
      const tab = resumed ? null : window.open(url, "_blank");
      if (tab) {
        try {
          tab.opener = null;
        } catch (e) {
          /* cross-origin already */
        }
        return;
      }
      toast.success("Tap here to open the WhatsApp chat.", { toastId: "contact-open", autoClose: 15000, onClick: () => window.open(url, "_blank", "noopener") });
      return;
    }
    if (action === CALL && onPhone()) {
      if (resumed) {
        toast.success(`Tap here to call ${data.display}.`, { toastId: "contact-open", autoClose: 15000, onClick: () => window.location.assign(`tel:${data.tel}`) });
      } else {
        window.location.assign(`tel:${data.tel}`);
      }
      return;
    }
    // Contact, and Call on a computer (no phone dialler): the existing Contact Details popup
    if (target.onContact) target.onContact(data);
    else setCard({ fullName: data.name || "Owner", mobile: data.display });
  }, []);

  const run = useCallback(
    async (target, action = CONTACT, opts = {}) => {
      if (!target || !target.id) {
        toast.error(TEXT.not_found);
        return;
      }
      if (running.current) return; // one contact request at a time: repeated clicks are ignored
      if (!loggedIn()) {
        askLogin(target, action);
        return;
      }
      if (!sessionToken()) {
        askLogin(target, action, TEXT.relogin); // signed in before sessions existed: a fresh login issues one
        return;
      }
      running.current = true;
      setBusy(`${target.kind}:${target.id}`);
      try {
        const { data } = await axios.post(
          `${API}/cust_api/contact_access/reveal`,
          { kind: target.kind, id: target.id, action },
          { headers: { [SESSION_HEADER]: sessionToken() } },
        );
        if (!data || data.status !== 1 || !data.tel) throw new Error("unexpected answer");
        if (data.charged) toast.success(viewsLeft(data.remaining), { toastId: "contact-charged" });
        open(action, data, target, opts.resumed);
      } catch (err) {
        const res = err && err.response;
        const code = res && res.data && res.data.code;
        const message = res && res.data && res.data.message;
        if ((res && res.status === 401) || code === "login_required") askLogin(target, action, message || TEXT.relogin);
        else if (PLAN_CODES.includes(code)) toPlans(code, message);
        else if (code && TEXT[code]) toast.error(message || TEXT[code]);
        else toast.error(TEXT.failed); // network / server failure: nothing is opened
      } finally {
        running.current = false;
        setBusy(null);
      }
    },
    [askLogin, toPlans, open],
  );

  // After a login (every login path reloads the page) resume the click the guest made on this same page.
  useEffect(() => {
    const pending = read(PENDING);
    if (!pending || !loggedIn() || !sessionToken()) return;
    sessionStorage.removeItem(PENDING);
    if (Date.now() - pending.at > PENDING_TTL || pending.path !== here(where.current)) return;
    run({ kind: pending.kind, id: pending.id, message: pending.message }, pending.action, { resumed: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const closeLogin = useCallback(() => {
    setLogin(false);
    if (!loggedIn() || !sessionToken()) sessionStorage.removeItem(PENDING);
  }, []);

  const value = useMemo(() => {
    const isBusy = (target) => !!target && busy === `${target.kind}:${target.id}`;
    // Props for an existing Contact / WhatsApp / Call element: same element and classes, the action goes through `run`.
    const bind = (target, action) => ({
      onClick: (e) => {
        if (e) {
          e.preventDefault();
          e.stopPropagation();
        }
        run(target, action);
      },
      "aria-busy": isBusy(target) || undefined,
      style: isBusy(target) ? { opacity: 0.6, cursor: "wait" } : undefined,
    });
    // For the <a> WhatsApp / Call icons: no number in the markup, only after the server allows it.
    const anchor = (target, action) => ({ ...bind(target, action), href: "#", role: "button" });
    return { run, isBusy, bind, anchor };
  }, [run, busy]);

  return (
    <Ctx.Provider value={value}>
      {children}
      {login && <Login1 isOpen onClose={closeLogin} />}
      {card && <ContactDetails fullName={card.fullName} mobile={card.mobile} onClose={() => setCard(null)} />}
    </Ctx.Provider>
  );
}

export const useContactAccess = () => {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useContactAccess must be used inside <ContactAccessProvider>");
  return ctx;
};

// Plans page, after a plan has been activated: offer the way back to the listing the customer wanted to contact.
export const offerReturnAfterPurchase = (history) => {
  const back = read(RETURN);
  sessionStorage.removeItem(RETURN);
  if (!back || !back.path || Date.now() - back.at > RETURN_TTL) return;
  toast.success("Your plan is active. Tap here to go back to the listing you were viewing.", {
    toastId: "contact-return",
    autoClose: 15000,
    onClick: () => (history ? history.push(back.path) : window.location.assign(back.path)),
  });
};
