import React, { useCallback, useEffect, useMemo, useRef } from "react";
import { MapContainer, TileLayer, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import PropertyMapMarker from "./PropertyMapMarker";
import { DEFAULT_MAP_CENTER, hasCoords, hasValue } from "./PropertyMapUtils";
import "./PropertyMap.css";

/*
 * The property map used by every listing page (Search, Advisor, Featured,
 * Recommended, City-wise, Property dashboards and All Properties).
 *
 * The base map is ALWAYS mounted. Loading, empty and failed states are shown
 * as small overlays on top of it, instead of replacing the map with a
 * "Loading properties..." paragraph (which unmounted the map on every fetch
 * and left the panel without a map for as long as a request was pending).
 */

const STREET_TILES =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}";

const toLatLng = (c) => {
  const lat = Number(c?.[0]);
  const lng = Number(c?.[1]);
  return Number.isFinite(lat) && Number.isFinite(lng)
    ? [lat, lng]
    : DEFAULT_MAP_CENTER;
};

/** Wheel-zoom only while the cursor is over the map, so the page scrolls normally. */
function ScrollWheelZoomOnHover() {
  const map = useMap();
  useEffect(() => {
    map.scrollWheelZoom.disable();
    const el = map.getContainer();
    const on = () => map.scrollWheelZoom.enable();
    const off = () => map.scrollWheelZoom.disable();
    el.addEventListener("mouseenter", on);
    el.addEventListener("mouseleave", off);
    return () => {
      el.removeEventListener("mouseenter", on);
      el.removeEventListener("mouseleave", off);
    };
  }, [map]);
  return null;
}

/**
 * Re-centres the (persistent) map when a new result set arrives, as the old
 * remount-per-fetch did, but not when the same results re-render (favourite
 * toggles, hover), so the user's pan/zoom is kept in that case.
 */
function FollowResults({ resultKey, center, zoom, loading }) {
  const map = useMap();
  const last = useRef(resultKey);
  useEffect(() => {
    if (loading || last.current === resultKey) return;
    last.current = resultKey;
    map.closePopup();
    map.setView(center, zoom, { animate: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resultKey, loading, map]);
  return null;
}

/** Keeps tiles correct if the map column is resized (sidebar, orientation). */
function InvalidateOnResize() {
  const map = useMap();
  useEffect(() => {
    const el = map.getContainer();
    if (typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => map.invalidateSize({ pan: false }));
    ro.observe(el);
    return () => ro.disconnect();
  }, [map]);
  return null;
}

/**
 * props:
 *  properties        listing objects (same array the cards render)
 *  loading           the page's loading flag
 *  error             the page's error message (shown only for failures)
 *  center            initial / result-set centre [lat, lng]
 *  formatPrice       the page's price formatter ("₹ 18 K")
 *  activeId, hoveredId   highlighted marker(s)
 *  onHover(id|null)  keeps card <-> marker highlight in sync
 *  onToggleFavorite(property)   the same handler the listing card uses
 *  isFavorite(property) optional override for pages with their own flag
 *  tileUrl, tileProps, mapProps   page-specific basemap settings (unchanged)
 *  mapRef            forwarded to MapContainer (pages that toggle wheel zoom)
 *  wheelZoomOnHover  default true
 */
export default function PropertyMap({
  properties,
  loading = false,
  error = null,
  center,
  zoom = 12,
  formatPrice,
  activeId = null,
  hoveredId = null,
  onHover,
  onToggleFavorite,
  isFavorite,
  tileUrl = STREET_TILES,
  tileProps,
  mapProps,
  mapRef,
  wheelZoomOnHover = true,
  style,
}) {
  // Page callbacks are recreated on every render; keep them in a ref and hand
  // the markers stable wrappers so memoised markers do not all re-render.
  const cb = useRef({});
  cb.current = { formatPrice, onHover, onToggleFavorite };
  const fmt = useCallback((v) => cb.current.formatPrice?.(v) ?? "", []);
  const hover = useCallback((id) => cb.current.onHover?.(id), []);
  const toggleFav = useCallback(
    (p) => cb.current.onToggleFavorite?.(p),
    [],
  );

  const list = useMemo(
    () => (Array.isArray(properties) ? properties : []).filter(hasCoords),
    [properties],
  );
  const resultKey = useMemo(() => list.map((p) => p._id).join("|"), [list]);
  const mapCenter = toLatLng(center);
  // Pages put "No properties available" in `error` for an empty result and a
  // failure / server message otherwise. Some never clear `error` after a
  // later success, so only trust it when there is nothing on the map.
  const failed =
    !loading &&
    list.length === 0 &&
    hasValue(error) &&
    !/no propert/i.test(String(error));
  const empty = !loading && !failed && list.length === 0;

  return (
    <div
      className={`agm-map${loading ? " is-loading" : ""}`}
      style={style}
      aria-busy={loading}
    >
      <MapContainer
        center={mapCenter}
        zoom={zoom}
        scrollWheelZoom={false}
        maxZoom={18}
        minZoom={4}
        zoomSnap={1}
        zoomDelta={1}
        className="map-container"
        style={{ width: "100%", height: "100%", minHeight: "400px" }}
        ref={mapRef}
        {...mapProps}
      >
        {wheelZoomOnHover && <ScrollWheelZoomOnHover />}
        <InvalidateOnResize />
        <FollowResults
          resultKey={resultKey}
          center={mapCenter}
          zoom={zoom}
          loading={loading}
        />
        <TileLayer
          url={tileUrl}
          maxNativeZoom={17}
          maxZoom={18}
          minZoom={4}
          attribution="Tiles &copy; Esri"
          {...tileProps}
        />
        {list.map((property) => (
          <PropertyMapMarker
            key={property._id}
            property={property}
            formatPrice={fmt}
            highlighted={
              property._id === activeId || property._id === hoveredId
            }
            isFavorite={
              isFavorite ? !!isFavorite(property) : !!property.is_favorite
            }
            onHover={hover}
            onToggleFavorite={toggleFav}
          />
        ))}
      </MapContainer>

      <div className="agm-map-status" role="status" aria-live="polite">
        {loading && (
          <span className="agm-status-pill">
            <span className="agm-spinner" aria-hidden="true" />
            Loading properties…
          </span>
        )}
        {empty && (
          <span className="agm-status-pill is-muted">
            No properties to show on the map
          </span>
        )}
        {failed && (
          <span className="agm-status-pill is-error">
            Couldn’t load properties. Please try again.
          </span>
        )}
      </div>
    </div>
  );
}
