# Phase 8 – `project` (27 routes) and `offers` (9 routes) services

Status: **done and verified** (gaps in section 6). Approval for Phase 9 (`appointments`) is requested at the end.

## 1. What was built

| Part | Location |
|---|---|
| **URL-config generator** (new, reusable for Phases 9-12): reads each declaration straight from the monolith's real `urls.py` via the Python AST, imports views from the module the monolith imports them from (including wildcard imports), and can print the nginx route regex | `services/tools/gen_service_urls.py` |
| `project` service (27 routes: 23 customer + 4 admin) | `services/project/project_service/{urls,settings,wsgi}.py` |
| `offers` service (9 routes: 7 customer + 2 admin) | `services/offers/offers_service/{urls,settings,wsgi}.py` |
| Contract tests + value-free snapshots | `tests/contract/contract_project.py`, `contract_offers.py`, `golden/project.shapes.json`, `golden/offers.shapes.json` |
| Cross-process cache check | `tests/contract/cache_invalidation_check.py` |
| Gateway blocks (monolith fallback; nginx regexes generated from the same route lists) | `docker/nginx/nginx.conf` (backups: `backups/nginx.conf.before-phase8.bak`, `…phase8-active.bak`) |
| Compose definitions (shared media + Firebase mounts, named build contexts) | `compose.microservices.yaml` |
| Harness: safe new-row cleanup (`snapshot_ids` / `cleanup_new_rows`: deletes only rows that demonstrably reference the test's own ids, reports the rest), debugging aid | `tests/contract/harness.py` |

Same design as before: each service runs the existing view code unchanged behind its own URL config as a separate container (**project ≈ 145 MiB, offers ≈ 134 MiB**). Both mount the shared media folder (project/advertisement/offer images; nginx keeps serving `/media/`). Quota (`counts`) is still updated directly by the shared view code, so the "free posts fail-open / paid actions refused" policy still only applies in Phase 10.

**Service map correction:** `respond_offer_reschedule` is the customer's accept/reject of a proposed appointment time (the workflow built earlier), so it moved from offers to **appointments** (Phase 9). `docs/api_service_map.csv` is updated (offers 9, appointments 17).

## 2. Tests actually executed

| Test | Result |
|---|---|
| Shared-library unit tests | **PASS 19/19** |
| `project` contract: same 54 checks to monolith and service, status + JSON identical. Real-data read parity (details, lists, sorted/filtered lists, admin list, favourites, agent list, advertisements, legacy admin GETs); validation/unknown-id for every write route; full lifecycle of a TEMPORARY project: create → read → lists → rename → status → admin approval → add/get/remove project unit → favourite add/get/remove → advertisement add (2 images)/get/delete → delete → 404 | **PASS 54/54** |
| `offers` contract: 31 checks. Real-data parity with the **shared Redis cache bypassed between the two calls** (so the service really computes its own answer), validation cases, and a temporary offer on a temporary property: add, duplicate refused, check, owner list, offered-property, booking info, admin approval, public list, rename, delete (twice), lists after delete | **PASS 31/31** |
| **Cross-process cache invalidation (no bypass):** an offer created and approved through the offers SERVICE is visible at once in the MONOLITH's cached list; one deleted through the MONOLITH disappears at once from the service's list | **PASS 9/9** |
| No side effects, every suite: row counts of all 64 models identical before/after; temporary rows removed; test images swept; no `ctest` file left in `media/` | **PASS** |
| Earlier contracts re-run: auth-user 39/39, property 53/53, search 50/50 | **PASS** |
| Gateway routing (confirmed by `up=` in the nginx log): offers, project, search, property, auth-user each answered by its own service; `get_home_data` and `create_offer_appointment` still by the monolith | **PASS** |
| **Failure test, migration mode:** stop **both** project and offers at once → every project and offers request still answered (HTTP 200/404 as normal) through the monolith (1.3–2.1 s) | **PASS** |
| **Failure test, final-state mode:** same double outage with no monolith fallback → project and offers return the **controlled JSON 503** (≈ 1.1 s) while property details, search, property list, login, home data, appointments and both websites answer normally | **PASS** |
| **Recovery:** both restarted → healthy, served by the services again; config restored (5 monolith-fallback blocks) | **PASS** |

## 3. Findings about the existing system (preserved, not fixed)

* `add_favorite_project` calls `serializer.save()` **before** checking that the user exists: an unknown user gets an **orphan favourite row and a 404** (same pattern as `add_to_favorite`). My first run provoked it with identical fake ids on both targets, so the second call saw a duplicate (400) and an orphan row was left behind; I removed exactly that row (verified it carried the fake ids; the one real favourite was untouched). The test now uses distinct fake ids per target and removes the rows it provokes.
* `my_project_search_filter` returns **HTTP 500** for a freshly created builder with a keyword search (identical on the monolith and the service).
* `add_offer` for a property that already has an offer answers **HTTP 200 with `status: 0`**, not a 4xx.
* Performance observations (monolith, unchanged): `get_home_data` ≈ 11–14 s under load, `get_project_list` ≈ 2–5 s (per-project count queries). Candidates for the Phase 12 performance pass.

## 4. Runtime footprint (measured)

`auth-user` 114 + `property` 125 + `search` 121 + `project` 146 + `offers` 134 = **≈ 640 MiB** for five services, plus the monolith (2 × ≈ 360 MiB), frontends, nginx, redis. Comfortable on the 3.65 GB Docker VM.

## 5. Commands

```bash
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build --no-deps project offers
python services/tools/gen_service_urls.py project --out services/project/project_service/urls.py     # regenerate a service's routes
python services/tools/gen_service_urls.py offers --nginx                                              # the matching nginx regex
docker cp tests/contract/harness.py tests/contract/contract_project.py apnaghar-backend-1:/app/ && docker exec apnaghar-backend-1 python /app/contract_project.py
docker stop apnaghar-project-1 apnaghar-offers-1 ; docker start apnaghar-project-1 apnaghar-offers-1   # failure / recovery
# rollback: delete the "PHASE 8" location blocks (or restore backups/nginx.conf.before-phase8.bak) and
docker exec apnaghar-nginx-1 nginx -s reload
```

## 6. Honest gaps / not tested

* A human using the project and offers screens in the browser (the Add Project wizard, offer pages); only HTTP-level behaviour was tested. URLs are unchanged, so no frontend change is needed.
* **File-upload edge paths:** `update_offer` and `update_advertisement` with a replacement image were contract-tested for validation only; `post_project` with project images (added through the media routes, Phase 11) was not exercised.
* **Push notifications** to real users were deliberately avoided (temporary city, owner without a token); the push code is unchanged shared code.
* Several replicas of project/offers, MongoDB restart under load, and Redis stopped (offers must then fall through to MongoDB as it does today): left for the Phase 17 failure suite.
* What the customer/admin UI displays for the controlled 503 (final state only).

## 7. Files

**Created:** `services/tools/gen_service_urls.py`, `services/project/project_service/*`, `services/offers/offers_service/*`, `tests/contract/{contract_project,contract_offers,cache_invalidation_check}.py`, `tests/contract/golden/{project,offers}.shapes.json`, this document.
**Modified:** `docker/nginx/nginx.conf` (two blocks), `compose.microservices.yaml` (two definitions), `tests/contract/harness.py`, `docs/api_service_map.csv` (`respond_offer_reschedule` → appointments).
**Untouched:** all application source, `compose.yaml`, database content (one orphan row my first run created was removed).

## 8. Next: Phase 9 – `appointments` service (needs your approval)

17 routes: the 11 offer-appointment routes (create, accept, reject, reschedule, respond to reschedule, cancel, complete, my/requests/history lists, notifications read/mark) plus virtual-tour scheduling (`add/get/reschedule_virtual_tour`, `update_tour_status`, `get_tours_data`). This is the service in your **failure test 1** (stop Appointment service → everything unrelated keeps working; appointment screens show a temporary-unavailable message). It reads `Offer` data owned by the new offers service and writes its own collections (`offer_appointments`, `appointment_notifications`, `virtual_tour_schedules`), and it is **event-producer #1**: the first place where a Kafka outbox event (AppointmentCreated → notification/analytics) makes sense. I will extract it with the same contract-test-first approach, and treat the Kafka outbox as a separate, explicitly approved step inside Phase 13 unless you want it earlier.
