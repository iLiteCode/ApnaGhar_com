import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import {
  AlertTriangle, BarChart3, CalendarClock, CheckCircle2, Download, ExternalLink, Eye, Flag, Inbox, List, Mail, MessageCircle, Pencil, Phone, PhoneCall, Plus, RefreshCw,
  Settings2, Sparkles, Trash2, XCircle,
} from "lucide-react";
import { Avatar, Btn, cx, inputCls, Thumb } from "../VirtualTours/tourUi";
import { csv, Empty, Failed, Page, Pager, SearchBox, Skeleton, TableShell, Tabs, Td, useDebounced, useLoad, useMenu, when } from "../shared/adminKit";
import { api, CATEGORY, KIND, listingPath, mailHref, NA, openWhatsApp, PriorityPill, STATUS, StatusPill, telHref } from "./enquiryShared";
import { ActionDialog, AddEnquiry, PermissionsDialog } from "./EnquiryDialogs";
import EnquiryDrawer from "./EnquiryDrawer";
import EnquiryAnalytics from "./EnquiryAnalytics";

const EMPTY = { search: "", listing: "", kind: "", category: "", city: "", status: "", priority: "", followup: "", date_from: "", date_to: "" };
const COLUMNS = ["Enquiry ID", "Customer", "Contact Details", "Property / Project", "Message", "Priority", "Status", "Enquiry Date", "Follow-up", "Actions"];

