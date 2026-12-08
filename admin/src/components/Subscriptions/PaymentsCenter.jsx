import React, { useEffect, useState } from "react";
import { toast } from "react-toastify";
import { AlertTriangle, CheckCircle2, Clock, Download, Eye, FileText, IndianRupee, ListChecks, Mail, MailWarning, Receipt, RefreshCw, ShieldCheck, User, UserCheck, XCircle } from "lucide-react";
import { Btn, cx, inputCls, Modal, Spinner } from "../VirtualTours/tourUi";
import { Empty, Failed, Pager, Panel, Pill, SearchBox, Skeleton, Stats, TableShell, Tabs, Td, csv, useDebounced, useLoad, useMenu, when } from "../shared/adminKit";
import { api, fromMinor } from "./planUi";
import { fetchPdf, savePdf } from "./pdfFiles";
import { useModuleCan } from "../../NavAccess";

const PAYMENT = { paid: ["Successful", "green"], failed: ["Failed", "red"], cancelled: ["Cancelled", "red"], pending: ["Pending", "orange"], created: ["Not completed", "slate"], refunded: ["Refunded", "purple"], partially_refunded: ["Partly refunded", "purple"], free: ["Free", "blue"], unverified: ["Unverified (older)", "amber"] };
const SUBSCRIPTION = { active: ["Active", "green"], scheduled: ["Scheduled", "blue"], expired: ["Expired", "slate"], cancelled: ["Cancelled", "red"], none: ["Not activated", "slate"] };
const RECEIPT = { generated: ["Generated", "green"], pending: ["Pending", "orange"], failed: ["Failed", "red"], none: ["None", "slate"] };
const EMAIL = { sent: ["Sent", "green"], pending: ["Pending", "orange"], sending: ["Sending", "blue"], waiting: ["Waiting for receipt", "slate"], failed: ["Failed", "red"], held: ["Held (test)", "amber"], disabled: ["Automatic e-mail off", "slate"], no_address: ["No address", "amber"], unconfirmed: ["Unconfirmed", "amber"], none: ["—", "slate"] };
const EMPTY = { search: "", plan_id: "", payment_status: "", subscription_status: "", receipt_status: "", email_status: "", date_from: "", date_to: "" };

const money = (v) => (v === null || v === undefined ? "—" : fromMinor(v));
const State = ({ map, value }) => { const [label, tone] = map[value] || [value || "—", "slate"]; return <Pill tone={tone}>{label}</Pill>; };
const Lines = ({ rows }) => (
  <dl className="m-0">{rows.filter(Boolean).map(([k, v]) => <div key={k} className="flex justify-between gap-4 py-1.5 text-sm border-b border-slate-100 last:border-0"><dt className="text-[#64748B]">{k}</dt><dd className="m-0 font-semibold text-right break-all text-[#172033]">{v === 0 ? 0 : v || "—"}</dd></div>)}</dl>
);

