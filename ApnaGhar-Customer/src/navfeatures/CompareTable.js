// Lazy-loaded comparison table. Uses only real listing data; missing values show "Not Available".
// Amenities use the existing amenity catalog (grouped by its categories); nearby data uses the existing nearby APIs
// and is loaded on demand only.
import React, { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { FiHome, FiX, FiRefreshCw, FiAlertCircle } from "react-icons/fi";
import { useI18n } from "./i18n";
import { fetchListing, fetchAmenityCatalog, fetchNearby, formatINR } from "./stores";

const NEARBY = [
  ["metro", "nMetro"], ["bus_stop", "nBus"], ["school", "nSchool"], ["hospital", "nHospital"],
  ["it_park", "nIt"], ["mall", "nMall"], ["railway_station", "nConn"],
];

const s = (v) => {
  if (v === null || v === undefined) return "";
  const x = String(v).trim();
  return x === "" || x === "null" || x === "undefined" || x === "0" ? "" : x;
};
const n = (v) => {
  const x = parseFloat(String(v ?? "").replace(/,/g, ""));
  return Number.isFinite(x) && x > 0 ? x : null;
};
const uniq = (arr) => [...new Set(arr.filter(Boolean))];
const area = (v, unit) => (n(v) ? `${n(v)} ${s(unit) || "sq.ft"}` : "");
const isSqft = (u) => !s(u) || /sq\.?\s*ft|sqft|square feet/i.test(s(u));
const range = (nums, suffix) => {
  const a = nums.filter(Boolean);
  if (!a.length) return "";
  const lo = Math.min(...a);
  const hi = Math.max(...a);
  return lo === hi ? `${lo} ${suffix}` : `${lo} - ${hi} ${suffix}`;
};
const bhkNum = (b) => {
  const m = s(b).match(/(\d+(\.\d+)?)/);
  return m ? m[1] : "";
};

const categoryGroup = (cat) => {
  switch (cat) {
    case "basic": return "gBasic";
    case "security": return "gSecurity";
    case "sports": return "gSports";
    case "lifestyle": return "gLifestyle";
    default: return "gOther";
  }
};

// derive plain-text field values for one listing
const fieldsOf = (it, t) => {
  const r = it.raw || {};
  if (it.type === "project") {
    const units = it.units || [];
    const lowest = units.filter((u) => n(u.price)).sort((a, b) => n(a.price) - n(b.price))[0];
    const ppsf = lowest && n(lowest.area) && isSqft(lowest.area_in) ? Math.round(n(lowest.price) / n(lowest.area)) : null;
    return {
      price: it.price,
      ppsf: ppsf ? `₹${ppsf.toLocaleString("en-IN")} / sq.ft` : "",
      ptype: uniq([s(r.building_type), ...units.map((u) => s(u.project_type))]).join(", "),
      config: s(it.config) || uniq(units.map((u) => s(u.bhk_type))).join(", "),
      carpet: range(units.map((u) => n(u.carpet_area)), "sq.ft"),
      builtup: range(units.map((u) => n(u.area)), s(units[0]?.area_in) || "sq.ft"),
      beds: uniq(units.map((u) => bhkNum(u.bhk_type))).join(", "),
      baths: uniq(units.map((u) => s(u.bathroom))).join(", ") || s(r.bathroom),
      furnishing: uniq(units.map((u) => s(u.furnished_type))).join(", "),
      parking: s(r.parking_availability) ? `${r.parking_availability}${s(r.covered_parking) ? ` (Covered: ${r.covered_parking})` : ""}` : "",
      lift: s(r.lift_availability),
      status: s(r.possession_status) || s(r.construction_status) || s(r.available_status),
      location: it.location,
    };
  }
  const sale = !it.isRent;
  const ppsf = sale && n(it.priceNum) && n(r.area) && isSqft(r.area_in) ? Math.round(it.priceNum / n(r.area)) : null;
  return {
    price: it.price ? (it.isRent ? `${formatINR(it.priceNum)} ${t("monthly")}` : it.price) : "",
    ppsf: ppsf ? `₹${ppsf.toLocaleString("en-IN")} / sq.ft` : "",
    ptype: s(r.property_type) || s(r.building_type),
    config: s(it.config),
    carpet: area(r.carpet_area, r.carpet_area_unit),
    builtup: area(r.area, r.area_in),
    beds: bhkNum(r.bhk_type),
    baths: s(r.bathroom) || s(r.number_of_minimum_bathrooms),
    furnishing: s(r.furnished_type),
    parking: s(r.parking_availability)
      ? `${r.parking_availability}${s(r.covered_parking) ? ` (Covered: ${r.covered_parking})` : ""}`
      : s(r.parking_types),
    lift: s(r.lift_availability),
    status: s(r.possession_status) || s(r.construction_status) || s(r.available_status),
    location: it.location,
  };
};

const CompareTable = ({ items, onRemove, onClose }) => {
  const { t } = useI18n();
  const [data, setData] = useState({});
  const [failed, setFailed] = useState({});
  const [catalog, setCatalog] = useState([]);
  const [nearby, setNearby] = useState({}); // key -> { category -> result|null }
  const [nearbyState, setNearbyState] = useState("idle"); // idle | loading | done
  const [hl, setHl] = useState(false);

  const load = () => {
    items.forEach((x) => {
      const k = `${x.type}:${x.id}`;
      setFailed((p) => ({ ...p, [k]: false }));
      fetchListing(x.type, x.id).then((d) => setData((p) => ({ ...p, [k]: d }))).catch(() => setFailed((p) => ({ ...p, [k]: true })));
    });
  };
  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [items.map((x) => x.id).join(",")]);
  useEffect(() => { fetchAmenityCatalog().then(setCatalog); }, []);

  const cols = items.map((x) => ({ ref: x, key: `${x.type}:${x.id}`, it: data[`${x.type}:${x.id}`], bad: failed[`${x.type}:${x.id}`] }));
  const ready = cols.filter((c) => c.it);
  const mixedPrice = ready.some((c) => c.it.isRent) && ready.some((c) => !c.it.isRent);

  const amenityGroups = useMemo(() => {
    const byId = {};
    const byName = {};
    catalog.forEach((a) => { byId[a._id] = a; byName[String(a.amenity_name).toLowerCase()] = a; });
    const out = {};
    cols.forEach((c) => {
      const g = {};
      (c.it?.amenities || []).forEach((a) => {
        const hit = byId[a._id] || byName[String(a.name || a.amenity_name || "").toLowerCase()];
        const grp = categoryGroup(hit?.category);
        (g[grp] = g[grp] || []).push(a.name || a.amenity_name);
      });
      out[c.key] = g;
    });
    return out;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalog, data, items]);

  const loadNearby = async () => {
    setNearbyState("loading");
    const queue = [];
    ready.forEach((c) => NEARBY.forEach(([cat]) => queue.push([c, cat])));
    let i = 0;
    const worker = async () => {
      while (i < queue.length) {
        const [c, cat] = queue[i++];
        const res = await fetchNearby(c.ref.type, c.ref.id, cat);
        setNearby((p) => ({ ...p, [c.key]: { ...(p[c.key] || {}), [cat]: res || { error: true } } }));
      }
    };
    await Promise.all([worker(), worker(), worker()]); // small concurrency so the API is not flooded
    setNearbyState("done");
  };

  const na = <span className="ng-na">{t("notAvailable")}</span>;
  const F = cols.map((c) => (c.it ? fieldsOf(c.it, t) : null));

  const differs = (vals) => {
    const v = vals.map((x) => (Array.isArray(x) ? [...x].sort().join("|") : x || ""));
    return new Set(v).size > 1;
  };

  const textRow = (label, field, opts = {}) => {
    const vals = F.map((f) => (f ? f[field] : ""));
    const diff = !opts.noDiff && ready.length > 1 && differs(vals);
    return (
      <tr key={field} className={hl && diff ? "is-diff" : ""}>
        <th scope="row">{label}</th>
        {vals.map((v, i) => <td key={cols[i].key}>{cols[i].it ? v || na : "…"}</td>)}
      </tr>
    );
  };

  const groupRows = ["gBasic", "gSecurity", "gSports", "gLifestyle", "gOther"].map((g) => {
    const lists = cols.map((c) => (amenityGroups[c.key] || {})[g] || []);
    const diff = ready.length > 1 && differs(lists);
    const inAll = (name) => lists.every((l) => l.includes(name));
    return (
      <tr key={g} className={hl && diff ? "is-diff" : ""}>
        <th scope="row">{t(g)}</th>
        {lists.map((l, i) => (
          <td key={cols[i].key}>
            {!cols[i].it ? "…" : l.length ? (
              <div className="ng-tags">
                {l.map((name) => <span key={name} className={`ng-tag ${hl && !inAll(name) ? "is-unique" : ""}`}>{name}</span>)}
              </div>
            ) : na}
          </td>
        ))}
      </tr>
    );
  });

  const nearbyText = (c, cat) => {
    const r = nearby[c.key]?.[cat];
    if (!r) return nearbyState === "loading" ? "…" : na;
    if (r.error) return na;
    if (!r.total) return `0`;
    const near = r.nearest;
    return (
      <>
        <strong>{r.total}</strong>
        {near ? <small> · {t("nearestAway")}: {near.name || "—"}{near.distance_km != null ? ` (${near.distance_km} km)` : ""}</small> : null}
      </>
    );
  };

  const nearbyRows = NEARBY.map(([cat, label]) => {
    const vals = cols.map((c) => { const r = nearby[c.key]?.[cat]; return r && !r.error ? String(r.total) : ""; });
    const diff = nearbyState === "done" && differs(vals);
    return (
      <tr key={cat} className={hl && diff ? "is-diff" : ""}>
        <th scope="row">{t(label)}</th>
        {cols.map((c) => <td key={c.key}>{c.it ? nearbyText(c, cat) : "…"}</td>)}
      </tr>
    );
  });

  return (
    <div className="ng-cmp">
      <div className="ng-cmp-bar">
        <label className="ng-switch">
          <input type="checkbox" checked={hl} onChange={(e) => setHl(e.target.checked)} />
          <span>{t("highlightDifferences")}</span>
        </label>
        <button type="button" className="ng-btn ng-btn-ghost ng-btn-sm" onClick={loadNearby} disabled={nearbyState === "loading" || !ready.length}>
          {nearbyState === "loading" ? <span className="ng-spin ng-spin-sm" /> : <FiRefreshCw />} {t("loadNearby")}
        </button>
      </div>
      {mixedPrice && <p className="ng-hint ng-warn"><FiAlertCircle /> {t("rentNote")}</p>}
      <div className="ng-table-wrap">
        <table className="ng-table">
          <thead>
            <tr>
              <th scope="col" className="ng-corner">{t("sections")}</th>
              {cols.map((c) => (
                <th scope="col" key={c.key}>
                  <div className="ng-col-head">
                    <button type="button" className="ng-col-x" aria-label={t("removeFromCompare")} title={t("removeFromCompare")} onClick={() => onRemove(c.ref.type, c.ref.id)}><FiX /></button>
                    {c.bad ? (
                      <div className="ng-na">{t("loadError")} <button type="button" className="ng-link" onClick={load}>{t("retry")}</button></div>
                    ) : c.it ? (
                      <>
                        <div className="ng-cmp-img">{c.it.image ? <img src={c.it.image} alt={c.it.name} loading="lazy" /> : <FiHome />}</div>
                        <p className="ng-cmp-name" title={c.it.name}>{c.it.name}</p>
                        <Link to={c.it.link} className="ng-btn ng-btn-primary ng-btn-sm" onClick={onClose}>{t("viewDetails")}</Link>
                      </>
                    ) : <span className="ng-spin" />}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {textRow(t("fPrice"), "price", { noDiff: mixedPrice })}
            {textRow(t("fPricePerSqft"), "ppsf", { noDiff: mixedPrice })}
            {textRow(t("fType"), "ptype")}
            {textRow(t("fConfig"), "config")}
            {textRow(t("fCarpet"), "carpet")}
            {textRow(t("fBuiltup"), "builtup")}
            {textRow(t("fBeds"), "beds")}
            {textRow(t("fBaths"), "baths")}
            {textRow(t("fFurnishing"), "furnishing")}
            {textRow(t("fParking"), "parking")}
            {textRow(t("fLift"), "lift")}
            {textRow(t("fStatus"), "status")}
            {textRow(t("fLocation"), "location")}
            {groupRows}
            {nearbyRows}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default CompareTable;
