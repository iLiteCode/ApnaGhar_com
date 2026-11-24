# Phase 6 – `property` service (26 routes)

Status: **done and verified** (gaps listed in section 5). Approval for Phase 7 (`search`) is requested at the end.

## 1. What was built

| Part | Location |
|---|---|
| Generic service image (reused by every later service) | `services/Dockerfile.service` (build arg `SERVICE_PACKAGE`) |
| `property` service: URL config for the 26 routes, settings, WSGI | `services/property/property_service/{urls,settings,wsgi}.py` |
| Reusable lock-step contract harness | `tests/contract/harness.py` |
| Property contract test | `tests/contract/contract_property.py` + value-free snapshot `tests/contract/golden/property.shapes.json` |
| Gateway routing (backups: `backups/nginx.conf.before-phase6.bak`, `backups/nginx.conf.before-504fix.bak`) | `docker/nginx/nginx.conf` |
| Compose definition (media + Firebase mounts, named build contexts) | `compose.microservices.yaml` (service `property`) |

Same design as Phase 5: the service runs the **existing view/serializer/model code unchanged** with its own URL configuration (no copy, no drift), as a separate container
(≈ 132–144 MiB, one worker × 4 threads). `post_property` saves the cover image, so the service mounts the same media folder as the monolith (`/app/media`), which nginx keeps serving at `/media/`.

**Routes (26):** `post_property`, `edit_property`, `get_property_list`, `get_property_details`, `get-listing-properties(-admin)`, `delete_listing_property`,
`get-properties-by-category-type`, `get_recommended_properties`, `get_featured_property`, `my_properties_search`, `my_properties_filter`, `my_properties_search_filter(_admin)`,
`change_property_status`, `agent_property_list`, `get_nearby_places`, amenities (`add_property_amenities`, `get_amenities`, `remove_property_amenity`),
admin `api/recently_posted_properties`, `api/update_property_status`, and the four legacy DRF routers `geo/list/`, `api/properties/`, `api/topproperty/`, `api/productsold/`.

## 2. Quota policy (a correction to what I said earlier)

I described property→billing as a synchronous call. With the shared-code design it is not: `post_property`/`edit_property` read and update the `counts` collection **directly in the same code as today**, so there is no billing outage mode yet. The "fail-open for free posts, refuse paid/featured" policy only becomes necessary in **Phase 10** when billing is extracted and the quota step turns into a timeout-bounded call (circuit breaker already exists in `apnaghar_common.resilience`). Until then the property service writes `counts`, an exception to the "one writer per collection" rule, kept deliberately so behaviour is identical.

## 3. Tests actually executed

| Test | Result |
|---|---|
| Shared-library unit tests | **PASS 19/19** |
| Property contract: the SAME 53 requests sent in lock-step to monolith and service, status + JSON identical. Covers: read-only parity on **real** data (listings, details, featured/recommended, my-properties search/filter, agent list, amenities, 4 legacy routers; compared in memory, values never printed), validation and unknown-id cases for every write route, and a full lifecycle of a TEMPORARY property: multipart create with image → read → list/filter → rename → invalid-unit rejection → wrong-owner/valid status change → admin approval → amenity add/list/remove → soft delete → 404 after delete | **PASS 53/53** |
| No side effects: row counts of all 64 models identical before/after; temporary rows (2 properties, 4 activities), uploaded test images (4 files) removed; no `ctest` file left in `media/` | **PASS** |
| Auth-user contract re-run after the gateway changes | **PASS 39/39** |
| Routing through the real gateway: property routes → property service, `get_offer` → monolith, `user_login` → auth-user (confirmed by `up=` in the nginx log) | **PASS** |
| **Failure test 3** – two replicas: traffic split across both (8 / 12 of 20); one replica stopped **while requests were flowing: 30 of 30 succeeded** (nginx logged connection refused on the dead replica and retried on the live one) | **PASS** |
| Only one replica left: 15 of 15 OK. **Last replica also stopped:** requests are served by the monolith; customer site, admin site and `get_offer` unaffected | **PASS** |
| **Recovery (test 5)** – both replicas restarted: healthy, and traffic is again split across both (9 / 11 of 20) | **PASS** |
| Auth-user stop/start repeated after the gateway change: login still answers (≈ 1.1 s during the outage), instantly normal after restart | **PASS** |
| Isolated proof (throw-away nginx + slow server): a **connect timeout is replayed** on the monolith (HTTP 200 after 1 s) but a **read timeout is not** (HTTP 504 after 11 s), so a request that may already have executed is never run twice | **PASS** |

