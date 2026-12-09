/* Nearby Connectivity, shared by the Property Details page (Detail.js) and the Project Details page (ProjectDetail.js).
   Places come from the backend (get_nearby_places / get_project_nearby_places), which searches around the coordinates
   stored on the record. No provider key is used for the search in the browser.
   - Only the selected list is requested. Lists the server already has cached are shown too, without any provider call.
   - Map: Google Maps; if Google rejects the browser key, an OpenStreetMap map with the same markers (Google results
     are only ever shown on a Google map). */
import React, { useState, useRef, useEffect, useCallback, useMemo } from "react";
import axios from "axios";
import * as GoogleMapsApi from "@react-google-maps/api";
import L from "leaflet";
import { MapContainer, Marker, Polyline, Popup, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import {
  MapPin, Star, Phone, Train, Bus, Airplane, GraduationCap, Student, Books, Hospital, Stethoscope, Pill, Siren,
  Desktop, BuildingOffice, Briefcase, Buildings, ShoppingBag, Storefront, Basket, ForkKnife, FilmSlate,
  GameController, Bank, Money, GasPump, Tree, Plant, Church, NavigationArrow, ArrowClockwise, WarningCircle,
  MapPinLine, PersonSimpleWalk, ArrowSquareOut, ShoppingCart, Bed, Barbell, PoliceCar, FireTruck, Envelope,
} from "@phosphor-icons/react";

const nearbyToCoords = (lat, lon) => {
  const a = parseFloat(lat);
  const b = parseFloat(lon);
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null;
  if (a < -90 || a > 90 || b < -180 || b > 180 || (a === 0 && b === 0)) return null;
  return [a, b];
};

const nearbyHaversine = (lat1, lon1, lat2, lon2) => {
  const R = 6371008.8;
  const toRad = (d) => (d * Math.PI) / 180;
  const h =
    Math.sin(toRad(lat2 - lat1) / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(toRad(lon2 - lon1) / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
};

const nearbyFormatDistance = (m) => {
  if (m >= 10000) return `${Math.round(m / 1000)} km`;
  const rounded = Math.max(10, Math.round(m / 10) * 10);
  return rounded < 1000 ? `${rounded} m` : `${(m / 1000).toFixed(1)} km`;
};

const nearbyKmText = (m) => {
  const n = Number(m);
  if (!Number.isFinite(n) || n <= 0) return "";
  return n >= 1000 ? `${Number.isInteger(n / 1000) ? n / 1000 : (n / 1000).toFixed(1)} km` : `${n} m`;
};


const nearbyIsDev = process.env.NODE_ENV !== "production";

const NEARBY_GOOGLE_MAPS_API_KEY =
  process.env.REACT_APP_GOOGLE_MAPS_API_KEY || "";
const NEARBY_GOOGLE_MAPS_LIBRARIES = ["places"]; // must match the other pages
const NearbyGMarker = GoogleMapsApi["MarkerF"] || GoogleMapsApi["Marker"];
const NearbyGInfoWindow = GoogleMapsApi["InfoWindowF"] || GoogleMapsApi["InfoWindow"];

const NEARBY_MAP_STYLE = { width: "100%", height: "100%" };
const NEARBY_MAP_OPTIONS = {
  streetViewControl: false,
  mapTypeControl: false,
  fullscreenControl: true,
  clickableIcons: false,
  gestureHandling: "cooperative",
  styles: [{ featureType: "poi.business", stylers: [{ visibility: "off" }] }],
};


// Google calls window.gm_authFailure when the key is rejected (billing,
// referrer or API not enabled). Remember it so the page can switch to the
// embedded map instead of Google's "Oops! Something went wrong" box.
if (typeof window !== "undefined" && !window.__nearbyAuthHooked) {
  window.__nearbyAuthHooked = true;
  const previous = window.gm_authFailure;
  window.gm_authFailure = () => {
    window.__nearbyGmAuthFailed = true;
    try {
      window.dispatchEvent(new Event("nearby-gm-auth-failure"));
    } catch (e) {
      /* ignore */
    }
    if (typeof previous === "function") previous();
  };
}
const nearbyGoogleAuthFailed = () => typeof window !== "undefined" && !!window.__nearbyGmAuthFailed;


const nearbySvgUrl = (svg) => `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;

// Red map pin with a house: the property.
const NEARBY_HOME_PIN = nearbySvgUrl(
  '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="50" viewBox="0 0 40 50">' +
  '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#D61F45"/><stop offset="1" stop-color="#B91C3C"/></linearGradient></defs>' +
  '<path d="M20 48C20 48 4 30.5 4 19a16 16 0 0 1 32 0c0 11.5-16 29-16 29z" fill="url(#g)" stroke="#fff" stroke-width="3"/>' +
  '<path d="M20 10.5 11.5 18h2.5v8.5h4.5V21h3v5.5h4.5V18h2.5z" fill="#fff"/></svg>',
);

// Numbered circle: a nearby place (filled red when selected).
const nearbyNumberPin = (n, selected, accent = "#D61F45") => {
  const size = selected ? 34 : 28;
  const r = size / 2 - 2;
  return nearbySvgUrl(
    `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}">` +
    `<circle cx="${size / 2}" cy="${size / 2}" r="${r}" fill="${selected ? accent : "#fff"}" stroke="${accent}" stroke-width="2.5"/>` +
    `<text x="50%" y="50%" dy=".35em" text-anchor="middle" font-family="Arial,sans-serif" font-weight="700" ` +
    `font-size="${selected ? 14 : 12}" fill="${selected ? "#fff" : accent}">${n}</text></svg>`,
  );
};

const NearbyMapFallback = ({ origin, sel }) => {
  // Google results while Google Maps can't load: Google's simple embedded map.
  const target = sel ? `${sel.latitude},${sel.longitude}` : origin ? `${origin[0]},${origin[1]}` : null;
  return target ? (
    <iframe
      title="Nearby map"
      className="block w-full h-64 md:h-80 border border-[#FDE8EC] rounded-2xl"
      src={`https://maps.google.com/maps?q=${target}&z=14&output=embed`}
      loading="lazy"
      allowFullScreen
    />
  ) : null;
};

