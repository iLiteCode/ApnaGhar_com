// "Download App" landing page. Availability, store links, texts and screenshots are managed in
// Admin > General Settings > Mobile Application and read from /cust_api/app_download.
import React, { useCallback, useEffect, useRef, useState } from "react";
import { Helmet } from "react-helmet";
import { Link } from "react-router-dom";
import {
  BadgeCheck, Bell, Building2, ChevronDown, CirclePlus, Columns3, Download as DownloadIcon, Headset, Heart, House, IndianRupee, KeyRound, MapPin,
  MessagesSquare, Search, ShieldCheck, SlidersHorizontal, UserPlus, Video, BellRing,
} from "lucide-react";
import { useSite } from "../site/siteConfig";
import { useI18n } from "../navfeatures/i18n";
import { Phone, SCREENS } from "./download/AppPreview";
import DownloadCard, { QrCode, STORES, StoreBadge } from "./download/DownloadCard";
import "./download/download.css";

const API = process.env.REACT_APP_API_URL;

const useAppDownload = () => {
  const [state, setState] = useState({ cfg: null, error: false });
  const load = useCallback(() => {
    setState((s) => ({ ...s, error: false }));
    fetch(`${API}/cust_api/app_download`, { cache: "no-store" })
      .then((r) => r.json()).then((d) => { if (!d.data) throw new Error("no data"); setState({ cfg: d.data, error: false }); })
      .catch(() => setState((s) => ({ ...s, error: !s.cfg })));
  }, []);
  useEffect(() => {
    load();
    const seen = () => document.visibilityState === "visible" && load();
    document.addEventListener("visibilitychange", seen);
    return () => document.removeEventListener("visibilitychange", seen);
  }, [load]);
  return { ...state, reload: load };
};

// fades a block in the first time it scrolls into view; without IntersectionObserver it is simply visible
const Reveal = ({ as: Tag = "div", className = "", delay = 0, children, ...rest }) => {
  const ref = useRef(null);
  const [shown, setShown] = useState(() => typeof IntersectionObserver === "undefined");
  useEffect(() => {
    if (shown || !ref.current) return undefined;
    const io = new IntersectionObserver((entries) => { if (entries.some((e) => e.isIntersecting)) setShown(true); }, { rootMargin: "0px 0px -8% 0px" });
    io.observe(ref.current);
    return () => io.disconnect();
  }, [shown]);
  return <Tag ref={ref} className={`agd-reveal ${shown ? "is-in" : ""} ${className}`} style={delay ? { transitionDelay: `${delay}ms` } : undefined} {...rest}>{children}</Tag>;
};

const Heading = ({ id, eyebrow, title, text }) => (
  <Reveal className="agd-heading">
    <p className="agd-eyebrow">{eyebrow}</p>
    <h2 id={id}>{title}</h2>
    {text && <p>{text}</p>}
  </Reveal>
);

// [icon, title, description, website feature switch]
const FEATURES = [
  [Search, "Smart Property Search", "Search by city and locality and see matching homes quickly."],
  [KeyRound, "Buy and Rent Properties", "Browse listings for sale and for rent in one place."],
  [IndianRupee, "Zero Brokerage", "Deal with owners and builders without paying a brokerage."],
  [BadgeCheck, "Verified Property Listings", "Listings are reviewed by our team, and checked ones carry a Verified mark."],
  [MessagesSquare, "Direct Owner Contact", "View contact details and send enquiries to the person who listed."],
  [Building2, "New Residential Projects", "Explore projects from builders with their configurations."],
  [Heart, "Save Favourite Properties", "Shortlist the homes you like and return to them later.", "saved_properties"],
  [Columns3, "Property Comparison", "Compare up to four listings side by side.", "comparison"],
  [Video, "Virtual Property Tours", "Book a virtual tour and view a home from where you are.", "virtual_tours"],
  [Bell, "Property Alerts", "Get notifications about your enquiries, listings and visits.", "notifications"],
  [SlidersHorizontal, "Advanced Property Filters", "Filter by budget, property type, configuration and more."],
  [CirclePlus, "Easy Property Posting", "List your property with details and photos in guided steps.", "property_posting"],
];

const TRUST = [
  [IndianRupee, "Zero Brokerage", "No brokerage between you and the owner."],
  [MessagesSquare, "Direct Communication", "Speak to the person who listed the property."],
  [ShieldCheck, "Secure Account Access", "Sign in with a one-time code or your password."],
  [BadgeCheck, "Verified Listings", "Our team reviews listings before they are published."],
  [MapPin, "Convenient Property Search", "Search by location and see what is nearby."],
  [Headset, "Customer Support", "Reach our team from the Contact Us page."],
];

