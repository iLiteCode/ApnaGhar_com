// Shared pieces of Legal Management.
import React, { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import Swal from "sweetalert2";
import { Ban, ChevronRight, Cookie, FileText, HelpCircle, HardHat, Info, LifeBuoy, ListChecks, Lock, ReceiptText, ShieldCheck, TriangleAlert } from "lucide-react";
import { Empty, Failed, Pill, Skeleton, makeApi, useLoad } from "../shared/adminKit";

export const api = makeApi("admin_legal");
export const useMe = () => useLoad(() => api("me"), "me");

export const LANGS = { en: "English", mr: "मराठी (Marathi)", hi: "हिंदी (Hindi)" };

// type -> admin route (the two original URLs /terms and /privacy, /faq and /about-us are unchanged)
export const PAGES = [
  { type: "terms", path: "/terms", title: "Terms & Conditions", icon: FileText },
  { type: "privacy", path: "/privacy", title: "Privacy Policy", icon: Lock },
  { type: "refund", path: "/legal/refund-policy", title: "Refund Policy", icon: ReceiptText },
  { type: "cancellation", path: "/legal/cancellation-policy", title: "Cancellation Policy", icon: Ban },
  { type: "cookies", path: "/legal/cookie-policy", title: "Cookie Policy", icon: Cookie },
  { type: "disclaimer", path: "/legal/disclaimer", title: "Disclaimer", icon: TriangleAlert },
  { type: "listing_guidelines", path: "/legal/listing-guidelines", title: "Property Listing Guidelines", icon: ListChecks },
  { type: "builder_policy", path: "/legal/builder-policy", title: "Builder & Developer Policy", icon: HardHat },
  { type: "safety", path: "/legal/safety-guidelines", title: "Safety & Security Guidelines", icon: ShieldCheck },
  { type: "grievance", path: "/legal/grievance-redressal", title: "Grievance Redressal Policy", icon: LifeBuoy },
  { type: "about", path: "/about-us", title: "About Us", icon: Info },
];
export const FAQ_PAGE = { path: "/faq", title: "FAQ", icon: HelpCircle };
export const pathOf = (doc) => {
  const page = PAGES.find((p) => p.type === doc.document_type);
  return page ? `${page.path}?lang=${doc.language}` : `/legal/document/${doc.id}`;
};

export const StatusPill = ({ doc }) => {
  const s = { published: ["green", "Published"], draft: ["amber", "Draft"], archived: ["slate", "Archived"] }[doc.status] || ["slate", doc.status];
  return <Pill tone={s[0]}>{s[1]}</Pill>;
};
export const ReviewPill = ({ status }) => {
  const s = { approved: ["green", "Legal review approved"], in_review: ["blue", "In legal review"], changes_requested: ["red", "Changes requested"], not_reviewed: ["slate", "Not reviewed"] }[status] || ["slate", status];
  return <Pill tone={s[0]}>{s[1]}</Pill>;
};

export const confirmAction = async (title, text, confirmText = "Confirm", danger = false) =>
  (await Swal.fire({ title, text, icon: danger ? "warning" : "question", showCancelButton: true, confirmButtonText: confirmText, confirmButtonColor: danger ? "#DC2626" : "#7C3AED", reverseButtons: true })).isConfirmed;
export const notify = { ok: (m) => toast.success(m), error: (m) => toast.error(m), info: (m) => toast.info(m) };

// Page frame: breadcrumbs + header. `self-start` lets the page grow with its content so the sticky toolbars work.
export const LegalShell = ({ title, subtitle, icon: Icon, crumbs = [], actions, children }) => (
  <main className="legal-page self-start flex-1 w-full min-w-0 min-h-screen bg-[#F8FAFC]" style={{ padding: "84px clamp(12px, 1.8vw, 24px) 24px" }}>
    <nav aria-label="Breadcrumb" className="flex flex-wrap items-center gap-1 mb-2 text-xs text-[#64748B]">
      <Link to="/admin" className="text-[#64748B] no-underline hover:text-[#7C3AED]">Dashboard</Link><ChevronRight size={12} />
      <Link to="/legal" className="text-[#64748B] no-underline hover:text-[#7C3AED]">Legal Management</Link>
      {crumbs.concat(title === "Legal Overview" ? [] : [title]).map((c) => <React.Fragment key={c}><ChevronRight size={12} /><span className="font-semibold text-[#201D4D]">{c}</span></React.Fragment>)}
    </nav>
    <header className="flex flex-wrap items-start justify-between gap-3 mb-4">
      <div className="flex items-center min-w-0 gap-3">
        {Icon && <span className="flex items-center justify-center flex-none text-white shadow-sm w-11 h-11 rounded-2xl bg-gradient-to-br from-[#7C3AED] to-[#9333EA]"><Icon size={20} /></span>}
        <div className="min-w-0"><h1 className="m-0 text-2xl font-bold text-[#201D4D]">{title}</h1>{subtitle && <p className="m-0 mt-0.5 text-sm text-[#64748B]">{subtitle}</p>}</div>
      </div>
      <div className="flex flex-wrap items-center gap-2">{actions}</div>
    </header>
    {children}
    <ToastContainer position="top-right" autoClose={4000} style={{ top: 72 }} />
  </main>
);

// Loading / error / permission states. Content is rendered only after a successful answer, so a failed load can never be saved over.
export const Loaded = ({ state, children, rows = 5 }) => {
  if (state.error) {
    return state.error.http === 403
      ? <Empty icon={Lock} title="You do not have permission" text="Ask a Super Admin to grant you this Legal Management permission in Legal Settings." />
      : <Failed error={state.error} onRetry={state.reload} />;
  }
  if (!state.data) return <Skeleton rows={rows} />;
  return children(state.data);
};

// Warns before unsaved work is lost: closing the tab, or following any in-app link.
export const useUnsavedGuard = (dirty) => {
  const flag = useRef(dirty);
  flag.current = dirty;
  useEffect(() => {
    const unload = (e) => { if (flag.current) { e.preventDefault(); e.returnValue = ""; } };
    const click = (e) => {
      const a = e.target.closest && e.target.closest("a[href]");
      if (!flag.current || !a || a.target === "_blank" || a.closest(".ProseMirror")) return;
      if (!window.confirm("You have unsaved changes. Leave this page and discard them?")) { e.preventDefault(); e.stopPropagation(); } else flag.current = false;
    };
    window.addEventListener("beforeunload", unload);
    document.addEventListener("click", click, true);
    return () => { window.removeEventListener("beforeunload", unload); document.removeEventListener("click", click, true); };
  }, []);
};

export const Html = ({ html, className = "" }) => <div className={`legal-content ${className}`} dangerouslySetInnerHTML={{ __html: html }} />; // content is sanitised by the server
