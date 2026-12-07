// Receipt PDFs are private: they are fetched with the admin token and handled as blobs, never linked publicly.
import { BASE } from "./planUi";

export async function fetchPdf(path, body = {}) {
  const token = sessionStorage.getItem("token");
  if (!token) throw new Error("Your admin session has expired. Please log in again.");
  const res = await fetch(`${BASE}/cust_api/admin_plans/${path}`, { method: "POST", headers: { Authorization: `Token ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!res.ok || !(res.headers.get("content-type") || "").includes("pdf")) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.message || `The PDF could not be loaded (${res.status}).`);
  }
  return res.blob();
}

export function savePdf(blob, name) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name || "ApnaGhar-Receipt.pdf";
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