const BENEFITS = ["Zero Brokerage", "Verified Properties", "Direct Owner Connections", "Smart Property Search"];

const faqs = (cfg) => {
  const live = cfg?.status === "live";
  const paused = cfg?.status === "unavailable";
  const store = (p) => {
    const name = p === "android" ? "Android" : "iPhone";
    if (paused) return "App downloads are temporarily unavailable. Please check back soon.";
    if (live && cfg.platforms[p].available) return p === "android" ? "Yes. The Android app is available on Google Play. Use the Google Play button on this page." : "Yes. The iPhone app is available on the App Store. Use the App Store button on this page.";
    return `The ${name} app is not available yet. ${cfg?.notify.enabled ? "You can register on this page to be notified." : "Please check this page again later."}`;
  };
  const link = () => {
    if (live && cfg.send_link.enabled && (cfg.send_link.sms || cfg.send_link.email)) return "Use the form at the top of this page to send the link to yourself, or open the store directly with the buttons.";
    if (live) return "Open the store directly with the download buttons on this page.";
    if (paused) return "Download links cannot be sent while downloads are temporarily unavailable.";
    return cfg?.notify.enabled ? "The app is not released yet. Register your mobile number on this page and we will contact you when it is available." : "The app is not released yet. Download links will be offered on this page after launch.";
  };
  return [
    ["Is the ApnaGhar app free to download?", live ? "Check the price shown on the store listing before installing. Some ApnaGhar services, such as additional contact views, are part of paid plans." : "The app is not available for download at the moment. Browsing properties on the website is free; some services, such as additional contact views, are part of paid plans."],
    ["Is the app available for Android?", store("android")],
    ["Is the app available for iPhone?", store("ios")],
    ["How can I receive the download link?", link()],
    ["Can I use my existing ApnaGhar account?", live ? "Sign in with the same mobile number or e-mail address you use on the website." : "Your ApnaGhar account works on the website today. Keep using the same mobile number or e-mail address."],
    ["Can I post properties using the app?", live ? "Property posting is part of ApnaGhar. You can always post from the website as well." : "You can post properties on the ApnaGhar website today."],
    ["How can I contact customer support?", "Use the Contact Us page on this website.", true],
  ];
};

// splits "The Android app is not available yet. ..." style answers into whole sentences so each one can be translated
const Sentences = ({ text }) => text.split(/(?<=\.)\s+/).map((s, i) => <React.Fragment key={s}>{i > 0 && " "}<span>{s}</span></React.Fragment>);

const Faq = ({ cfg }) => {
  const [open, setOpen] = useState(0);
  return (
    <div className="agd-faq">
      {faqs(cfg).map(([q, a, support], i) => (
        <div key={q} className={`agd-faq-item ${open === i ? "is-open" : ""}`}>
          <h3>
            <button type="button" id={`agd-q-${i}`} aria-expanded={open === i} aria-controls={`agd-a-${i}`} onClick={() => setOpen(open === i ? -1 : i)}>
              <span>{q}</span><ChevronDown size={18} aria-hidden="true" />
            </button>
          </h3>
          <div className="agd-faq-panel" id={`agd-a-${i}`} role="region" aria-labelledby={`agd-q-${i}`}>
            <div>
              <p><Sentences text={a} /></p>
              {support && cfg && (
                <p className="agd-faq-support">
                  <Link to="/contact-us">Contact Us</Link>
                  {cfg.support.phone && <a href={`tel:${cfg.support.phone}`} data-no-translate="">{cfg.support.phone}</a>}
                  {cfg.support.email && <a href={`mailto:${cfg.support.email}`} data-no-translate="">{cfg.support.email}</a>}
                </p>
              )}
            </div>
          </div>
        </div>
      ))}
    </div>
  );
};

const Showcase = ({ previews }) => {
  const [active, setActive] = useState("home");
  const index = SCREENS.findIndex((s) => s.id === active);
  const meta = SCREENS[index];
  const move = (e) => {
    const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
    if (!step) return;
    e.preventDefault();
    const next = SCREENS[(index + step + SCREENS.length) % SCREENS.length].id;
    setActive(next);
    document.getElementById(`agd-tab-${next}`)?.focus();
  };
  return (
    <div className="agd-showcase">
      <div className="agd-tabs" role="tablist" aria-label="App screens" onKeyDown={move}>
        {SCREENS.map(({ id, label, icon: Icon }) => (
          <button key={id} id={`agd-tab-${id}`} type="button" role="tab" aria-selected={active === id} aria-controls="agd-screen" tabIndex={active === id ? 0 : -1} onClick={() => setActive(id)}>
            <Icon size={16} aria-hidden="true" /><span>{label}</span>
          </button>
        ))}
      </div>
      <div className="agd-stage" id="agd-screen" role="tabpanel" aria-labelledby={`agd-tab-${active}`}>
        <div className="agd-stage-phone" key={active}><Phone screen={active} shot={previews?.[active]} /></div>
        <div className="agd-stage-text" key={`${active}-text`}>
          <h3>{meta.label}</h3>
          <p>{meta.text}</p>
          <p className="agd-note">{previews?.[active] ? "App screenshot" : "Illustrative preview with sample content. The released app may look different."}</p>
        </div>
      </div>
    </div>
  );
};

