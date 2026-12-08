// Which permissions open which admin page. The sidebar and the route guard both read this table, so they cannot disagree.
// It only decides what is SHOWN: the server checks every request again (RealEstateApp_Api/rbac.py).
export const ANY = "any"; // every signed-in admin
export const SUPER = "super"; // Super Admin only

export const PROPERTY_SEE = ["properties.view", "property_approvals.view"];
export const PROJECT_SEE = ["projects.view", "project_approvals.view"];

const listing = (see, view) => (query) => {
  if (query.get("settings") === "1") return SUPER;
  return ["pending", "rejected"].includes(query.get("scope")) ? see : [view];
};

const PAGES = [
  [/^\/(admin|profile|change-password)$/, ANY],
  [/^\/(admin-settings|legal|admin-accounts|audit-logs)(\/.*)?$/, SUPER],
  [/^\/(terms|privacy|faq|about-us)$/, SUPER],
  [/^\/customers$/, (q) => (q.get("settings") === "1" ? SUPER : ["users.view"])],
  [/^\/(developers|properties-added-by|user-type\/[^/]+|properties\/[^/]+)$/, ["users.view"]],
  [/^\/properties$/, listing(PROPERTY_SEE, "properties.view")],
  [/^\/projects$/, listing(PROJECT_SEE, "projects.view")],
  [/^\/(recent-properties|property-details\/[^/]+|property-images\/[^/]+)$/, PROPERTY_SEE],
  [/^\/(recent-project|project-details\/[^/]+)$/, PROJECT_SEE],
  [/^\/add-property$/, ["properties.create"]],
  [/^\/add-project$/, ["projects.create"]],
  [/^\/update-property\/[^/]+$/, ["properties.edit"]],
  [/^\/update-project\/[^/]+$/, ["projects.edit"]],
  [/^\/amenities$/, ["amenities.view"]],
  [/^\/add-amenity$/, ["amenities.create"]],
  [/^\/activities$/, ["activity.view"]],
  [/^\/(notificationsList|app-launch-registrations)$/, ["notifications.view"]],
  [/^\/notification$/, ["notifications.create"]],
  [/^\/offers$/, ["offers.view"]],
  [/^\/virtual-tour-(all|my)$/, ["virtual_tours.view"]],
  [/^\/inquiry$/, ["enquiries.view"]],
  [/^\/feedbacks$/, ["feedback.view"]],
  [/^\/plans-purchase$/, ["plans.view"]],
  [/^\/add-plan$/, ["plans.create"]],
  [/^\/update-plan\/[^/]+$/, ["plans.edit"]],
  [/^\/plans-purchase-history$/, ["plan_history.view"]],
];

// ANY, SUPER or a list of alternative permissions. A page that is not listed is Super Admin only.
export const requirementFor = (path, search = "") => {
  const clean = path.length > 1 ? path.replace(/\/+$/, "") : path;
  const found = PAGES.find(([pattern]) => pattern.test(clean));
  if (!found) return SUPER;
  return typeof found[1] === "function" ? found[1](new URLSearchParams(search)) : found[1];
};
