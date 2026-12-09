
// import { Link } from "react-router-dom";
// import React, { useState } from "react";

// const ExploreServices = () => {
//   const [type, setType] = useState("");

//   const services = [
//     {
//       image: "/image/plots.jpg",
//       title: "Modern Residences",
//       description: "Beautifully curated residential properties perfect for individuals and families from apartments to villas",
//       link: "/property",
//       propertyType: "Residential",
//       payloadKey: "building_type",
//     },
//     {
//       image: "/image/leasing.jpg",
//       title: "Smart Spaces for Business",
//       description: "Top commercial spaces for offices, retail, and startups.",
//       link: "/property",
//       propertyType: "Commercial",
//       payloadKey: "building_type",
//     },
//     {
//       image: "/image/commercial.jpg",
//       title: "Industrial and Investment Land",
//       description: "Warehouses, industrial plots, and raw land - perfect for factories, logistics, or future projects.",
//       link: "/property",
//       propertyType: "Buy",
//       payloadKey: "property_category_type",
//     },
//     {
//       image: "/image/pgpg.jpg",
//       title: "PG and Co-living",
//       description: "Affordable and community-style living for students and working professionals with shared amenities.",
//       link: "/property",
//       propertyType: "PG/Co-living",
//       payloadKey: "property_category_type",
//     }
//   ];

//   return (
//     <div className="bg-white py-8">
//       <div className="max-w-9xl mx-auto px-10">
//         <h2 className="text-2xl sm:text-4xl text-gray-900">
//           Explore our services
//         </h2>
//         <p className="text-gray-500 text-[18px]">Go from browsing to buying</p>

//         {/* Services Grid */}
//         <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-2 gap-8 ">
//           {services.map((service, index) => (
//             <Link
//               key={index}
//               to={{
//                 pathname: service.link,
//                 state: { propertyType: service.propertyType },
//               }}
//               className="flex items-center bg-white rounded-2xl border border-gray-300 transform hover:scale-105 p-3 no-underline text-gray-800 hover:no-underline"
//             >
//               {/* Images Section - Left Side */}
//               <div className="w-1/3">
//                 <div className="w-full h-20 mb-2">
//                   <img
//                     src={service.image}
//                     alt={service.title}
//                     className="w-full h-full object-cover rounded-md"
//                   />
//                 </div>

//                 {/* Vertical Images */}
//                 <div className="flex space-x-2">
//                   <div className="w-1/2 h-12">
//                     <img
//                       src={service.image}
//                       alt={service.title}
//                       className="w-full h-full object-cover rounded-md"
//                     />
//                   </div>
//                   <div className="w-1/2 h-12">
//                     <img
//                       src={service.image}
//                       alt={service.title}
//                       className="w-full h-full object-cover rounded-md"
//                     />
//                   </div>
//                 </div>
//               </div>

//               {/* Text Section - Right Side */}
//               <div className="ml-4 w-1/2">
//                 <h3 className="text-lg font-semibold text-gray-800 mb-2">
//                   {service.title}
//                 </h3>
//                 <p className="text-base text-gray-600">{service.description}</p>
//               </div>
//             </Link>
//           ))}
//         </div>
//       </div>
//     </div>
//   );
// };

// export default ExploreServices;



// ==============================


import { Link } from "react-router-dom";
import React, { useEffect, useRef, useState } from "react";
import { ConciergeBell, Home, Building2, Factory, Users, ArrowRight } from "lucide-react";
import "./serviceCards.css";

// Navigation unchanged: every card goes to /property with state.propertyType,
// which PropertyDashboard turns into the matching filter.
const SERVICES = [
  {
    image: "/image/svc-residential.webp",
    alt: "Modern residential villa",
    title: "Modern Residences",
    description: "Beautifully curated residential properties perfect for individuals and families from apartments to villas.",
    cta: "Explore Residences",
    link: "/property",
    propertyType: "Residential",
    Icon: Home,
  },
  {
    image: "/image/svc-commercial.webp",
    alt: "Modern glass commercial towers",
    title: "Smart Spaces for Business",
    description: "Top commercial spaces for offices, retail, and startups.",
    cta: "Explore Commercial",
    link: "/property",
    propertyType: "Commercial",
    Icon: Building2,
  },
  {
    image: "/image/svc-land.webp",
    alt: "Open investment land",
    title: "Industrial and Investment Land",
    description: "Warehouses, industrial plots, and raw land - perfect for factories, logistics, or future projects.",
    cta: "Explore Land",
    link: "/property",
    propertyType: "Plot/Land",
    Icon: Factory,
  },
  {
    image: "/image/svc-pg.webp",
    alt: "Furnished co-living interior",
    title: "PG and Co-living",
    description: "Affordable and community-style living for students and working professionals with shared amenities.",
    cta: "Explore PG",
    link: "/property",
    propertyType: "PG/Co-living",
    Icon: Users,
  },
];

const prefersReducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const ServiceCard = React.memo(({ service, delay }) => {
  const { Icon } = service;
  return (
    <Link
      to={{ pathname: service.link, state: { propertyType: service.propertyType } }}
      className="sv-card sv-reveal"
      style={{ transitionDelay: `${delay}ms` }}
      aria-label={`${service.title}. ${service.cta}`}
    >
      <div className="sv-body">
        <span className="sv-icon" aria-hidden="true">
          <Icon size={24} strokeWidth={2.1} />
        </span>
        <h3 className="sv-name">{service.title}</h3>
        <p className="sv-desc">{service.description}</p>
        <span className="sv-btn">
          {service.cta} <ArrowRight size={16} aria-hidden="true" />
        </span>
      </div>
      <div className="sv-media" aria-hidden="true">
        <div className="sv-img-clip">
          <img src={service.image} alt={service.alt} loading="lazy" decoding="async" width="320" height="240" />
        </div>
        <svg className="sv-curve" viewBox="0 0 100 100" preserveAspectRatio="none">
          <defs>
            <linearGradient id="svStroke" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#E50946" />
              <stop offset="1" stopColor="#F8A5C2" />
            </linearGradient>
          </defs>
          <path d="M18 0 C-4 30 34 62 10 100" fill="none" stroke="url(#svStroke)" strokeWidth="5" vectorEffect="non-scaling-stroke" />
        </svg>
      </div>
    </Link>
  );
});

const ExploreServices = () => {
  const ref = useRef(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    if (typeof IntersectionObserver === "undefined" || prefersReducedMotion()) {
      setVisible(true);
      return undefined;
    }
    const io = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          setVisible(true);
          io.disconnect();
        }
      },
      { threshold: 0.12 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <div className="bg-white py-8">
      <div className="max-w-9xl mx-auto px-4 sm:px-6 lg:px-10">
        <section ref={ref} className={`sv-section${visible ? " sv-in" : ""}`} aria-labelledby="sv-heading">
          <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true" focusable="false">
            <clipPath id="svCurve" clipPathUnits="objectBoundingBox">
              <path d="M0.18 0 C-0.04 0.3 0.34 0.62 0.1 1 L1 1 L1 0 Z" />
            </clipPath>
          </svg>

          <div className="sv-bg" aria-hidden="true">
            <svg className="sv-sky" viewBox="0 0 2400 200" preserveAspectRatio="none">
              <g fill="none" stroke="#E50946" strokeOpacity=".16" strokeWidth="1.5">
                <path d="M0 200V120h40V80h30v40h30V100h36v100 M200 200V90h26V60h30v30h26v110 M360 200V130h50V70h24v60h40v70 M520 200V100h30V50h34v50h30v100 M700 200V140h44V90h28v50h30v60 M860 200V80h30V40h28v40h30v120 M1010 200V120h40V96h36v104 M1160 200V70h28V30h30v40h30v130 M1300 200V130h52V90h30v110 M1460 200V100h32V60h28v40h32v100 M1620 200V120h40V80h30v40h30v80 M1780 200V90h28V50h32v40h28v110 M1940 200V130h46V100h30v100 M2090 200V80h30V44h26v36h30v120 M2250 200V120h40V90h30v110" />
              </g>
            </svg>
            <svg className="sv-wave" viewBox="0 0 2400 140" preserveAspectRatio="none">
              <path d="M0 70 C200 20 400 120 600 70 S1000 20 1200 70 S1600 120 1800 70 S2200 20 2400 70 V140 H0Z" fill="#FCE7EF" opacity=".7" />
            </svg>
            <svg className="sv-wave sv-wave--2" viewBox="0 0 2400 140" preserveAspectRatio="none">
              <path d="M0 95 C200 55 400 135 600 95 S1000 55 1200 95 S1600 135 1800 95 S2200 55 2400 95 V140 H0Z" fill="#F9D3E0" opacity=".5" />
            </svg>
          </div>

          <div className="sv-head">
            <div>
              <div className="sv-eyebrow sv-reveal">
                <span className="sv-dot" aria-hidden="true">
                  <ConciergeBell size={13} strokeWidth={2.4} />
                </span>
                <span className="sv-label">Our Services</span>
                <span className="sv-rule" />
              </div>
              <h2 id="sv-heading" className="sv-title sv-reveal" style={{ transitionDelay: "60ms" }}>
                Explore Premium <em>Real Estate Services</em>
              </h2>
              <p className="sv-sub sv-reveal" style={{ transitionDelay: "120ms" }}>
                From modern homes to commercial spaces — find the perfect property for every need.
              </p>
            </div>
            {/* Same target as before: /property with no propertyType filter. */}
            <Link to={{ pathname: "/property" }} className="sv-all sv-reveal" style={{ transitionDelay: "180ms" }}>
              View All Services
              <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>

          <div className="sv-grid">
            {SERVICES.map((service, index) => (
              <ServiceCard key={service.title} service={service} delay={240 + index * 120} />
            ))}
          </div>
        </section>
      </div>
    </div>
  );
};

export default ExploreServices;