const Detail = ({ row, start, onClose }) => {
  const [tab, setTab] = useState(start);
  const d = useLoad(() => api("payments/detail", { transaction_id: row.transaction_id }), row.transaction_id);
  const p = d.data?.payment, c = d.data?.customer, s = d.data?.subscription, v = d.data?.verification;
  return (
    <Modal title="Payment record" subtitle={`${row.plan_name} · ${row.name}`} onClose={onClose} size="lg">
      <Tabs label="Sections" value={tab} onChange={setTab} tabs={[["transaction", "Transaction"], ["customer", "Customer"], ["subscription", "Subscription"], ["verification", "Verification"]]} />
      {d.loading && <Spinner />}
      {d.error && <Failed error={d.error} onRetry={d.reload} />}
      {p && tab === "transaction" && <Lines rows={[["Transaction ID", p.transaction_id], ["Mode", p.mode], ["Payment status", PAYMENT[p.payment_status]?.[0]], ["Original price", money(p.original_minor)], ["Discount", money(p.discount_minor)], ["Final paid", money(p.amount_minor)], p.refunded_minor ? ["Refunded", money(p.refunded_minor)] : null, ["Method", p.method], ["Payment ID", p.payment_id], ["Order ID", p.order_id], ["Date", when(p.date)], ["Receipt number", p.receipt.number], ["Receipt status", RECEIPT[p.receipt.status]?.[0]], ["E-mail status", EMAIL[p.email_delivery.status]?.[0]], ["E-mail accepted at", p.email_delivery.sent_at ? when(p.email_delivery.sent_at) : "—"]]} />}
      {d.data && tab === "customer" && (c ? <Lines rows={[["Customer ID", c.id], ["Name", c.name], ["E-mail", c.email], ["Mobile", c.mobile], ["City", c.address]]} /> : <p className="text-sm text-[#64748B]">The customer account no longer exists.</p>)}
      {d.data && tab === "subscription" && (s ? <>
        <Lines rows={[["Purchase ID", s.purchase_id], ["Plan", s.plan_name], ["Status", SUBSCRIPTION[s.subscription_state]?.[0]], ["Start", s.start_date], ["Expiry", s.expiry_date], ["Validity", s.validity]]} />
        {s.benefits.map((b) => <Panel key={b.category} className="mt-2" title={b.label}><div className="text-sm text-[#172033]">Total {b.units}{b.remaining === null ? "" : ` · used ${b.used} · remaining ${b.remaining}`}</div></Panel>)}
      </> : <p className="text-sm text-[#64748B]">No subscription was activated for this payment.</p>)}
      {d.data && tab === "verification" && (v ? <>
        <Lines rows={[["Razorpay order", v.order_id], ["Environment", v.environment], ["Expected amount", `${money(v.expected_minor)} ${v.currency || ""}`], ["Order status", v.order_status], ["Gateway payment status", v.gateway_status || "not captured"], ["Gateway method", v.gateway_method], ["Order created", when(v.created_at)], ["Paid", when(v.paid_at)], ["Subscription activated", v.activated ? "Yes" : "No"], ["Receipt attempts", v.receipt_attempts], ["Receipt error", v.receipt_error], ["E-mail recipient", v.email_recipient], ["E-mail error", v.email_error]]} />
        {v.email_history.length > 0 && <Panel title="E-mail attempts" className="mt-3"><ul className="pl-4 m-0 text-xs text-[#172033]">{v.email_history.map((h, i) => <li key={i}>{when(h.at)} — {h.status}{h.manual ? " (manual)" : ""}{h.error ? `: ${h.error}` : ""}</li>)}</ul></Panel>}
      </> : <p className="text-sm text-[#64748B]">This purchase was recorded before online payment verification existed.</p>)}
    </Modal>
  );
};

const Preview = ({ row, onClose }) => {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let made = "", gone = false;
    fetchPdf("payments/receipt", { transaction_id: row.transaction_id, preview: true }).then((blob) => { if (!gone) { made = URL.createObjectURL(blob); setUrl(made); } }).catch((e) => setError(e.message));
    return () => { gone = true; if (made) URL.revokeObjectURL(made); };
  }, [row.transaction_id]);
  return (
    <Modal title="Receipt preview" subtitle={row.receipt.number} onClose={onClose} size="xl">
      {error ? <div role="alert" className="text-sm text-red-700">{error}</div> : url ? <iframe title="Receipt PDF" src={url} className="w-full border rounded-lg border-[#E2E8F0]" style={{ height: "70vh" }} /> : <Spinner />}
    </Modal>
  );
};

