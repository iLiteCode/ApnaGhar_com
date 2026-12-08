// Single source of truth for the admin sidebar.
//
// Every entry points at a page that exists and works today (existing admin pages, or the existing list pages opened with a filter such as
// /properties?scope=pending). Nothing here is a placeholder. An entry is shown only when the account may open its page: the rule comes from
// access.js (the same one the route guard uses), unless the entry names a narrower `need`. The server checks every request again.
//
// Deliberately NOT listed (no module exists to open): Buyers / Tenants (stored roles are Owner / Agent / Builder / Cp), City and Location
// management, Site Visit management, Support Tickets, Complaints, Coupons, SMS / Push / E-mail notification channels, Reports, Roles and
// Permissions management. They are reported as not implemented rather than shown as dead links.
import {
  LayoutDashboard, Home, FolderKanban, Smile, ClipboardCheck, Users, Inbox, Video, MessageSquare, CreditCard, History, Gift, Bell, Settings,
  Scale, UserCog, ScrollText, Plus, Clock, BadgeCheck, Star, Ban, Trash2, List, CheckCircle2, XCircle, Mail, Smartphone, UserRound, HardHat,
  KeyRound, ReceiptText, Cookie, TriangleAlert, ListChecks, LifeBuoy, UserCheck, Bot, Tag, Banknote, Wrench, FileText, ShieldCheck, Activity, Send, CalendarCheck, Cog, Shield, HelpCircle, Info, Lock,
} from "lucide-react";
import { requirementFor } from "../../access";

const leaf = (id, label, href, icon, extra = {}) => ({ id, label, href, icon, ...extra });

