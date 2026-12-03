// Homepage "Why ApnaGhar" section. Every card opens a page that already exists; a card whose feature is switched off in
// Admin > General Settings is not shown. Interface text is translated by the DOM translation layer (i18n/locales).
import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Headset, Percent, ShieldCheck, Sparkles, LockKeyhole, Video } from "lucide-react";
import { useSite } from "../site/siteConfig";
import "./featuresSection.css";

const FEATURES = [
  {
    icon: Percent, title: "Zero Brokerage", text: "Connect directly with property owners and save on brokerage charges.",
    action: "Browse Owner Listings", to: "/advisordashboard?label=Owner",
  },
  {
    icon: ShieldCheck, title: "Verified Owners", text: "Connect confidently with verified property owners and builders.",
    action: "View Verified Listings", to: { pathname: "/searchdashboard", state: { verifiedOnly: true } },
  },
  {
    icon: Sparkles, title: "AI Smart Match", text: "Discover relevant properties based on your preferences and requirements.",
    action: "See Recommendations", to: "/recommendedpropertiesDashboard",
  },
  {
    icon: Video, title: "Virtual Tours", text: "Book a virtual tour and explore a property from the comfort of your home.",
    action: "Explore Properties", to: { pathname: "/searchdashboard", state: { browseAll: true } }, feature: "virtual_tours",
  },
  {
    icon: LockKeyhole, title: "Secure & Safe", text: "Experience a safer and more transparent property journey.",
    action: "Read Privacy Policy", to: "/privacy-policy",
  },
  {
    icon: Headset, title: "Customer Support", text: "Questions about a property or your account? Our team is here to help.",
    action: "Contact Us", to: "/contact-us",
  },
];

// true once the element has scrolled into view (immediately where IntersectionObserver is missing)
const useSeen = () => {
  const ref = useRef(null);
  const [seen, setSeen] = useState(() => typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (seen || !ref.current) return undefined;
    const io = new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting)) setSeen(true); }, { rootMargin: "0px 0px -6% 0px" });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [seen]);
  return [ref, seen];
};

const Backdrop = () => (
  <div className="why-bg" aria-hidden="true">
    <span className="why-ring" />
    <span className="why-square" />
    <svg className="why-skyline" viewBox="0 0 1440 150" preserveAspectRatio="xMidYMax slice" focusable="false">
      <path d="M0 149H1440M40 149V92h54v57M54 106h8M72 106h8M54 122h8M72 122h8M110 149V58l30-22 30 22v91M128 76h24M128 94h24M128 112h24M190 149v-45h70v45M205 149v-22h14v22
        M318 149V74h38v75M366 149V42h46v107M389 42V20M378 60h22M378 78h22M378 96h22M470 149v-38l34-28 34 28v38M494 149v-20h20v20
        M880 149v-40l36-30 36 30v40M906 149v-22h20v22M1010 149V52h44v97M1022 68h20M1022 86h20M1022 104h20M1064 149V86h36v63
        M1150 149V30h52v119M1176 30V10M1163 48h26M1163 66h26M1163 84h26M1163 102h26M1218 149v-52h62v52M1296 149V66l28-20 28 20v83M1372 149v-40h46v40" />
    </svg>
  </div>
);

const FeaturesSection = () => {
  const { on } = useSite();
  const [headRef, headSeen] = useSeen();
  const [gridRef, gridSeen] = useSeen();
  const features = FEATURES.filter((f) => !f.feature || on(f.feature));

  return (
    <section className="why" aria-labelledby="why-title">
      <Backdrop />
      <div className="why-wrap">
        <header ref={headRef} className={`why-head ${headSeen ? "is-in" : ""}`}>
          <p className="why-eyebrow"><span aria-hidden="true" className="why-rule" /><span>Why ApnaGhar</span><span aria-hidden="true" className="why-rule is-right" /></p>
          <h2 id="why-title" className="why-title"><span>A Smarter Way to Find Your</span> <em>Dream Home</em></h2>
          <p className="why-sub">Everything you need for a smarter, safer and simpler property journey.</p>
        </header>

        <ul ref={gridRef} className={`why-grid ${gridSeen ? "is-in" : ""}`} data-count={features.length}>
          {features.map(({ icon: Icon, title, text, action, to }, i) => (
            <li key={title} style={{ "--why-delay": `${i * 70}ms` }}>
              <Link to={to} className="why-card">
                <span className="why-icon"><Icon size={24} strokeWidth={1.8} aria-hidden="true" /></span>
                <span className="why-body">
                  <h3>{title}</h3>
                  <span className="why-text">{text}</span>
                  <span className="why-action"><span>{action}</span><ArrowRight size={15} aria-hidden="true" /></span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
};

export default FeaturesSection;
