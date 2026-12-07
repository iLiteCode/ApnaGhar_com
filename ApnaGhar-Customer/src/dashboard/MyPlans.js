import React, { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "react-toastify";
import { ArrowClockwise, Crown, DownloadSimple, EnvelopeSimple, Info, Receipt, X } from "@phosphor-icons/react";
import { RELOGIN, day, downloadReceipt, errorMessage, inr, paymentPost } from "./paymentsApi";

const BADGES = {
  active: ["Active", "bg-green-100 text-green-700"],
  scheduled: ["Scheduled", "bg-blue-100 text-blue-700"],
  expired: ["Expired", "bg-gray-200 text-gray-600"],
  cancelled: ["Cancelled", "bg-red-100 text-red-700"],
  pending: ["Awaiting payment confirmation", "bg-amber-100 text-amber-800"],
};
const PAYMENT = { paid: "Paid", free: "Free", pending: "Pending", refunded: "Refunded", partially_refunded: "Partly refunded", unverified: "Recorded (not verified online)" };

const Fact = ({ label, children }) => (
  <div className="px-3 py-2 min-w-0 rounded-xl bg-[#FFF7F9]">
    <p className="m-0 text-[11px] text-gray-500">{label}</p>
    <p className="m-0 text-[13.5px] font-bold break-words text-[#17253a]">{children}</p>
  </div>
);

const Sheet = ({ title, rows, onClose }) => (
  <div className="fixed inset-0 z-[1100] flex items-center justify-center px-4 bg-black bg-opacity-50" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
    <div role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-md max-h-[92vh] overflow-y-auto bg-white shadow-2xl rounded-3xl p-5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="m-0 text-lg font-bold text-[#17253a]">{title}</h3>
        <button type="button" aria-label="Close" onClick={onClose} className="flex items-center justify-center w-9 h-9 rounded-full bg-[#FDE8EC] text-[#D61F45]"><X size={16} weight="bold" /></button>
      </div>
      <dl className="m-0 mt-3">
        {rows.filter(Boolean).map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4 py-2 text-[13px] border-b border-[#FDE8EC] last:border-0">
            <dt className="text-gray-500">{k}</dt>
            <dd className="m-0 font-semibold text-right break-all text-[#17253a] whitespace-pre-line">{v || "—"}</dd>
          </div>
        ))}
      </dl>
    </div>
  </div>
);

