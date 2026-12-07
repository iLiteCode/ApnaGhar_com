import React, { useState } from "react";
import { ArcElement, BarElement, CategoryScale, Chart as ChartJS, Legend, LinearScale, LineElement, PointElement, Tooltip } from "chart.js";
import { Bar, Doughnut, Line } from "react-chartjs-2";
import { BarChart3 } from "lucide-react";
import { Btn, inputCls, Spinner } from "../VirtualTours/tourUi";
import { Empty, Failed, Panel, useLoad } from "../shared/adminKit";
import { api, CATEGORY, STATUS } from "./enquiryShared";

ChartJS.register(ArcElement, BarElement, CategoryScale, Legend, LinearScale, LineElement, PointElement, Tooltip);

const base = { responsive: true, maintainAspectRatio: false };
const counts = { beginAtZero: true, ticks: { precision: 0 } };
const bars = { ...base, plugins: { legend: { display: false } } };

const EnquiryAnalytics = ({ version }) => {
  const [range, setRange] = useState({ days: 30 });
  const [custom, setCustom] = useState({ date_from: "", date_to: "" });
  const { data: d, error, reload } = useLoad(() => api("analytics", range), `${JSON.stringify(range)}|${version}`);
  return (
    <div>
      <div className="flex flex-wrap items-end gap-2 mb-3">
        {[7, 30, 90].map((n) => <Btn key={n} tone={range.days === n ? "navy" : "light"} aria-pressed={range.days === n} onClick={() => setRange({ days: n })}>Last {n} days</Btn>)}
        <label className="text-xs text-[#64748B]">From<input type="date" aria-label="Analytics from" className={inputCls} value={custom.date_from} onChange={(e) => setCustom({ ...custom, date_from: e.target.value })} /></label>
        <label className="text-xs text-[#64748B]">To<input type="date" aria-label="Analytics to" className={inputCls} value={custom.date_to} onChange={(e) => setCustom({ ...custom, date_to: e.target.value })} /></label>
        <Btn tone={range.days ? "light" : "navy"} disabled={!custom.date_from} onClick={() => setRange({ ...custom })}>Apply custom range</Btn>
        {d && <span className="ml-auto text-sm text-[#64748B]">{d.total} enquiries · {d.date_from} to {d.date_to}</span>}
      </div>
      {error && <Failed error={error} onRetry={reload} />}
      {!d && !error && <Spinner />}
      {d && !error && d.total === 0 && <Empty icon={BarChart3} title="No enquiries in this period" text="Choose a longer range. Charts only show enquiries that exist." />}
      {d && !error && d.total > 0 && (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          <Panel title="Enquiries over time" className="lg:col-span-2"><div className="h-60"><Line options={{ ...bars, scales: { y: counts } }} data={{ labels: d.over_time.map((x) => x.label), datasets: [{ label: "Enquiries", data: d.over_time.map((x) => x.count), borderColor: "#8B2CF5", backgroundColor: "#8B2CF5", tension: 0.25 }] }} /></div></Panel>
          <Panel title="By property category"><div className="h-60"><Bar options={{ ...bars, scales: { y: counts } }} data={{ labels: d.categories.map((x) => CATEGORY[x.label] || x.label), datasets: [{ label: "Enquiries", data: d.categories.map((x) => x.count), backgroundColor: "#8B2CF5" }] }} /></div></Panel>
          <Panel title="By city (top 10)"><div className="h-60"><Bar options={{ ...bars, indexAxis: "y", scales: { x: counts } }} data={{ labels: d.cities.map((x) => x.label), datasets: [{ label: "Enquiries", data: d.cities.map((x) => x.count), backgroundColor: "#201D4D" }] }} /></div></Panel>
          <Panel title="Lead conversion rate">
            <div className="flex flex-col items-center justify-center h-60">
              <div className="text-5xl font-extrabold text-[#16A34A]">{d.conversion_rate}%</div>
              <div className="mt-1 text-sm text-[#64748B]">{d.converted} converted of {d.total} enquiries</div>
              <div className="w-full max-w-xs mt-4 overflow-hidden rounded-full h-2.5 bg-slate-100"><div className="h-full bg-[#16A34A]" style={{ width: `${d.conversion_rate}%` }} /></div>
            </div>
          </Panel>
          <Panel title="Status distribution"><div className="h-60"><Doughnut options={{ ...base, plugins: { legend: { position: "right" } } }} data={{ labels: d.statuses.map((x) => `${x.label} (${x.count})`), datasets: [{ data: d.statuses.map((x) => x.count), backgroundColor: Object.values(STATUS).map((s) => s[2]) }] }} /></div></Panel>
        </div>
      )}
    </div>
  );
};

export default EnquiryAnalytics;
