// Shared client-side stores for the Navbar features: Shortlist (backed by the existing favourites API),
// Compare and Recently Viewed (per-user localStorage), plus listing normalisation helpers.
// Every store is a tiny pub/sub module so Navbar, drawers and (optionally) any page share one state,
// with request de-duplication and caching — no component refetches account data on render.
import { useEffect, useState } from "react";
import axios from "axios";

const API = process.env.REACT_APP_API_URL;

export const getUserId = () => sessionStorage.getItem("accessToken") || "";
const userKey = () => getUserId() || "guest";

// ---------------------------------------------------------------- generic helpers
const makeStore = (initial) => {
  let state = initial;
  const subs = new Set();
  return {
    get: () => state,
    set: (patch) => {
      state = { ...state, ...patch };
      subs.forEach((f) => f(state));
    },
    sub: (f) => {
      subs.add(f);
      return () => subs.delete(f);
    },
  };
};

const useStore = (store) => {
  const [s, setS] = useState(store.get());
  useEffect(() => {
    setS(store.get());
    return store.sub(setS);
  }, [store]);
  return s;
};

const num = (v) => {
  const n = typeof v === "number" ? v : parseFloat(String(v || "").replace(/,/g, ""));
  return Number.isFinite(n) ? n : null;
};

export const formatINR = (v) => {
  const n = num(v);
  if (n === null || n <= 0) return "";
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(2).replace(/\.?0+$/, "")} Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(2).replace(/\.?0+$/, "")} Lac`;
  return `₹${n.toLocaleString("en-IN")}`;
};

const clean = (v) => {
  if (v === null || v === undefined) return "";
  const s = String(v).trim();
  return s === "null" || s === "undefined" ? "" : s;
};

const firstImage = (list, key = "image") => {
  const hit = (list || []).find((x) => x && x[key]);
  return hit ? hit[key] : "";
};

const location = (o) => [clean(o.address_area), clean(o.city_name)].filter(Boolean).join(", ") || clean(o.address);

// ---------------------------------------------------------------- normalisers
export const normalizeProperty = (p, extra = {}) => {
  const rent = (clean(p.property_category_type) || "").toLowerCase() === "rent" || p.price_type === "rent";
  const priceNum = rent ? num(p.rent) || num(p.display_price) : num(p.property_price) || num(p.display_price) || num(p.price);
  return {
    type: "property",
    id: String(p._id),
    name: clean(p.property_name) || clean(p.flat_name) || clean(p.project_name) || "Property",
    image: clean(p.cover_image) || firstImage(p.property_images) || extra.image || "",
    location: location(p),
    isRent: rent,
    priceNum,
    price: priceNum ? `${formatINR(priceNum)}${rent ? "/mo" : ""}` : "",
    config: clean(p.bhk_type) || clean(p.display_configuration) || "",
    link: `/propertydetails/${p._id}`,
    raw: p,
  };
};

export const normalizeProject = (p, props = []) => {
  const pp = props && props.length ? props : p.project_properties || [];
  const prices = pp.map((x) => num(x.price)).filter((x) => x && x > 0);
  const avg = num(p.average_project_price);
  let price = "";
  if (prices.length) {
    const lo = Math.min(...prices);
    const hi = Math.max(...prices);
    price = lo === hi ? formatINR(lo) : `${formatINR(lo)} - ${formatINR(hi)}`;
  } else if (avg) price = formatINR(avg);
  return {
    type: "project",
    id: String(p._id),
    name: clean(p.project_name) || "Project",
    image: clean(p.cover_image) || firstImage(p.project_images) || "",
    location: location(p),
    isRent: false,
    priceNum: prices.length ? Math.min(...prices) : avg,
    price,
    config: clean(p.congfigurations) || clean(p.display_configuration) || "",
    link: `/projectdetail/${p._id}`,
    raw: p,
  };
};

// ================================================================= SHORTLIST
const shortlist = makeStore({ uid: "", properties: [], projects: [], loading: false, loaded: false, error: false });
let shortlistInflight = null;

const fetchFavs = async (uid) => {
  const post = (path) =>
    axios
      .post(`${API}/cust_api/${path}`, { user_id: uid, page: 1, page_size: 100 })
      .then((r) => r.data?.data || [])
      .catch((e) => {
        if (e?.response?.status === 404) return []; // API answers 404 when the user has no favourites
        throw e;
      });
  const [props, projs] = await Promise.all([post("get_favorite_properties"), post("get_favorite_projects")]);
  return {
    properties: props.map((p) => ({ ...normalizeProperty(p), favId: p.favorite_id })),
    projects: projs.map((p) => ({ ...normalizeProject(p, p.project_properties), favId: p.favorite_id })),
  };
};

export const refreshShortlist = (force = false) => {
  const uid = getUserId();
  if (!uid) {
    if (shortlist.get().uid) shortlist.set({ uid: "", properties: [], projects: [], loaded: false, error: false });
    return Promise.resolve();
  }
  if (shortlistInflight) return shortlistInflight; // request de-duplication
  if (!force && shortlist.get().loaded && shortlist.get().uid === uid) return Promise.resolve();
  shortlist.set({ loading: true, error: false, uid });
  shortlistInflight = fetchFavs(uid)
    .then((d) => shortlist.set({ ...d, loading: false, loaded: true, error: false, uid }))
    .catch(() => shortlist.set({ loading: false, error: true }))
    .finally(() => {
      shortlistInflight = null;
    });
  return shortlistInflight;
};

export const removeShortlisted = async (item) => {
  if (!item.favId) return false;
  const isProj = item.type === "project";
  try {
    await axios.delete(`${API}/cust_api/${isProj ? "remove_favorite_project" : "remove_from_favorite"}`, {
      data: { favorite_id: item.favId },
    });
    // optimistic local update; the axios interceptor below also triggers a background refresh
    const s = shortlist.get();
    shortlist.set(
      isProj ? { projects: s.projects.filter((x) => x.id !== item.id) } : { properties: s.properties.filter((x) => x.id !== item.id) },
    );
    return true;
  } catch (e) {
    return false;
  }
};

export const useShortlist = () => useStore(shortlist);

// Keep the Navbar shortlist in sync with the existing Heart buttons (they all call these four endpoints through the
// default axios instance) without touching those pages: a successful call schedules one debounced refresh.
let favTimer = null;
const FAV_URL = /\/cust_api\/(add_to_favorite|remove_from_favorite|add_favorite_project|remove_favorite_project)/;
if (!window.__apnagharFavInterceptor) {
  window.__apnagharFavInterceptor = true;
  axios.interceptors.response.use((res) => {
    if (res?.config?.url && FAV_URL.test(res.config.url)) {
      clearTimeout(favTimer);
      favTimer = setTimeout(() => refreshShortlist(true), 250);
    }
    return res;
  });
}

// ================================================================= COMPARE
export const COMPARE_MAX = 4;
const cmpKey = () => `apnaghar_compare_${userKey()}`;
const readCmp = () => {
  try {
    const v = JSON.parse(localStorage.getItem(cmpKey()) || "[]");
    return Array.isArray(v) ? v.filter((x) => x && x.id && (x.type === "property" || x.type === "project")) : [];
  } catch (e) {
    return [];
  }
};
const compare = makeStore({ uid: userKey(), items: readCmp() });

export const syncCompareUser = () => {
  if (compare.get().uid !== userKey()) compare.set({ uid: userKey(), items: readCmp() });
};

const writeCmp = (items) => {
  try { localStorage.setItem(cmpKey(), JSON.stringify(items)); } catch (e) { /* ignore */ }
  compare.set({ items });
};

// returns "" on success or an i18n key describing why the add was refused
export const addToCompare = (type, id) => {
  syncCompareUser();
  const items = compare.get().items;
  if (items.some((x) => x.type === type && x.id === id)) return "compareDuplicate";
  if (items.length && items[0].type !== type) return "compareSameType";
  if (items.length >= COMPARE_MAX) return "compareMax";
  writeCmp([...items, { type, id }]);
  return "";
};
export const removeFromCompare = (type, id) => writeCmp(compare.get().items.filter((x) => !(x.type === type && x.id === id)));
export const clearCompare = () => writeCmp([]);
export const useCompare = () => useStore(compare);

// ================================================================= RECENTLY VIEWED
const RECENT_MAX = 20;
const recKey = () => `apnaghar_recent_${userKey()}`;
const readRec = () => {
  try {
    const v = JSON.parse(localStorage.getItem(recKey()) || "[]");
    return Array.isArray(v) ? v : [];
  } catch (e) {
    return [];
  }
};
const recent = makeStore({ uid: userKey(), items: readRec() });

export const syncRecentUser = () => {
  if (recent.get().uid !== userKey()) recent.set({ uid: userKey(), items: readRec() });
};

export const recordView = (type, id) => {
  syncRecentUser();
  const items = [{ type, id, t: Date.now() }, ...recent.get().items.filter((x) => !(x.type === type && x.id === id))].slice(0, RECENT_MAX);
  try { localStorage.setItem(recKey(), JSON.stringify(items)); } catch (e) { /* ignore */ }
  recent.set({ items });
};
export const clearRecent = () => {
  try { localStorage.removeItem(recKey()); } catch (e) { /* ignore */ }
  recent.set({ items: [] });
};
export const useRecent = () => useStore(recent);

// ================================================================= LISTING DETAILS (cached, de-duplicated)
const detailCache = new Map();

export const fetchListing = (type, id) => {
  const key = `${type}:${id}`;
  if (detailCache.has(key)) return detailCache.get(key);
  const uid = getUserId();
  const p =
    type === "project"
      ? axios.post(`${API}/cust_api/get_project_details`, { project_id: id, user_id: uid }).then((r) => {
          const d = r.data?.data;
          if (!d?.project_details) throw new Error("not found");
          const n = normalizeProject({ ...d.project_details, project_images: d.project_images }, d.project_properties);
          n.amenities = d.amenities || [];
          n.units = d.project_properties || [];
          return n;
        })
      : axios.post(`${API}/cust_api/get_property_details`, { property_id: id, user_id: uid }).then((r) => {
          const d = r.data?.data;
          if (!d?.property_details) throw new Error("not found");
          const n = normalizeProperty({ ...d.property_details, property_images: d.property_images });
          n.amenities = d.amenities || [];
          return n;
        });
  detailCache.set(key, p);
  p.catch(() => detailCache.delete(key)); // allow retry after a failure
  return p;
};

let amenityCatalogP = null;
export const fetchAmenityCatalog = () => {
  if (!amenityCatalogP) {
    amenityCatalogP = axios
      .post(`${API}/cust_api/amenity_catalog`, {})
      .then((r) => r.data?.data || [])
      .catch(() => {
        amenityCatalogP = null;
        return [];
      });
  }
  return amenityCatalogP;
};

const listCache = {};
export const fetchListingIndex = (type) => {
  if (!listCache[type]) {
    const path = type === "project" ? "get_project_list" : "get_property_list";
    listCache[type] = axios
      .post(`${API}/cust_api/${path}`, { page: 1, page_size: 100 })
      .then((r) => (r.data?.data || []).map((x) => (type === "project" ? normalizeProject(x) : normalizeProperty(x))))
      .catch((e) => {
        delete listCache[type];
        throw e;
      });
  }
  return listCache[type];
};

// Nearby places via the EXISTING nearby APIs (read-only use).
export const fetchNearby = (type, id, category) =>
  axios
    .post(`${API}/cust_api/${type === "project" ? "get_project_nearby_places" : "get_nearby_places"}`, {
      [type === "project" ? "project_id" : "property_id"]: id,
      category,
      radius_km: 5,
    })
    .then((r) => ({ total: r.data?.total_results ?? (r.data?.results || []).length, nearest: (r.data?.results || [])[0] || null }))
    .catch(() => null);