const NearbyLegend = ({ originLabel, accent }) => (
  <div className="absolute z-[1000] flex items-center gap-3 px-3 py-1.5 text-[11.5px] font-medium text-gray-600 bg-white/95 border border-[#FDE8EC] rounded-xl shadow-sm left-12 top-3 pointer-events-none">
    <span className="flex items-center gap-1.5">
      <span className="inline-block w-3 h-3 rounded-full bg-[#D61F45]" /> {originLabel}
    </span>
    <span className="flex items-center gap-1.5">
      <span className="inline-block w-3 h-3 bg-white border-2 rounded-full" style={{ borderColor: accent }} /> Nearby
    </span>
  </div>
);

const nbHomeIcon = L.icon({ iconUrl: NEARBY_HOME_PIN, iconSize: [40, 50], iconAnchor: [20, 48] });

// Keeps the property and the places in view (all of them when the list changes, the property + the chosen one after a tap).
const NearbyLeafletFrame = ({ origin, items, sel }) => {
  const map = useMap();
  const lastItems = useRef(null);
  useEffect(() => {
    const changed = lastItems.current !== items;
    lastItems.current = items;
    const pts = [origin, ...(changed || !sel ? items.map((it) => [it.latitude, it.longitude]) : [[sel.latitude, sel.longitude]])];
    if (pts.length === 1) map.setView(origin, 15);
    else map.fitBounds(pts, { padding: [40, 40], maxZoom: 16 });
  }, [map, origin, items, sel]);
  return null;
};

// The same markers on OpenStreetMap, for when the Google browser key is not accepted.
const NearbyOsmMap = ({ origin, items, selected, onSelect, accent, originTitle, originLabel }) => {
  const sel = items[selected];
  return (
    <div className="relative z-0 overflow-hidden border border-[#FDE8EC] rounded-2xl h-64 md:h-80">
      <MapContainer center={origin} zoom={14} scrollWheelZoom={false} style={NEARBY_MAP_STYLE}>
        <TileLayer url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="&copy; OpenStreetMap contributors" />
        <NearbyLeafletFrame origin={origin} items={items} sel={sel} />
        <Marker position={origin} icon={nbHomeIcon} title={originTitle} zIndexOffset={1000} />
        {items.map((it, i) => {
          const size = i === selected ? 34 : 28;
          return (
            <Marker
              key={it.id}
              position={[it.latitude, it.longitude]}
              title={`${it.name} · ${it.distanceText}`}
              zIndexOffset={i === selected ? 900 : 100}
              icon={L.icon({ iconUrl: nearbyNumberPin(i + 1, i === selected, accent), iconSize: [size, size], iconAnchor: [size / 2, size / 2] })}
              eventHandlers={{ click: () => onSelect(i) }}
            />
          );
        })}
        {sel && <Polyline positions={[origin, [sel.latitude, sel.longitude]]} pathOptions={{ color: "#D61F45", weight: 2.5, dashArray: "4 8" }} />}
        {sel && (
          <Popup key={sel.id} position={[sel.latitude, sel.longitude]} offset={[0, -12]} autoPan={false}>
            <b>{sel.name}</b> · {sel.distanceText}
            {sel.address ? <div>{sel.address}</div> : null}
            <a href={sel.directionsUrl} target="_blank" rel="noopener noreferrer">Get Directions</a>
          </Popup>
        )}
      </MapContainer>
      <NearbyLegend originLabel={originLabel} accent={accent} />
    </div>
  );
};

