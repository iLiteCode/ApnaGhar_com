# Phase 15 – Integrating the two existing frontends with the gateway

Status: **done and verified at HTTP level; a human click-through in a browser was NOT done** (section 5).

## 1. How the frontends are wired (unchanged, confirmed)

Both React apps already take their API address from a build-time variable: customer `REACT_APP_API_URL` (624 uses), admin `REACT_APP_API_BASE_URL` (126 uses), both set from `PUBLIC_API_URL` (`http://localhost:8000` = the gateway) in `compose.yaml`. Because the gateway keeps every original URL (`/cust_api/…`, `/api/…`) and routes it to the owning service (or the monolith), **no URL in the apps had to change for the microservices**. Both sites are separate containers behind the same nginx (customer :4000, admin :3000); either can be down without the other noticing.

## 2. What I verified

| Check | Result |
|---|---|
| Static scan of both apps (comments ignored): **141 distinct backend paths** are callable (customer 94, admin 73) | done |
| **CORS preflight through the real gateway** for every one of those paths with the apps' real origins (`http://localhost:4000`, `http://localhost:3000`), as a browser sends before a JSON POST | **PASS 149/149** (status 200/204 and matching `Access-Control-Allow-Origin`) |
| Gateway routing of one request per service block to the right container | **PASS 13/13** (`tests/gateway/route_smoke.py`) |
| The two sites answer through their ports | customer 200, admin 302 (login redirect) |
| Tests: `tests/gateway/frontend_paths_check.py`, `tests/gateway/route_smoke.py` | re-runnable |

## 3. Defects found in the customer app and fixed (6 live call sites)

**Six live calls sent traffic to a third party's production server `api.nowaybroker.com` instead of the configured gateway:**
* `get_amenities` in `AdvisorDashboard.js`, `City_Wise.js`, `FeaturedDashboard.js`, `PropertyDashboard.js`, `RecommendedPropertiesDashboard.js` (filter amenity lists);
* **`add_nri_leads` in `NRIPage.js`: the NRI enquiry form posted the visitor's name, phone and e-mail to that external server, so your own `leads` service never received them.**

Each now uses `${process.env.REACT_APP_API_URL}/cust_api/…` like the other 600+ calls. Originals are in `backups/phase15/`. The customer bundle was rebuilt on the host (as `compose.prebuilt.yaml` documents), the customer image recreated and nginx reloaded. The served bundle contains **0** references to the third-party host and 298 uses of the configured API address. Through the gateway with the app's origin: `get_amenities` → 200 (data returned, CORS header present); `add_nri_leads` with an empty form → 400 validation (nothing stored).

## 4. Findings (not changed; need your decision)

1. **An OpenAI key is compiled into the public customer JavaScript.** `REACT_APP_OPENAI_API_KEY` is set in `.env`, and three screens still call `api.openai.com` straight from the browser with it: `postproject/AddNewProject.js`, `postproject/Editproject.js`, `postproperty/EditProperty.js`. Anyone who opens the site can read that key from the bundle. The admin-managed backend route (`generate_property_description`, key encrypted server-side) already exists and the Add New Property page uses it. **Recommended:** move these three screens to that route (their response handling must be adapted), then remove the variable from `.env`, rebuild, and **rotate the OpenAI key**. I did not change them because it alters the screens' request/response code; say the word.
2. **17 paths the apps call do not exist in the backend** (they would 404 in the old system too): `/api/accounts/signup`, `/api/contactSeller`, `/api/realtors`, `/api/token`, `/cust_api/add_developer`, `add_timeslot`, `delete_timeslot`, `get_timeslot` (admin Time Slot screen), `change_password`, `delete_property_image`, `delete_upcoming_project`, `edit_project_property`, `get_developer_details`, `get_developer_enquiry`, `get_upcoming_project`, `upcoming_project`, and the `admin_config` prefix. These screens or buttons cannot work today; separate from the migration.
3. Three files contain old hard-coded hosts but **nothing imports them** (dead code, left in place): `admin/src/Api/Config.jsx` (an AWS address), `admin/src/Axios.jsx` (`api.truloapp.com`), `ApnaGhar-Customer/src/containers/Axois.jsx` (`localhost:8000`).
4. `containers/Shots.js` loads trending videos from `http://crm.houzza.in/…` (an external CRM, plain HTTP, not part of this backend). Left as is.
5. The browser-visible API address is fixed at build time. For any host other than your own machine set `PUBLIC_API_URL` (e.g. your domain) and rebuild both apps.
6. Host memory: the host-side React build left only ≈ 0.6 GB of the 7.6 GB free and the Docker engine stalled for several minutes (see the Phase 16 document, where the monitor caught it).

## 5. Honest gaps

* **No browser click-through** (login, post a property, book an appointment, admin screens) was run: only the HTTP contract, routing and CORS layers were verified, plus the per-service contract suites of earlier phases. I recommend a manual pass of the main flows.
* The admin app was not rebuilt (nothing in it needed to change).
* Image and video URLs (`/media/…`) are served by nginx directly as before.

## 6. Files

**Modified:** 6 customer files (`AdvisorDashboard.js`, `City_Wise.js`, `FeaturedDashboard.js`, `PropertyDashboard.js`, `RecommendedPropertiesDashboard.js`, `NRIPage.js`: one line each, line endings preserved). **Created:** `tests/gateway/{route_smoke,frontend_paths_check}.py`, `backups/phase15/*`, this document. `docker/customer/prebuilt/` now holds the new build output (generated).
