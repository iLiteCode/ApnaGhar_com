import React, { useState, useEffect } from "react";
import axios from "axios";
import DatePicker from "react-datepicker";
import "react-datepicker/dist/react-datepicker.css";
import { useNavigate } from "react-router-dom";
import Chart from "chart.js/auto";
import { Doughnut } from "react-chartjs-2";
import { Building2, Home, FolderKanban, Activity, CalendarDays, User } from "lucide-react";
import "./dashboard.css";
import { useNavAccess } from "../../NavAccess";
import { PROJECT_SEE, PROPERTY_SEE } from "../../access";
import { visibleMenu } from "../Sidebar/menuConfig";
import { Link } from "react-router-dom";

// ---------------------------------------------------------------------------------------------------------------------
// Presentation helpers. They only animate how an EXISTING value is shown; the final value is always the backend value.
// ---------------------------------------------------------------------------------------------------------------------
const prefersReducedMotion = () =>
  typeof window !== "undefined" && window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Counts up to `target` and ends on exactly `target`.
const useCountUp = (target, ready, duration = 900) => {
  const [value, setValue] = useState(0);
  useEffect(() => {
    const end = Number(target) || 0;
    if (!ready || prefersReducedMotion() || end === 0) {
      setValue(end);
      return undefined;
    }
    let raf;
    const t0 = performance.now();
    const tick = (now) => {
      const p = Math.min((now - t0) / duration, 1);
      setValue(p >= 1 ? end : Math.round(end * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, ready, duration]);
  return value;
};

const KpiCard = ({ icon: Icon, label, value, ready, tone, delay }) => {
  const shown = useCountUp(value, ready);
  return (
    <div
      className="agd-card agd-kpi agd-rise"
      style={{ "--d": `${delay}ms`, "--kpi-grad": tone.grad, "--kpi-soft": tone.soft, "--kpi-shadow": tone.shadow }}
    >
      <div className="agd-kpi-ico"><Icon size={26} strokeWidth={2.2} /></div>
      <div>
        <p className="agd-kpi-num" aria-label={`${label}: ${value}`}>{ready ? shown : "—"}</p>
        <p className="agd-kpi-label">{label}</p>
      </div>
    </div>
  );
};

const TONES = {
  indigo: { grad: "linear-gradient(135deg,#6366f1,#4338ca)", soft: "#eef2ff", shadow: "rgba(79,70,229,.35)" },
  emerald: { grad: "linear-gradient(135deg,#34d399,#059669)", soft: "#ecfdf5", shadow: "rgba(5,150,105,.32)" },
  amber: { grad: "linear-gradient(135deg,#fbbf24,#d97706)", soft: "#fffbeb", shadow: "rgba(217,119,6,.32)" },
  rose: { grad: "linear-gradient(135deg,#fb7185,#e11d48)", soft: "#fff1f2", shadow: "rgba(225,29,72,.3)" },
};

const clampPct = (v) => Math.max(0, Math.min(100, Number(v) || 0));

// Fills 0 -> value after first paint so the bar animates; the printed text elsewhere is the untouched backend value.
const useGrow = (ready) => {
  const [on, setOn] = useState(false);
  useEffect(() => {
    if (!ready) return undefined;
    const id = requestAnimationFrame(() => requestAnimationFrame(() => setOn(true)));
    return () => cancelAnimationFrame(id);
  }, [ready]);
  return on;
};

const chartTooltip = {
  backgroundColor: "#0f172a",
  titleColor: "#fff",
  bodyColor: "#e2e8f0",
  padding: 12,
  cornerRadius: 10,
  displayColors: true,
  boxPadding: 6,
};

const AdminPage = () => {
  // sections the account may not see are neither requested nor drawn
  const { allow } = useNavAccess();
  const seeProperties = allow(...PROPERTY_SEE);
  const seeProjects = allow(...PROJECT_SEE);
  const seeActivity = allow("activity.view");
  const seeRevenue = allow("plan_history.view");
  const seeUsers = allow("users.view");

  // Summary
  const [property_percent, set_property_percent] = useState("");
  const [user_percent, set_user_percent] = useState("");
  const [plan_purchase_percent, set_plan_purchase_percent] = useState("");

  // Properties for
  const [PG, set_PG] = useState(0);
  const [Sell, set_Sell] = useState(0);
  const [Rent, set_Rent] = useState(0);

  // Properties percent
  const [properties_count, set_properties_count] = useState(0);
  const [Approved, set_Approved] = useState(0);
  const [Pending, set_Pending] = useState(0);
  const [Disapproved, set_Disapproved] = useState(0);

  // Recent Properties
  const [recentProperties, setProperties] = useState([]);
  const [recent_properties, set_recent_properties] = useState(0);

  // Recent Projects
  const [recentProjects, setProjects] = useState([]);
  const [recent_projects, set_recent_projects] = useState(0);

  // Revenue
  const [upcomingProjects, setUpcomingProjects] = useState(0);
  const [contactDetails, setContactDetails] = useState(0);
  const [topDevelopers, setTopDevelopers] = useState(0);
  const [offers, setOffers] = useState(0);
  const [postProperties, setPostProperties] = useState(0);
  const [featuredProperties, setFeaturedProperties] = useState(0);

  // Properties added by
  const [owner, setOwner] = useState(0);
  const [developer, setDeveloper] = useState(0);
  const [broker, setBroker] = useState(0);

  // Overview
  const [selectedGraph, setSelectedGraph] = useState("Available");
  const [overviewData, setOverviewData] = useState({ Available: {}, Sold: {} });

  // Activities
  const [activities, setActivities] = useState([]);
  const [activities_count, set_activities_count] = useState(0);

  // Track image errors to prevent repeated logging
  const [imageErrors, setImageErrors] = useState({});

  // Presentation only: true once the dashboard request has finished (drives skeletons / count-up / bar growth)
  const [loaded, setLoaded] = useState(false);

  const navigate = useNavigate();
  const [fromDate, setFromDate] = useState(null);
  const [toDate, setToDate] = useState(null);

  const fetchDashboardData = async (from = null, to = null) => {
    try {
      // Set default dates if not provided (mimic backend logic)
      let fromDate = from;
      let toDate = to;
      if (!fromDate || !toDate) {
        const today = new Date();
        toDate = new Date(today.getFullYear(), today.getMonth(), 0); // Last day of previous month
        fromDate = new Date(toDate.getFullYear(), toDate.getMonth() - 5, 1); // First day of 5 months ago
      }

      const formData = new FormData();
      formData.append("from_date", fromDate.toISOString().split("T")[0]);
      formData.append("to_date", toDate.toISOString().split("T")[0]);

      // Debug: Log the payload
      console.log("Sending payload:", {
        from_date: fromDate.toISOString().split("T")[0],
        to_date: toDate.toISOString().split("T")[0],
      });

      const response = await axios.post(
        `${process.env.REACT_APP_API_BASE_URL}/api/get_dashboard`,
        formData,
        {
          headers: {
            "Content-Type": "multipart/form-data",
          },
        }
      );

      const data = response.data.data;
      console.log("API Response:", data); // Debug: Log the response

      // Set summary
      set_property_percent(data.summary.property_percent || 0);
      set_user_percent(data.summary.user_percent || 0);
      set_plan_purchase_percent(data.summary.plan_purchase_percent || 0);

      // Set properties for
      set_Rent(data.properties_for_count.Rent || 0);
      set_Sell(data.properties_for_count.Buy || 0); // Note: Backend uses "Buy", not "Sell"
      set_PG(data.properties_for_count.PG || 0);

      // Set properties percent according to status
      set_properties_count(data.properties_count || 0);
      set_Approved(data.properties_percent.Approved || 0);
      set_Disapproved(data.properties_percent.Disapproved || 0);
      set_Pending(data.properties_percent.Pending || 0);

      // Set count
      set_recent_properties(data.recent_properties || 0);
      set_activities_count(data.activities || 0);
      set_recent_projects(data.recent_projects || 0);

      // Set revenue
      setUpcomingProjects((data.revenue_percent["Upcoming Projects"] || 0).toFixed(2));
      setPostProperties((data.revenue_percent["Post Properties"] || 0).toFixed(2));
      setFeaturedProperties((data.revenue_percent["Featured Properties"] || 0).toFixed(2));
      setTopDevelopers((data.revenue_percent["Top Developers"] || 0).toFixed(2));
      setOffers((data.revenue_percent["Offers"] || 0).toFixed(2));
      setContactDetails((data.revenue_percent["Contact Details"] || 0).toFixed(2));

      // Set properties added by
      setOwner((data.properties_added_by_percent["Owner"] || 0).toFixed(2));
      setBroker((data.properties_added_by_percent["Agent"] || 0).toFixed(2));
      setDeveloper((data.properties_added_by_percent["Builder"] || 0).toFixed(2));

      // Set overview data
      setOverviewData(data.overview_for_percent);
    } catch (error) {
      console.error("Error fetching dashboard data:", error);
    } finally {
      setLoaded(true);
    }
  };

  const fetchProperties = async () => {
    try {
      const response = await fetch(
        `${process.env.REACT_APP_API_BASE_URL}/api/recently_posted_properties`
      );
      if (!response.ok) {
        throw new Error("Failed to fetch properties.");
      }

      const result = await response.json();
      if (result.status === 1 && Array.isArray(result.data)) {
        setProperties(result.data);
      } else {
        throw new Error("Invalid data format.");
      }
    } catch (error) {
      console.error("Error fetching properties:", error);
    }
  };

  const fetchProjects = async () => {
    try {
      const response = await fetch(
        `${process.env.REACT_APP_API_BASE_URL}/api/recently_posted_project`
      );
      if (!response.ok) {
        throw new Error("Failed to fetch projects.");
      }

      const result = await response.json();
      if (result.status === 1 && Array.isArray(result.data)) {
        setProjects(result.data);
      } else {
        throw new Error("Invalid data format.");
      }
    } catch (error) {
      console.error("Error fetching projects:", error);
    }
  };

  const fetchActivities = async () => {
    try {
      const response = await axios.get(
        `${process.env.REACT_APP_API_BASE_URL}/api/get_activities`
      );
      if (response.data.status === 1) {
        setActivities(response.data.data);
      } else {
        console.error("Failed to fetch activities");
      }
    } catch (error) {
      console.error("Error fetching activities:", error);
    }
  };

  const truncateText = (text, wordLimit) => {
    if (!text) return "No Name";
    const words = text.split(" ");
    if (words.length > wordLimit) {
      return words.slice(0, wordLimit).join(" ") + "...";
    }
    return text;
  };

  const formatPrice = (price) => {
    if (!price) return "₹0";

    let num = 0;

    if (typeof price === "number") {
      num = price;
    } else if (typeof price === "string") {
      // Handle ranges (e.g., "₹45 K - ₹6 L" or "45000 - 500000")
      const cleanedPrice = price.split("-")[0].trim(); // Take lower bound
      num = parseFloat(cleanedPrice.replace(/[^0-9.]/g, "")) || 0;
    }

    const formatValue = (value, divisor, unit) => {
      let result = value / divisor;
      // Remove .00 if unnecessary
      result = result % 1 === 0 ? result.toFixed(0) : result.toFixed(2);
      return `₹${result} ${unit}`;
    };

    if (num >= 10000000) {
      return formatValue(num, 10000000, "Cr");
    } else if (num >= 100000) {
      return formatValue(num, 100000, "L");
    } else if (num >= 1000) {
      return formatValue(num, 1000, "K");
    }
    return `₹${num}`;
  };


  const handleImageError = (id, type, e) => {
    if (!imageErrors[`${id}-${type}`]) {
      console.warn(`Failed to load ${type} for ${id}: ${e.target.src}`);
      setImageErrors((prev) => ({ ...prev, [`${id}-${type}`]: true }));
      e.target.onerror = null;
      e.target.src = type === "profile" ? "https://placehold.co/32x32" : "https://placehold.co/48x48";
    }
  };

  const getValidImageUrl = (img, type = "cover") => {
    const placeholder = type === "profile" ? "https://placehold.co/32x32" : "https://placehold.co/48x48";
    if (!img || typeof img !== "string" || !img.trim()) {
      console.warn(`Invalid or missing ${type} URL, using placeholder:`, img);
      return placeholder;
    }
    const url = img.startsWith("http") ? img : `${process.env.REACT_APP_API_BASE_URL}${img}`;
    return url;
  };

  useEffect(() => {
    // Set default dates for initial load
    const today = new Date();
    const toDate = new Date(today.getFullYear(), today.getMonth(), 0);
    const fromDate = new Date(toDate.getFullYear(), toDate.getMonth() - 5, 1);
    setFromDate(fromDate);
    setToDate(toDate);
    fetchDashboardData(fromDate, toDate);
    if (seeProperties) fetchProperties();
    if (seeProjects) fetchProjects();
    if (seeActivity) fetchActivities();
  }, [seeProperties, seeProjects, seeActivity]);

  const handleDateChange = (from, to) => {
    setFromDate(from);
    setToDate(to);
    if (from && to) {
      fetchDashboardData(from, to);
    }
  };

  const RevenueData = {
    labels: [
      "Upcoming Projects",
      "Post Properties",
      "Featured Properties",
      "Top Developers",
      "Offers",
      "Contact Details",
    ],
    datasets: [
      {
        data: [
          upcomingProjects || 0,
          postProperties || 0,
          featuredProperties || 0,
          topDevelopers || 0,
          offers || 0,
          contactDetails || 0,
        ],
        backgroundColor: ["#6366f1", "#0ea5e9", "#f59e0b", "#10b981", "#ec4899", "#8b5cf6"],
        borderColor: "#ffffff",
        borderWidth: 3,
        hoverOffset: 10,
      },
    ],
  };

  const donutOptions = {
    responsive: true,
    maintainAspectRatio: false,
    cutout: "62%",
    animation: prefersReducedMotion() ? false : { duration: 900, easing: "easeOutQuart" },
    plugins: {
      legend: {
        position: "bottom",
        labels: { font: { size: 12, family: "Noto Sans, sans-serif" }, padding: 14, usePointStyle: true, pointStyle: "circle", boxWidth: 8 },
      },
      tooltip: {
        ...chartTooltip,
        callbacks: {
          label: function (context) {
            const label = context.label || "";
            const value = context.raw || 0;
            return `${label}: ${value.toLocaleString()}%`;
          },
        },
      },
    },
  };

  const AddedByData = {
    labels: ["Owner", "Agent", "Builder"],
    datasets: [
      {
        data: [owner || 0, broker || 0, developer || 0],
        backgroundColor: ["#6366f1", "#f59e0b", "#0ea5e9"],
        borderColor: "#ffffff",
        borderWidth: 3,
        hoverOffset: 10,
      },
    ],
  };

  const isEmpty = (arr) => arr.every((v) => !Number(v));

  const handleViewAll = () => {
    navigate("/recent-properties");
  };

  const handleViewAllProject = () => {
    navigate("/recent-project");
  };

  const handleSubmit = () => {
    navigate("/activities");
  };

  const handleNavigate = () => {
    navigate("/properties-added-by");
  };

  useEffect(() => {
    const data = overviewData[selectedGraph]?.value || [];
    const ctx = document.getElementById("revenueChart")?.getContext("2d");
    if (!ctx) return;

    if (window.revenueChart && typeof window.revenueChart.destroy === "function") {
      window.revenueChart.destroy();
    }

    const available = selectedGraph === "Available";
    const grad = ctx.createLinearGradient(0, 0, 0, 260);
    grad.addColorStop(0, available ? "rgba(99,102,241,0.95)" : "rgba(244,63,94,0.95)");
    grad.addColorStop(1, available ? "rgba(165,180,252,0.55)" : "rgba(253,164,175,0.55)");

    const chartData = {
      labels: overviewData[selectedGraph]?.title || [],
      datasets: [
        {
          label: `${selectedGraph} Properties`,
          data: data,
          backgroundColor: grad,
          borderColor: available ? "#4f46e5" : "#e11d48",
          borderWidth: 0,
          borderRadius: 8,
          borderSkipped: false,
          maxBarThickness: 38,
        },
      ],
    };

    window.revenueChart = new Chart(ctx, {
      type: "bar",
      data: chartData,
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: prefersReducedMotion() ? false : { duration: 800, easing: "easeOutQuart" },
        plugins: {
          legend: { display: false },
          tooltip: chartTooltip,
        },
        scales: {
          y: { beginAtZero: true, grid: { color: "#eef2f7" }, border: { display: false }, ticks: { color: "#64748b" } },
          x: { grid: { display: false }, border: { display: false }, ticks: { color: "#64748b" } },
        },
      },
    });

    return () => {
      if (window.revenueChart) {
        window.revenueChart.destroy();
      }
    };
  }, [overviewData, selectedGraph]);

  const grown = useGrow(loaded);
  const mix = [
    { label: "For Buy", value: Sell, ring: "#4f46e5" },
    { label: "For Rent", value: Rent, ring: "#059669" },
    { label: "For PG", value: PG, ring: "#9333ea" },
  ];
  const summary = [
    { label: "Properties", value: property_percent, tone: "#e11d48", tone2: "#fb7185" },
    { label: "Users", value: user_percent, tone: "#4f46e5", tone2: "#818cf8" },
    { label: "Plans Purchase", value: plan_purchase_percent, tone: "#059669", tone2: "#34d399" },
  ];
  const revenueEmpty = isEmpty(RevenueData.datasets[0].data);
  const addedByEmpty = isEmpty(AddedByData.datasets[0].data);

  return (
    <div className="agd-page">
      <header className="agd-head">
        <div>
          <h1 className="agd-title">Dashboard Overview</h1>
          <p className="agd-sub">Live snapshot of properties, projects and platform activity.</p>
        </div>
        <div className="agd-filter" role="group" aria-label="Dashboard date range">
          <label>
            From
            <span className="agd-date">
              <CalendarDays size={16} />
              <DatePicker
                selected={fromDate}
                onChange={(date) => handleDateChange(date, toDate)}
                selectsStart
                startDate={fromDate}
                endDate={toDate}
                dateFormat="yyyy-MM-dd"
                className="border rounded form-control"
                placeholderText="Select date"
              />
            </span>
          </label>
          <span className="agd-sep" aria-hidden="true">→</span>
          <label>
            To
            <span className="agd-date">
              <CalendarDays size={16} />
              <DatePicker
                selected={toDate}
                onChange={(date) => handleDateChange(fromDate, date)}
                selectsEnd
                startDate={fromDate}
                endDate={toDate}
                minDate={fromDate}
                dateFormat="yyyy-MM-dd"
                className="border rounded form-control"
                placeholderText="Select date"
              />
            </span>
          </label>
        </div>
      </header>

      {/* Key figures: only values the dashboard API already returns */}
      <section className="agd-grid agd-g4" aria-label="Key figures">
        {seeProperties && <KpiCard icon={Building2} label="Total Properties" value={properties_count} ready={loaded} tone={TONES.indigo} delay={0} />}
        {seeProperties && <KpiCard icon={Home} label="Recent Properties" value={recent_properties} ready={loaded} tone={TONES.emerald} delay={70} />}
        {seeProjects && <KpiCard icon={FolderKanban} label="Recent Projects" value={recent_projects} ready={loaded} tone={TONES.amber} delay={140} />}
        {seeActivity && <KpiCard icon={Activity} label="Activities" value={activities_count} ready={loaded} tone={TONES.rose} delay={210} />}
      </section>

      <section className="agd-grid agd-g2" aria-label="Distribution charts">
        {seeRevenue && (
<div className="agd-card agd-rise" style={{ "--d": "120ms" }}>
          <div className="agd-card-head"><h3>Revenue Distribution</h3></div>
          <div className="agd-chart">
            {!loaded ? (
              <div className="agd-skel" style={{ height: "100%" }} />
            ) : revenueEmpty ? (
              <div className="agd-empty"><div><b>No revenue data</b>Nothing to show for the selected dates.</div></div>
            ) : (
              <Doughnut data={RevenueData} options={donutOptions} />
            )}
          </div>
        </div>
)}
        {seeProperties && (
        <div
          className="agd-card agd-clickable agd-rise"
          style={{ "--d": "180ms" }}
          onClick={seeUsers ? handleNavigate : undefined}
          onKeyDown={(e) => seeUsers && (e.key === "Enter" || e.key === " ") && handleNavigate()}
          role="button"
          tabIndex={0}
          title="Open Properties Added By"
        >
          <div className="agd-card-head"><h3>Properties Added By</h3>{seeUsers && <span className="agd-pill">View details</span>}</div>
          <div className="agd-chart">
            {!loaded ? (
              <div className="agd-skel" style={{ height: "100%" }} />
            ) : addedByEmpty ? (
              <div className="agd-empty"><div><b>No data</b>No properties added in the selected dates.</div></div>
            ) : (
              <Doughnut data={AddedByData} options={donutOptions} />
            )}
          </div>
        </div>
        )}
      </section>

      {seeProperties && <section className="agd-grid agd-g3" aria-label="Properties by listing type">
        {mix.map((m, i) => (
          <div className="agd-card agd-mix agd-rise" style={{ "--d": `${i * 70}ms`, "--ring": m.ring }} key={m.label}>
            <div className="agd-ring" style={{ "--p": grown ? clampPct(m.value) : 0 }} aria-hidden="true"><span>{Math.round(clampPct(m.value))}%</span></div>
            <div>
              <p className="agd-mix-label">{m.label}</p>
              <p className="agd-big">{`${m.value.toFixed(2)}%`}</p>
            </div>
          </div>
        ))}
      </section>}

      <section className="agd-grid agd-g3" aria-label="Availability, summary and approval">
        {seeProperties && (
<div className="agd-card agd-col agd-rise" style={{ "--d": "0ms", minHeight: 360 }}>
          <div className="agd-card-head"><h3>Properties Availability</h3></div>
          <div className="agd-tabs" role="tablist" aria-label="Availability view">
            {["Available", "Sold"].map((t) => (
              <button
                key={t}
                type="button"
                role="tab"
                aria-selected={selectedGraph === t}
                className="agd-tab"
                onClick={() => setSelectedGraph(t)}
              >
                {t}
              </button>
            ))}
          </div>
          <div className="agd-avail">
            <canvas id="revenueChart" style={{ width: "100%", height: "100%" }}></canvas>
          </div>
        </div>
)}

        <div className="agd-card agd-col agd-rise" style={{ "--d": "70ms", minHeight: 360 }}>
          <div className="agd-card-head"><h3>Summary</h3></div>
          <div style={{ display: "flex", flexDirection: "column", justifyContent: "center", flex: 1 }}>
            {summary.map((s) => (
              <div className="agd-prog" key={s.label} style={{ "--tone": s.tone, "--tone2": s.tone2 }}>
                <div className="agd-prog-row">
                  <span>{s.label}:</span>
                  <span>{`${s.value}%`}</span>
                </div>
                <div className="agd-track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={clampPct(s.value)} aria-label={s.label}>
                  <div className="agd-fill" style={{ width: grown ? `${clampPct(s.value)}%` : "0%" }} />
                </div>
              </div>
            ))}
          </div>
        </div>

        {seeProperties && (
<div className="agd-card agd-col agd-rise" style={{ "--d": "140ms", minHeight: 360 }}>
          <div className="agd-card-head">
            <h3>Properties Approval Status</h3>
            <span className="agd-pill">{`(${properties_count})`}</span>
          </div>
          <div className="agd-stack" aria-hidden="true">
            <i style={{ width: grown ? `${clampPct(Approved)}%` : "0%", background: "linear-gradient(90deg,#a855f7,#c084fc)" }} />
            <i style={{ width: grown ? `${clampPct(Disapproved)}%` : "0%", background: "linear-gradient(90deg,#f87171,#fca5a5)" }} />
          </div>
          <div className="agd-stat" style={{ "--soft": "#faf5ff", "--tone": "#9333ea" }}>
            <b><span className="agd-dot" />Approved</b>
            <em>{`${Approved.toFixed(2)}%`}</em>
          </div>
          <div className="agd-stat" style={{ "--soft": "#fef2f2", "--tone": "#ef4444" }}>
            <b><span className="agd-dot" />Disapproved</b>
            <em>{`${Disapproved.toFixed(2)}%`}</em>
          </div>
        </div>
)}
      </section>

      <section className="agd-grid agd-g3" aria-label="Recent activity">
        {seeProperties && (
<div className="agd-card agd-col agd-rise" style={{ "--d": "0ms", minHeight: 380 }}>
          <div className="agd-card-head">
            <h3>Recent Properties</h3>
            <span className="agd-pill">{`(${recent_properties})`}</span>
          </div>
          <ul className="agd-list">
            {recentProperties.slice(0, 3).map((property, idx) => (
              <li className="agd-item" key={property._id || idx}>
                <img
                  className="agd-thumb"
                  src={getValidImageUrl(property.cover_image, "cover")}
                  alt={property.property_name || "No Property Name"}
                  loading="lazy"
                  decoding="async"
                  onError={(e) => handleImageError(property._id || idx, "cover", e)}
                />
                <div style={{ minWidth: 0 }}>
                  <h5 className="agd-item-title">{truncateText(property.property_name, 2)}</h5>
                  <p className="agd-item-price">{formatPrice(property.property_price)}</p>
                </div>
              </li>
            ))}
            {recentProperties.length === 0 && <li className="agd-none">No recent properties.</li>}
          </ul>
          <button type="button" onClick={handleViewAll} className="agd-btn">View All</button>
        </div>
)}

        {seeProjects && (
<div className="agd-card agd-col agd-rise" style={{ "--d": "70ms", minHeight: 380 }}>
          <div className="agd-card-head">
            <h3>Recent Projects</h3>
            <span className="agd-pill">{`(${recent_projects})`}</span>
          </div>
          <ul className="agd-list">
            {recentProjects.slice(0, 3).map((project, idx) => (
              <li className="agd-item" key={project._id || idx}>
                <img
                  className="agd-thumb"
                  src={getValidImageUrl(project.cover_image, "cover")}
                  alt={project.project_name || "No Project Name"}
                  loading="lazy"
                  decoding="async"
                  onError={(e) => handleImageError(project._id || idx, "cover", e)}
                />
                <div style={{ minWidth: 0 }}>
                  <h5 className="agd-item-title">{truncateText(project.project_name, 2)}</h5>
                  <p className="agd-item-price">{formatPrice(project.average_project_price)}</p>
                </div>
              </li>
            ))}
            {recentProjects.length === 0 && <li className="agd-none">No recent projects.</li>}
          </ul>
          <button type="button" onClick={handleViewAllProject} className="agd-btn">View All</button>
        </div>
)}

        {seeActivity && (
<div className="agd-card agd-col agd-rise" style={{ "--d": "140ms", minHeight: 380 }}>
          <div className="agd-card-head">
            <h3>Activities</h3>
            <span className="agd-pill">{`(${activities_count})`}</span>
          </div>
          <ul className="agd-tl">
            {activities.slice(0, 3).map((activity, index) => (
              <li key={activity._id || index}>
                {activity.user_profile ? (
                  <img
                    className="agd-av"
                    src={getValidImageUrl(`/media/${activity.user_profile}`, "profile")}
                    alt={activity.username || "User Photo"}
                    loading="lazy"
                    decoding="async"
                    onError={(e) => handleImageError(activity._id || index, "profile", e)}
                  />
                ) : (
                  <span className="agd-av" aria-hidden="true"><User size={16} /></span>
                )}
                <p className="agd-tl-text">
                  {activity.sentance}: {activity.username}
                </p>
              </li>
            ))}
            {activities.length === 0 && <li className="agd-none">No recent activity.</li>}
          </ul>
          <button type="button" onClick={handleSubmit} className="agd-btn">View All</button>
        </div>
)}
      </section>
    </div>
  );
};

// Home page of every admin account. The overview needs the Dashboard permission; other staff get the list of what they can open.
const AdminHome = () => {
  const { admin, open, allow } = useNavAccess();
  if (allow("dashboard.view")) return <AdminPage />;
  const sections = visibleMenu(open);
  return (
    <div className="agd-page">
      <header className="agd-head">
        <div>
          <h1 className="agd-title">Welcome, {admin?.full_name || admin?.username}</h1>
          <p className="agd-sub">{admin?.role}{admin?.department ? ` · ${admin.department}` : ""}</p>
        </div>
      </header>
      {sections.length === 0 ? (
        <div className="agd-card"><p style={{ margin: 0 }}>No modules have been assigned to your account yet. Ask a Super Admin to grant you access.</p></div>
      ) : (
        <section className="agd-grid agd-g3" aria-label="Your modules">
          {sections.flatMap((section) => section.items).map((item) => (
            <Link key={item.id} to={item.href || item.children[0].href} className="agd-card" style={{ display: "flex", alignItems: "center", gap: 14, textDecoration: "none", color: "#201D4D" }}>
              <item.icon size={26} color="#8B2CF5" />
              <b>{item.label}</b>
            </Link>
          ))}
        </section>
      )}
    </div>
  );
};

export default AdminHome;