const NearbyMap = ({ origin, items, selected, onSelect, accent = "#D61F45", originTitle, originLabel, googleData }) => {
  const { isLoaded, loadError } = GoogleMapsApi.useJsApiLoader({
    googleMapsApiKey: NEARBY_GOOGLE_MAPS_API_KEY,
    libraries: NEARBY_GOOGLE_MAPS_LIBRARIES,
  });
  const [map, setMap] = useState(null);
  const lastItemsRef = useRef(null);
  // FIX: if Google rejects the key, show the embedded map instead of
  // Google's "Oops! Something went wrong" box.
  const [authFailed, setAuthFailed] = useState(nearbyGoogleAuthFailed);
  useEffect(() => {
    const onFail = () => setAuthFailed(true);
    window.addEventListener("nearby-gm-auth-failure", onFail);
    return () => window.removeEventListener("nearby-gm-auth-failure", onFail);
  }, []);
  const sel = items[selected];

  const onLoad = useCallback((m) => setMap(m), []);
  const onUnmount = useCallback(() => setMap(null), []);

  // Frame the property + places (all of them when the list changes,
  // the property + selected place when only the selection changes).
  useEffect(() => {
    const g = window.google && window.google.maps;
    if (!map || !g) return;
    try {
      const itemsChanged = lastItemsRef.current !== items;
      lastItemsRef.current = items;
      const pts = [];
      if (origin) pts.push({ lat: origin[0], lng: origin[1] });
      if (itemsChanged || !sel) items.forEach((it) => pts.push({ lat: it.latitude, lng: it.longitude }));
      else pts.push({ lat: sel.latitude, lng: sel.longitude });
      if (pts.length === 1) {
        map.setCenter(pts[0]);
        map.setZoom(15);
      } else if (pts.length > 1) {
        const bounds = new g.LatLngBounds();
        pts.forEach((p) => bounds.extend(p));
        map.fitBounds(bounds, 48);
        g.event.addListenerOnce(map, "idle", () => {
          if (map.getZoom() > 16) map.setZoom(16);
        });
      }
    } catch (e) {
      // Never let a map problem break the project page.
      if (nearbyIsDev) console.warn("[Nearby] map framing skipped:", e?.message);
    }
  }, [map, origin, items, sel]);

  // Dashed red line: property -> selected place.
  // FIX: drawn directly with Google's API instead of the library's <Polyline>
  // component, whose setPath() call crashed with
  // "Cannot read properties of undefined (reading 'setAt')".
  // A new line is created for every change and the old one is removed.
  const selLat = sel ? sel.latitude : null;
  const selLng = sel ? sel.longitude : null;
  useEffect(() => {
    const g = window.google && window.google.maps;
    if (!map || !g || !origin || selLat === null || selLng === null) return undefined;
    let line = null;
    try {
      line = new g.Polyline({
        path: [
          { lat: origin[0], lng: origin[1] },
          { lat: selLat, lng: selLng },
        ],
        strokeOpacity: 0,
        clickable: false,
        icons: [
          {
            icon: { path: "M 0,-1 0,1", strokeOpacity: 0.9, strokeColor: "#D61F45", scale: 3 },
            offset: "0",
            repeat: "14px",
          },
        ],
        map,
      });
    } catch (e) {
      if (nearbyIsDev) console.warn("[Nearby] line skipped:", e?.message);
    }
    return () => {
      if (line) {
        try {
          line.setMap(null);
        } catch (e) {
          /* map already gone */
        }
      }
    };
  }, [map, origin, selLat, selLng]);

  if (loadError || authFailed) {
    return googleData || !origin ? (
      <NearbyMapFallback origin={origin} sel={sel} />
    ) : (
      <NearbyOsmMap origin={origin} items={items} selected={selected} onSelect={onSelect} accent={accent} originTitle={originTitle} originLabel={originLabel} />
    );
  }

  const g = isLoaded && window.google && window.google.maps;
  const center = origin ? { lat: origin[0], lng: origin[1] } : sel ? { lat: sel.latitude, lng: sel.longitude } : null;

  return (
    <div className="relative overflow-hidden border border-[#FDE8EC] rounded-2xl bg-[#FFF7F9] h-64 md:h-80">
      {!g || !center ? (
        <div className="absolute inset-0 flex items-center justify-center text-[13px] text-gray-400 animate-pulse">
          Loading map…
        </div>
      ) : (
        <GoogleMapsApi.GoogleMap
          mapContainerStyle={NEARBY_MAP_STYLE}
          center={center}
          zoom={14}
          options={NEARBY_MAP_OPTIONS}
          onLoad={onLoad}
          onUnmount={onUnmount}
        >
          {origin && (
            <NearbyGMarker
              position={{ lat: origin[0], lng: origin[1] }}
              title={originTitle}
              zIndex={1000}
              icon={{
                url: NEARBY_HOME_PIN,
                scaledSize: new g.Size(40, 50),
                anchor: new g.Point(20, 48),
              }}
            />
          )}

          {items.map((it, i) => {
            const isSel = i === selected;
            const size = isSel ? 34 : 28;
            return (
              <NearbyGMarker
                key={`${it.id}-${isSel ? "s" : "n"}-${accent}`}
                position={{ lat: it.latitude, lng: it.longitude }}
                title={`${it.name} · ${it.distanceText}`}
                zIndex={isSel ? 900 : 100 + i}
                onClick={() => onSelect(i)}
                icon={{
                  url: nearbyNumberPin(i + 1, isSel, accent),
                  scaledSize: new g.Size(size, size),
                  anchor: new g.Point(size / 2, size / 2),
                }}
              />
            );
          })}

          {sel && (
            <NearbyGInfoWindow
              position={{ lat: sel.latitude, lng: sel.longitude }}
              options={{ pixelOffset: new g.Size(0, -18), disableAutoPan: true, headerDisabled: true }}
            >
              <div style={{ font: "600 12.5px/1.3 system-ui, sans-serif", color: "#17253a", padding: "2px 4px", maxWidth: 230 }}>
                <div>
                  {sel.name} · {sel.distanceText}
                </div>
                {sel.address ? <div style={{ fontWeight: 400, color: "#4b5563", marginTop: 2 }}>{sel.address}</div> : null}
                {sel.directionsUrl ? (
                  <a href={sel.directionsUrl} target="_blank" rel="noopener noreferrer" style={{ color: "#D61F45", fontWeight: 600, textDecoration: "none", display: "inline-block", marginTop: 4 }}>
                    Get Directions
                  </a>
                ) : null}
              </div>
            </NearbyGInfoWindow>
          )}
        </GoogleMapsApi.GoogleMap>
      )}

      <NearbyLegend originLabel={originLabel} accent={accent} />
    </div>
  );
};

/* ---------------- Cards & states ---------------- */

const NearbySkeleton = () => (
  <div className="grid grid-cols-1 gap-3 mt-4 sm:grid-cols-2 xl:grid-cols-3" aria-hidden="true">
    {Array.from({ length: 6 }).map((_, i) => (
      <div key={i} className="p-4 bg-white border border-[#FDE8EC] rounded-2xl animate-pulse">
        <div className="flex items-start gap-3">
          <div className="flex-shrink-0 w-11 h-11 rounded-xl bg-[#FFF1F4]" />
          <div className="flex-1 space-y-2">
            <div className="w-3/4 h-3.5 rounded bg-gray-100" />
            <div className="w-1/2 h-3 rounded bg-gray-100" />
          </div>
        </div>
        <div className="flex justify-between mt-4">
          <div className="w-24 h-6 rounded-full bg-gray-100" />
          <div className="w-20 h-4 rounded bg-gray-100" />
        </div>
      </div>
    ))}
  </div>
);

const NearbyStateBox = ({ icon: Icon, title, text, action }) => (
  <div className="flex flex-col items-center justify-center px-4 py-10 mt-4 text-center rounded-2xl bg-[#FFF7F9] border border-dashed border-[#FAD3DB]">
    <span className="flex items-center justify-center w-14 h-14 bg-white rounded-full text-[#D61F45] shadow-[0_6px_16px_rgba(214,31,69,0.1)]">
      <Icon size={28} weight="fill" />
    </span>
    {title && <p className="m-0 mt-3 text-[15px] font-semibold text-[#17253a]">{title}</p>}
    {text && <p className="m-0 mt-1 text-[13px] text-gray-500">{text}</p>}
    {action}
  </div>
);


const nearbyPlural = (n, noun) => `${n} ${noun}${n === 1 ? "" : "s"}`;


