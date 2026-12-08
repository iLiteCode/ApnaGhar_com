import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import axios from "axios";
import { Link } from "react-router-dom";
import { FontAwesomeIcon } from "@fortawesome/react-fontawesome";
import { Allowed, useModuleCan } from "../../NavAccess";
import {
  faPlus,
  faTrash,
  faPen,
  faImage,
  faMagnifyingGlass,
  faChevronDown,
  faChevronRight,
  faXmark,
  faPowerOff,
} from "@fortawesome/free-solid-svg-icons";

const API = process.env.REACT_APP_API_BASE_URL;
const MAX_BYTES = 2 * 1024 * 1024;
const OTHER = { slug: "", label: "Other Amenities" };
const EMPTY_FORM = {
  _id: "",
  amenity_name: "",
  category: "basic",
  applicable_to: "both",
  display_order: 0,
  is_active: true,
  file: null,
  previewUrl: "",
  currentImage: "",
};

const imgSrc = (a) => (a.image_url ? `${API}${a.image_url}` : "");

const AmenityImage = ({ amenity }) => {
  const [failed, setFailed] = useState(false);
  useEffect(() => setFailed(false), [amenity.image_url]);
  if (!amenity.image_url || failed || !amenity.image_ok) {
    return (
      <div
        className="flex items-center justify-center flex-shrink-0 text-[10px] font-semibold text-center text-red-600 bg-red-50 border border-red-200 rounded-xl"
        style={{ width: 56, height: 56 }}
        title="Image file is missing"
      >
        No image
      </div>
    );
  }
  return (
    <img
      src={imgSrc(amenity)}
      alt={amenity.amenity_name}
      onError={() => setFailed(true)}
      className="flex-shrink-0"
      style={{ width: 56, height: 56, objectFit: "contain" }}
    />
  );
};

