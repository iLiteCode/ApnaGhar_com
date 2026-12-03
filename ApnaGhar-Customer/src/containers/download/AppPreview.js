// Phone mock-ups for the Download App page. Screenshots uploaded in Admin > General Settings are shown as they are;
// otherwise an illustrative interface is drawn (sample content only) and the page labels it as a preview.
import React from "react";
import { Bell, Camera, Check, Heart, Home, IndianRupee, MapPin, MessageSquare, Plus, Search, ShieldCheck, SlidersHorizontal, User } from "lucide-react";
import { abs } from "../../site/siteConfig";

export const SCREENS = [
  { id: "home", label: "Home", icon: Home, text: "Start from your city and jump straight to homes, projects and offers." },
  { id: "search", label: "Property Search", icon: Search, text: "Narrow listings by location, budget, property type and configuration." },
  { id: "details", label: "Property Details", icon: ShieldCheck, text: "Photos, amenities, nearby places and a way to contact the owner." },
  { id: "saved", label: "Saved Properties", icon: Heart, text: "Keep a shortlist and compare the homes you like." },
  { id: "post", label: "Post Property", icon: Plus, text: "List a property with its details and photos." },
  { id: "profile", label: "User Profile", icon: User, text: "Your listings, enquiries, scheduled visits and subscription." },
];

const img = (name) => `${process.env.PUBLIC_URL || ""}/image/app/${name}.webp`;

const Photo = ({ name, className = "" }) => <img className={`agd-s-photo ${className}`} src={img(name)} alt="" loading="lazy" decoding="async" width="480" height="320" />;

const Listing = ({ photo, title, place }) => (
  <div className="agd-s-listing">
    <Photo name={photo} />
    <div className="agd-s-listing-body">
      <b>{title}</b>
      <span><MapPin size={9} /> <span>{place}</span></span>
    </div>
    <Heart size={12} className="agd-s-heart" />
  </div>
);

const Bar = ({ icon: Icon, text }) => <div className="agd-s-search"><Icon size={11} /><span>{text}</span><SlidersHorizontal size={11} /></div>;

const BODY = {
  home: () => (<>
    <div className="agd-s-hello"><span>Find your next home</span><Bell size={13} /></div>
    <Bar icon={Search} text="Search city or locality" />
    <div className="agd-s-chips"><i className="on">Buy</i><i>Rent</i><i>Projects</i></div>
    <div className="agd-s-banner"><Photo name="city" /><b>New residential projects</b></div>
    <Listing photo="house" title="3 BHK Independent House" place="Sample locality" />
    <Listing photo="interior" title="1 BHK Apartment" place="Sample locality" />
  </>),
  search: () => (<>
    <Bar icon={MapPin} text="Choose a location" />
    <div className="agd-s-chips"><i className="on">Apartment</i><i>2 BHK</i><i>Budget</i></div>
    <div className="agd-s-map"><span className="pin a"><IndianRupee size={9} /></span><span className="pin b"><IndianRupee size={9} /></span><span className="pin c"><MapPin size={10} /></span></div>
    <Listing photo="villa" title="4 BHK Villa" place="Sample locality" />
    <Listing photo="interior" title="2 BHK Apartment" place="Sample locality" />
  </>),
  details: () => (<>
    <Photo name="villa" className="agd-s-cover" />
    <div className="agd-s-title">4 BHK Villa</div>
    <div className="agd-s-muted"><MapPin size={9} /> <span>Sample locality</span></div>
    <div className="agd-s-badges"><i><ShieldCheck size={9} /> <span>Verified</span></i><i><span>Zero brokerage</span></i></div>
    <div className="agd-s-facts"><span><b>4</b>Beds</span><span><b>3</b>Baths</span><span><b>2</b>Parking</span></div>
    <div className="agd-s-lines"><i /><i /><i className="short" /></div>
    <div className="agd-s-cta"><MessageSquare size={11} /> <span>Contact Owner</span></div>
  </>),
  saved: () => (<>
    <div className="agd-s-hello"><span>Saved Properties</span><Heart size={13} /></div>
    <Listing photo="house" title="3 BHK Independent House" place="Sample locality" />
    <Listing photo="villa" title="4 BHK Villa" place="Sample locality" />
    <Listing photo="interior" title="1 BHK Apartment" place="Sample locality" />
    <div className="agd-s-cta ghost"><span>Compare Properties</span></div>
  </>),
  post: () => (<>
    <div className="agd-s-hello"><span>Post Property</span><Plus size={13} /></div>
    <div className="agd-s-chips"><i className="on">Sell</i><i>Rent</i></div>
    {["Property Type", "Location", "Price", "Built-up Area"].map((f) => <div key={f} className="agd-s-field"><small>{f}</small><i /></div>)}
    <div className="agd-s-upload"><Camera size={16} /><span>Add photos</span></div>
    <div className="agd-s-cta"><span>Continue</span></div>
  </>),
  profile: () => (<>
    <div className="agd-s-avatar"><User size={22} /></div>
    <div className="agd-s-title center">Your account</div>
    {["My Properties", "Saved Searches", "My Enquiries", "Scheduled Site Visits", "My Subscription"].map((r) => <div key={r} className="agd-s-row"><Check size={10} /><span>{r}</span></div>)}
  </>),
};

export const Phone = ({ screen, shot, className = "" }) => {
  const meta = SCREENS.find((s) => s.id === screen);
  const Body = BODY[screen];
  return (
    <div className={`agd-phone ${className}`}>
      <div className="agd-phone-screen">
        <span className="agd-phone-notch" />
        {shot ? <img className="agd-phone-shot" src={abs(shot)} alt={`${meta.label} screen of the ApnaGhar app`} loading="lazy" decoding="async" />
          : (
            <div className="agd-s" role="img" aria-label={`Illustrative preview: ${meta.label}`}>
              <div className="agd-s-top" aria-hidden="true"><span className="agd-s-brand" data-no-translate="">Apna<b>Ghar</b></span></div>
              <div className="agd-s-body" aria-hidden="true"><Body /></div>
              <div className="agd-s-tabs" aria-hidden="true">{[Home, Search, Plus, Heart, User].map((I, i) => <I key={i} size={13} className={["home", "search", "post", "saved", "profile"][i] === screen ? "on" : ""} />)}</div>
            </div>
          )}
      </div>
    </div>
  );
};