export const MENU = [
  {
    heading: "OVERVIEW",
    items: [
      { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, module: "dashboard", children: [
        leaf("dash-overview", "Admin Overview", "/admin", LayoutDashboard, { need: ["dashboard.view"] }),
        leaf("dash-activity", "Recent Activity", "/activities", Activity, { need: ["activity.view"] }),
      ] },
    ],
  },
  {
    heading: "REAL ESTATE MANAGEMENT",
    items: [
      { id: "properties", label: "Property Management", icon: Home, module: "properties", badge: "pending_properties", children: [
        leaf("prop-all", "All Properties", "/properties", List),
        leaf("prop-add", "Add Property", "/add-property", Plus),
        leaf("prop-pending", "Pending Approvals", "/properties?scope=pending", Clock, { badge: "pending_properties", need: ["properties.view"] }),
        leaf("prop-verified", "Verified Properties", "/properties?scope=verified", BadgeCheck),
        leaf("prop-featured", "Featured Properties", "/properties?scope=featured", Star),
        leaf("prop-blocked", "Blocked Properties", "/properties?scope=blocked", Ban),
        leaf("prop-deleted", "Deleted Properties", "/properties?scope=deleted", Trash2),
        leaf("prop-settings", "Property Settings", "/properties?settings=1", Cog),
      ] },
      { id: "projects", label: "Project Management", icon: FolderKanban, module: "projects", badge: "pending_projects", children: [
        leaf("proj-all", "All Projects", "/projects", List),
        leaf("proj-add", "Add Project", "/add-project", Plus),
        leaf("proj-pending", "Pending Projects", "/projects?scope=pending", Clock, { badge: "pending_projects", need: ["projects.view"] }),
        leaf("proj-approved", "Approved Projects", "/projects?scope=published", CheckCircle2),
        leaf("proj-featured", "Featured Projects", "/projects?scope=featured", Star),
        leaf("proj-deleted", "Deleted Projects", "/projects?scope=deleted", Trash2),
        leaf("proj-settings", "Project Settings", "/projects?settings=1", Cog),
      ] },
      { id: "amenities", label: "Amenities Management", icon: Smile, module: "amenities", children: [
        leaf("amen-all", "All Amenities", "/amenities", List),
        leaf("amen-add", "Add Amenity", "/add-amenity", Plus),
      ] },
      { id: "approvals", label: "Listing Approvals", icon: ClipboardCheck, module: "properties", badge: "pending_listings", children: [
        leaf("appr-prop", "Property Approvals", "/properties?scope=pending", Home, { badge: "pending_properties", need: ["property_approvals.view"] }),
        leaf("appr-proj", "Project Approvals", "/projects?scope=pending", FolderKanban, { badge: "pending_projects", need: ["project_approvals.view"] }),
        leaf("appr-rej-prop", "Rejected Properties", "/properties?scope=rejected", XCircle, { need: ["property_approvals.view"] }),
        leaf("appr-rej-proj", "Rejected Projects", "/projects?scope=rejected", XCircle, { need: ["project_approvals.view"] }),
      ] },
    ],
  },
  {
    heading: "CUSTOMER MANAGEMENT",
    items: [
      { id: "users", label: "User Management", icon: Users, module: "users", children: [
        leaf("user-all", "All Users", "/customers", List),
        leaf("user-owners", "Owners", "/customers?user_type=Owner", UserRound),
        leaf("user-builders", "Builders / Developers", "/customers?user_type=Builder", HardHat),
        leaf("user-email", "Email Registered Users", "/customers?registration_method=email", Mail),
        leaf("user-mobile", "Mobile Registered Users", "/customers?registration_method=mobile", Smartphone),
        leaf("user-blocked", "Blocked Users", "/customers?scope=blocked", Ban),
        leaf("user-deleted", "Deleted Users", "/customers?scope=deleted", Trash2),
        leaf("user-settings", "User Management Settings", "/customers?settings=1", Cog),
      ] },
      { id: "enquiries", label: "Enquiries & Leads", icon: Inbox, module: "enquiries", href: "/inquiry", badge: "new_enquiries" },
      { id: "tours", label: "Virtual Tours", icon: Video, module: "virtual_tours", children: [
        leaf("tour-all", "All Virtual Tours", "/virtual-tour-all", Video),
        leaf("tour-my", "My Schedules", "/virtual-tour-my", CalendarCheck),
      ] },
      { id: "feedback", label: "Customer Feedback", icon: MessageSquare, module: "feedback", href: "/feedbacks" },
    ],
  },
  {
    heading: "BUSINESS & MARKETING",
    items: [
      { id: "plans", label: "Subscription Plans", icon: CreditCard, module: "plans", children: [
        leaf("plan-all", "All Plans", "/plans-purchase", List),
        leaf("plan-add", "Add Plan", "/add-plan", Plus),
      ] },
      { id: "plan-history", label: "Plan History", icon: History, module: "plans", href: "/plans-purchase-history" },
      { id: "offers", label: "Offers & Coupons", icon: Gift, module: "offers", href: "/offers" },
      { id: "notifications", label: "Notifications", icon: Bell, module: "notifications", children: [
        leaf("notif-all", "All Notifications", "/notificationsList", List),
        leaf("notif-send", "Send Notification", "/notification", Send),
        leaf("notif-app", "App Launch Registrations", "/app-launch-registrations", Smartphone),
      ] },
    ],
  },
  {
    heading: "SYSTEM MANAGEMENT",
    items: [
      { id: "accounts", label: "Admin Roles & Permissions", icon: UserCog, module: "admin_accounts", children: [
        leaf("acct-all", "Admin Accounts", "/admin-accounts", Users),
        leaf("acct-super", "Super Admin Accounts", "/admin-accounts?role=super", ShieldCheck),
        leaf("acct-staff", "Staff Accounts", "/admin-accounts?role=staff", UserRound),
      ] },
      { id: "audit", label: "Activity & Audit Logs", icon: ScrollText, module: "audit_logs", children: [
        leaf("log-all", "Admin Activity", "/audit-logs", Activity),
        leaf("log-users", "User Activity", "/audit-logs?source=users", Users),
        leaf("log-props", "Property Activity", "/audit-logs?source=properties", Home),
        leaf("log-projs", "Project Activity", "/audit-logs?source=projects", FolderKanban),
        leaf("log-auth", "Authentication Logs", "/audit-logs?source=auth", KeyRound),
        leaf("log-settings", "Settings Changes", "/audit-logs?source=settings", Wrench),
      ] },
      { id: "settings", label: "Settings", icon: Settings, module: "settings", children: [
        leaf("set-general", "General Settings", "/admin-settings/general-setting", Settings),
        leaf("set-razorpay", "Razorpay Settings", "/admin-settings/razorpay-setting", Banknote),
        leaf("set-receipt", "Receipt & Invoice Settings", "/admin-settings/receipt-setting", ReceiptText),
        leaf("set-otp", "Mobile OTP Settings", "/admin-settings/otp-setting", Smartphone),
        leaf("set-email", "Email OTP / SMTP Settings", "/admin-settings/email-setting", Mail),
        leaf("set-ai", "AI API Key Settings", "/admin-settings/ai-api-key-setting", Bot),
        leaf("set-places", "Google Places Settings", "/admin-settings/google-places-settings", Bot),
        leaf("set-price", "Dynamic Pricing Settings", "/admin-settings/dynamic-price", Tag),
        leaf("set-users", "User Management Settings", "/customers?settings=1", Users, { module: "users" }),
        leaf("set-props", "Property Management Settings", "/properties?settings=1", Home, { module: "properties" }),
        leaf("set-projs", "Project Management Settings", "/projects?settings=1", FolderKanban, { module: "projects" }),
      ] },
      { id: "legal", label: "Legal Management", icon: Scale, module: "legal", children: [
        leaf("legal-overview", "Legal Overview", "/legal", LayoutDashboard),
        leaf("legal-terms", "Terms & Conditions", "/terms", FileText),
        leaf("legal-privacy", "Privacy Policy", "/privacy", Lock),
        leaf("legal-refund", "Refund Policy", "/legal/refund-policy", ReceiptText),
        leaf("legal-cancel", "Cancellation Policy", "/legal/cancellation-policy", Ban),
        leaf("legal-cookies", "Cookie Policy", "/legal/cookie-policy", Cookie),
        leaf("legal-disclaimer", "Disclaimer", "/legal/disclaimer", TriangleAlert),
        leaf("legal-listing", "Property Listing Guidelines", "/legal/listing-guidelines", ListChecks),
        leaf("legal-builder", "Builder & Developer Policy", "/legal/builder-policy", HardHat),
        leaf("legal-safety", "Safety & Security Guidelines", "/legal/safety-guidelines", ShieldCheck),
        leaf("legal-grievance", "Grievance Redressal Policy", "/legal/grievance-redressal", LifeBuoy),
        leaf("legal-faq", "FAQ", "/faq", HelpCircle),
        leaf("legal-about", "About Us", "/about-us", Info),
        leaf("legal-versions", "Policy Version History", "/legal/versions", History),
        leaf("legal-acceptance", "User Policy Acceptance", "/legal/acceptance", UserCheck),
        leaf("legal-settings", "Legal Settings", "/legal/settings", Cog),
      ] },
    ],
  },
];

