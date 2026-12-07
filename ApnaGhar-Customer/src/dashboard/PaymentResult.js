import React, { useEffect, useRef, useState } from "react";
import { useHistory } from "react-router-dom";
import { toast } from "react-toastify";
import { CheckCircle, Clock, DownloadSimple, EnvelopeSimple, X } from "@phosphor-icons/react";
import { day, downloadReceipt, emailMessage, inr, paymentPost } from "./paymentsApi";

const CSS = `
@keyframes agPop{0%{transform:scale(.4);opacity:0}70%{transform:scale(1.08);opacity:1}100%{transform:scale(1)}}
@keyframes agDraw{to{stroke-dashoffset:0}}
.ag-pop{animation:agPop .45s ease-out both}.ag-tick{stroke-dasharray:60;stroke-dashoffset:60;animation:agDraw .5s .3s ease-out forwards}
@media (prefers-reduced-motion:reduce){.ag-pop,.ag-tick{animation:none;stroke-dashoffset:0}}`;

const Row = ({ label, value }) => (
  <div className="flex justify-between gap-4 py-1.5 text-[13px] border-b border-[#FDE8EC] last:border-0">
    <span className="text-gray-500">{label}</span>
    <span className="font-semibold text-right break-all text-[#17253a]">{value || "—"}</span>
  </div>
);

// Shown after checkout. Everything displayed comes from the server's verified record of the payment.
const PaymentResult = ({ initial, onClose, onViewPlans }) => {
  const history = useHistory();
  const [payment, setPayment] = useState(initial);
  const [downloading, setDownloading] = useState(false);
  const polls = useRef(0);
  const paid = payment.payment_status === "paid";
  const waiting = !paid ? payment.payment_status === "pending" : ["none", "pending", "sending", "waiting"].includes(payment.email.status) || payment.receipt.status !== "generated";

  useEffect(() => {
    if (!waiting || polls.current > 30) return undefined;
    const timer = setTimeout(async () => {
      polls.current += 1;
      try {
        const res = await paymentPost("payment_status", { transaction_id: payment.transaction_id });
        setPayment(res.data.payment);
      } catch (e) {
        setPayment((p) => ({ ...p }));
      }
    }, paid ? 3000 : 6000);
    return () => clearTimeout(timer);
  }, [payment, waiting, paid]);

  const download = async () => {
    setDownloading(true);
    try {
      await downloadReceipt(payment.transaction_id, payment.receipt.filename);
    } catch (e) {
      toast.error(e.message);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[1200] flex items-center justify-center px-3 bg-black bg-opacity-60">
      <style>{CSS}</style>
      <div role="dialog" aria-modal="true" aria-label={paid ? "Payment successful" : "Payment pending"} data-testid="payment-result"
        className="relative w-full max-w-lg max-h-[94vh] overflow-y-auto bg-white shadow-2xl rounded-3xl p-5 sm:p-7">
        <button type="button" aria-label="Close" onClick={onClose} className="absolute flex items-center justify-center w-9 h-9 rounded-full top-3 right-3 bg-[#FDE8EC] text-[#D61F45]">
          <X size={16} weight="bold" />
        </button>

        <div className="text-center">
          {paid ? (
            <div className="flex items-center justify-center w-20 h-20 mx-auto bg-green-100 rounded-full ag-pop">
              <svg width="46" height="46" viewBox="0 0 46 46" aria-hidden="true">
                <path className="ag-tick" d="M10 24l9 9 18-19" fill="none" stroke="#15803D" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </div>
          ) : (
            <div className="flex items-center justify-center w-20 h-20 mx-auto rounded-full ag-pop bg-amber-100 text-amber-700"><Clock size={42} weight="fill" /></div>
          )}
          <h2 className="m-0 mt-3 text-2xl font-extrabold text-[#17253a]">{paid ? "Payment Successful!" : "Payment is being confirmed"}</h2>
          <p className="m-0 mt-1 text-[14px] text-gray-500">
            {paid ? "Your subscription has been activated." : "Your plan will be activated automatically once the payment is captured. Please do not pay again."}
          </p>
          {payment.mode === "test" && <span className="inline-block px-3 py-1 mt-2 text-[11px] font-bold rounded-full bg-amber-100 text-amber-800">TEST PAYMENT</span>}
        </div>

        <div className="p-4 mt-4 rounded-2xl bg-[#FFF7F9] border border-[#FDE8EC]">
          <Row label="Plan" value={payment.plan_name} />
          <Row label={paid ? "Amount paid" : "Amount"} value={inr(payment.amount_minor)} />
          {paid && <Row label="Receipt number" value={payment.receipt.number || "Being generated"} />}
          <Row label="Payment ID" value={payment.payment_id || "Awaiting confirmation"} />
          {paid && <Row label="Validity" value={payment.validity} />}
          {paid && <Row label="Valid until" value={day(payment.expiry_date)} />}
        </div>

        {paid && payment.benefits.length > 0 && (
          <ul className="grid gap-1.5 p-0 m-0 mt-3 list-none sm:grid-cols-2">
            {payment.benefits.map((b) => (
              <li key={b.category} className="flex items-start gap-2 text-[13px] text-[#17253a]">
                <CheckCircle size={17} weight="fill" className="flex-shrink-0 text-green-600" />
                <span>{b.label}: <b>{b.units} units</b></span>
              </li>
            ))}
          </ul>
        )}

        {paid && (
          <p role="status" data-testid="email-status" className="flex items-start gap-2 p-3 m-0 mt-3 text-[13px] rounded-xl bg-gray-50 text-gray-700">
            <EnvelopeSimple size={18} weight="fill" className="flex-shrink-0 text-[#D61F45]" />
            {emailMessage(payment.email.status)}
          </p>
        )}

        <div className="grid gap-2.5 mt-5 sm:grid-cols-2">
          {paid && (
            <button type="button" onClick={download} disabled={downloading}
              className="flex items-center justify-center gap-2 py-3 text-[14px] font-semibold text-white rounded-xl sm:col-span-2 bg-gradient-to-r from-[#D61F45] to-[#B91C3C] disabled:opacity-60">
              <DownloadSimple size={18} weight="bold" /> {downloading ? "Preparing…" : "Download Receipt"}
            </button>
          )}
          <button type="button" onClick={onViewPlans} className="py-2.5 text-[14px] font-semibold bg-white border-[1.5px] rounded-xl border-[#D61F45] text-[#D61F45]">View My Plans</button>
          <button type="button" onClick={() => history.push("/")} className="py-2.5 text-[14px] font-semibold bg-white border rounded-xl border-gray-300 text-[#17253a]">Continue Exploring Properties</button>
        </div>
      </div>
    </div>
  );
};

export default PaymentResult;
