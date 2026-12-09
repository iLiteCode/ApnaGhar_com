// import { Link } from "react-router-dom";
// import React, { useEffect, useState } from "react";

// const Adviser = ({ data }) => {
//   const [propertyCounts, setPropertyCounts] = useState({
//     Owner: 0,
//     Broker: 0,
//     Developer: 0,
//   });
//   const [ownerPropertyCount, setOwnerPropertyCount] = useState(0);
//   const [agentPropertyCount, setAgentPropertyCount] = useState(0);
//   const [builderPropertyCount, setBuilderPropertyCount] = useState(0);
//   const [upcomingProjectCount, setUpcomingProjectCount] = useState(0);
//   const [rawCounts, setRawCounts] = useState({
//     owner: 0,
//     agent: 0,
//     builder: 0,
//   });

//   const fetchCounts = async () => {
//     try {
//       if (data && data.status === 1 && Array.isArray(data.data)) {
//         const {
//           owner_property_count,
//           agent_property_count,
//           builder_property_count,
//         } = data;

//         animateCount(owner_property_count, setOwnerPropertyCount);
//         animateCount(agent_property_count, setAgentPropertyCount);
//         animateCount(builder_property_count, setBuilderPropertyCount);
//         animateCount(20, setUpcomingProjectCount); 
//       }
//     } catch (error) {
//       console.error("Error fetching property counts:", error);
//     }
//   };

//   useEffect(() => {
//     fetchCounts();
//   }, [data]);

//   const animateCount = (target, setFn) => {
//     let count = 0;
//     const maxDisplay = target > 50 ? 50 : target;

//     const interval = setInterval(() => {
//       count++;
//       if (count >= maxDisplay) {
//         clearInterval(interval);
//         setFn(target > 50 ? "50+" : target);
//       } else {
//         setFn(count);
//       }
//     }, 50);
//   };

//   return (
//     <div className="bg-white py-6">
//       <div className="max-w-9xl mx-auto px-10">
//         <h2 className="text-2xl sm:text-4xl text-gray-900 ">Select Category</h2>
//         <p className="text-gray-500 mb-8 text-[18px]">
//           Go from browsing to buying
//         </p>
//         {/* adviser Grid */}
//         <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-8">
//           {/* adviser 1 */}
//           <Link
//             to={`/advisordashboard?label=Owner`}
//             className="flex items-center bg-slate-100 rounded-2xl 
//             transform hover:scale-105 p-3 no-underline text-gray-800 hover:no-underline"
//           >
//             <div
//               className="w-1/3
//             "
//             >
//               <div className="w-full h-16 mb-2">
//                 <img
//                   src="/image/commercial.jpg"
//                   alt="Buying property"
//                   className="w-full h-full object-cover rounded-2xl"
//                 />
//               </div>
//               <div className="flex space-x-2">
//                 <div className="w-full h-16">
//                   <img
//                     src="/image/commercial.jpg"
//                     alt="Buying property"
//                     className="w-full h-full object-cover rounded-2xl"
//                   />
//                 </div>
//                 <div className="w-full h-16">
//                   <img
//                     src="/image/commercial.jpg"
//                     alt="Buying property"
//                     className="w-full h-full object-cover rounded-2xl"
//                   />
//                 </div>
//               </div>
//             </div>
//             <div className="ml-4 w-1/2">
//               <h3 className="text-3xl font-semibold text-rose-800 mb-2">
//                 {ownerPropertyCount}
//               </h3>
//               <p className="text-md text-gray-600 font-bold">Owner</p>
//               <p className="text-lg my-text flex items-center">
//                 Explore <span className="ml-2 text-rose-800">&#8594;</span>
//               </p>
//             </div>
//           </Link>

//           {/* adviser 2 */}
//           {/* <Link
//             to={`/advisordashboard?label=Agent`}
//             className="flex items-center bg-slate-100 rounded-2xl  transform hover:scale-105 p-3 no-underline text-gray-800 hover:no-underline"
//           >
//             <div className="w-1/3">
//               <div className="w-full h-16 mb-2">
//                 <img
//                   src="/image/leasing.jpg"
//                   alt="Leasing property"
//                   className="w-full h-full object-cover rounded-2xl"
//                 />
//               </div>
//               <div className="flex space-x-2">
//                 <div className="w-1/2 h-16">
//                   <img
//                     src="/image/leasing.jpg"
//                     alt="Leasing property"
//                     className="w-full h-full object-cover rounded-2xl"
//                   />
//                 </div>
//                 <div className="w-1/2 h-16">
//                   <img
//                     src="/image/leasing.jpg"
//                     alt="Leasing property"
//                     className="w-full h-full object-cover rounded-2xl"
//                   />
//                 </div>
//               </div>
//             </div>
//             <div className="ml-4 w-1/2">
//               <h3 className="text-3xl font-semibold text-rose-800 mb-2">
//                 {agentPropertyCount}
//               </h3>
//               <p className="text-md text-gray-600 font-bold">Agent</p>
//               <p className="text-lg my-text flex items-center">
//                 Explore <span className="ml-2 text-rose-800">&#8594;</span>
//               </p>
//             </div>
//           </Link> */}

