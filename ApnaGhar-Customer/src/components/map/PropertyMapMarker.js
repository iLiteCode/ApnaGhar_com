import React, { memo, useEffect, useMemo, useRef, useState } from "react";
import { Marker, Popup } from "react-leaflet";
import L from "leaflet";
import PropertyMapPopup from "./PropertyMapPopup";
import { compactPrice, getMapPrice } from "./PropertyMapUtils";

const escapeHtml = (s) =>
  String(s).replace(
    /[&<>"']/g,
    (ch) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        ch
      ],
  );

const HOUSE_SVG =
  '<svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M12 3.2 2.6 11a.9.9 0 0 0 1.15 1.38L5 11.33V20a1 1 0 0 0 1 1h4.5v-5.5h3V21H18a1 1 0 0 0 1-1v-8.67l1.25 1.05A.9.9 0 0 0 21.4 11Z"/></svg>';

// Built once per price. Hover / selected states are toggled as classes on the
// existing element: rebuilding the icon would replace the DOM node under the
// pointer and swallow the click that should open the popup.
const createMarkerIcon = (label) =>
  L.divIcon({
    className: "agm-marker-icon",
    // Zero-size anchor on the coordinate; the pin is drawn above it in CSS,
    // so its tip sits exactly on the property whatever the price width.
    iconSize: [0, 0],
    iconAnchor: [0, 0],
    popupAnchor: [0, -42],
    html: `<div class="agm-pin${label ? "" : " no-price"}">
        <span class="agm-pin-house">${HOUSE_SVG}</span>
        ${label ? `<span class="agm-pin-price">${escapeHtml(label)}</span>` : ""}
        <span class="agm-pin-tail"></span>
      </div>`,
  });

/**
 * One property on the map: price marker + preview popup.
 * Callbacks must be stable (PropertyMap passes stable ones) so that a page
 * re-render only redraws markers whose data or highlight actually changed.
 */
function PropertyMapMarker({
  property,
  formatPrice,
  highlighted,
  isFavorite,
  onHover,
  onToggleFavorite,
}) {
  const [selected, setSelected] = useState(false);
  const lat = Number(property.latitude);
  const lng = Number(property.longitude);
  const label = compactPrice(getMapPrice(property, formatPrice).text);

  const icon = useMemo(() => createMarkerIcon(label), [label]);
  const markerRef = useRef(null);
  useEffect(() => {
    const pin = markerRef.current?.getElement()?.querySelector(".agm-pin");
    if (!pin) return;
    pin.classList.toggle("is-hover", !!highlighted);
    pin.classList.toggle("is-selected", selected);
  }, [highlighted, selected, icon]);
  const position = useMemo(() => [lat, lng], [lat, lng]);
  const id = property._id;
  const eventHandlers = useMemo(
    () => ({
      mouseover: () => onHover?.(id),
      mouseout: () => onHover?.(null),
      popupopen: (e) => {
        setSelected(true);
        // Leaflet sizes and auto-pans the popup on open, before React has
        // rendered the card into it. Re-measure once the card is in, so the
        // popup is panned fully inside the map instead of being cut off.
        requestAnimationFrame(() =>
          requestAnimationFrame(() => {
            if (e.popup?.isOpen()) e.popup.update();
          }),
        );
      },
      popupclose: () => setSelected(false),
    }),
    [id, onHover],
  );

  return (
    <Marker
      ref={markerRef}
      position={position}
      icon={icon}
      title={property.property_name || undefined}
      keyboard
      zIndexOffset={selected ? 1000 : highlighted ? 500 : 0}
      eventHandlers={eventHandlers}
    >
      <Popup
        className="agm-popup"
        closeButton={false}
        maxWidth={320}
        minWidth={240}
        autoPanPadding={[16, 16]}
      >
        <PropertyMapPopup
          property={property}
          formatPrice={formatPrice}
          isFavorite={isFavorite}
          onToggleFavorite={onToggleFavorite}
        />
      </Popup>
    </Marker>
  );
}

export default memo(PropertyMapMarker);
