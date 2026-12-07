// Messages and checks for the "Post Your Property" form.
export const MAX_IMAGE_BYTES = 50 * 1024 * 1024; // the limit stated next to the upload boxes
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/gif", "image/bmp", "image/webp", "image/avif"];

export const imageProblem = (file) => {
  if (!IMAGE_TYPES.includes(file.type)) return `"${file.name}" is not a supported image. Please upload JPG, PNG, GIF, BMP or WEBP files.`;
  if (file.size > MAX_IMAGE_BYTES) return `"${file.name}" is larger than 50MB. Please choose a smaller image.`;
  return "";
};

// backend field name -> key the form uses to show an inline error
export const FORM_ERROR_KEYS = {
  area: "builtUpArea",
  area_in: "builtUpAreaUnit",
  carpet_area: "carpetArea",
  carpet_area_unit: "carpetAreaUnit",
  city_name: "city",
  zip_code: "zipCode",
  property_image: "cover_image",
};

const STEP_FIELDS = [
  ["property_name", "property_category_type", "property_type", "building_type", "mark_as_featured"],
  ["address", "country", "state", "zip_code", "city_name", "latitude", "longitude"],
  null, // property details: everything not listed elsewhere
  ["amenities"],
  ["cover_image", "property_image", "property_video", "video_url", "video_url_type"],
];

export const stepOfField = (field) => {
  const index = STEP_FIELDS.findIndex((fields) => fields && fields.includes(field));
  return index === -1 ? 2 : index;
};

// Turns a failed post_property call into one safe sentence plus per-field sentences.
export const explainPostError = (error) => {
  const res = error && error.response;
  if (!res) return { message: "Network error. Please check your connection and try again.", fieldErrors: {} };
  if (res.status === 413) return { message: "The photos or video are too large. Please upload smaller files.", fieldErrors: {} };
  if (res.status >= 500 && !(res.data && res.data.code === "save_failed")) {
    return { message: "Something went wrong on our side. Please try again in a moment.", fieldErrors: {} };
  }
  const data = res.data || {};
  const fieldErrors = {};
  Object.entries(data.errors || {}).forEach(([field, value]) => {
    fieldErrors[field] = String(Array.isArray(value) ? value[0] : value);
  });
  const first = Object.values(fieldErrors)[0];
  return { message: first || data.message || data.msg || "The property could not be posted. Please try again.", fieldErrors };
};