//           {/* adviser 3 */}
//           <Link
//             to={`/advisordashboard?label=Builder`}
//             className="flex items-center bg-slate-100 rounded-2xl transform hover:scale-105 p-3 no-underline text-gray-800 hover:no-underline"
//           >
//             <div className="w-1/3">
//               <div className="w-full h-16 mb-2">
//                 <img
//                   src="/image/plots.jpg"
//                   alt="Buy Plots/Land"
//                   className="w-full h-full object-cover rounded-2xl"
//                 />
//               </div>
//               <div className="flex space-x-2">
//                 <div className="w-1/2 h-16">
//                   <img
//                     src="/image/plots.jpg"
//                     alt="Buy Plots/Land"
//                     className="w-full h-full object-cover rounded-2xl"
//                   />
//                 </div>
//                 <div className="w-1/2 h-16">
//                   <img
//                     src="/image/plots.jpg"
//                     alt="Buy Plots/Land"
//                     className="w-full h-full object-cover rounded-2xl"
//                   />
//                 </div>
//               </div>
//             </div>
//             <div className="ml-4 w-1/2">
//               <h3 className="text-3xl font-semibold text-rose-800 mb-2">
//                 {builderPropertyCount}
//               </h3>
//               <p className="text-md text-gray-600 font-bold">Builders</p>
//               <p className="text-lg my-text flex items-center">
//                 Explore <span className="ml-2 text-rose-800">&#8594;</span>
//               </p>
//             </div>
//           </Link>


//           {/* adviser 3 - Upcoming Projects */}

// <Link
//   to={`/advisordashboard?label=Builder`}
//   className="flex items-center bg-slate-100 rounded-2xl transform hover:scale-105 p-3 no-underline text-gray-800 hover:no-underline"
// >
//   <div className="w-1/3">

//     <div className="w-full h-16 mb-2">
//       <img
//         src="/image/BuilderProject.jpg"
//         alt="Upcoming Projects"
//         className="w-full h-full object-cover rounded-2xl"
//       />
//     </div>

//     <div className="flex gap-2">

//       <div className="w-1/2 h-16">
//         <img
//           src="/image/BuilderProject.jpg"
//           alt=""
//           className="w-full h-full object-cover rounded-2xl"
//         />
//       </div>

//       <div className="w-1/2 h-16">
//         <img
//           src="/image/BuilderProject.jpg"
//           alt=""
//           className="w-full h-full object-cover rounded-2xl"
//         />
//       </div>

//     </div>

//   </div>

//   <div className="ml-4 w-1/2">

//   <h3 className="text-3xl font-semibold text-rose-800 mb-2">
//   {upcomingProjectCount}{typeof upcomingProjectCount === "number" && upcomingProjectCount === 20 ? "+" : ""}
// </h3>

//     <p className="text-md text-gray-700 font-bold">
//       Upcoming Projects
//     </p>

//     <p className="text-lg my-text flex items-center">
//       Explore
//       <span className="ml-2 text-rose-800">
//         →
//       </span>
//     </p>

//   </div>

// </Link>
//         </div>
//       </div>
//     </div>
//   );
// };

// export default Adviser;


// ============================================================================================================

import { Link } from "react-router-dom";
import React, { useEffect, useRef, useState } from "react";
import { LayoutGrid, Home, Building2, Rocket, ArrowRight } from "lucide-react";
import "./categoryCards.css";

const prefersReducedMotion = () =>
  typeof window !== "undefined" &&
  window.matchMedia &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Count-up that only runs once `active` (section visible) and a real number exists.