const NB_NONE = [];
const NB_RADII = [1, 2, 5, 10, 15];
const NB_DEFAULT_RADIUS = 5;
const NB_TIMEOUT_MS = 25000; // the backend answers within ~8 s; "still_loading" when its lookup needs longer
const NB_RETRY_DELAYS_MS = [3000, 6000, 10000]; // then the list is asked for again, the skeleton staying up
const NB_MEMORY_MS = 30 * 60 * 1000;
// Both values must be real. Detail.js sets latitude and longitude one after the other, and a latitude with the
// longitude still at its initial 0 is a point in the ocean, not this property (it caused a rejected request and a
// stuck error box). Properties are in India, so neither coordinate is legitimately 0.
const nbCoords = (lat, lon) => {
  const c = nearbyToCoords(lat, lon);
  return c && c[0] !== 0 && c[1] !== 0 ? c : null;
};
const nbOriginKey = (origin) => `${origin[0].toFixed(5)},${origin[1].toFixed(5)}`;

// One entry per backend category key. `tab` decides the pin colour.
const NB_CATS = {
  metro: { label: "Metro Stations", noun: "metro station", icon: Train },
  bus_stop: { label: "Bus Stops", noun: "bus stop", icon: Bus },
  railway_station: { label: "Railway Stations", noun: "railway station", icon: Train },
  local_train: { label: "Local Train", noun: "local train station", icon: Train },
  airport: { label: "Airports", noun: "airport", icon: Airplane },
  bus_terminal: { label: "Bus Terminals", noun: "bus terminal", icon: Bus },
  school: { label: "Schools", noun: "school", icon: GraduationCap },
  college: { label: "Colleges", noun: "college", icon: Student },
  university: { label: "Universities", noun: "university", icon: Books },
  coaching: { label: "Coaching", noun: "coaching institute", icon: Student },
  hospital: { label: "Hospitals", noun: "hospital", icon: Hospital },
  clinic: { label: "Clinics", noun: "clinic", icon: Stethoscope },
  pharmacy: { label: "Medical Stores", noun: "medical store", icon: Pill },
  emergency: { label: "Emergency", noun: "emergency service", icon: Siren },
  it_park: { label: "IT Parks", noun: "IT park", icon: Desktop },
  software_company: { label: "Software Companies", noun: "software company", icon: Desktop },
  business_park: { label: "Business Parks", noun: "business park", icon: BuildingOffice },
  corporate_office: { label: "Corporate Offices", noun: "corporate office", icon: Briefcase },
  commercial_hub: { label: "Commercial Hubs", noun: "commercial hub", icon: Buildings },
  mall: { label: "Malls", noun: "mall", icon: ShoppingBag },
  market: { label: "Markets", noun: "market", icon: Storefront },
  supermarket: { label: "Supermarkets", noun: "supermarket", icon: Basket },
  restaurant: { label: "Restaurants", noun: "restaurant", icon: ForkKnife },
  cinema: { label: "Cinemas", noun: "cinema", icon: FilmSlate },
  entertainment: { label: "Entertainment", noun: "entertainment centre", icon: GameController },
  bank: { label: "Banks", noun: "bank", icon: Bank },
  atm: { label: "ATMs", noun: "ATM", icon: Money },
  petrol_pump: { label: "Petrol Pumps", noun: "petrol pump", icon: GasPump },
  park: { label: "Parks", noun: "park", icon: Tree },
  garden: { label: "Gardens", noun: "garden", icon: Plant },
  religious: { label: "Religious Places", noun: "religious place", icon: Church },
  grocery: { label: "Grocery Stores", noun: "grocery store", icon: ShoppingCart },
  hotel: { label: "Hotels", noun: "hotel", icon: Bed },
  gym: { label: "Gyms", noun: "gym", icon: Barbell },
  police: { label: "Police Stations", noun: "police station", icon: PoliceCar },
  fire_station: { label: "Fire Stations", noun: "fire station", icon: FireTruck },
  post_office: { label: "Post Offices", noun: "post office", icon: Envelope },
};

// The tabs (the first three keep their existing names). `accent` colours that tab's map pins.
const NB_TABS = [
  { key: "transit", label: "Metro + Bus Stops", icon: Train, accent: "#2563EB",
    subs: ["metro", "bus_stop", "railway_station", "local_train", "airport", "bus_terminal"] },
  { key: "education", label: "Schools + Hospitals", icon: GraduationCap, accent: "#059669",
    subs: ["school", "college", "university", "coaching", "hospital", "clinic", "pharmacy"] },
  { key: "lifestyle", label: "IT Parks + Malls + Markets", icon: Storefront, accent: "#D61F45",
    subs: ["it_park", "software_company", "business_park", "corporate_office", "commercial_hub", "mall", "market", "supermarket", "grocery", "cinema", "entertainment"] },
  { key: "other", label: "Other Nearby Places", icon: MapPin, accent: "#7C3AED",
    subs: ["bank", "atm", "restaurant", "hotel", "park", "garden", "gym", "petrol_pump", "police", "fire_station", "post_office", "religious"] },
];

const nbMemory = new Map(); // "kind|id|category|radius|origin" -> { data, at }, this browser tab only
const nbInflight = new Map(); // same key -> { promise, source, refs }

// Starts (or joins) a request. release() cancels it when nobody is waiting for it any more.
const nbEndpoint = (baseUrl, kind) => `${baseUrl.replace(/\/+$/, "")}/${kind === "project" ? "get_project_nearby_places" : "get_nearby_places"}`;
const nbForm = (kind, id, fields) => {
  const form = new FormData();
  form.append(`${kind}_id`, id);
  Object.entries(fields).forEach(([k, v]) => form.append(k, v));
  return form;
};
const nbKey = (kind, id, category, radius, origin) => `${kind}|${id}|${category}|${radius}|${nbOriginKey(origin)}`;