const InquiriesList = () => {
  const navigate = useNavigate();
  const [filters, setFilters] = useState(EMPTY);
  const [sort, setSort] = useState("newest");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [version, setVersion] = useState(0);
  const [view, setView] = useState("leads");
  const [open, setOpen] = useState(null);
  const [dialog, setDialog] = useState(null);
  const [adding, setAdding] = useState(false);
  const [permissions, setPermissions] = useState(false);
  const [exporting, setExporting] = useState(false);
  const menu = useMenu();

  const search = useDebounced(filters.search);
  const listing = useDebounced(filters.listing);
  const query = { ...filters, search, listing, sort, page, page_size: size };
  const { data: d, loading, error, reload } = useLoad(() => api("list", query), `${JSON.stringify(query)}|${version}`);

  const set = (patch) => { setFilters((f) => ({ ...f, ...patch })); setPage(1); };
  const changed = () => setVersion((n) => n + 1);
  const done = (r) => { toast.success(r.message); setDialog(null); setAdding(false); setPermissions(false); changed(); };
  const viewer = d?.viewer;
  const dirty = JSON.stringify(filters) !== JSON.stringify(EMPTY) || sort !== "newest";

  const cards = [
    ["total", "Total Enquiries", d?.stats.total, Inbox, "bg-purple-50 text-[#8B2CF5]", { status: "", followup: "" }],
    ["new", "New Enquiries", d?.stats.new, Sparkles, "bg-blue-50 text-blue-600", { status: "new", followup: "" }],
    ["followups", "Pending Follow-ups", d?.stats.pending_followups, CalendarClock, "bg-orange-50 text-orange-600", { status: "", followup: "open" }],
    ["contacted", "Contacted Leads", d?.stats.contacted, PhoneCall, "bg-cyan-50 text-cyan-700", { status: "contacted", followup: "" }],
    ["converted", "Converted Leads", d?.stats.converted, CheckCircle2, "bg-green-50 text-green-600", { status: "converted", followup: "" }],
    ["closed", "Closed Enquiries", d?.stats.closed, XCircle, "bg-slate-100 text-slate-600", { status: "closed", followup: "" }],
  ];
  const isActive = (patch) => filters.status === patch.status && filters.followup === patch.followup;
  const tabs = [["", "All Enquiries", d?.counts.total], ...Object.entries(STATUS).map(([k, s]) => [k, s[1], d?.counts[k]])];

  const act = (kind, r, followup) => setDialog({ kind, r, followup });

  const items = (r) => {
    const can = viewer?.can_manage;
    return [
      ["View Details", Eye, () => setOpen(r)],
      r.listing_available && [`View ${KIND[r.kind]}`, ExternalLink, () => navigate(listingPath(r))],
      can && ["Edit Enquiry", Pencil, () => act("edit", r)],
      r.mobile && ["Call Customer", Phone, () => { window.location.href = telHref(r.mobile); }],
      r.email && ["Send Email", Mail, () => { window.location.href = mailHref(r); }],
      r.mobile && ["Contact via WhatsApp", MessageCircle, () => openWhatsApp(r.mobile)],
      can && r.status !== "contacted" && ["Mark as Contacted", PhoneCall, () => act("contacted", r)],
      can && ["Schedule Follow-up", CalendarClock, () => act("schedule", r)],
      can && ["Change Priority", Flag, () => act("priority", r)],
      can && r.status !== "converted" && ["Mark as Converted", CheckCircle2, () => act("convert", r)],
      can && r.status !== "closed" && ["Close Enquiry", XCircle, () => act("close", r), true],
      viewer?.can_delete && ["Delete Enquiry", Trash2, () => act("delete", r), true],
    ].filter(Boolean);
  };

  const exportCsv = async () => {
    setExporting(true);
    try {
      const x = await api("list", { ...filters, sort, export: true });
      if (!x.enquiries.length) { toast.info("There are no enquiries matching these filters."); return; }
      csv("enquiries-leads",
        ["Enquiry ID", "Record ID", "Type", "Customer", "Mobile", "E-mail", "Property/Project", "Property/Project ID", "Category", "City", "Message", "Priority", "Status", "Source", "Assigned Admin", "Enquiry Date (IST)", "Next Follow-up (IST)"],
        x.enquiries.map((r) => [r.ref, r._id, KIND[r.kind], r.name, r.mobile, r.email, r.listing_title, r.listing_id, CATEGORY[r.category], r.city, r.message, r.priority, STATUS[r.status][1], r.source, r.assigned_admin, when(r.created_at), r.followup ? when(r.followup.at) : ""]));
      toast.success(`Exported ${x.enquiries.length} enquiries.`);
    } catch (e) { toast.error(e.message); } finally { setExporting(false); }
  };

  const select = (key, label, options, all) => (
    <select aria-label={label} className={inputCls} value={filters[key]} onChange={(e) => set({ [key]: e.target.value })}>
      <option value="">{all}</option>{options.map(([k, t]) => <option key={k} value={k}>{t}</option>)}
    </select>
  );

  return (
    <Page title="Enquiries & Leads" subtitle="Manage property enquiries, track customer interest and convert leads into successful property deals."
      actions={<>
        {viewer?.is_superuser && <Btn tone="light" title="Staff permissions" aria-label="Staff permissions" onClick={() => setPermissions(true)}><Settings2 size={15} /></Btn>}
        <Btn tone="light" onClick={() => { changed(); }} disabled={loading}><RefreshCw size={15} className={cx(loading && "animate-spin")} />Refresh</Btn>
        <Btn tone="light" onClick={exportCsv} disabled={exporting || !d}><Download size={15} />{exporting ? "Exporting…" : "Export CSV"}</Btn>
        {viewer?.can_manage && <Btn onClick={() => setAdding(true)}><Plus size={15} />Add Enquiry</Btn>}
      </>}>

      <div className="grid grid-cols-2 gap-3 mb-4 md:grid-cols-3 xl:grid-cols-6">
        {cards.map(([key, label, value, Icon, tone, patch]) => (
          <button key={key} type="button" data-testid={`stat-${key}`} aria-pressed={isActive(patch)} onClick={() => { set(patch); setView("leads"); }}
            className={cx("flex items-center gap-3 p-3 text-left bg-white border shadow-sm rounded-2xl transition duration-200 hover:-translate-y-0.5 hover:shadow-md focus:outline-none focus-visible:ring-2 focus-visible:ring-purple-500", isActive(patch) ? "border-[#8B2CF5]" : "border-[#E2E8F0]")}>
            <span className={cx("flex items-center justify-center flex-none w-10 h-10 rounded-xl", tone)}><Icon size={19} /></span>
            <span className="min-w-0">
              <span data-testid={`stat-value-${key}`} className="block text-xl font-bold leading-tight text-[#172033]">{value ?? "…"}</span>
              <span className="block text-xs leading-tight text-[#64748B]">{label}</span>
              {key === "followups" && d?.stats.overdue > 0 && <span className="block text-[11px] font-bold leading-tight text-red-600">{d.stats.overdue} overdue</span>}
            </span>
          </button>
        ))}
      </div>

      <div className="inline-flex p-1 mb-3 bg-white border rounded-xl border-[#E2E8F0]" role="group" aria-label="View">
        {[["leads", "Leads", List], ["analytics", "Analytics", BarChart3]].map(([k, t, Icon]) => <button key={k} type="button" aria-pressed={view === k} onClick={() => setView(k)} className={cx("inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-semibold rounded-lg", view === k ? "bg-[#8B2CF5] text-white" : "text-[#64748B] hover:bg-purple-50")}><Icon size={14} />{t}</button>)}
      </div>

      {view === "analytics" ? <EnquiryAnalytics version={version} /> : (<>
        <Tabs label="Enquiry status" tabs={tabs} value={filters.status} onChange={(k) => set({ status: k, followup: "" })} />

        <div className="p-3 mb-3 bg-white border rounded-2xl border-[#E2E8F0]">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
            <SearchBox className="" label="Search customer" placeholder="Name, e-mail or mobile" value={filters.search} onChange={(v) => set({ search: v })} />
            <SearchBox className="" label="Search property or project" placeholder="Property name or ID" value={filters.listing} onChange={(v) => set({ listing: v })} />
            {select("kind", "Enquiry type", Object.entries(KIND), "All enquiry types")}
            {select("category", "Property category", Object.entries(CATEGORY), "All categories")}
            {select("city", "City", (d?.cities || []).map((c) => [c, c]), "All cities")}
            {select("status", "Lead status", Object.entries(STATUS).map(([k, s]) => [k, s[1]]), "All statuses")}
            {select("priority", "Priority", [["high", "High"], ["medium", "Medium"], ["low", "Low"]], "All priorities")}
            {select("followup", "Follow-up", [["open", "Has open follow-up"], ["overdue", "Overdue"]], "Any follow-up")}
            <label className="flex items-center gap-2 text-xs text-[#64748B]">From<input type="date" aria-label="From date" className={inputCls} value={filters.date_from} max={filters.date_to || undefined} onChange={(e) => set({ date_from: e.target.value })} /></label>
            <label className="flex items-center gap-2 text-xs text-[#64748B]">To<input type="date" aria-label="To date" className={inputCls} value={filters.date_to} min={filters.date_from || undefined} onChange={(e) => set({ date_to: e.target.value })} /></label>
            <select aria-label="Sort" className={inputCls} value={sort} onChange={(e) => { setSort(e.target.value); setPage(1); }}><option value="newest">Newest first</option><option value="oldest">Oldest first</option></select>
            <Btn tone="light" disabled={!dirty} onClick={() => { setFilters(EMPTY); setSort("newest"); setPage(1); }}>Clear Filters</Btn>
          </div>
        </div>

        {error ? <Failed error={error} onRetry={reload} />
          : !d ? <Skeleton rows={7} />
            : d.enquiries.length === 0 ? (
              <Empty icon={Inbox} title={d.database_empty ? "No enquiries yet" : "No enquiries match these filters"} text={d.database_empty ? "Enquiries sent from the website appear here. You can also add one manually." : "Try a different search, status or date range."}>
                {!d.database_empty && <Btn tone="light" onClick={() => { setFilters(EMPTY); setPage(1); }}>Clear Filters</Btn>}
              </Empty>
            ) : (
              <div className={cx("transition-opacity duration-200", loading && "opacity-60")} aria-busy={loading}>
                <TableShell columns={COLUMNS} minWidth={1280}>
                  {d.enquiries.map((r) => (
                    <tr key={r._id} data-testid="enquiry-row" className="group hover:bg-[#faf6ff] transition-colors">
                      <Td className="whitespace-nowrap" ><button type="button" className="p-0 font-bold bg-transparent border-0 text-[#6d1fc9] hover:underline" onClick={() => setOpen(r)}>{r.ref}</button><div className="text-[11px] text-[#64748B]">{KIND[r.kind]}</div></Td>
                      <Td><div className="flex items-center gap-2 min-w-[140px]"><Avatar person={{ name: r.name, image: r.customer_image, available: true }} /><span className="font-semibold break-words text-[#172033]">{r.name}</span></div></Td>
                      <Td className="whitespace-nowrap"><div>{r.mobile || <NA />}</div><div className="max-w-[180px] truncate text-[#64748B]" title={r.email}>{r.email || <NA>E-mail not provided</NA>}</div></Td>
                      <Td>
                        <div className="flex gap-2 min-w-[200px] max-w-[250px]"><Thumb item={{ image: r.listing_image }} />
                          <div className="min-w-0">
                            <div className="font-semibold truncate text-[#172033]" title={r.listing_title}>{r.listing_title || <NA>Property unavailable</NA>}</div>
                            <div className="text-[11px] text-[#64748B]" title={r.listing_id}>ID …{r.listing_id.slice(-8) || "—"} · {CATEGORY[r.category]}{r.city ? ` · ${r.city}` : ""}</div>
                            {!r.listing_available && r.listing_title && <div className="text-[11px] font-semibold text-amber-700">{KIND[r.kind]} unavailable</div>}
                          </div>
                        </div>
                      </Td>
                      <Td><div className="max-w-[200px] min-w-[130px] break-words line-clamp-2" title={r.message}>{r.message || <NA />}</div></Td>
                      <Td><PriorityPill v={r.priority} /></Td>
                      <Td><StatusPill v={r.status} /></Td>
                      <Td className="whitespace-nowrap">{when(r.created_at, false)}<div className="text-[11px] text-[#64748B]">{new Date(r.created_at).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour: "2-digit", minute: "2-digit" })}</div></Td>
                      <Td className="whitespace-nowrap">{r.followup ? <div className={cx(r.overdue && "font-bold text-red-600")}>{when(r.followup.at)}{r.overdue && <div className="flex items-center gap-1 text-[11px]"><AlertTriangle size={11} />Overdue</div>}</div> : <NA>Not scheduled</NA>}</Td>
                      <Td actions>{menu.dots(r.name, items(r))}</Td>
                    </tr>
                  ))}
                </TableShell>
                <Pager meta={d} onPage={setPage} onSize={(n) => { setSize(n); setPage(1); }} />
              </div>
            )}
      </>)}

      {menu.node}
      {open && <EnquiryDrawer key={open._id} target={open} version={version} locked={Boolean(dialog)} onClose={() => setOpen(null)} onAct={act} onChanged={changed} />}
      {dialog && <ActionDialog dialog={dialog} admins={d?.admins || []} onClose={() => setDialog(null)} onDone={(r) => { if (dialog.kind === "delete") setOpen(null); done(r); }} />}
      {adding && <AddEnquiry onClose={() => setAdding(false)} onDone={done} />}
      {permissions && <PermissionsDialog onClose={() => setPermissions(false)} onDone={done} />}
      <ToastContainer position="bottom-right" autoClose={4000} style={{ zIndex: 2000 }} />
    </Page>
  );
};

export default InquiriesList;