const MyPlans = ({ plans, imageSrc, onRenew, onBrowse, focus }) => {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [relogin, setRelogin] = useState(false);
  const [sheet, setSheet] = useState(null);
  const [busy, setBusy] = useState("");
  const focused = useRef(false);

  const load = useCallback(async () => {
    try {
      const res = await paymentPost("my_payments");
      setRows(res.data.payments);
      setError("");
    } catch (e) {
      if (e.response?.data?.code === "login_required") setRelogin(true);
      else setError(errorMessage(e, "Your plans could not be loaded."));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!rows || !focus || focused.current) return;
    focused.current = true;
    const el = document.getElementById(`plan-${focus}`);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
  }, [rows, focus]);

  const run = async (key, task) => {
    setBusy(key);
    try {
      await task();
    } catch (e) {
      toast.error(errorMessage(e, e.message || "Please try again."));
    } finally {
      setBusy("");
    }
  };

  const resend = (p) => run(`mail-${p.transaction_id}`, async () => {
    const res = await paymentPost("receipt/resend", { transaction_id: p.transaction_id });
    toast.success(res.data.msg);
    load();
  });

  const signOut = () => {
    sessionStorage.clear();
    window.location.href = "/";
  };

  if (relogin)
    return (
      <div role="alert" className="p-6 text-center bg-white border border-[#FDE8EC] rounded-2xl">
        <p className="m-0 text-[15px] font-semibold text-[#17253a]">{RELOGIN}</p>
        <button type="button" onClick={signOut} className="px-6 py-2.5 mt-3 text-sm font-semibold text-white rounded-xl bg-[#D61F45]">Log out and sign in again</button>
      </div>
    );
  if (error)
    return (
      <div role="alert" className="p-6 text-center text-red-700 bg-red-50 rounded-2xl">
        {error} <button type="button" onClick={load} className="font-semibold underline">Retry</button>
      </div>
    );
  if (!rows) return <p className="p-6 text-center text-gray-500">Loading your plans…</p>;
  if (!rows.length)
    return (
      <div className="p-10 text-center bg-white border border-[#FDE8EC] rounded-2xl">
        <Crown size={48} weight="fill" className="text-[#D61F45]" />
        <h3 className="m-0 mt-2 text-xl font-bold text-[#17253a]">No Plans Purchased</h3>
        <button type="button" onClick={onBrowse} className="px-6 py-2.5 mt-3 text-sm font-semibold text-white rounded-xl bg-[#D61F45]">Browse All Plans</button>
      </div>
    );

  return (
    <div className="grid grid-cols-1 gap-4 2xl:grid-cols-2">
      {rows.map((p) => {
        const state = p.payment_status === "pending" ? "pending" : p.subscription_state;
        const [badge, tone] = BADGES[state] || ["—", "bg-gray-100 text-gray-600"];
        const hasReceipt = p.payment_status !== "pending" && p.receipt.status !== "none";
        const renewable = plans.find((x) => x._id === p.plan_id);
        return (
          <article key={p.transaction_id} id={`plan-${p.transaction_id}`} data-testid="my-plan-card"
            className={`flex flex-col gap-3 p-4 bg-white border rounded-2xl ${focus === p.transaction_id ? "border-[#D61F45] ring-2 ring-[#FAD3DB]" : "border-[#FDE8EC]"} shadow-[0_8px_24px_rgba(214,31,69,0.06)]`}>
            <div className="flex gap-3">
              <img src={imageSrc(p.plan_image)} alt="" className="flex-shrink-0 object-cover w-20 h-20 rounded-xl bg-[#FFF1F4]" />
              <div className="min-w-0">
                <h3 className="m-0 text-[17px] font-bold break-words text-[#17253a]">{p.plan_name}</h3>
                <span className={`inline-block px-2.5 py-0.5 mt-1 text-[11px] font-bold rounded-md ${tone}`}>{badge}</span>
                {p.mode === "test" && <span className="inline-block px-2 py-0.5 mt-1 ml-1 text-[11px] font-bold rounded-md bg-amber-100 text-amber-800">TEST</span>}
                <p className="m-0 mt-1 text-[12px] text-gray-500 break-all">{p.receipt.number ? `Receipt ${p.receipt.number}` : hasReceipt ? "Receipt is being prepared" : "No online receipt"}</p>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Fact label="Purchased">{day(p.purchase_date)}</Fact>
              <Fact label="Expires">{day(p.expiry_date)}</Fact>
              <Fact label="Total paid">{inr(p.amount_minor)}</Fact>
              <Fact label="Payment">{PAYMENT[p.payment_status] || p.payment_status}</Fact>
            </div>

            {p.benefits.map((b) => {
              const known = b.remaining !== null;
              const pct = known && b.units ? Math.round((b.used / b.units) * 100) : 0;
              return (
                <div key={b.category}>
                  <div className="flex flex-wrap justify-between gap-2 text-[12.5px] text-[#17253a]">
                    <span className="font-semibold">{b.label}</span>
                    <span className="text-gray-600">{known ? `Total ${b.units} · Used ${b.used} · Remaining ${b.remaining}` : `Total ${b.units} units`}</span>
                  </div>
                  <div className="h-2 mt-1 overflow-hidden rounded-full bg-[#FDE8EC]" role="progressbar" aria-label={`${b.label} used`} aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
                    <div className="h-full rounded-full bg-gradient-to-r from-[#D61F45] to-[#E8456A]" style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}

            <div className="flex flex-wrap gap-2 mt-auto">
              <button type="button" className="ag-act" onClick={() => setSheet({ title: "Plan details", rows: [
                ["Plan", p.plan_name], ["Description", p.description], ["Status", badge], ["Validity", p.validity], ["Start date", day(p.start_date)], ["Expiry date", day(p.expiry_date)],
                ["Benefits", p.benefits.map((b) => `${b.label}: ${b.units} units`).join("\n")]] })}>
                <Info size={15} weight="bold" /> Plan Details
              </button>
              <button type="button" className="ag-act" onClick={() => setSheet({ title: "Payment details", rows: [
                ["Transaction ID", p.transaction_id], ["Payment status", PAYMENT[p.payment_status] || p.payment_status], ["Amount", inr(p.amount_minor)], ["Method", p.method],
                ["Payment ID", p.payment_id], p.order_id && ["Order ID", p.order_id], ["Paid on", p.paid_at ? new Date(p.paid_at).toLocaleString("en-IN") : "—"], ["Receipt number", p.receipt.number]] })}>
                <Receipt size={15} weight="bold" /> Payment Details
              </button>
              {hasReceipt && (
                <button type="button" className="ag-act ag-act-solid" disabled={busy === `pdf-${p.transaction_id}`}
                  onClick={() => run(`pdf-${p.transaction_id}`, () => downloadReceipt(p.transaction_id, p.receipt.filename))}>
                  <DownloadSimple size={15} weight="bold" /> Download PDF Receipt
                </button>
              )}
              {hasReceipt && p.receipt.status === "generated" && (
                <button type="button" className="ag-act" disabled={busy === `mail-${p.transaction_id}`} onClick={() => resend(p)}>
                  <EnvelopeSimple size={15} weight="bold" /> {busy === `mail-${p.transaction_id}` ? "Sending…" : "Resend Receipt Email"}
                </button>
              )}
              {renewable && p.payment_status !== "pending" && (
                <button type="button" className="ag-act" onClick={() => onRenew(renewable)}><ArrowClockwise size={15} weight="bold" /> Renew Plan</button>
              )}
            </div>
          </article>
        );
      })}
      <style>{`.ag-act{display:inline-flex;align-items:center;gap:6px;padding:8px 12px;font-size:12.5px;font-weight:600;border-radius:10px;border:1.5px solid #D61F45;color:#D61F45;background:#fff}
.ag-act:hover{background:#FDE8EC}.ag-act:disabled{opacity:.6;cursor:wait}.ag-act-solid{background:#D61F45;color:#fff}.ag-act-solid:hover{background:#B91C3C}`}</style>
      {sheet && <Sheet {...sheet} onClose={() => setSheet(null)} />}
    </div>
  );
};

export default MyPlans;