const nbRequest = (baseUrl, kind, id, category, radius, origin) => {
  const key = nbKey(kind, id, category, radius, origin);
  let entry = nbInflight.get(key);
  if (!entry) {
    const source = axios.CancelToken.source();
    const form = nbForm(kind, id, { category, radius_km: radius, latitude: origin[0], longitude: origin[1] });
    const promise = axios
      .post(nbEndpoint(baseUrl, kind), form, { cancelToken: source.token, timeout: NB_TIMEOUT_MS })
      .then((res) => {
        if (!res.data || !res.data.success) throw new Error(res.data?.error?.message || "Nearby places unavailable");
        nbMemory.set(key, { data: res.data, at: Date.now() });
        return res.data;
      })
      .finally(() => {
        if (nbInflight.get(key) === entry) nbInflight.delete(key);
      });
    entry = { promise, source, refs: 0 };
    nbInflight.set(key, entry);
  }
  entry.refs += 1;
  let released = false;
  return {
    promise: entry.promise,
    release: () => {
      if (released) return;
      released = true;
      entry.refs -= 1;
      if (entry.refs <= 0 && nbInflight.get(key) === entry) {
        nbInflight.delete(key);
        entry.source.cancel("nearby: request no longer needed");
      }
    },
  };
};

const nbMemoryGet = (key) => {
  const hit = nbMemory.get(key);
  if (!hit) return null;
  if (Date.now() - hit.at > NB_MEMORY_MS) {
    nbMemory.delete(key);
    return null;
  }
  return hit.data;
};

const nbSafeUrl = (raw) => {
  const s = String(raw || "").trim();
  if (!s) return null;
  if (/^https?:\/\//i.test(s)) return s;
  if (/^[a-z][a-z0-9+.-]*:/i.test(s)) return null; // javascript:, data:, ... are never linked
  return /^[\w-]+(\.[\w-]+)+(\/.*)?$/i.test(s) ? `https://${s}` : null;
};

// Backend place -> the shape the card / map use. Nothing is invented: absent fields stay null.
const nbMapPlace = (p, origin, kind) => {
  const f6 = (n) => Number(n).toFixed(6);
  const from = `${f6(origin[0])},${f6(origin[1])}`;
  const to = `${f6(p.latitude)},${f6(p.longitude)}`;
  const dir = (mode) => `https://www.google.com/maps/dir/?api=1&origin=${from}&destination=${to}&travelmode=${mode}`;
  const googleId = String(p.place_id || "").startsWith("g:") ? String(p.place_id).slice(2) : "";
  return {
    id: p.place_id,
    name: p.name,
    latitude: p.latitude,
    longitude: p.longitude,
    distanceM: p.distance_m,
    distanceText: nearbyFormatDistance(p.distance_m),
    address: p.address || null,
    rating: typeof p.rating === "number" ? p.rating : null,
    ratingCount: p.rating_count || null,
    phone: p.phone || null,
    website: nbSafeUrl(p.website),
    openStatus: p.open_status || null,
    openingHours: p.opening_hours || null,
    viewUrl:
      nbSafeUrl(p.maps_url) ||
      `https://www.google.com/maps/search/?api=1&query=${to}${googleId ? `&query_place_id=${encodeURIComponent(googleId)}` : ""}`,
    directionsUrl: dir("driving"),
    walkingUrl: p.distance_m <= 2000 ? dir("walking") : null,
    transitUrl: kind === "project" && p.distance_m > 1000 ? dir("transit") : null,
    travelTimeMin: typeof p.travel_time_minutes === "number" ? p.travel_time_minutes : null,
  };
};

const NearbyPlaceCard = React.memo(({ item, index, selected, onSelect, icon: Icon, categoryLabel, accent, kind }) => {
  const actionCls =
    "inline-flex items-center gap-1 text-[12.5px] font-semibold no-underline text-[#D61F45] hover:underline";
  return (
    <div
      id={`nb-card-${item.id}`}
      role="button"
      tabIndex={0}
      aria-pressed={selected}
      onClick={onSelect}
      onKeyDown={(e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          onSelect();
        }
      }}
      className={`flex flex-col h-full p-4 bg-white border rounded-2xl cursor-pointer transition-all outline-none focus-visible:ring-2 focus-visible:ring-[#FAD3DB] ${selected
        ? "border-[#D61F45] shadow-[0_10px_24px_rgba(214,31,69,0.15)]"
        : "border-[#FDE8EC] hover:border-[#FAD3DB] hover:shadow-[0_10px_24px_rgba(214,31,69,0.08)]"
        }`}
    >
      <div className="flex items-start gap-3">
        <span
          className="relative flex items-center justify-center flex-shrink-0 w-11 h-11 rounded-xl"
          style={{ background: selected ? accent : "#FDE8EC", color: selected ? "#fff" : accent }}
        >
          <Icon size={22} weight="fill" />
          <span className="absolute -top-1.5 -right-1.5 flex items-center justify-center w-5 h-5 text-[10.5px] font-bold text-white rounded-full border-2 border-white" style={{ background: selected ? "#17253a" : accent }}>
            {index + 1}
          </span>
        </span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h4 className="m-0 text-[15px] font-semibold leading-snug text-[#17253a] truncate" title={item.name}>
              {item.name}
            </h4>
            {index === 0 && (
              <span className="flex-shrink-0 px-2 py-0.5 text-[10.5px] font-bold uppercase tracking-wide rounded-full bg-[#ECFDF3] text-[#15803D]">
                Nearest
              </span>
            )}
          </div>
          <p className="m-0 mt-0.5 text-[11.5px] font-medium text-gray-400">{categoryLabel}</p>
          {item.address && (
            <p className="m-0 mt-1 text-[12.5px] leading-snug text-gray-600 line-clamp-2" title={item.address}>
              {item.address}
            </p>
          )}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mt-3">
        <span className="inline-flex items-center px-3 py-1 text-[12.5px] font-semibold rounded-full bg-[#FFF7F9] text-[#17253a] border border-[#FDE8EC]" title={`Straight-line distance from the ${kind}`}>
          {item.distanceText}
          <span className="ml-1 font-normal text-gray-500">straight-line</span>
        </span>
        {item.travelTimeMin !== null && (
          <span className="text-[12.5px] font-semibold text-[#17253a]">~{item.travelTimeMin} min</span>
        )}
        {item.rating !== null && (
          <span className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-[#17253a]">
            <Star size={13} weight="fill" className="text-[#F59E0B]" />
            {item.rating.toFixed(1)}
            {item.ratingCount ? <span className="font-normal text-gray-400">({item.ratingCount})</span> : null}
          </span>
        )}
        {item.openStatus && (
          <span className={`px-2 py-0.5 text-[11px] font-bold rounded-full ${item.openStatus === "open" ? "bg-[#ECFDF3] text-[#15803D]" : "bg-[#FEF2F2] text-[#B91C1C]"}`}>
            {item.openStatus === "open" ? "Open now" : "Closed"}
          </span>
        )}
      </div>
      {item.openingHours && (
        <p className="m-0 mt-1 text-[11.5px] text-gray-500 truncate" title={item.openingHours}>
          Hours: {item.openingHours}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5 pt-3 mt-auto">
        <a href={item.viewUrl} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()} className={actionCls}>
          <MapPin size={14} weight="fill" />
          View on Map
        </a>
        <a href={item.directionsUrl} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()} className={actionCls}>
          <NavigationArrow size={14} weight="fill" />
          Get Directions
        </a>
        {item.walkingUrl && (
          <a href={item.walkingUrl} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()} className={actionCls}>
            <PersonSimpleWalk size={14} weight="fill" />
            Walk
          </a>
        )}
        {item.transitUrl && (
          <a href={item.transitUrl} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()} className={actionCls}>
            <Bus size={14} weight="fill" />
            Transit
          </a>
        )}
        {item.phone && (
          <a href={`tel:${item.phone.replace(/[^\d+]/g, "")}`} onClick={(e) => e.stopPropagation()} className={actionCls}>
            <Phone size={14} weight="fill" />
            Call
          </a>
        )}
        {item.website && (
          <a href={item.website} target="_blank" rel="noopener noreferrer" onClick={(e) => e.stopPropagation()} className={actionCls}>
            <ArrowSquareOut size={14} weight="bold" />
            Website
          </a>
        )}
      </div>
    </div>
  );
});

