import React from "react";
import { makeApi, Pill } from "../shared/adminKit";

export const api = makeApi("admin_enquiries");

export const STATUS = { new: ["purple", "New", "#8B2CF5"], pending: ["orange", "Pending", "#F97316"], contacted: ["blue", "Contacted", "#2563EB"], follow_up: ["cyan", "Follow-up", "#0891B2"], converted: ["green", "Converted", "#16A34A"], closed: ["slate", "Closed", "#64748B"] };
export const PRIORITY = { high: ["red", "High"], medium: ["amber", "Medium"], low: ["slate", "Low"] };
export const CATEGORY = { buy: "Buy", rent: "Rent", pg: "PG", commercial: "Commercial", land: "Land" };
export const KIND = { property: "Property", project: "Project" };

export const StatusPill = ({ v }) => <Pill tone={STATUS[v]?.[0]}><span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-current" />{STATUS[v]?.[1] || v}</Pill>;
export const PriorityPill = ({ v }) => <Pill tone={PRIORITY[v]?.[0]}>{PRIORITY[v]?.[1] || v}</Pill>;

export const NA = ({ children = "Not provided" }) => <span className="italic text-slate-400">{children}</span>;
export const price = (n) => (n ? `₹${Number(n).toLocaleString("en-IN")}` : "");
export const listingPath = (r) => `/${r.kind === "property" ? "property" : "project"}-details/${r.listing_id}`;

export const telHref = (mobile) => `tel:${mobile.replace(/[^\d+]/g, "")}`;
export const waHref = (mobile) => {
  const digits = mobile.replace(/\D/g, "").replace(/^0+/, "");
  return `https://wa.me/${digits.length === 10 ? `91${digits}` : digits}`;
};
export const mailHref = (r) => `mailto:${r.email}?subject=${encodeURIComponent(`Your enquiry${r.listing_title ? ` about ${r.listing_title}` : ""} (${r.ref})`)}`;
export const openWhatsApp = (mobile) => window.open(waHref(mobile), "_blank", "noopener,noreferrer");

// value for <input type="datetime-local">, in India time (what the server expects)
export const istInput = (date) => new Date(new Date(date).getTime() + 330 * 60000).toISOString().slice(0, 16);
