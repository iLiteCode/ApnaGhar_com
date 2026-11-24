# Phase 7 – `search` service (11 customer routes + 3 legacy routers)

Status: **done and verified** (gaps in section 5). Approval for Phase 8 (`project`, `offers`) is requested at the end.

## 1. What was built

| Part | Location |
|---|---|
| `search` service: URL config, settings, WSGI (image built from the generic `services/Dockerfile.service`) | `services/search/search_service/{urls,settings,wsgi}.py` |
| Contract test (uses `tests/contract/harness.py`) + value-free snapshot | `tests/contract/contract_search.py`, `tests/contract/golden/search.shapes.json` |
| Gateway block with monolith fallback, and the controlled-unavailable JSON response | `docker/nginx/nginx.conf` (backups: `backups/nginx.conf.before-phase7.bak`, `backups/nginx.conf.phase7-active.bak`) |
| Compose definition | `compose.microservices.yaml` (service `search`) |
| Harness improvements (path-level diffs, order-insensitive comparison) | `tests/contract/harness.py` |

Same approach as Phases 5–6: the service runs the **existing** view code unchanged behind its own URL config, as a separate container (**135–159 MiB**). It has **no dependency on any other service**; it reads property/project data and writes only its own history collections (`recent_search_property`, `save_search_property`, `user_search_history`).

**Routes:** `search_location`, `filter_property`, `search_properties`, `property_search_filter`, `search_suggestions`, `get_citywise_property_count`, `add/get_recent_search_properties`, `add/get/delete_save_search(_property)`, and the legacy admin routers `api/cities/`, `api/area/`, `api/map/`. The monolith declares four of these paths twice (the later declarations are dead in Django); each is declared once in the service.

## 2. A design correction: `get_home_data` stays on the monolith

My Phase 2 map had assigned `get_home_data` (the customer **home page** aggregator) to search. It reads offers, projects, project properties, plans, counts and search history, so putting it in the search service would let a search outage degrade the home page, contradicting your fault-isolation goal. It is now marked **"monolith (home aggregator)"** in `docs/api_service_map.csv` and stays routed to the monolith until Phase 12. Search is therefore 14 live routes (19 rows in the map including the 5 dead duplicates).

## 3. Tests actually executed

| Test | Result |
|---|---|
| Shared-library unit tests | **PASS 19/19** |
| Search contract: the SAME 50 checks sent in lock-step to monolith and service, status + JSON identical. **Anonymous** read-only parity on real data: `filter_property` (city, category+building, price range, featured, keyword, 2 BHK, no match, empty, with a real user), `search_properties` (city, keyword, type, sorted, no match, empty), `property_search_filter`, `search_location`, `search_suggestions` (4 queries), saved/recent search reads, the three routers; validation/unknown-id cases; history lifecycle of a temporary user (add recent search, add saved search, search with history, delete saved search twice) | **PASS 50/50** |
| No side effects: row counts of all 64 models identical before/after; temporary rows removed | **PASS** |
| Auth-user and property contracts re-run | **PASS 39/39** and **53/53** |
| Gateway: `filter_property`, `search_suggestions`, city counts → search service; `get_home_data`, `get_offer` → monolith; `get_property_list` → property; `user_login` → auth-user (confirmed by `up=`) | **PASS** |
| **Failure test 4, migration mode** (monolith still contains the code): stop search → all 5 search requests still answered (HTTP 200, via the monolith, 1.5–3.4 s) | **PASS** |
| **Failure test 4, final-state mode** (no monolith copy; config switched temporarily and restored): stop search → search returns a **controlled JSON 503** `{"status":0,"message":"This feature is temporarily unavailable…","error_code":"service_unavailable"}` with `Retry-After`, in ≈ 1 s; at the same time **property details (real id), offers, home-page data, login, customer site and admin site all answered normally** | **PASS** |
| **Recovery (test 5)**: restart search → healthy → served by the service again (≈ 0.85 s per request); config restored (3 monolith-fallback blocks present) | **PASS** |

## 4. Findings about the existing system (preserved, not fixed)

* `add_recent_search_properties` accepts an **empty body and stores a blank row** (HTTP 201 on both targets). My first run left two such rows; the row-count check caught it, I removed exactly those two rows, and the test now removes any blank rows it creates.
* The `get_citywise_property_count` city list is returned in a **different order on every call** (verified: the monolith's own two replicas disagree, and so do repeated calls on one replica). The contract therefore compares it as a set.
* `get_home_data` took ≈ 5.6 s on a cold call through the gateway (monolith, unchanged). A candidate for the performance work in Phase 12.
* `search_properties` / `property_search_filter` **write a history row for any supplied `user_id`**; the contract keeps real-data cases anonymous for that reason.

## 5. Honest gaps / not tested

* A human searching and filtering in the **customer web UI**; only HTTP-level behaviour was verified (the URLs are identical, so no frontend change is needed).
* What the customer app **displays** when it receives the controlled 503 (it shows a server message only if its error handler reads `message`; I did not change any frontend). This only matters in the final state; in migration mode search never fails.
* Behaviour with Redis stopped, MongoDB restarted under load, and several search replicas: left for the full failure suite (Phase 17).
* The legacy routers `api/cities/`, `api/area/`, `api/map/` work on empty legacy collections.

## 6. Switching a service to the final state

When a service's code has been removed from the monolith, change its two lines in the matching `nginx.conf` block from
`error_page 502 503 = @monolith_fallback;` + `error_page 504 = @fallback_if_unreached;` to a single `error_page 502 503 504 = @service_unavailable;` and `docker exec apnaghar-nginx-1 nginx -s reload`. (This is exactly what failure test 4 exercised.)

## 7. Commands

```bash
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build --no-deps search
docker cp tests/contract/harness.py tests/contract/contract_search.py apnaghar-backend-1:/app/ && docker exec apnaghar-backend-1 python /app/contract_search.py
docker stop apnaghar-search-1 ; docker start apnaghar-search-1        # failure / recovery
# rollback: remove the "PHASE 7" location block (or restore backups/nginx.conf.before-phase7.bak) and
docker exec apnaghar-nginx-1 nginx -s reload
```

## 8. Files

**Created:** `services/search/search_service/{__init__,settings,urls,wsgi}.py`, `tests/contract/contract_search.py`, `tests/contract/golden/search.shapes.json`, this document.
**Modified:** `docker/nginx/nginx.conf` (search block + `@service_unavailable`), `compose.microservices.yaml` (search definition), `tests/contract/harness.py`, `docs/api_service_map.csv` (`get_home_data` reassigned).
**Untouched:** all application source, `compose.yaml`, database content (the two blank rows my first run created were removed).

## 9. Running footprint now (measured)

`auth-user` 130 MiB + `property` 142 MiB + `search` 135 MiB = ≈ 410 MiB for three services, plus the monolith (2 × ≈ 405 MiB), frontends, nginx and redis; the 3.65 GB Docker VM is comfortable so far.

## 10. Next: Phase 8 – `project` and `offers` (needs your approval)

`project` is the largest service (27 routes: projects, developers, advertisements, NRI leads moved to `leads`) and `offers` has 10 (Hot Deals / Exclusive Offers; my Redis-cached public list lives here). Both **write** counts/quota data (`add_offer`, `post_project`) and `offers` also triggers push notifications, so they need the same temporary-data contract approach. The offers/appointments boundary (Phase 9) matters: `create_offer_appointment` reads `Offer` data. I will extract `project` first, then `offers`, each with its own contract test, gateway block and failure test.