const NearbyConnectivity = ({ kind = "property", recordId, baseUrl, latitude, longitude, recordName, locationNote }) => {
  const given = useMemo(() => nbCoords(latitude, longitude), [latitude, longitude]);
  const [resolved, setResolved] = useState(null); // coordinates looked up by the server for a record that has none
  const origin = given || resolved;
  const originKey = origin ? nbOriginKey(origin) : "";
  const [radius, setRadius] = useState(NB_DEFAULT_RADIUS);
  const [tabKey, setTabKey] = useState(NB_TABS[0].key);
  const [subKey, setSubKey] = useState(NB_TABS[0].subs[0]);
  const [selected, setSelected] = useState(0);
  const [lists, setLists] = useState({}); // "category|radius" -> { status, data, error }
  const [noLocation, setNoLocation] = useState(false);
  const releases = useRef(new Map()); // "category|radius" -> release()
  const retried = useRef(new Map()); // "category|radius" -> automatic retries used
  const aliveRef = useRef(true);

  useEffect(() => {
    aliveRef.current = true;
    const live = releases.current;
    return () => {
      aliveRef.current = false;
      live.forEach((release) => release());
      live.clear();
    };
  }, []);

  // New record: back to the first list; drop everything that belonged to the previous one.
  useEffect(() => {
    setTabKey(NB_TABS[0].key);
    setSubKey(NB_TABS[0].subs[0]);
    setSelected(0);
    setRadius(NB_DEFAULT_RADIUS);
    setResolved(null);
    setNoLocation(false);
    retried.current.clear();
  }, [recordId]);

  // Different coordinates (e.g. the real longitude arrived): cancel what was asked for the old ones and start clean.
  useEffect(() => {
    releases.current.forEach((release) => release());
    releases.current.clear();
    setLists({});
  }, [recordId, originKey]);

  // A record without a stored pin: the server may be able to place it from its address.
  useEffect(() => {
    if (given || resolved || !recordId || !baseUrl) return undefined;
    const source = axios.CancelToken.source();
    // the page fills latitude and longitude one after the other, so wait a moment before concluding there are none
    const timer = setTimeout(() => {
      axios
        .post(nbEndpoint(baseUrl, kind), nbForm(kind, recordId, { resolve_only: 1 }), { cancelToken: source.token, timeout: NB_TIMEOUT_MS })
        .then((res) => {
          const l = res.data?.[`${kind}_location`];
          const c = l && nbCoords(l.latitude, l.longitude);
          if (c) setResolved(c);
          else setNoLocation(true);
        })
        .catch((e) => {
          if (!axios.isCancel(e)) setNoLocation(true);
        });
    }, 1500);
    return () => {
      clearTimeout(timer);
      source.cancel("nearby: location no longer needed");
    };
  }, [given, resolved, recordId, baseUrl, kind]);

  // Make sure one list is loaded.
  const ensure = useCallback(
    (category, r, force = false) => {
      if (!origin || !recordId || !baseUrl) return;
      const lk = `${category}|${r}`;
      const cached = force ? null : nbMemoryGet(nbKey(kind, recordId, category, r, origin));
      if (cached) {
        setLists((s) => (s[lk]?.status === "ok" ? s : { ...s, [lk]: { status: "ok", data: cached } }));
        return;
      }
      if (releases.current.has(lk)) return; // this view is already waiting for it
      setLists((s) => ({ ...s, [lk]: { status: "loading" } }));
      const req = nbRequest(baseUrl, kind, recordId, category, r, origin);
      releases.current.set(lk, req.release);
      req.promise.then(
        (data) => {
          releases.current.delete(lk);
          if (aliveRef.current) setLists((s) => ({ ...s, [lk]: { status: "ok", data } }));
        },
        (err) => {
          releases.current.delete(lk);
          if (axios.isCancel(err) || !aliveRef.current) return;
          const answer = err?.response?.data?.error;
          const error = err?.code === "ECONNABORTED" ? "timeout" : answer?.code || (err?.response ? "server" : "network");
          setLists((s) => ({ ...s, [lk]: { status: "error", error, retryable: answer?.retryable !== false } }));
        },
      );
    },
    [origin, recordId, baseUrl, kind],
  );

  const tab = NB_TABS.find((t) => t.key === tabKey) || NB_TABS[0];
  const subId = tab.subs.includes(subKey) ? subKey : tab.subs[0];
  const cat = NB_CATS[subId];
  const entry = lists[`${subId}|${radius}`];

  // The selected list only. A short pause so that clicking through tabs or radii does not start a search for each one.
  useEffect(() => {
    const timer = setTimeout(() => ensure(subId, radius), 150);
    return () => clearTimeout(timer);
  }, [ensure, subId, radius]);

  // The other lists of this tab that the server already has cached (no provider is asked for these).
  useEffect(() => {
    if (!origin || !recordId || !baseUrl) return undefined;
    const source = axios.CancelToken.source();
    const form = nbForm(kind, recordId, { cached_only: 1, radius_km: radius, categories: tab.subs.join(",") });
    axios
      .post(nbEndpoint(baseUrl, kind), form, { cancelToken: source.token, timeout: NB_TIMEOUT_MS })
      .then((res) => {
        const found = res.data?.lists || {};
        if (!aliveRef.current) return;
        setLists((s) => {
          const next = { ...s };
          Object.entries(found).forEach(([k, data]) => {
            if (next[`${k}|${radius}`]?.status !== "ok") next[`${k}|${radius}`] = { status: "ok", data };
            nbMemory.set(nbKey(kind, recordId, k, radius, origin), { data, at: Date.now() });
          });
          return next;
        });
      })
      .catch(() => {}); // only an optimisation
    return () => source.cancel("nearby: tab changed");
  }, [origin, recordId, baseUrl, kind, tab, radius]);

  // Still searching on the server after its wait: ask again by itself; the answer is normally cached by then.
  useEffect(() => {
    const lk = `${subId}|${radius}`;
    const used = retried.current.get(lk) || 0;
    if (entry?.status !== "error" || entry.error !== "still_loading" || used >= NB_RETRY_DELAYS_MS.length) return undefined;
    const timer = setTimeout(() => {
      retried.current.set(lk, used + 1);
      ensure(subId, radius, true);
    }, NB_RETRY_DELAYS_MS[used]);
    return () => clearTimeout(timer);
  }, [entry, subId, radius, ensure]);

  const items = useMemo(() => {
    if (!origin || entry?.status !== "ok") return [];
    return (entry.data.results || []).map((p) => nbMapPlace(p, origin, kind));
  }, [entry, origin, kind]);

  const switchTab = (t) => {
    setTabKey(t.key);
    setSubKey(t.subs[0]);
    setSelected(0);
  };
  const switchSub = (k) => {
    setSubKey(k);
    setSelected(0);
  };
  const changeRadius = (r) => {
    // requests still running for the radius being left are no longer needed
    releases.current.forEach((release, lk) => {
      if (!lk.endsWith(`|${r}`)) {
        release();
        releases.current.delete(lk);
      }
    });
    setRadius(r);
    setSelected(0);
  };
  const selectItem = useCallback((i) => setSelected(i), []);
  const selectFromMap = useCallback(
    (i) => {
      setSelected(i);
      const it = items[i];
      const el = it && document.getElementById(`nb-card-${it.id}`);
      if (el && el.scrollIntoView) el.scrollIntoView({ block: "nearest", behavior: "smooth" });
    },
    [items],
  );
  const retry = () => {
    const lk = `${subId}|${radius}`;
    const rel = releases.current.get(lk);
    if (rel) rel();
    releases.current.delete(lk);
    retried.current.delete(lk);
    ensure(subId, radius, true);
  };

  if (!origin || !recordId) {
    return noLocation ? (
      <NearbyStateBox icon={MapPinLine} title={`Location details aren't available for this ${kind} yet.`} text={null} />
    ) : (
      <NearbySkeleton />
    );
  }

  const waiting = entry?.error === "still_loading" && (retried.current.get(`${subId}|${radius}`) || 0) < NB_RETRY_DELAYS_MS.length;
  const loading = !entry || entry.status === "loading" || waiting;
  const failed = entry?.status === "error" && !waiting;
  const stateOf = (k) => lists[`${k}|${radius}`];
  const meta = entry?.status === "ok" ? entry.data : null;
  const shownRadius = meta?.radius_km || radius;
  const totalFound = meta ? meta.total_found ?? items.length : 0;
  const errorText =
    {
      timeout: "The places service took too long to answer.",
      still_loading: "The places service took too long to answer.",
      provider_unavailable: "The places service is busy right now.",
      rate_limited: "Too many searches in a short time. Please wait a minute.",
      not_configured: "Nearby places are temporarily unavailable.",
      network: "Check your internet connection and try again.",
    }[entry?.error] || "Something went wrong while loading nearby places.";
  const originLabel = kind === "project" ? "Project" : "Property";
  const originTitle = recordName || `This ${kind}`;
  const googleData = meta?.source === "google";

  return (
    <div>
      {/* Tabs */}
      <div className="flex gap-2 pb-1 -mx-1 overflow-x-auto px-1 [scrollbar-width:none]" role="tablist" aria-label="Nearby connectivity">
        {NB_TABS.map((t) => {
          const active = t.key === tab.key;
          const Icon = t.icon;
          const pending = t.subs.some((k) => stateOf(k)?.status === "loading");
          const done = t.subs.filter((k) => stateOf(k)?.status === "ok");
          const count = done.reduce((n, k) => n + stateOf(k).data.results.length, 0);
          const partial = done.length < t.subs.length;
          return (
            <button
              key={t.key}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => switchTab(t)}
              className={`flex items-center flex-shrink-0 gap-2 px-4 py-2.5 text-[14px] font-semibold rounded-xl transition-all ${active
                ? "bg-[#D61F45] text-white shadow-[0_6px_16px_rgba(214,31,69,0.28)]"
                : "text-gray-600 bg-white border border-gray-200 hover:text-[#D61F45] hover:border-[#FAD3DB]"
                }`}
            >
              <Icon size={18} weight={active ? "fill" : "regular"} />
              {t.label}
              {pending && active ? (
                <span className="w-3 h-3 border-2 rounded-full animate-spin border-white/40 border-t-white" />
              ) : done.length === 0 ? null : (
                <span
                  className={`min-w-[22px] px-1.5 py-0.5 text-[11px] leading-none rounded-full ${active ? "bg-white/25 text-white" : "bg-gray-100 text-gray-600"}`}
                  title={partial ? `${done.length} of ${t.subs.length} lists loaded so far` : "All lists loaded"}
                >
                  {count}
                  {partial ? "+" : ""}
                </span>
              )}
            </button>
          );
        })}
      </div>

      {/* Sub-tabs + radius */}
      <div className="flex flex-wrap items-center justify-between gap-2 mt-3">
        <div className="inline-flex max-w-full gap-1 p-1 overflow-x-auto align-top bg-gray-100 rounded-xl [scrollbar-width:none]" role="tablist" aria-label={tab.label}>
          {tab.subs.map((k) => {
            const c = NB_CATS[k];
            const active = k === subId;
            const Icon = c.icon;
            const st = stateOf(k);
            return (
              <button
                key={k}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => switchSub(k)}
                className={`flex items-center flex-shrink-0 gap-1.5 px-3.5 py-2 text-[13px] font-semibold rounded-lg transition-all ${active ? "bg-white text-[#D61F45] shadow-sm" : "text-gray-600 hover:text-[#17253a]"}`}
              >
                <Icon size={16} weight={active ? "fill" : "regular"} />
                {c.label}
                {st?.status === "ok" ? (
                  <span className="text-[11.5px] font-medium text-gray-400">{st.data.has_more ? `${st.data.results.length}+` : st.data.results.length}</span>
                ) : st?.status === "loading" ? (
                  <span className="w-2.5 h-2.5 border-2 rounded-full animate-spin border-gray-200 border-t-[#D61F45]" />
                ) : st?.status === "error" ? (
                  <WarningCircle size={13} className="text-gray-400" />
                ) : null}
              </button>
            );
          })}
        </div>

        <div className="inline-flex items-center gap-1 p-1 overflow-x-auto max-w-full bg-gray-100 rounded-xl [scrollbar-width:none]" role="radiogroup" aria-label="Search radius">
          <span className="px-2 text-[12px] font-medium text-gray-500">Within</span>
          {NB_RADII.map((r) => (
            <button
              key={r}
              type="button"
              role="radio"
              aria-checked={r === radius}
              onClick={() => changeRadius(r)}
              className={`px-3 py-1.5 text-[12.5px] font-semibold whitespace-nowrap rounded-lg transition-all ${r === radius ? "bg-white text-[#D61F45] shadow-sm" : "text-gray-600 hover:text-[#17253a]"}`}
            >
              {r} km
            </button>
          ))}
        </div>
      </div>

      {/* Summary */}
      {meta && items.length > 0 && (
        <p className="flex flex-wrap items-center gap-x-1.5 m-0 mt-3 text-[13px] text-gray-600">
          <span>
            {totalFound > items.length ? `${items.length} nearest of ${totalFound}` : nearbyPlural(items.length, cat.noun)} within {shownRadius} km · Nearest:
          </span>
          <b className="text-[#17253a]">{items[0].name}</b>
          <span>({items[0].distanceText})</span>
        </p>
      )}
      {meta && shownRadius !== radius && (
        <p className="m-0 mt-1 text-[12px] text-gray-500">
          {shownRadius > radius ? `${cat.label} are searched within ${shownRadius} km.` : `Searched within ${shownRadius} km (the most useful range for ${cat.label.toLowerCase()}).`}
        </p>
      )}

      {/* Map */}
      <div className="mt-3">
        <NearbyMap origin={origin} items={loading || failed ? NB_NONE : items} selected={selected} onSelect={selectFromMap} accent={tab.accent} originTitle={originTitle} originLabel={originLabel} googleData={googleData} />
      </div>

      {/* List / states */}
      {loading && <NearbySkeleton />}

      {failed && (
        <NearbyStateBox
          icon={WarningCircle}
          title={`We couldn't load nearby ${cat.label.toLowerCase()}.`}
          text={errorText}
          action={
            entry.retryable && <button
              type="button"
              onClick={retry}
              className="inline-flex items-center gap-1.5 px-4 py-2 mt-4 text-[13px] font-semibold text-[#D61F45] bg-white border-[1.5px] border-[#D61F45] rounded-xl hover:bg-[#FDE8EC]"
            >
              <ArrowClockwise size={15} weight="bold" />
              Try again
            </button>
          }
        />
      )}

      {!loading && !failed && items.length === 0 && (
        <NearbyStateBox
          icon={cat.icon}
          title="No Nearby Places Found"
          text={`We couldn't find any ${cat.noun} within ${shownRadius} km of this ${kind}.${radius < 15 ? " Try a larger radius." : ""}`}
        />
      )}

      {!loading && !failed && items.length > 0 && (
        <div className="grid grid-cols-1 gap-3 mt-4 sm:grid-cols-2 xl:grid-cols-3">
          {items.map((item, i) => (
            <NearbyPlaceCard
              key={item.id}
              item={item}
              index={i}
              selected={i === selected}
              onSelect={() => selectItem(i)}
              icon={cat.icon}
              categoryLabel={cat.label}
              accent={tab.accent}
              kind={kind}
            />
          ))}
        </div>
      )}

      <p className="m-0 mt-4 text-[11.5px] leading-relaxed text-gray-400">
        Tap a place to see it on the map. Distances are straight-line from the {kind}, not walking or driving distance; use Get
        Directions for the real route.{" "}
        {locationNote ? `${locationNote} ` : ""}{meta?.source === "osm" ? "Data © OpenStreetMap contributors." : googleData ? "Places data: Google Maps." : ""}
      </p>
    </div>
  );
};

export default NearbyConnectivity;
