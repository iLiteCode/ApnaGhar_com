// ApnaGhar secondary indexes - NOT applied automatically.
// Derived from the fields the Django views actually filter on (filter(...) frequency in
// RealEstateApp_Api/views.py and Api/views.py) and the stored field types in the live database.
// Types differ per collection (e.g. property.user_id is a string, property_images.property_id is an
// ObjectId), so each index follows the type the collection really stores.
//
// createIndex is idempotent and only adds indexes: no documents are read, changed or removed.
// Apply to a database you have backed up:
//   mongosh "mongodb://<host>:27017/ApnaGhar" --file docker/mongo/indexes.js
const d = db.getSiblingDB("ApnaGhar");

const plan = [
  // Auth: the DRF token is looked up by key on every authenticated request. djongo created no index for it.
  ["authtoken_token", { key: 1 }, { unique: true }],
  ["authtoken_token", { user_id: 1 }, {}],
  ["users", { mobile_number: 1 }, {}],
  ["users", { token: 1 }, { sparse: true }],

  // Property / project listings and dashboards
  ["property", { user_id: 1 }, {}],
  ["property", { admin_approval: 1, deleted_at: 1, created_at: -1 }, {}],
  ["property", { city_name: 1, property_category_type: 1 }, {}],
  ["property", { mark_as_featured: 1 }, {}],
  ["project", { user_id: 1 }, {}],
  ["project", { admin_approval: 1, deleted_at: 1, created_at: -1 }, {}],
  ["project", { city_name: 1 }, {}],
  ["project_properties", { project_id: 1 }, {}],
  ["property_images", { property_id: 1 }, {}],
  ["project_images", { project_id: 1 }, {}],
  ["property_aminities", { user_id: 1 }, {}],

  // Per-user lookups
  ["favourite_property", { user_id: 1, property_id: 1 }, {}],
  ["favourite_project", { user_id: 1, project_id: 1 }, {}],
  ["viewed_property", { property_id: 1 }, {}],
  ["viewed_property", { user_id: 1 }, {}],
  ["viewed_project", { project_id: 1 }, {}],
  ["property_enquiry", { property_id: 1 }, {}],
  ["property_enquiry", { user_id: 1 }, {}],
  ["offers", { property_id: 1 }, {}],
  ["offers", { user_id: 1 }, {}],
  ["virtual_tour_schedules", { property_id: 1 }, {}],
  ["virtual_tour_schedules", { user_id: 1 }, {}],
  ["purchase_plan_orders", { user_id: 1 }, {}],
  ["save_search_property", { user_id: 1 }, {}],
  ["user_search_history", { user_id: 1 }, {}],
  ["activities", { user_id: 1 }, {}],

  // Session cleanup
  ["django_session", { expire_date: 1 }, {}],
];

plan.forEach(([coll, keys, opts]) => {
  const name = d.getCollection(coll).createIndex(keys, opts);
  print(coll.padEnd(24) + name);
});
