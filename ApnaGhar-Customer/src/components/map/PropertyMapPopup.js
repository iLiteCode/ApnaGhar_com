import React, { useEffect, useMemo, useState } from "react";
import { useMap } from "react-leaflet";
import { Link } from "react-router-dom";
import {
  Heart,
  X,
  Crown,
  ShieldCheck,
  BedDouble,
  Bath,
  Ruler,
  Sofa,
  MapPin,
  Info,
  ChevronLeft,
  ChevronRight,
  ArrowRight,
  ImageOff,
} from "lucide-react";
import {
  hasValue,
  positiveNumber,
  isCommercial,
  getMapPrice,
  rentPeriod,
  getDeposit,
  categoryLabel,
  isFeatured,
  isVerified,
  getImages,
  getLocation,
  getName,
} from "./PropertyMapUtils";

/*
 * Preview card shown when a property marker is clicked. Reads only listing
 * fields; owner contact fields (connect_to_*) are never used here, so the
 * subscription / contact-access rules stay with the details page.
 */
export default function PropertyMapPopup({
  property,
  formatPrice,
  isFavorite,
  onToggleFavorite,
}) {
  const map = useMap();
  const images = useMemo(
    () => getImages(property),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [property.cover_image, property.property_images],
  );
  const [index, setIndex] = useState(0);
  useEffect(() => setIndex(0), [property._id]);
  const current = images.length ? index % images.length : 0;

  const step = (delta) => (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIndex((i) => (i + delta + images.length) % images.length);
  };

  const detailsUrl = `/propertydetails/${property._id}`;
  const { text: priceText, isRent } = getMapPrice(property, formatPrice);
  const deposit = getDeposit(property);
  const name = getName(property);
  const location = getLocation(property);
  const typeLine = [categoryLabel(property), property.property_type]
    .filter(hasValue)
    .join(" · ");
  const featured = isFeatured(property);
  const verified = isVerified(property);

  const area = positiveNumber(property.area);
  const baths = positiveNumber(property.bathroom);
  const features = [
    // Residential / PG configuration only: commercial listings have no BHK.
    !isCommercial(property) &&
      hasValue(property.bhk_type) && {
        key: "config",
        Icon: BedDouble,
        text: property.bhk_type,
        label: "Configuration",
      },
    area && {
      key: "area",
      Icon: Ruler,
      text: `${area.toLocaleString("en-IN")}${
        hasValue(property.area_in) ? ` ${property.area_in}` : ""
      }`,
      label: "Built-up area",
    },
    baths && {
      key: "bath",
      Icon: Bath,
      text: `${baths} ${baths === 1 ? "Bath" : "Baths"}`,
      label: "Bathrooms",
    },
    hasValue(property.furnished_type) && {
      key: "furnish",
      Icon: Sofa,
      text: property.furnished_type,
      label: "Furnishing",
    },
  ].filter(Boolean);

  const stop = (e) => {
    e.preventDefault();
    e.stopPropagation();
  };

  return (
    <div className="agm-card">
      <div className="agm-media">
        {images.length ? (
          <img
            key={images[current]}
            src={images[current]}
            alt={name || "Property"}
            className="agm-img"
            loading="lazy"
          />
        ) : (
          <div className="agm-img agm-img-empty">
            <ImageOff size={26} />
          </div>
        )}

        {images.length > 1 && (
          <>
            <button
              type="button"
              className="agm-nav agm-nav-prev"
              aria-label="Previous photo"
              onClick={step(-1)}
            >
              <ChevronLeft size={16} strokeWidth={2.6} />
            </button>
            <button
              type="button"
              className="agm-nav agm-nav-next"
              aria-label="Next photo"
              onClick={step(1)}
            >
              <ChevronRight size={16} strokeWidth={2.6} />
            </button>
            <div className="agm-dots" aria-hidden="true">
              {images.slice(0, 6).map((src, i) => (
                <span
                  key={src + i}
                  className={`agm-dot${i === Math.min(current, 5) ? " is-on" : ""}`}
                />
              ))}
            </div>
            <span className="agm-count">
              {current + 1}/{images.length}
            </span>
          </>
        )}

        {(featured || verified) && (
          <div className="agm-badges">
            {featured && (
              <span className="agm-badge agm-badge-featured">
                <Crown size={11} className="agm-badge-crown" />
                Featured
              </span>
            )}
            {verified && (
              <span className="agm-badge agm-badge-verified">
                <ShieldCheck size={11} strokeWidth={2.6} />
                Verified
              </span>
            )}
          </div>
        )}

        <div className="agm-actions">
          <button
            type="button"
            className={`agm-icon-btn${isFavorite ? " is-fav" : ""}`}
            aria-label={isFavorite ? "Remove from wishlist" : "Add to wishlist"}
            aria-pressed={!!isFavorite}
            onClick={(e) => {
              stop(e);
              onToggleFavorite?.(property);
            }}
          >
            <Heart
              size={16}
              strokeWidth={2.2}
              fill={isFavorite ? "#D61F45" : "none"}
              color={isFavorite ? "#D61F45" : "#ffffff"}
            />
          </button>
          <button
            type="button"
            className="agm-icon-btn"
            aria-label="Close"
            onClick={(e) => {
              stop(e);
              map.closePopup();
            }}
          >
            <X size={16} strokeWidth={2.4} color="#ffffff" />
          </button>
        </div>
      </div>

      <div className="agm-body">
        <div className="agm-price-row">
          {priceText ? (
            <div className="agm-price-main">
              <span className="agm-price">{priceText}</span>
              {isRent && (
                <span className="agm-period">{rentPeriod(property)}</span>
              )}
            </div>
          ) : (
            // No price in the listing: nothing, rather than an empty "₹".
            <span />
          )}
          <Link
            to={detailsUrl}
            className="agm-info"
            aria-label="Property information"
            title="Property information"
          >
            <Info size={16} strokeWidth={2.4} />
          </Link>
        </div>
        {deposit && (
          <p className="agm-deposit">
            Deposit: <strong>{deposit}</strong>
          </p>
        )}

        {name && (
          <h4 className="agm-name" title={name}>
            {name}
          </h4>
        )}
        {typeLine && <p className="agm-type">{typeLine}</p>}

        {location && (
          <p className="agm-loc" title={location}>
            <MapPin size={13} className="agm-loc-icon" />
            <span>{location}</span>
          </p>
        )}

        {features.length > 0 && (
          <ul className="agm-features">
            {features.map(({ key, Icon, text, label }) => (
              <li key={key} className="agm-feature" title={`${label}: ${text}`}>
                <Icon size={13} className="agm-feature-icon" />
                <span>{text}</span>
              </li>
            ))}
          </ul>
        )}

        <Link to={detailsUrl} className="agm-cta">
          View Property Details
          <ArrowRight size={15} strokeWidth={2.4} />
        </Link>
      </div>
    </div>
  );
}
