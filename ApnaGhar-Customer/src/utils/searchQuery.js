// One definition of a homepage search: its categories, budgets, shareable URL and the API fields it turns into.
import { EMPTY, EXTRA_KEYS, prune, toTypeFilter } from "./propertyTypes";

// shown on a result card whose photo is missing or cannot be loaded
export const NO_IMAGE = "data:image/svg+xml;utf8," + encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="400" height="225"><rect width="400" height="225" fill="#f1f5f9"/><text x="200" y="119" text-anchor="middle" font-family="sans-serif" font-size="18" fill="#64748b">No image</text></svg>');
export const showNoImage = (e) => { if (e.target.src !== NO_IMAGE) e.target.src = NO_IMAGE; };

export const SEARCH_TABS = ["Buy", "Rent", "PG", "Plot", "Commercial", "Projects"];

const L = 100000;
const CR = 10000000;
const range = (label, min, max) => ({ label, min: min ? String(min) : "", max: max ? String(max) : "" });
const SALE = [range("Under ₹25 Lakh", 0, 25 * L), range("₹25 Lakh - ₹50 Lakh", 25 * L, 50 * L), range("₹50 Lakh - ₹1 Crore", 50 * L, CR), range("₹1 Crore - ₹2 Crore", CR, 2 * CR), range("Above ₹2 Crore", 2 * CR, 0)];
const BUDGETS = {
  Buy: { title: "Purchase price", ranges: SALE },
  Rent: { title: "Monthly rent", ranges: [range("Under ₹10,000 / month", 0, 10000), range("₹10,000 - ₹20,000 / month", 10000, 20000), range("₹20,000 - ₹35,000 / month", 20000, 35000), range("₹35,000 - ₹60,000 / month", 35000, 60000), range("Above ₹60,000 / month", 60000, 0)] },
  PG: { title: "Monthly charges", ranges: [range("Under ₹5,000 / month", 0, 5000), range("₹5,000 - ₹8,000 / month", 5000, 8000), range("₹8,000 - ₹12,000 / month", 8000, 12000), range("₹12,000 - ₹20,000 / month", 12000, 20000), range("Above ₹20,000 / month", 20000, 0)] },
  Plot: { title: "Total land price", ranges: [range("Under ₹10 Lakh", 0, 10 * L), range("₹10 Lakh - ₹25 Lakh", 10 * L, 25 * L), range("₹25 Lakh - ₹50 Lakh", 25 * L, 50 * L), range("₹50 Lakh - ₹1 Crore", 50 * L, CR), range("Above ₹1 Crore", CR, 0)] },
  Commercial: { title: "Purchase price", ranges: [range("Under ₹50 Lakh", 0, 50 * L), range("₹50 Lakh - ₹1 Crore", 50 * L, CR), range("₹1 Crore - ₹3 Crore", CR, 3 * CR), range("₹3 Crore - ₹5 Crore", 3 * CR, 5 * CR), range("Above ₹5 Crore", 5 * CR, 0)] },
  Projects: { title: "Project price", ranges: SALE },
};
export const budgetsFor = (tab) => BUDGETS[tab] || BUDGETS.Buy;
// changes whenever the meaning of a budget changes, so an old amount is never carried across
export const priceModel = (tab) => budgetsFor(tab).title + (["Plot", "Commercial"].includes(tab) ? tab : "");

export const budgetError = (min, max) => {
  if ([min, max].some((v) => v !== "" && !/^\d{1,12}$/.test(v))) return "Enter the budget as a whole number of rupees.";
  if (min !== "" && max !== "" && Number(min) > Number(max)) return "The minimum budget cannot be more than the maximum budget.";
  return "";
};

export const budgetLabel = (tab, min, max) => {
  if (!min && !max) return "";
  const known = budgetsFor(tab).ranges.find((r) => r.min === min && r.max === max);
  if (known) return known.label;
  const money = (v) => `₹${Number(v).toLocaleString("en-IN")}`;
  return min && max ? `${money(min)} - ${money(max)}` : min ? `${money(min)} +` : `≤ ${money(max)}`;
};

