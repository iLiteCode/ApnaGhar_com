/*
 * Data helpers shared by the property map marker and popup.
 * They read the same property object the listing cards use
 * (cust_api/filter_property, search_properties, get_featured_property, ...).
 */

export const DEFAULT_MAP_CENTER = [18.5204, 73.8567]; // Pune

export const hasValue = (v) =>
  v !== null && v !== undefined && String(v).trim() !== "";

/** Numbers and numeric strings ("18000", 18000.0) > 0, else null. */
export const positiveNumber = (v) => {
  if (!hasValue(v)) return null;
  const n = Number(String(v).replace(/,/g, ""));
  return Number.isFinite(n) && n > 0 ? n : null;
};

export const hasCoords = (property) =>
  hasValue(property?.latitude) &&
  hasValue(property?.longitude) &&
  Number.isFinite(Number(property.latitude)) &&
  Number.isFinite(Number(property.longitude));

export const isCommercial = (property) =>
  /commercial/i.test(property?.building_type || "");

export const isPG = (property) =>
  /pg|co-?\s?living/i.test(property?.property_category_type || "");

/** Rent, lease and PG listings carry their price in `rent`, like the cards. */
export const isRentLike = (property) =>
  /rent|lease|pg|co-?\s?living/i.test(property?.property_category_type || "");

/**
 * The price to show, formatted once by the page's own formatPrice
 * ("₹ 18 K"), and whether it is a periodic rent.
 */
export const getMapPrice = (property, formatPrice) => {
  const rent = positiveNumber(property?.rent);
  const sale = positiveNumber(property?.property_price);
  const rentLike = isRentLike(property);
  const value = rentLike ? rent ?? sale : sale ?? rent;
  if (value === null) return { text: "", isRent: false };
  const text = (formatPrice ? formatPrice(value) : `₹ ${value}`) || "";
  return { text, isRent: value === rent && (rentLike || sale === null) };
};

/** "₹ 18 K" -> "₹18K" for the marker pill. */
export const compactPrice = (text) => String(text || "").replace(/\s+/g, "");

export const rentPeriod = (property) => {
  const d = String(property?.rent_duration || "").trim();
  if (!d) return "/ month";
  return `/ ${d.replace(/^per\s+/i, "").toLowerCase()}`;
};

/** Deposit as the cards show it: "₹ 8,000". Only for rent-like listings. */
export const getDeposit = (property) => {
  if (!isRentLike(property)) return "";
  const v = positiveNumber(property?.custom_deposit_amount);
  return v === null ? "" : `₹ ${v.toLocaleString("en-IN")}`;
};

export const categoryLabel = (property) => {
  const c = String(property?.property_category_type || "").toLowerCase();
  const commercial = isCommercial(property);
  if (/pg|co-?\s?living/.test(c)) return "PG / Co-living";
  if (/rent|lease/.test(c)) return commercial ? "Commercial Lease" : "For Rent";
  if (/buy|sale/.test(c)) return commercial ? "Commercial Sale" : "For Sale";
  return "";
};

export const isFeatured = (property) =>
  String(property?.mark_as_featured || "").trim().toLowerCase() === "yes";

/** Same rule as the listing cards' "Verified" badge. */
export const isVerified = (property) => property?.admin_approval === "Approved";

export const getImages = (property) =>
  [
    property?.cover_image,
    ...(property?.property_images || []).map((i) => i?.image),
  ].filter(hasValue);

export const getLocation = (property) =>
  hasValue(property?.address)
    ? String(property.address).trim()
    : [property?.locality, property?.city_name].filter(hasValue).join(", ");

export const getName = (property) =>
  hasValue(property?.property_name)
    ? String(property.property_name).trim()
    : [property?.bhk_type, property?.property_type].filter(hasValue).join(" ");