const useCountUp = (target, active) => {
  const [value, setValue] = useState(0);
  useEffect(() => {
    if (!active || typeof target !== "number") return undefined;
    if (prefersReducedMotion() || target === 0) {
      setValue(target);
      return undefined;
    }
    let raf;
    const start = performance.now();
    const dur = 1100;
    const tick = (now) => {
      const p = Math.min((now - start) / dur, 1);
      setValue(Math.round(target * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, active]);
  return value;
};

const toCount = (v) => {
  const n = Number(v);
  return v !== undefined && v !== null && v !== "" && Number.isFinite(n) && n >= 0 ? n : null;
};

const CategoryCard = ({ to, Icon, count, title, desc, image, alt, delay, visible, state }) => {
  const shown = useCountUp(count, visible);
  return (
    <Link
      to={to}
      className="cc-card cc-reveal"
      style={{ transitionDelay: visible ? `${delay}ms` : "0ms" }}
      aria-label={`${title}. ${desc}. Explore`}
    >
      <div className="cc-body">
        <span className="cc-icon" aria-hidden="true">
          <Icon size={24} strokeWidth={2.1} />
        </span>
        {state === "loading" ? (
          <span className="cc-count is-loading" aria-hidden="true" />
        ) : state === "ready" ? (
          <span className="cc-count">{shown.toLocaleString("en-IN")}</span>
        ) : null}
        <h3 className="cc-name">{title}</h3>
        <p className="cc-desc">{desc}</p>
        <span className="cc-btn">
          Explore <ArrowRight size={16} aria-hidden="true" />
        </span>
      </div>
      <div className="cc-media" aria-hidden="true">
        <div className="cc-img-clip">
          <img src={image} alt={alt} loading="lazy" decoding="async" width="380" height="285" />
        </div>
        <svg className="cc-curve" viewBox="0 0 100 100" preserveAspectRatio="none">
          <defs>
            <linearGradient id="ccStroke" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0" stopColor="#E50946" />
              <stop offset="1" stopColor="#F8A5C2" />
            </linearGradient>
          </defs>
          <path d="M22 0 C-2 25 -2 75 22 100" fill="none" stroke="url(#ccStroke)" strokeWidth="5" vectorEffect="non-scaling-stroke" />
        </svg>
      </div>
    </Link>
  );
};

// data = existing home API `user_type_property_count` ({} while loading).
// The home API exposes no upcoming-project count, so that card only shows a
// number if the API ever supplies `upcoming_project_count`.
const Adviser = ({ data }) => {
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
      { threshold: 0.15 }
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  // If the home API never answers (failure), stop the skeleton after 8s.
  const [timedOut, setTimedOut] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setTimedOut(true), 8000);
    return () => clearTimeout(t);
  }, []);

  const loaded = !!data && data.status === 1;
  const failed = timedOut || (!!data && data.status === 0);
  const stateFor = (n) => (loaded && n !== null ? "ready" : failed || (loaded && n === null) ? "none" : "loading");
  const owner = toCount(data && data.owner_property_count);
  const builder = toCount(data && data.builder_property_count);
  const upcoming = toCount(data && data.upcoming_project_count);
  // Upcoming has no API count: don't show a skeleton forever.
  const upcomingState = loaded && upcoming !== null ? "ready" : "none";

  return (
    <div className="bg-white py-6">
      <div className="max-w-9xl mx-auto px-4 sm:px-6 lg:px-10">
        <section ref={ref} className={`cc-section${visible ? " cc-in" : ""}`} aria-labelledby="cc-heading">
          {/* shared clip path for the curved image edge (objectBoundingBox units) */}
          <svg width="0" height="0" style={{ position: "absolute" }} aria-hidden="true" focusable="false">
            <clipPath id="ccCurve" clipPathUnits="objectBoundingBox">
              <path d="M0.22 0 C-0.02 0.25 -0.02 0.75 0.22 1 L1 1 L1 0 Z" />
            </clipPath>
          </svg>

          <div className="cc-waves" aria-hidden="true">
            <svg className="cc-wave" viewBox="0 0 2400 150" preserveAspectRatio="none">
              <path d="M0 80 C200 30 400 130 600 80 S1000 30 1200 80 S1600 130 1800 80 S2200 30 2400 80 V150 H0Z" fill="#FCE7EF" opacity=".7" />
            </svg>
            <svg className="cc-wave cc-wave--2" viewBox="0 0 2400 150" preserveAspectRatio="none">
              <path d="M0 100 C200 60 400 140 600 100 S1000 60 1200 100 S1600 140 1800 100 S2200 60 2400 100 V150 H0Z" fill="#F9D3E0" opacity=".55" />
            </svg>
          </div>

          <div className="cc-head">
            <div>
              <div className="cc-eyebrow cc-reveal">
                <LayoutGrid size={16} strokeWidth={2.4} aria-hidden="true" />
                <span className="cc-label">Explore by Category</span>
                <span className="cc-rule" />
              </div>
              <h2 id="cc-heading" className="cc-title cc-reveal" style={{ transitionDelay: "60ms" }}>
                Find Your Perfect <em>Property Category</em>
              </h2>
              <p className="cc-sub cc-reveal" style={{ transitionDelay: "120ms" }}>
                Choose from top real estate categories to start your property journey.
              </p>
            </div>
            <div className="cc-hand cc-reveal" style={{ transitionDelay: "180ms" }} aria-hidden="true">
              Explore<br />More Options
              <i />
            </div>
          </div>

          <div className="cc-grid">
            <CategoryCard
              to="/advisordashboard?label=Owner"
              Icon={Home}
              count={owner}
              state={stateFor(owner)}
              title="Owner Properties"
              desc="Direct owner listings for better deals."
              image="/image/cat-owner.webp"
              alt="Modern residential apartment"
              delay={240}
              visible={visible}
            />
            <CategoryCard
              to="/advisordashboard?label=Builder"
              Icon={Building2}
              count={builder}
              state={stateFor(builder)}
              title="Builder Projects"
              desc="Explore premium projects from top builders."
              image="/image/cat-builder.webp"
              alt="Premium residential towers"
              delay={360}
              visible={visible}
            />
            <CategoryCard
              to="/upcomingproject"
              Icon={Rocket}
              count={upcoming}
              state={upcomingState}
              title="Upcoming Projects"
              desc="Discover upcoming projects in prime locations."
              image="/image/cat-upcoming.webp"
              alt="Modern architectural building"
              delay={480}
              visible={visible}
            />
          </div>
        </section>
      </div>
    </div>
  );
};

export default Adviser;
