# Phase 1 – Audit and architecture map

Derived from the actual source. Nothing in the existing projects was modified to produce this.

## 1. Project locations (workspace `D:\ApnaGhar_Customer\ApnaGhar.com`)
| Application | Folder | Stack |
|---|---|---|
| Customer frontend | `ApnaGhar-Customer/` | React (CRA), axios 0.21, MUI, Razorpay, Google Maps |
| Admin frontend | `admin/` | React (CRA), `"homepage": "/admin"`, Tailwind |
| Backend | `ApnaGhar-Customer-Backend/` | Django 3.1.12, DRF 3.12, **djongo 1.3.7 + pymongo 3.11.4**, Token + Session auth, Firebase Admin |
| Infra (added earlier) | `docker/`, `compose.yaml`, `scripts/`, `backups/`, `docs/INFRASTRUCTURE.md` | Docker, nginx, Redis, Kafka, Mongo backup/restore |

`D:\ApnaGhar_Customer\apnaghar-microservices\` is a separate, earlier folder outside this workspace; it is not used here.

## 2. Backend structure: one Django project, three URL spaces
`Admin/urls.py` mounts:
| Prefix | App | Size | Consumer |
|---|---|---|---|
| `/` (`/api/...`, `/geo/`, `/Customer`) | `Api` | views 2,131 lines, models 204 | Admin frontend (plus legacy mobile routes) |
| `/cust_api/...` | `RealEstateApp_Api` | views **9,000 lines**, models 1,893, serializers 840, ~190 routes, 120 view classes | Customer frontend |
| `/admin/` | Django admin | n/a | n/a |
| `/media/` | static media | n/a | both |

Key consequence: the split into services is a split of `RealEstateApp_Api/views.py` by URL group. Both apps already share one
database through djongo, so a first extraction can keep one Mongo database (as you required).

## 3. Route-to-service map (existing URLs, all preserved)
**User** (`/cust_api/`): register_user, generate-otp, generate-login-otp, verify-otp, user_login, get_profile, get_profile_by_number,
edit_profile, delete_user, restore_user. Admin: `/api/login|logout|profile|change-password`, get_users, update_user_status.
Models: User, LoginRecord, (Customer).

**Property**: post_property, edit_property, get_property_list/details, delete_listing_property, change_property_status,
amenities (add/get/remove), favorites, offers (add/get/update/delete/check_offer_property), property enquiry, virtual tours,
view_property, featured/offered property, agent_property_list, my_properties_*; admin `update_property_status`, recently_posted_properties.
Models: Property, Amenity, Favorite, Offer, PropertyEnquiry, VirtualTour, ViewProperty, ContactedProperty.

**Search**: search_location, search_suggestions, search_properties, filter_property, property_search_filter, get_citywise_property_count,
recent/saved searches, get_recommended_properties, get-properties-by-category-type. Models: RecentSearch, SaveSearch, UserSearch.
Note: `search_location`, `filter_property`, `get_citywise_property_count`, `search_properties` are each registered twice in `RealEstateApp_Api/urls.py`
(harmless: first match wins). Left as is.

**Project**: post/edit/delete_project, get_project_list(_admin), all_project_list, get_project_details, project images/properties,
project enquiry, favorite projects, view_project, my_project_*, change_project_status; admin `update_project_status`, recently_posted_project.
Models: Project, ProjectImage, ProjectProperty, ProjectEnquiry, FavoriteProjects, ViewProject, UpcomingProject, TopDevelopers.

**Subscription**: purchase_plan, Plan_purchased_History, get_subscription_plans, update_plan_status, create_razorpay_order, verify_payment;
admin add/get/update/delete_plan, plan_purchase_history. Models: SubscriptionPlan, PlanPurchase.

**Admin**: everything under `Api/urls.py` (`/api/...`), plus `*_admin` routes in `/cust_api/`, get_dashboard, get_activities,
dynamic pricing keys, legal content (add_about/term/privacy/faq). Models: Activity, DynamicPricingKeys, Settings, Counts.

**Notification**: admin get_notifications / send_notification; Firebase push in `Api/firebase_helper.py`. Models: Notifications, Notification.

**Media**: add/get/remove_property_images, add/get/remove_project_images, advertisement CRUD, `/media/`. Models: PropertyImage, ProjectImage, Advertisement.

**Unassigned / shared (stay in the core backend for now)**: FAQ, PrivacyPolicy, TermCondition, AboutUs, Feedback, Contact, NRILeads,
get_home_data (aggregates property + project + ads, so it must be the last thing to move), Settings.

## 4. Findings that affect the plan (verified in code)
1. **Frontends contain hard-coded hosts**: `admin/src/Api/Config.jsx` sets `axios.defaults.baseURL='http://13.127.244.70:4444'`,
   `admin/src/Axios.jsx` uses `https://api.truloapp.com/`, `ApnaGhar-Customer/src/containers/Axois.jsx` uses `http://localhost:8000/api/properties/`,
   and `BhkProperties.js` reads `REACT_APP_API_BASE_URL2`. Whether those files are imported by live screens has not been traced yet. If they are,
   those screens will bypass nginx. They need a decision from you (changing them is a source edit).
2. Both frontends use env vars (`REACT_APP_API_URL`, `REACT_APP_API_BASE_URL`) baked at build time; compose already passes them as build args.
3. Admin is built with `homepage: /admin`, so the `/admin/` nginx route matches without changing its router.
4. djongo is old (Django 3.1). Upgrading is not justified by any requirement here; extraction should not depend on it.
5. A 9,000-line `views.py` has no tests (`tests.py` is a stub). Per-service tests need to be written before any extraction, as "contract tests" that
   record current status codes and response shapes for each route.

## 5. Proposed extraction order (Phases 5–6, each needing your approval)
1. Contract tests against the running monolith (read-only, record current responses).
2. In-process modularisation: split `RealEstateApp_Api/views.py` into per-domain modules re-exported from `views.py` (no URL or behaviour change, original kept).
3. Extract in increasing risk: **Media -> Notification -> Subscription -> Project -> Search -> Property -> User/Admin**, each as its own container behind the
   gateway, same Mongo database, old URLs unchanged. User/auth goes last because every other service validates its tokens.

## 6. Status of earlier phases (from existing files; not re-verified this session)
Docker daemon was **not running** when this session started, so nothing below was re-tested now.
- Phase 2 (Dockerfiles, backup): files present; backup `backups/mongo/20261102-181828-ApnaGhar.archive.gz` exists.
- Phase 3 (Mongo/Redis/Kafka): configured in `compose.yaml`; INFRASTRUCTURE.md records earlier verification.
- Phase 4 (nginx): `docker/nginx/nginx.conf` exists; no dedicated API gateway container yet.
- Redis/Kafka are provisioned but the Django code does not use them yet (Phases 7–8).