const Amenities = () => {
  const may = useModuleCan("amenities");
  const [amenities, setAmenities] = useState([]);
  const [categories, setCategories] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState("");
  const [success, setSuccess] = useState("");
  const [search, setSearch] = useState("");
  const [catFilter, setCatFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [collapsed, setCollapsed] = useState({});
  const [form, setForm] = useState(null); // null = closed
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);
  const replaceRef = useRef(null);
  const replaceTarget = useRef(null);
  const flash = useRef(null);

  const notify = (msg, isError = false) => {
    clearTimeout(flash.current);
    setErrors(isError ? msg : "");
    setSuccess(isError ? "" : msg);
    flash.current = setTimeout(() => {
      setErrors("");
      setSuccess("");
    }, 6000);
  };

  const fetchAmenities = useCallback(async () => {
    try {
      const res = await axios.post(`${API}/cust_api/amenity_catalog`, { include_usage: 1 });
      setAmenities(res.data.data || []);
      setCategories(res.data.categories || []);
      setErrors("");
    } catch (e) {
      console.error("Error fetching amenities:", e);
      setErrors("Failed to fetch amenities.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAmenities();
    const msg = localStorage.getItem("success");
    if (msg) {
      setSuccess(msg);
      localStorage.removeItem("success");
    }
  }, [fetchAmenities]);

  // ---- derived
  const summary = useMemo(() => {
    const active = amenities.filter((a) => a.is_active).length;
    return {
      total: amenities.length,
      categories: new Set(amenities.map((a) => a.category).filter(Boolean)).size,
      active,
      inactive: amenities.length - active,
      missing: amenities.filter((a) => !a.image_ok).length,
    };
  }, [amenities]);

  const groups = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = amenities.filter(
      (a) =>
        (!q || a.amenity_name.toLowerCase().includes(q)) &&
        (catFilter === "all" || a.category === catFilter || (catFilter === "other" && !a.category)) &&
        (statusFilter === "all" || (statusFilter === "active") === a.is_active),
    );
    const defs = [...categories, OTHER];
    return defs
      .map((c) => ({ ...c, items: list.filter((a) => (a.category || "") === c.slug) }))
      .filter((g) => g.items.length > 0);
  }, [amenities, categories, search, catFilter, statusFilter]);

  const shown = groups.reduce((n, g) => n + g.items.length, 0);

  // ---- actions
  const openAdd = () => {
    setFormError("");
    setForm({ ...EMPTY_FORM, display_order: (amenities.length + 1) * 10 });
  };
  const openEdit = (a) => {
    setFormError("");
    setForm({
      _id: a._id,
      amenity_name: a.amenity_name,
      category: a.category || "basic",
      applicable_to: a.applicable_to || "both",
      display_order: a.display_order || 0,
      is_active: a.is_active,
      file: null,
      previewUrl: "",
      currentImage: a.image_ok ? imgSrc(a) : "",
    });
  };
  const closeForm = () => {
    if (form?.previewUrl) URL.revokeObjectURL(form.previewUrl);
    setForm(null);
  };

  const validateFile = (file) => {
    if (!file) return "";
    if (!/\.(png|webp|jpe?g|svg)$/i.test(file.name)) return "Only PNG, WebP, JPEG or SVG images are allowed.";
    if (file.size > MAX_BYTES) return "Image must be 2 MB or smaller.";
    return "";
  };

  const onPickFile = (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    const err = validateFile(file);
    if (err) {
      setFormError(err);
      return;
    }
    setFormError("");
    if (form.previewUrl) URL.revokeObjectURL(form.previewUrl);
    setForm({ ...form, file, previewUrl: URL.createObjectURL(file) });
  };

  const buildBody = (a, extra = {}) => {
    const fd = new FormData();
    if (a._id) fd.append("_id", a._id);
    fd.append("amenity_name", a.amenity_name);
    fd.append("category", a.category);
    fd.append("applicable_to", a.applicable_to);
    fd.append("display_order", a.display_order);
    fd.append("is_active", a.is_active ? "true" : "false");
    Object.entries(extra).forEach(([k, v]) => fd.append(k, v));
    return fd;
  };

  const save = async (e) => {
    e.preventDefault();
    if (!form.amenity_name.trim()) return setFormError("Amenity name is required.");
    if (!form._id && !form.file) return setFormError("Please choose an image.");
    setSaving(true);
    setFormError("");
    try {
      const body = buildBody({ ...form, amenity_name: form.amenity_name.trim() });
      if (form.file) body.append("image", form.file);
      await axios.post(`${API}/cust_api/amenity_save`, body);
      closeForm();
      await fetchAmenities();
      notify(form._id ? "Amenity updated." : "Amenity added.");
    } catch (err) {
      setFormError(err?.response?.data?.msg || "Could not save the amenity.");
    } finally {
      setSaving(false);
    }
  };

  const toggleActive = async (a) => {
    try {
      await axios.post(`${API}/cust_api/amenity_status`, { _id: a._id, is_active: a.is_active ? "false" : "true" });
      await fetchAmenities();
      notify(`${a.amenity_name} ${a.is_active ? "deactivated" : "activated"}.`);
    } catch (err) {
      notify(err?.response?.data?.msg || "Could not change the status.", true);
    }
  };

  const remove = async (a) => {
    const used = a.usage_count || 0;
    if (used > 0) {
      window.alert(
        `"${a.amenity_name}" is used by ${used} saved propert${used === 1 ? "y" : "ies"}/project(s) and cannot be deleted.\n\nDeactivate it instead: it will stay on existing listings but will not be offered for new ones.`,
      );
      return;
    }
    if (!window.confirm(`Delete "${a.amenity_name}" permanently? This cannot be undone.`)) return;
    try {
      await axios.post(`${API}/cust_api/amenity_delete`, { _id: a._id });
      await fetchAmenities();
      notify("Amenity deleted.");
    } catch (err) {
      notify(err?.response?.data?.msg || "Could not delete the amenity.", true);
    }
  };

  const startReplace = (a) => {
    replaceTarget.current = a;
    replaceRef.current.value = "";
    replaceRef.current.click();
  };
  const onReplaceFile = async (e) => {
    const file = e.target.files && e.target.files[0];
    const a = replaceTarget.current;
    if (!file || !a) return;
    const err = validateFile(file);
    if (err) return notify(err, true);
    try {
      await axios.post(`${API}/cust_api/amenity_save`, buildBody(a, { image: file }));
      await fetchAmenities();
      notify(`Image replaced for ${a.amenity_name}.`);
    } catch (er) {
      notify(er?.response?.data?.msg || "Could not replace the image.", true);
    }
  };

  const setAllCollapsed = (value) => {
    const next = {};
    groups.forEach((g) => (next[g.slug || "other"] = value));
    setCollapsed(next);
  };

  const summaryCards = [
    ["Total Amenities", summary.total, "text-gray-900"],
    ["Total Categories", summary.categories, "text-blue-700"],
    ["Active Amenities", summary.active, "text-green-700"],
    ["Inactive Amenities", summary.inactive, "text-amber-700"],
    ["Missing Images", summary.missing, summary.missing ? "text-red-600" : "text-gray-900"],
  ];

  const btn = "inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-semibold border rounded-lg transition-colors";

  return (
    <div className="w-100 container-fluid mt-28">
      <nav className="flex justify-end mb-4" aria-label="Breadcrumb">
        <ol className="flex flex-wrap items-center space-x-2 text-sm md:space-x-4">
          <li>
            <Link to="/properties" className="font-medium text-blue-600 transition-colors hover:underline">
              Go TO Properties
            </Link>
          </li>
          <li className="text-gray-400">/</li>
          <li>
            <span className="inline-block px-3 py-1 text-base font-bold text-gray-800 rounded-full">Property Amenities Page</span>
          </li>
        </ol>
      </nav>

      <div className="p-3 bg-white border rounded-xl shadow-lg">
        {errors && <div className="alert alert-danger">{errors}</div>}
        {success && <div className="alert alert-success">{success}</div>}

        <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
          <div>
            <h4 className="mb-1 text-2xl font-bold text-gray-900">Amenities Management</h4>
            <p className="mb-0 text-sm text-gray-500">Manage property and project amenities, categories and images.</p>
          </div>
          {may.create && (
<button
            type="button"
            onClick={openAdd}
            className="inline-flex items-center gap-2 px-4 py-2 font-bold text-white bg-blue-600 rounded-lg hover:bg-blue-700"
          >
            <FontAwesomeIcon icon={faPlus} /> Add Amenity
          </button>
)}
        </div>

        {/* summary */}
        <div className="grid grid-cols-2 gap-3 mb-4 md:grid-cols-5">
          {summaryCards.map(([label, value, color]) => (
            <div key={label} className="p-3 bg-gray-50 border rounded-xl">
              <div className="text-xs font-semibold tracking-wide text-gray-500 uppercase">{label}</div>
              <div className={`text-2xl font-bold ${color}`}>{value}</div>
            </div>
          ))}
        </div>

        {/* controls */}
        <div className="flex flex-wrap items-center gap-2 mb-4">
          <div className="relative flex-1" style={{ minWidth: 220 }}>
            <FontAwesomeIcon icon={faMagnifyingGlass} className="absolute text-gray-400" style={{ left: 12, top: 12 }} />
            <input
              type="search"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search amenities"
              aria-label="Search amenities"
              className="w-full py-2 pr-3 border rounded-lg"
              style={{ paddingLeft: 36 }}
            />
          </div>
          <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} aria-label="Filter by category" className="px-3 py-2 border rounded-lg">
            <option value="all">All categories</option>
            {categories.map((c) => (
              <option key={c.slug} value={c.slug}>
                {c.label}
              </option>
            ))}
            {amenities.some((a) => !a.category) && <option value="other">Other Amenities</option>}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Filter by status" className="px-3 py-2 border rounded-lg">
            <option value="all">All statuses</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
          <button type="button" onClick={() => setAllCollapsed(false)} className={`${btn} text-gray-700 border-gray-300 hover:bg-gray-50`}>
            Expand All
          </button>
          <button type="button" onClick={() => setAllCollapsed(true)} className={`${btn} text-gray-700 border-gray-300 hover:bg-gray-50`}>
            Collapse All
          </button>
        </div>

        <input ref={replaceRef} type="file" accept=".png,.webp,.jpg,.jpeg,.svg,image/*" onChange={onReplaceFile} className="hidden" />

        {loading ? (
          <p className="py-8 text-center text-gray-500">Loading amenities…</p>
        ) : shown === 0 ? (
          <p className="py-8 text-center text-gray-500">No amenities match your filters.</p>
        ) : (
          groups.map((g) => {
            const key = g.slug || "other";
            const isClosed = !!collapsed[key];
            return (
              <section key={key} className="mb-4">
                <button
                  type="button"
                  onClick={() => setCollapsed({ ...collapsed, [key]: !isClosed })}
                  aria-expanded={!isClosed}
                  className="flex items-center w-full gap-2 px-3 py-2 mb-2 text-left bg-gray-100 rounded-lg"
                >
                  <FontAwesomeIcon icon={isClosed ? faChevronRight : faChevronDown} className="text-gray-500" style={{ width: 12 }} />
                  <h5 className="mb-0 text-lg font-bold text-gray-900">{g.label}</h5>
                  <span className="px-2 py-0.5 text-xs font-semibold text-gray-600 bg-white border rounded-full">{g.items.length}</span>
                </button>
                {!isClosed && (
                  <div className="grid gap-3" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))" }}>
                    {g.items.map((a) => (
                      <div
                        key={a._id}
                        className={`p-3 bg-white border rounded-xl shadow-sm transition-shadow hover:shadow-md ${a.is_active ? "" : "opacity-75"}`}
                      >
                        <div className="flex items-center gap-3">
                          <AmenityImage amenity={a} />
                          <div className="min-w-0">
                            <div className="font-semibold leading-snug text-gray-900" style={{ overflowWrap: "anywhere" }}>
                              {a.amenity_name}
                            </div>
                            <span
                              className={`inline-block mt-1 px-2 py-0.5 text-[11px] font-bold rounded-full ${
                                a.is_active ? "bg-green-100 text-green-700" : "bg-gray-200 text-gray-600"
                              }`}
                            >
                              {a.is_active ? "Active" : "Inactive"}
                            </span>
                            <span className="ml-1 text-[11px] text-gray-400">
                              {a.applicable_to === "both" ? "Property + Project" : a.applicable_to === "project" ? "Project" : "Property"}
                            </span>
                          </div>
                        </div>
                        <div className="flex flex-wrap gap-1.5 mt-3">
                          {may.edit && (
<button type="button" onClick={() => openEdit(a)} className={`${btn} text-blue-700 border-blue-200 hover:bg-blue-50`}>
                            <FontAwesomeIcon icon={faPen} /> Edit
                          </button>
)}
                          {may.edit && (
<button type="button" onClick={() => startReplace(a)} className={`${btn} text-gray-700 border-gray-300 hover:bg-gray-50`}>
                            <FontAwesomeIcon icon={faImage} /> Replace Image
                          </button>
)}
                          {may.edit && (
<button
                            type="button"
                            onClick={() => toggleActive(a)}
                            className={`${btn} ${a.is_active ? "text-amber-700 border-amber-200 hover:bg-amber-50" : "text-green-700 border-green-200 hover:bg-green-50"}`}
                          >
                            <FontAwesomeIcon icon={faPowerOff} /> {a.is_active ? "Deactivate" : "Activate"}
                          </button>
)}
                          {(a.usage_count || 0) === 0 ? (
                            <Allowed need={["amenities.delete"]}>
<button type="button" onClick={() => remove(a)} className={`${btn} text-red-600 border-red-200 hover:bg-red-50`}>
                              <FontAwesomeIcon icon={faTrash} /> Delete
                            </button>
</Allowed>
                          ) : (
                            <span className="self-center text-[11px] text-gray-400" title="Used by saved listings: deactivate instead of deleting">
                              In use ({a.usage_count})
                            </span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            );
          })
        )}
      </div>

      {/* add / edit modal */}
      {form && (
        <div
          className="fixed inset-0 z-[1050] flex items-center justify-center p-3 bg-black/50"
          role="dialog"
          aria-modal="true"
          aria-label={form._id ? "Edit amenity" : "Add amenity"}
        >
          <form onSubmit={save} className="w-full bg-white rounded-2xl shadow-2xl" style={{ maxWidth: 520, maxHeight: "92vh", overflowY: "auto" }}>
            <div className="flex items-center justify-between px-4 py-3 border-b">
              <h5 className="mb-0 text-lg font-bold">{form._id ? "Edit Amenity" : "Add Amenity"}</h5>
              <button type="button" onClick={closeForm} aria-label="Close" className="p-2 text-gray-500 hover:text-gray-800">
                <FontAwesomeIcon icon={faXmark} />
              </button>
            </div>
            <div className="p-4 space-y-3">
              {formError && <div className="alert alert-danger mb-0">{formError}</div>}
              <label className="block">
                <span className="text-sm font-semibold">Amenity Name</span>
                <input
                  value={form.amenity_name}
                  onChange={(e) => setForm({ ...form, amenity_name: e.target.value })}
                  maxLength={100}
                  required
                  className="w-full px-3 py-2 mt-1 border rounded-lg"
                />
              </label>
              <label className="block">
                <span className="text-sm font-semibold">Category</span>
                <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="w-full px-3 py-2 mt-1 border rounded-lg">
                  {categories.map((c) => (
                    <option key={c.slug} value={c.slug}>
                      {c.label}
                    </option>
                  ))}
                </select>
              </label>
              <div className="flex gap-3">
                <label className="block flex-1">
                  <span className="text-sm font-semibold">Applicable To</span>
                  <select value={form.applicable_to} onChange={(e) => setForm({ ...form, applicable_to: e.target.value })} className="w-full px-3 py-2 mt-1 border rounded-lg">
                    <option value="both">Both</option>
                    <option value="property">Property</option>
                    <option value="project">Project</option>
                  </select>
                </label>
                <label className="block" style={{ width: 130 }}>
                  <span className="text-sm font-semibold">Display Order</span>
                  <input
                    type="number"
                    min={0}
                    max={9999}
                    value={form.display_order}
                    onChange={(e) => setForm({ ...form, display_order: e.target.value })}
                    className="w-full px-3 py-2 mt-1 border rounded-lg"
                  />
                </label>
              </div>
              <div>
                <span className="text-sm font-semibold">Amenity Image</span>
                <div className="flex items-center gap-3 mt-1">
                  <div className="flex items-center justify-center bg-gray-50 border rounded-xl" style={{ width: 72, height: 72 }}>
                    {form.previewUrl || form.currentImage ? (
                      <img src={form.previewUrl || form.currentImage} alt="Preview" style={{ width: 60, height: 60, objectFit: "contain" }} />
                    ) : (
                      <span className="text-xs text-gray-400">No image</span>
                    )}
                  </div>
                  <div className="text-sm">
                    <input type="file" accept=".png,.webp,.jpg,.jpeg,.svg,image/*" onChange={onPickFile} />
                    <div className="mt-1 text-xs text-gray-500">
                      PNG, WebP, JPEG or SVG, up to 2 MB.{form._id ? " Leave empty to keep the current image." : ""}
                    </div>
                  </div>
                </div>
              </div>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
                <span className="text-sm font-semibold">Active (available for new properties and projects)</span>
              </label>
            </div>
            <div className="flex justify-end gap-2 px-4 py-3 border-t">
              <button type="button" onClick={closeForm} className="px-4 py-2 font-semibold text-gray-700 border rounded-lg hover:bg-gray-50">
                Cancel
              </button>
              <button type="submit" disabled={saving} className="px-4 py-2 font-bold text-white bg-blue-600 rounded-lg hover:bg-blue-700 disabled:opacity-60">
                {saving ? "Saving…" : "Save"}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

export default Amenities;