export const parseHref = (href) => {
  const [path, query = ""] = href.split("?");
  return { path, params: Object.fromEntries(new URLSearchParams(query)) };
};

// query keys that select a view of a list page: a plain link (no query) is only "current" when none of them is in the URL
const VIEW_KEYS = ["scope", "user_type", "registration_method", "settings", "source", "role"];

export const isLeafActive = (href, location) => {
  const { path, params } = parseHref(href);
  if (location.pathname !== path) return false;
  const cur = new URLSearchParams(location.search);
  const keys = Object.keys(params);
  if (keys.length) return keys.every((k) => cur.get(k) === params[k]);
  return !VIEW_KEYS.some((k) => cur.has(k));
};

// everything the account may open (also what the menu search looks through). `open` comes from useNavAccess().
export const visibleMenu = (open) => {
  const shown = (leafItem) => { const { path } = parseHref(leafItem.href); return open(leafItem.need || requirementFor(path, leafItem.href.split("?")[1])); };
  return MENU.map((sec) => ({
    ...sec,
    items: sec.items
      .map((it) => (it.children ? { ...it, children: it.children.filter(shown) } : it))
      .filter((it) => (it.children ? it.children.length > 0 : shown(it))),
  })).filter((sec) => sec.items.length > 0);
};

export const flatLeaves = (sections) => {
  const out = [];
  sections.forEach((s) => s.items.forEach((it) => {
    if (it.children) it.children.forEach((c) => out.push({ ...c, parent: it.label }));
    else out.push({ ...it, parent: null });
  }));
  return out;
};