## 4. A real defect found and fixed during the failure tests

When the **last** replica stopped, nginx kept its IP in the DNS cache (5 s). Connecting to the address of a stopped container is not refused, it hangs; after the 2 s connect timeout nginx answered **504**, which my fallback did not cover, so ≈ 2 requests in that window failed (observed: HTTP 504, 504, then 200s).
Fix (in both the auth-user and property blocks): `proxy_connect_timeout 1s` and `error_page 504 = @fallback_if_unreached`, which replays on the monolith **only** when the upstream time shows a connect timeout (< 10 s), never after a genuine read timeout. Re-test: 8 of 8 requests succeeded in the same window (each ≈ 1.3–2.8 s while the service is gone).

## 5. Honest gaps / not tested

* A **human using the customer/admin UI** (Add Property wizard, property pages) through the new route: only HTTP-level behaviour was tested. The frontends need no change (same URLs), but I did not click through them.
* `get_nearby_places` was contract-tested for validation only (a real call would hit the internet and write `nearby_cache`); its real-world behaviour was verified earlier in the nearby-connectivity work, in the monolith.
* `post_property` push notifications to real users were intentionally avoided (temporary city, owner without token); the push code path is unchanged shared code.
* Three or more replicas, and MongoDB being restarted under load, are left for the full failure suite (Phase 17).
* The legacy admin routers `api/properties/`, `api/topproperty/`, `api/productsold/` work on the empty legacy `Api_property` collection (identical on both targets).
* Observation (unchanged): while the property service is entirely down every request pays ≈ 1–2 s extra before the monolith answers; this is the price of the safe fallback and disappears the moment the service is back (≈ 6 s).

## 6. Commands

```bash
# build + start (one replica)
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build --no-deps property
# high availability test: 2 replicas, stop one, stop both, restart
docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --no-deps --scale property=2 property
docker stop apnaghar-property-2 ; docker stop apnaghar-property-1 ; docker start apnaghar-property-1 apnaghar-property-2
# back to one replica
docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --no-deps property
# contract test
docker cp tests/contract/harness.py tests/contract/contract_property.py apnaghar-backend-1:/app/ && docker exec apnaghar-backend-1 python /app/contract_property.py
# rollback: remove the "PHASE 6" location block from docker/nginx/nginx.conf (or restore backups/nginx.conf.before-phase6.bak) and
docker exec apnaghar-nginx-1 nginx -s reload
```

## 7. Files

**Created:** `services/Dockerfile.service`, `services/property/property_service/{__init__,settings,urls,wsgi}.py`, `tests/contract/harness.py`, `tests/contract/contract_property.py`, `tests/contract/golden/property.shapes.json`, this document.
**Modified:** `docker/nginx/nginx.conf` (property block, 504-connect fallback for both service blocks), `compose.microservices.yaml` (property definition).
**Untouched:** all application source, `compose.yaml`, database content.

## 8. Next: Phase 7 – `search` service (needs your approval)

20 routes (`search_location`, `filter_property`, `search_properties`, `property_search_filter`, suggestions with Redis, saved/recent searches, project/my-property search, cities/area/map routers). `search` is a **critical** service that **reads** property/project data it does not own, so it will get contract tests on real data first (search/filter parity is where regressions would hurt most; this is also where the five dead duplicate URL declarations live), then the service, gateway routes with fallback, and failure test 4: stop search, property details/offers keep working and search shows a controlled message.