const Download = () => {
  const { cfg, error, reload } = useAppDownload();
  const { on } = useSite();
  const { lang } = useI18n();
  useEffect(() => { window.scrollTo({ top: 0 }); }, []);

  const live = cfg?.status === "live";
  const shots = cfg?.previews || {};
  const heading = (cfg?.hero_heading || "").split("\n").map((s) => s.trim()).filter(Boolean);
  const [first, ...second] = heading.length ? heading : ["Find Your Perfect Home.", "Anytime. Anywhere."];
  const available = live ? ["android", "ios"].filter((p) => cfg.platforms[p].available) : [];
  const anyShot = ["home", "search", "details"].some((s) => shots[s]);

  const toForm = () => {
    const card = document.getElementById("get-the-app");
    if (!card) return;
    card.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    document.getElementById("agd-mobile")?.focus({ preventScroll: true });
  };

  return (
    <main className="agd">
      <Helmet>
        <title>Download the ApnaGhar App | ApnaGhar</title>
        <meta name="description" content="Discover properties, connect with owners and explore new projects with the ApnaGhar mobile app." />
      </Helmet>

      <section className="agd-hero" aria-labelledby="agd-title">
        <div className="agd-wrap agd-hero-grid">
          <div className="agd-hero-copy">
            <p className="agd-eyebrow agd-in">YOUR DREAM HOME. ONE TAP AWAY.</p>
            <h1 id="agd-title" className="agd-in" style={{ animationDelay: "80ms" }}>
              <span>{first}</span>{second.length > 0 && <span className="agd-accent">{second.join(" ")}</span>}
            </h1>
            <p className="agd-sub agd-in" style={{ animationDelay: "160ms" }}>{cfg?.hero_description || "Discover properties, connect with owners, explore new projects and manage your property journey with the ApnaGhar mobile app."}</p>
            <ul className="agd-benefits agd-in" style={{ animationDelay: "220ms" }}>
              {BENEFITS.map((b) => <li key={b}><BadgeCheck size={17} aria-hidden="true" /><span>{b}</span></li>)}
            </ul>
            <div className="agd-in" style={{ animationDelay: "300ms" }}><DownloadCard cfg={cfg} error={error} onRetry={reload} lang={lang} /></div>
          </div>

          <div className="agd-hero-art">
            <div className="agd-blob a" aria-hidden="true" /><div className="agd-blob b" aria-hidden="true" />
            <div className="agd-phones">
              <Phone screen="search" shot={shots.search} className="agd-phone-left" />
              <Phone screen="home" shot={shots.home} className="agd-phone-main" />
              <Phone screen="details" shot={shots.details} className="agd-phone-right" />
              <div className="agd-chip c1"><ShieldCheck size={16} aria-hidden="true" /><span>Verified Property</span></div>
              <div className="agd-chip c2"><IndianRupee size={16} aria-hidden="true" /><span>Zero Brokerage</span></div>
              <div className="agd-chip c3"><MapPin size={16} aria-hidden="true" /><span>Location Search</span></div>
              <div className="agd-chip c4"><Heart size={16} aria-hidden="true" /><span>Saved Property</span></div>
              <div className="agd-float-card" aria-hidden="true">
                <img src={`${process.env.PUBLIC_URL || ""}/image/app/house.webp`} alt="" width="64" height="48" />
                <div><b>3 BHK House</b><small>Sample listing</small></div>
              </div>
            </div>
            <p className="agd-note agd-preview-note">{anyShot ? "App screens" : "App preview: illustrative screens with sample content."}</p>
          </div>
        </div>
      </section>

      {live && cfg.qr_enabled && available.length > 0 && (
        <section className="agd-section agd-qr-section" aria-labelledby="agd-qr-title">
          <div className="agd-wrap">
            <Reveal className="agd-qr-box">
              <div>
                <h2 id="agd-qr-title">Scan to Download</h2>
                <p>Scan the QR code with your phone camera to get the ApnaGhar app.</p>
              </div>
              <div className="agd-qr-list">
                {available.map((p) => (
                  <figure key={p}>
                    <QrCode url={cfg.platforms[p].url} label={`QR code for the ${STORES[p].store} listing`} />
                    <figcaption><a href={cfg.platforms[p].url} target="_blank" rel="noopener noreferrer"><span>{STORES[p].name}</span> · <span data-no-translate="">{STORES[p].store}</span></a></figcaption>
                  </figure>
                ))}
              </div>
            </Reveal>
          </div>
        </section>
      )}

      <section className="agd-section" aria-labelledby="agd-features">
        <div className="agd-wrap">
          <Heading id="agd-features" eyebrow="Features" title="Everything You Need, In One App"
            text={live ? "What you can do with ApnaGhar." : "These are ApnaGhar features you can use on the website today. The mobile app is not released yet."} />
          <ul className="agd-grid agd-features">
            {FEATURES.filter(([, , , flag]) => !flag || on(flag)).map(([Icon, title, text], i) => (
              <Reveal as="li" key={title} delay={(i % 4) * 60}><div className="agd-feature"><span className="agd-icon"><Icon size={21} aria-hidden="true" /></span><h3>{title}</h3><p>{text}</p></div></Reveal>
            ))}
          </ul>
        </div>
      </section>

      <section className="agd-section agd-tint" aria-labelledby="agd-screens">
        <div className="agd-wrap">
          <Heading id="agd-screens" eyebrow="App showcase" title="A closer look at the screens" text="Choose a screen to preview it." />
          <Reveal><Showcase previews={shots} /></Reveal>
        </div>
      </section>

      <section className="agd-section" aria-labelledby="agd-how">
        <div className="agd-wrap">
          <Heading id="agd-how" eyebrow="How it works" title="Three simple steps" />
          <ol className="agd-steps">
            {[[DownloadIcon, "Download the App", live ? "Install ApnaGhar from the store for your phone." : "Downloads will become available after launch."],
              [UserPlus, "Create Your Account", "Register with your mobile number or e-mail address."],
              [House, "Find Your Dream Property", "Search, shortlist and contact the owner directly."]].map(([Icon, title, text], i) => (
                <Reveal as="li" key={title} delay={i * 110}><span className="agd-step-icon"><Icon size={24} aria-hidden="true" /><b data-no-translate="">{i + 1}</b></span><h3>{title}</h3><p>{text}</p></Reveal>
            ))}
          </ol>
        </div>
      </section>

      <section className="agd-section agd-tint" aria-labelledby="agd-why">
        <div className="agd-wrap">
          <Heading id="agd-why" eyebrow="Trust" title="Why Choose ApnaGhar?" />
          <ul className="agd-grid agd-trust">
            {TRUST.map(([Icon, title, text], i) => (
              <Reveal as="li" key={title} delay={(i % 3) * 70}><div className="agd-feature is-row"><span className="agd-icon"><Icon size={20} aria-hidden="true" /></span><div><h3>{title}</h3><p>{text}</p></div></div></Reveal>
            ))}
          </ul>
        </div>
      </section>

      <section className="agd-section" aria-labelledby="agd-faq-title">
        <div className="agd-wrap agd-narrow">
          <Heading id="agd-faq-title" eyebrow="FAQ" title="Frequently Asked Questions" />
          <Faq cfg={cfg} />
        </div>
      </section>

      <section className="agd-cta" aria-labelledby="agd-cta-title">
        <Reveal className="agd-wrap agd-cta-inner">
          <h2 id="agd-cta-title">Your Next Home Is Just a Tap Away.</h2>
          <p>Explore a smarter way to discover your next property with ApnaGhar.</p>
          <div className="agd-cta-actions">
            {available.map((p) => <a key={p} className="agd-btn agd-btn-light" href={cfg.platforms[p].url} target="_blank" rel="noopener noreferrer"><DownloadIcon size={17} aria-hidden="true" /><span>{p === "android" ? "Download for Android" : "Download for iOS"}</span></a>)}
            {cfg?.status === "coming_soon" && cfg.notify.enabled && <button type="button" className="agd-btn agd-btn-light" onClick={toForm}><BellRing size={17} aria-hidden="true" /><span>Notify Me at Launch</span></button>}
            {live && available.length < 2 && <span className="agd-btn agd-btn-ghost is-off">{available[0] === "android" ? "iOS app coming soon" : "Android app coming soon"}</span>}
            <Link className="agd-btn agd-btn-ghost" to="/searchdashboard"><Search size={17} aria-hidden="true" /><span>Explore Properties on Website</span></Link>
          </div>
          {cfg && !live && <div className="agd-cta-stores"><StoreBadge platform="android" info={cfg.platforms.android} status={cfg.status} /><StoreBadge platform="ios" info={cfg.platforms.ios} status={cfg.status} /></div>}
        </Reveal>
      </section>
    </main>
  );
};

export default Download;
