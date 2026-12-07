import React, { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { LegalLinks } from "../legal/LegalWidgets";

// Shown before payment: the server's price for this customer, running offers, and the coupon box.
// Every figure comes from /cust_api/coupon_quote; the order amount is calculated again by the server.
const API = process.env.REACT_APP_API_URL;
const rupee = (v) => `₹${Number(v || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

const CheckoutSummary = ({ plan, userId, onClose, onPay }) => {
  const [quote, setQuote] = useState(null);
  const [error, setError] = useState("");
  const [codeError, setCodeError] = useState("");
  const [code, setCode] = useState("");
  const [applied, setApplied] = useState("");
  const [busy, setBusy] = useState(false);
  const [optIn, setOptIn] = useState(false);

  const load = useCallback(
    async (coupon) => {
      setBusy(true);
      setCodeError("");
      try {
        const res = await axios.post(`${API}/cust_api/coupon_quote`, { user_id: userId, plan_auto_id: plan._id, coupon_code: coupon });
        setQuote(res.data);
        setOptIn(res.data.promo_opt_in);
        setApplied(res.data.applied.some((a) => a.kind === "coupon") ? coupon : "");
        setError("");
      } catch (e) {
        const msg = e.response?.data?.msg || "The price could not be calculated. Please try again.";
        if (coupon) setCodeError(msg);
        else setError(msg);
      } finally {
        setBusy(false);
      }
    },
    [plan._id, userId],
  );

  useEffect(() => {
    load("");
  }, [load]);

  const consent = (on) => {
    setOptIn(on);
    axios.post(`${API}/cust_api/promo_consent`, { user_id: userId, opt_in: on }).catch(() => setOptIn(!on));
  };

  return (
    <div className="fixed inset-0 z-[1100] flex items-center justify-center px-4 bg-black bg-opacity-50" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label="Checkout" className="w-full max-w-md max-h-[92vh] overflow-y-auto bg-white shadow-2xl rounded-3xl p-5">
        <h2 className="m-0 text-xl font-bold text-[#17253a]">Checkout</h2>
        <p className="m-0 mt-1 text-[13px] text-gray-500">{plan.plan_name}</p>

        {error && (
          <div role="alert" className="p-3 mt-3 text-sm text-red-700 rounded-xl bg-red-50">
            {error}{" "}
            <button type="button" className="underline" onClick={() => load("")}>Retry</button>
          </div>
        )}
        {!quote && !error && <p className="mt-4 text-sm text-gray-500">Calculating your price…</p>}

        {quote && (
          <>
            {quote.coupons_enabled && (
              <div className="mt-4">
                <label htmlFor="coupon-code" className="text-[13px] font-semibold text-[#17253a]">Have a coupon code?</label>
                <div className="flex gap-2 mt-1">
                  <input id="coupon-code" value={code} onChange={(e) => setCode(e.target.value.toUpperCase().replace(/\s/g, ""))} maxLength={24} placeholder="Enter code"
                    className="flex-1 min-w-0 px-3 py-2 text-sm border rounded-xl border-[#FAD3DB]" />
                  <button type="button" disabled={busy || !code} onClick={() => load(code)} className="px-4 py-2 text-sm font-semibold text-[#D61F45] border-[1.5px] border-[#D61F45] rounded-xl disabled:opacity-50">Apply</button>
                </div>
                {codeError && <p role="alert" className="m-0 mt-1 text-[13px] text-red-600">{codeError}</p>}
                {applied && <p className="m-0 mt-1 text-[13px] text-green-700">Coupon {applied} applied. <button type="button" className="underline" onClick={() => { setCode(""); load(""); }}>Remove</button></p>}
              </div>
            )}
            {quote.note && <p className="p-2 mt-2 mb-0 text-[12px] rounded-lg bg-amber-50 text-amber-800">{quote.note}</p>}

            <div className="p-4 mt-4 text-sm rounded-2xl bg-[#FFF7F9] border border-[#FDE8EC]" data-testid="checkout-summary">
              <div className="flex justify-between"><span>Plan price</span><span>{rupee(quote.original)}</span></div>
              {quote.applied.map((a) => (
                <div key={`${a.kind}-${a.name}`} className="flex justify-between gap-3 mt-1 text-green-700"><span>{a.kind === "coupon" ? `Coupon ${a.code}` : a.name}</span><span>−{rupee(a.discount)}</span></div>
              ))}
              {quote.tax && (
                <div className="flex justify-between mt-1 text-gray-600"><span>GST {quote.tax.rate}% {quote.tax.inclusive ? "(included)" : ""}</span><span>{quote.tax.inclusive ? "" : "+"}{rupee(quote.tax.amount)}</span></div>
              )}
              <div className="flex justify-between pt-2 mt-2 text-[16px] font-bold border-t border-[#FDE8EC] text-[#17253a]"><span>You pay</span><span>{rupee(quote.final)}</span></div>
            </div>
            <label className="flex items-start gap-2 mt-3 text-[12px] text-gray-600">
              <input type="checkbox" checked={optIn} onChange={(e) => consent(e.target.checked)} className="mt-0.5" />
              <span>Send me offers and coupons by e-mail / SMS (you can switch this off any time).</span>
            </label>
          </>
        )}

        <LegalLinks types={["terms", "refund", "cancellation"]} />
        <div className="grid grid-cols-2 gap-3 mt-5">
          <button type="button" onClick={onClose} className="py-2.5 font-semibold bg-white border-[1.5px] rounded-xl border-[#D61F45] text-[#D61F45]">Cancel</button>
          <button type="button" disabled={!quote || busy} onClick={() => onPay(applied)} className="py-2.5 font-semibold text-white rounded-xl bg-gradient-to-r from-[#D61F45] to-[#B91C3C] disabled:opacity-60">
            {quote && Number(quote.final) === 0 ? "Activate" : quote ? `Pay ${rupee(quote.final)}` : "Pay"}
          </button>
        </div>
      </div>
    </div>
  );
};

export default CheckoutSummary;
