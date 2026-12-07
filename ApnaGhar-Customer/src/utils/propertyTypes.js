// Centralised property-type selection model used by BOTH the home search bar and the results pages.
// Keys (never labels) are what is stored, sent to the API and put in the URL, so translating a label cannot change a filter.
// The type key -> database-value mapping lives on the server (RealEstateApp_Api/property_type_filters.py).

export const TYPES = {
  flat: { label: "Apartment / Flat", bhk: true },
  house_villa: { label: "Independent House / Villa", bhk: true },
  builder_floor: { label: "Builder Floor", bhk: true },
  farm_house: { label: "Farm House", bhk: false },
  plot: { label: "Residential Plot", bhk: false },
  commercial_plot: { label: "Commercial Plot", bhk: false },
  industrial_land: { label: "Industrial Land", bhk: false },
  agricultural_land: { label: "Agricultural / Farm Land", bhk: false },
  office_space: { label: "Office Space", bhk: false },
  shop: { label: "Shop", bhk: false },
  showroom: { label: "Showroom", bhk: false },
  warehouse_godown: { label: "Warehouse", bhk: false },
  industrial: { label: "Industrial Property", bhk: false },
  hospitality: { label: "Hospitality", bhk: false },
  res_project: { label: "Residential Projects", bhk: false },
  com_project: { label: "Commercial Projects", bhk: false },
};

export const CATEGORIES = [
  { key: "residential", label: "Residential", types: ["flat", "house_villa", "builder_floor", "farm_house"] },
  { key: "land", label: "Plots / Land", types: ["plot", "commercial_plot", "industrial_land", "agricultural_land"] },
  { key: "commercial", label: "Commercial", types: ["office_space", "shop", "showroom", "warehouse_godown", "industrial", "hospitality"] },
  { key: "projects", label: "Project Type", types: ["res_project", "com_project"] },
];

export const BHK_OPTIONS = [
  { key: "1", label: "1 BHK" }, { key: "2", label: "2 BHK" }, { key: "3", label: "3 BHK" },
  { key: "4", label: "4 BHK" }, { key: "5", label: "5 BHK" }, { key: "5plus", label: "5+ BHK" },
];

// Category-specific choices beyond the property type. Values are what the API expects.
export const EXTRAS = {
  furnished: { title: "Furnishing", tabs: ["Rent"], options: [["Furnished", "Furnished"], ["Semi-Furnished", "Semi-Furnished"], ["Unfurnished", "Unfurnished"]] },
  gender: { title: "PG For", tabs: ["PG"], options: [["Boys", "Boys PG"], ["Girls", "Girls PG"]] },
  sharing: { title: "Sharing", tabs: ["PG"], options: [["1", "Single Sharing"], ["2", "Double Sharing"], ["3", "Triple Sharing"]] },
  status: { title: "Project Status", tabs: ["Projects"], options: [["under_construction", "Under Construction"], ["ready_to_move", "Ready to Move"], ["upcoming", "Upcoming Projects"]] },
};
export const EXTRA_KEYS = Object.keys(EXTRAS);
export const extraLabel = (key, value) => (EXTRAS[key].options.find((o) => o[0] === value) || [])[1] || value;

const DWELLINGS = ["flat", "house_villa", "builder_floor", "farm_house"];
export const TAB_TYPES = {
  Buy: DWELLINGS,
  Rent: DWELLINGS,
  PG: ["flat", "house_villa", "builder_floor"],
  Plot: ["plot", "commercial_plot", "industrial_land", "agricultural_land"],
  Commercial: ["office_space", "shop", "showroom", "warehouse_godown", "industrial", "hospitality"],
  Projects: ["res_project", "com_project"],
};
const BHK_TABS = ["Buy", "Rent"];

export const allowedTypes = (tab) => TAB_TYPES[tab] || TAB_TYPES.Buy;
export const tabAllowsBhk = (tab) => BHK_TABS.includes(tab);

export const EMPTY = { types: [], bhk: [], furnished: [], gender: [], sharing: [], status: [] };

export const hasBhkType = (types) => types.some((k) => TYPES[k] && TYPES[k].bhk);

const list = (v) => (Array.isArray(v) ? v : []);

// Remove whatever the tab cannot use; BHK needs a dwelling type; everything else that still applies is kept.
export const prune = (sel, tab) => {
  const ok = new Set(allowedTypes(tab));
  const types = list(sel?.types).filter((k) => ok.has(k));
  const out = { types, bhk: tabAllowsBhk(tab) && hasBhkType(types) ? list(sel?.bhk).filter((b) => BHK_OPTIONS.some((o) => o.key === b)) : [] };
  EXTRA_KEYS.forEach((k) => { out[k] = EXTRAS[k].tabs.includes(tab) ? list(sel?.[k]).filter((v) => EXTRAS[k].options.some((o) => o[0] === v)) : []; });
  return out;
};

export const selected = (sel) => [...list(sel?.types), ...list(sel?.bhk), ...EXTRA_KEYS.flatMap((k) => list(sel?.[k]))];
export const isEmpty = (sel) => selected(sel).length === 0;

// Payload for filter_property. "Any" on Plots / Land still restricts to land; elsewhere the tab's category / building type does that.
export const toTypeFilter = (sel, tab) => {
  if (tab === "Projects") return null;
  const clean = prune(sel, tab);
  if (!clean.types.length && tab === "Plot") return { types: ["land"], bhk: [] };
  if (!clean.types.length && !clean.bhk.length) return null;
  return { types: clean.types, bhk: clean.bhk };
};

export const sanitize = (raw, tab) => prune(raw || EMPTY, tab);

export const toggle = (values, key) => (values.includes(key) ? values.filter((k) => k !== key) : [...values, key]);

// Parts of the summary as data so the UI can render each translatable word as its own text node.
//  { kind: "any" } | { kind: "count", n } | { kind: "parts", labels }
export const summarize = (sel) => {
  const labels = [
    ...list(sel?.types).map((k) => TYPES[k].label),
    ...list(sel?.bhk).map((k) => BHK_OPTIONS.find((b) => b.key === k).label),
    ...EXTRA_KEYS.flatMap((k) => list(sel?.[k]).map((v) => extraLabel(k, v))),
  ];
  if (!labels.length) return { kind: "any" };
  return labels.length > 2 ? { kind: "count", n: labels.length } : { kind: "parts", labels };
};

export const describe = (sel) => {
  const s = summarize(sel);
  if (s.kind === "any") return "Any Property Type";
  return s.kind === "count" ? `${s.n} Filters Selected` : s.labels.join(", ");
};