const PaymentsCenter = ({ version }) => {
  const [mode, setMode] = useState("");
  const [f, setF] = useState(EMPTY);
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(10);
  const [open, setOpen] = useState(null);
  const [preview, setPreview] = useState(null);
  const search = useDebounced(f.search);
  const query = { ...f, search, mode };
  const list = useLoad(() => api("payments", { ...query, page, page_size: size }), JSON.stringify({ query, page, size, version }));
  const menu = useMenu();
  const set = (k, v) => { setF((x) => ({ ...x, [k]: v })); setPage(1); };
  const d = list.data, s = d?.stats;
  const canManage = useModuleCan("plans").edit;
  const canExport = useModuleCan("plan_history").export;

  const guard = (task) => task().catch((e) => toast.error(e.message));
  const action = (row, name) => guard(async () => { const r = await api("payments/action", { transaction_id: row.transaction_id, action: name }); toast.success(r.message); list.reload(); });
  const download = (row) => guard(async () => savePdf(await fetchPdf("payments/receipt", { transaction_id: row.transaction_id }), row.receipt.filename));
  const exportRows = (only) => guard(async () => {
    const r = await api("payments", only ? { search: only, export: true } : { ...query, export: true });
    csv("plan-payments", ["Transaction ID", "Customer", "E-mail", "Plan", "Original", "Discount", "Paid", "Method", "Payment ID", "Payment status", "Subscription", "Receipt", "E-mail status", "Mode", "Date"],
      r.payments.map((p) => [p.transaction_id, p.name, p.email, p.plan_name, p.original_minor == null ? "" : p.original_minor / 100, p.discount_minor == null ? "" : p.discount_minor / 100, p.amount_minor == null ? "" : p.amount_minor / 100, p.method, p.payment_id, p.payment_status, p.subscription_status, p.receipt.number, p.email_delivery.status, p.mode, p.date]));
  });

  const items = (p) => [
    ["View Transaction", Eye, () => setOpen({ row: p, start: "transaction" })],
    ["View Customer", User, () => setOpen({ row: p, start: "customer" })],
    ["View Subscription", ListChecks, () => setOpen({ row: p, start: "subscription" })],
    ["View Verification Details", ShieldCheck, () => setOpen({ row: p, start: "verification" })],
    ...(p.receipt.status === "generated" ? [["Preview Receipt PDF", FileText, () => setPreview(p)], ["Download Receipt PDF", Download, () => download(p)]] : []),
    ...(canManage && p.receipt.status === "generated" ? [["Resend Receipt Email", Mail, () => action(p, "resend")]] : []),
    ...(canManage && p.payment_status === "paid" ? [["Retry Receipt Generation", RefreshCw, () => action(p, "regenerate")]] : []),
    ...(canExport ? [["Export This Record", Download, () => exportRows(p.transaction_id)]] : []),
  ];

  const cards = [
    ["total", "Total Transactions", s?.total, Receipt, "bg-purple-50 text-[#8B2CF5]"],
    ["paid", "Successful Payments", s?.successful, CheckCircle2, "bg-green-50 text-green-600"],
    ["failed", "Failed / Cancelled", s?.failed, XCircle, "bg-red-50 text-red-600"],
    ["pending", "Pending Payments", s?.pending, Clock, "bg-orange-50 text-orange-600"],
    ["active", "Active Subscriptions", s?.active, UserCheck, "bg-blue-50 text-blue-600"],
    ["revenue", "Total Revenue (live)", s && fromMinor(s.revenue_minor), IndianRupee, "bg-emerald-50 text-emerald-600"],
    ["receipts", "Receipts Generated", s?.receipts, FileText, "bg-indigo-50 text-indigo-600"],
    ["mail", "Email Delivery Failures", s?.email_failures, MailWarning, "bg-amber-50 text-amber-600"],
  ];
  const sel = (k, label, map) => <select aria-label={label} className={inputCls} value={f[k]} onChange={(e) => set(k, e.target.value)}><option value="">{label}: any</option>{Object.entries(map).filter(([v]) => v !== "none" || k === "subscription_status" || k === "receipt_status").map(([v, [text]]) => <option key={v} value={v}>{text}</option>)}</select>;
  const rows = d?.payments || [];

  return (
    <div data-testid="payments-center">
      <Tabs label="Payment mode" value={mode} onChange={(v) => { setMode(v); setPage(1); }} tabs={[["", "All records"], ["live", "Live payments"], ["test", "Test payments"]]} />
      <Stats cards={cards} />
      <p className="mb-3 text-xs text-[#64748B]">Revenue counts live-mode payments net of refunds. Test-mode payments{s ? ` (${fromMinor(s.test_revenue_minor)})` : ""} are never included.</p>
      {d && !d.email_configured && <div className="flex items-center gap-2 px-3 py-2 mb-3 text-sm border rounded-lg text-amber-800 bg-amber-50 border-amber-200"><AlertTriangle size={15} />E-mail is not configured, so receipts cannot be e-mailed.</div>}

      <section aria-label="Payment filters" className="p-3 mb-3 bg-white border rounded-2xl border-[#E2E8F0]">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
          <SearchBox label="Search payments" placeholder="Customer, e-mail, payment ID or receipt number" value={f.search} onChange={(v) => set("search", v)} />
          <select aria-label="Plan" className={inputCls} value={f.plan_id} onChange={(e) => set("plan_id", e.target.value)}><option value="">All plans</option>{(d?.plans || []).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
          {sel("payment_status", "Payment", PAYMENT)}
          {sel("subscription_status", "Subscription", SUBSCRIPTION)}
          {sel("receipt_status", "Receipt", RECEIPT)}
          {sel("email_status", "E-mail", EMAIL)}
          <input type="date" aria-label="From date" className={inputCls} value={f.date_from} onChange={(e) => set("date_from", e.target.value)} />
          <input type="date" aria-label="To date" className={inputCls} value={f.date_to} onChange={(e) => set("date_to", e.target.value)} />
        </div>
        <div className="flex flex-wrap justify-end gap-2 mt-2">
          <Btn tone="light" small onClick={() => { setF(EMPTY); setPage(1); }}>Clear filters</Btn>
          {canExport && <Btn tone="light" small onClick={() => exportRows("")}><Download size={13} />Export CSV</Btn>}
        </div>
      </section>

      {list.error ? <Failed error={list.error} onRetry={list.reload} /> : !d ? <Skeleton /> : !rows.length ? <Empty icon={Receipt} title="No payment records" text="Payments appear here as customers buy plans." /> : (
        <>
          <TableShell minWidth={1500} columns={["Transaction ID", "Customer", "Plan", "Original", "Discount", "Paid", "Method / Payment ID", "Payment", "Subscription", "Receipt", "E-mail", "Date", "Actions"]}>
            {rows.map((p) => (
              <tr key={p.transaction_id} className="group">
                <Td><span className="font-mono text-[11px]" title={p.transaction_id}>…{p.transaction_id.slice(-8)}</span>{p.mode === "test" && <div><Pill tone="amber">Test</Pill></div>}</Td>
                <Td className="max-w-[200px]"><div className="font-semibold break-words">{p.name}</div><div className="text-xs break-all text-[#64748B]">{p.email}</div></Td>
                <Td>{p.plan_name}</Td>
                <Td className="whitespace-nowrap">{money(p.original_minor)}</Td>
                <Td className="whitespace-nowrap">{money(p.discount_minor)}</Td>
                <Td className="font-bold whitespace-nowrap">{money(p.amount_minor)}</Td>
                <Td><div className="capitalize">{p.method || "—"}</div><div className="text-[11px] font-mono break-all text-[#64748B]">{p.payment_id || "—"}</div></Td>
                <Td><State map={PAYMENT} value={p.payment_status} /></Td>
                <Td><State map={SUBSCRIPTION} value={p.subscription_status} /></Td>
                <Td><div className={cx("text-[11px] whitespace-nowrap", !p.receipt.number && "hidden")}>{p.receipt.number}</div><State map={RECEIPT} value={p.receipt.status} /></Td>
                <Td><State map={EMAIL} value={p.email_delivery.status} /></Td>
                <Td className="whitespace-nowrap">{when(p.date)}</Td>
                <Td actions>{menu.dots(p.name, items(p))}</Td>
              </tr>
            ))}
          </TableShell>
          <Pager meta={d} onPage={setPage} onSize={(n) => { setSize(n); setPage(1); }} />
        </>
      )}
      {menu.node}
      {open && <Detail {...open} onClose={() => setOpen(null)} />}
      {preview && <Preview row={preview} onClose={() => setPreview(null)} />}
    </div>
  );
};

export default PaymentsCenter;