const isRecordId = (v) => /^[a-f0-9]{24}$/i.test(String(v || ""));

export const toQuery = (c) => {
  const q = new URLSearchParams();
  q.set("tab", c.tab);
  if (c.city) q.set("city", c.city);
  if (c.q && c.q.trim()) q.set("q", c.q.trim());
  if (isRecordId(c.id)) q.set("id", c.id);        // one listing, picked from the suggestions
  const sel = prune(c.sel || EMPTY, c.tab);
  ["types", "bhk", ...EXTRA_KEYS].forEach((k) => { if (sel[k].length) q.set(k, sel[k].join(",")); });
  if (c.min) q.set("min", c.min);
  if (c.max) q.set("max", c.max);
  return `?${q.toString()}`;
};

// -> criteria, or null when the URL is not a homepage search. Anything unknown or invalid is dropped.
export const fromQuery = (search) => {
  const q = new URLSearchParams(search || "");
  const tab = q.get("tab");
  if (!SEARCH_TABS.includes(tab)) return null;
  const raw = {};
  ["types", "bhk", ...EXTRA_KEYS].forEach((k) => { raw[k] = (q.get(k) || "").split(",").filter(Boolean); });
  let min = q.get("min") || "";
  let max = q.get("max") || "";
  if (budgetError(min, max)) { min = ""; max = ""; }
  const id = isRecordId(q.get("id")) ? q.get("id") : "";
  return { tab, city: (q.get("city") || "").slice(0, 80), q: (q.get("q") || "").slice(0, 120), sel: prune(raw, tab), min, max, id };
};

export const resultsPath = (c) => `${c.tab === "Projects" ? "/projectlist" : "/searchdashboard"}${toQuery(c)}`;

// The shape the property results page starts from.
export const resultsState = (c) => ({
  hero: true, searchCity: c.city, searchQuery: c.q, entityId: c.id || "", type: "", listingType: c.tab,
  typeSel: c.sel, typeFilter: toTypeFilter(c.sel, c.tab), min_price: c.min, max_price: c.max,
  resultsCategory: { Buy: "Buy", Rent: "Rent", PG: "PG/Co-living", Commercial: "" }[c.tab] || "",     // Commercial: sale and rental together
  resultsBuilding: { Buy: "Residential", Rent: "Residential", PG: "Residential", Commercial: "Commercial" }[c.tab] || "",
});

// "PG For" choices -> every "Available For" value of the posting form that means the same audience
const PG_AUDIENCE = { Boys: "Boys,Single Men", Girls: "Girls,Single women" };

// Category-specific fields of filter_property. Choices made later in the results page's own filter bar take priority.
export const appendSearchExtras = (form, sel, tab, category) => {
  const clean = prune(sel || EMPTY, tab);
  if (clean.furnished.length && !form.has("furnished_type")) form.append("furnished_type", clean.furnished.join(","));
  if (clean.gender.length && !form.has("available_for")) form.append("available_for", clean.gender.map((g) => PG_AUDIENCE[g] || g).join(","));
  if (clean.sharing.length) form.append("occupancy", clean.sharing.join(","));
  // older records use the "Commercial Buy" / "Commercial Lease" category names
  if (tab === "Plot" && !category) form.set("property_category_type", "Buy,Commercial Buy");
  if (tab === "Commercial" && category === "Commercial Buy") form.set("property_category_type", "Buy,Commercial Buy");
  if (tab === "Commercial" && category === "Commercial Lease") form.set("property_category_type", "Rent,Commercial Lease");
};

export const projectParams = (c) => {
  const out = {};
  if (c.id) out.project_id = c.id;
  if (c.city) out.city_name = c.city;
  if (c.q.trim()) out.search_keyword = c.q.trim();
  if (c.sel.types.length === 1) out.building_type = c.sel.types[0] === "com_project" ? "Commercial" : "Residential";
  if (c.sel.status.length) out.project_status = c.sel.status.join(",");
  if (c.min) out.min_price = c.min;
  if (c.max) out.max_price = c.max;
  return out;
};
