// Groups the amenity catalog (POST /cust_api/amenity_catalog) by category, keeping the backend's order
// (category order, then display order). Amenities without a category land in "Other Amenities".
export const groupAmenities = (list) => {
  const groups = [];
  const byKey = {};
  (list || []).forEach((a) => {
    const key = a.category || "other";
    if (!byKey[key]) {
      byKey[key] = { slug: key, label: a.category_label || "Other Amenities", items: [] };
      groups.push(byKey[key]);
    }
    byKey[key].items.push(a);
  });
  return groups;
};

// Full URL of an amenity image from the catalog (the backend returns "/media/...").
export const amenityImageUrl = (a) => (a && a.amenity_icon ? `${process.env.REACT_APP_API_URL}${a.amenity_icon}` : "");
