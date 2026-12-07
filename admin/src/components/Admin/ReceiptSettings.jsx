import React, { useEffect, useState } from "react";
import { ToastContainer, toast } from "react-toastify";
import "react-toastify/dist/ReactToastify.css";
import { Download, Eye, Save, Send } from "lucide-react";
import { Btn, Check, ErrBox, Field, inputCls, Modal, Note, Spinner } from "../VirtualTours/tourUi";
import { Failed, Page, Panel, Skeleton, mediaUrl, useLoad } from "../shared/adminKit";
import { api } from "../Subscriptions/planUi";
import { fetchPdf, savePdf } from "../Subscriptions/pdfFiles";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

const ReceiptSettings = () => {
  const load = useLoad(() => api("receipt-settings"), "receipt-settings");
  const [f, setF] = useState(null);
  const [logo, setLogo] = useState(null);
  const [errors, setErrors] = useState({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [preview, setPreview] = useState("");
  const [to, setTo] = useState("");

  useEffect(() => { if (load.data) setF(load.data.settings); }, [load.data]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const d = load.data;
  const canEdit = !!d?.viewer?.is_superuser;
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));

  const run = async (name, task) => {
    setBusy(name); setError("");
    try { await task(); } catch (e) { setError(e.message); setErrors(e.errors || {}); toast.error(e.message); } finally { setBusy(""); }
  };
  const save = () => run("save", async () => {
    setErrors({});
    const form = new FormData();
    Object.entries(f).forEach(([k, v]) => k !== "logo" && form.append(k, v === null || v === undefined ? "" : v));
    if (logo === "remove") form.append("remove_logo", "true");
    else if (logo) form.append("logo", logo);
    const r = await api("receipt-settings/save", {}, form);
    toast.success(r.message); setLogo(null); load.reload();
  });
  const showSample = () => run("preview", async () => setPreview(URL.createObjectURL(await fetchPdf("receipt-settings/sample", { preview: true }))));
  const getSample = () => run("download", async () => savePdf(await fetchPdf("receipt-settings/sample", {}), "ApnaGhar-SAMPLE-Receipt.pdf"));
  const test = () => run("test", async () => toast.success((await api("receipt-settings/test-email", { to })).message));

  const text = (k, label, props = {}, help) => (
    <Field label={label} error={errors[k]} help={help}>
      <input className={inputCls} disabled={!canEdit} value={f[k] ?? ""} onChange={(e) => set(k, e.target.value)} {...props} />
    </Field>
  );

  return (
    <Page title="Receipt & Invoice Settings" subtitle="What is printed on subscription payment receipts and sent with them."
      actions={<>
        <Btn tone="light" disabled={!!busy || !f} onClick={showSample}><Eye size={15} />Preview Receipt</Btn>
        <Btn tone="light" disabled={!!busy || !f} onClick={getSample}><Download size={15} />Download Sample Receipt</Btn>
        <Btn disabled={!canEdit || !!busy || !f} onClick={save}><Save size={15} />{busy === "save" ? "Saving…" : "Save"}</Btn>
      </>}>
      <ToastContainer position="top-right" autoClose={4500} style={{ zIndex: 1200 }} />
      {load.error && <Failed error={load.error} onRetry={load.reload} />}
      {!f && !load.error && <Skeleton />}
      {f && d && (
        <>
          {!canEdit && <Note>Only a Super Admin can change these settings. You can preview and download the sample.</Note>}
          <Note>Preview and sample receipts use the saved settings and are marked “SAMPLE – NOT VALID FOR PAYMENT”. Receipts already issued keep the details they were issued with.</Note>
          <ErrBox>{error}</ErrBox>
          <div className="grid gap-4 xl:grid-cols-2">
            <Panel title="Company details">
              {text("company_legal_name", "Company legal name", {}, `Blank uses: ${d.effective.name}`)}
              {text("address", "Registered address", {}, d.effective.address ? `Blank uses: ${d.effective.address}` : "No address is configured yet.")}
              <div className="grid gap-x-3 sm:grid-cols-2">
                {text("support_email", "Support e-mail", {}, d.effective.email && `In use: ${d.effective.email}`)}
                {text("support_phone", "Support phone", {}, d.effective.phone && `In use: ${d.effective.phone}`)}
                {text("website_url", "Website URL", { placeholder: "https://" })}
                {text("customer_site_url", "Customer site address for e-mail links", { placeholder: d.site_url })}
              </div>
              <Field label="Company logo (PNG, JPG or WebP, up to 2 MB)" error={errors.logo} help="Without a logo the ApnaGhar mark is drawn.">
                <input type="file" accept="image/png,image/jpeg,image/webp" disabled={!canEdit} onChange={(e) => setLogo(e.target.files[0] || null)} />
              </Field>
              {d.effective.logo && logo !== "remove" && <div className="flex items-center gap-3"><img src={mediaUrl(d.effective.logo)} alt="Current logo" className="h-12" />{canEdit && f.logo && <Btn tone="light" small onClick={() => setLogo("remove")}>Remove on save</Btn>}</div>}
            </Panel>
            <Panel title="Numbering and text">
              <div className="grid gap-x-3 sm:grid-cols-2">
                {text("receipt_prefix", "Receipt prefix", { maxLength: 10 }, "Test payments add -TEST- and use their own sequence.")}
                <Field label="Financial year starts in" error={errors.fy_start_month}><select className={inputCls} disabled={!canEdit} value={f.fy_start_month} onChange={(e) => set("fy_start_month", Number(e.target.value))}>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select></Field>
              </div>
              {text("footer_message", "Receipt footer message")}
              {text("email_subject", "E-mail subject", {}, "{receipt_number} and {plan_name} are replaced. Test payments are prefixed [TEST].")}
              {text("email_footer", "E-mail footer line")}
              <Check label="Send the receipt automatically after payment" checked={f.auto_email} disabled={!canEdit} onChange={(v) => set("auto_email", v)} />
              {text("test_recipients", "Authorised test e-mail addresses", {}, "With a real mail server, receipts of TEST payments are sent only to these addresses.")}
            </Panel>
            <Panel title="GST / tax">
              <Note>{d.tax_invoice_ready ? "Tax details are complete and confirmed: live payments are issued as tax invoices." : "Receipts are issued as ordinary payment receipts, not tax invoices."}</Note>
              <Check label="Apply GST to subscription payments" checked={f.gst_enabled} disabled={!canEdit} onChange={(v) => set("gst_enabled", v)} />
              <div className="grid gap-x-3 sm:grid-cols-2">
                {text("gstin", "GSTIN", { maxLength: 15 })}
                {text("gst_rate", "GST rate (%)", { inputMode: "decimal" })}
                {text("sac_code", "SAC code", { maxLength: 8 })}
                {text("place_of_supply", "Place of supply")}
                <Field label="Supply type"><select className={inputCls} disabled={!canEdit} value={f.supply_type} onChange={(e) => set("supply_type", e.target.value)}><option value="intra">Within the state (CGST + SGST)</option><option value="inter">Inter-state (IGST)</option></select></Field>
                <Field label="Plan prices"><select className={inputCls} disabled={!canEdit} value={f.prices_include_tax ? "yes" : "no"} onChange={(e) => set("prices_include_tax", e.target.value === "yes")}><option value="yes">Already include GST</option><option value="no">GST is added on top</option></select></Field>
              </div>
              <Check label="I have verified these legal and tax details" note="Needs legal name, address, GSTIN, rate, SAC code and place of supply." checked={f.gst_verified} disabled={!canEdit} onChange={(v) => set("gst_verified", v)} />
            </Panel>
            <Panel title="Send a test e-mail">
              <p className="mb-2 text-sm text-[#64748B]">Sends the sample receipt e-mail with its PDF attached. Use only an address you are authorised to test with.</p>
              <div className="flex flex-wrap gap-2">
                <input type="email" aria-label="Test e-mail address" className={`${inputCls} flex-1`} placeholder="you@example.com" value={to} disabled={!canEdit} onChange={(e) => setTo(e.target.value)} />
                <Btn tone="navy" disabled={!canEdit || !to || !!busy} onClick={test}><Send size={15} />{busy === "test" ? "Sending…" : "Send Test Email"}</Btn>
              </div>
              {!d.email_configured && <Note>E-mail is not configured yet (Settings → Email OTP / SMTP Settings).</Note>}
            </Panel>
          </div>
        </>
      )}
      {busy === "preview" && <Spinner />}
      {preview && <Modal title="Sample receipt" size="xl" onClose={() => setPreview("")}><iframe title="Sample receipt PDF" src={preview} className="w-full border rounded-lg border-[#E2E8F0]" style={{ height: "70vh" }} /></Modal>}
    </Page>
  );
};

export default ReceiptSettings;
