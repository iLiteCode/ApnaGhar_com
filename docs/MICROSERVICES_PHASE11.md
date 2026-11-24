# Phase 11 – `notification` (3 routes) and `media` (6 routes) services

Status: **done and verified** (gaps in section 7). Approval for Phase 12 (`admin-ops`, `analytics`, `leads`) is requested at the end.

## 1. What was built

| Part | Location |
|---|---|
| `notification` service: `api/get_notifications`, `api/send_notification` (generated) + the DRF router `api/notifications/` (hand-added, the generator cannot read routers) | `services/notification/notification_service/{urls,settings,wsgi}.py` |
| `media` service: add/get/remove property images, add/get/remove project images (generated) | `services/media/media_service/{urls,settings,wsgi}.py` |
| Contract tests + value-free snapshots | `tests/contract/contract_notification.py` (21), `contract_media.py` (30), `golden/{notification,media}.shapes.json` |
| Gateway: three blocks | `docker/nginx/nginx.conf` (backup `backups/nginx.conf.before-phase11.bak`) |
| Compose definitions (named build contexts; media + Firebase mounts) | `compose.microservices.yaml` |
| Harness: a case's `path` may now be a function of the target (ids differ per target); existing behaviour unchanged | `tests/contract/harness.py` (backup `backups/harness.py.before-phase11.bak`) |

Same design as before: the existing view code runs unchanged behind its own URL config (notification ≈ 108–124 MiB, media ≈ 85–94 MiB). **Reading images is not part of the media service**: `/media/…` is served by nginx straight from the shared volume, so every image on every page keeps working while the service is down.

## 2. Gateway design (what is replayed into the monolith and what is not)

* `send_notification` and the `api/notifications/` router are **never replayed** (controlled JSON 503 on a real outage): a replay after a late 502 would push the same message to every user twice.
* `get_notifications` (read) and the six media routes fall back to the monolith in migration mode. A replayed upload can at worst create a duplicate image the owner can remove.

## 3. Tests actually executed

| Test | Result |
|---|---|
| Shared-library unit tests | **PASS 19/19** |
| **Notification contract (same requests to monolith and service, status + JSON identical):** real-data reads (list, no token, router list with/without token, unknown id); `send_notification` validation (empty, missing message), no matching user type (404) and a real send that reaches only ONE temporary user of a made-up type without a push token (201); router create (valid/invalid), list, get/patch/put/delete by id | **PASS 21/21** |
| **Media contract:** real-data reads; 17 validation/refusal cases (no body, no file, unknown/bad id, not an image, 6 files > max 5 for both property and project, unknown image ids); upload of 2 images → list → remove → remove again 404 → list; same for project images; **files written by the service exist on the shared media volume** | **PASS 30/30** |
| No side effects: row counts of all 64 models identical before/after for both suites; temporary rows removed; 10 test files swept; no real user was contacted | **PASS** |
| Earlier suites re-run: auth-user 39, property 53, search 50, project 54, offers 31, appointments 63, billing 69, cache check 9 (the JWT log-only check was not re-run: this phase does not touch auth-user) | **PASS** |
| Gateway routing (`up=` in the nginx log): notification and media routes → their own containers | **PASS** |
| **FAILURE TEST: stop notification AND media together.** Migration mode: `get_notifications`, `get_property_images`, `add_property_images`, `remove_property_image` all answered through the monolith (200/204/404/404 as normal; 1.0–6.8 s because the monolith was also under my load loop). `send_notification` and the router → **controlled JSON 503 in ≈ 1 s**. **Property images still loaded (HTTP 200 from nginx static)** | **PASS** |
| **Unrelated features during the outage under continuous load** (property list, offers, projects, login): all answered normally. `create_offer_appointment` returned 401 for my dummy body both before and during the outage (expected refusal; counted as expected) | **PASS** |
| **Recovery:** both restarted → healthy → each served by its own container again | **PASS** |

## 4. Findings about the existing system (preserved, not fixed)

* **The media routes have no authentication and no ownership check.** Anyone who knows (or guesses) a property/project/image id can upload images to it or delete an image. The only parameter is the id. Recommended: require the logged-in user and check that they own the property/project (the JWT of Phase 5 is the way to do it); needs your approval because it changes behaviour.
* `get_project_images` reads the request key `' '` (a single space), so it **never returns anything** (always 204) whatever `project_id` is sent. Preserved and pinned by the test; whether the project screens depend on it is unverified (the service map shows no frontend caller).
* `add_property_images` with a malformed property id returns **HTTP 500** instead of 400 (unhandled error path).
* The DRF router `api/notifications/`: create and list work, but **retrieve, update and delete by id return 404** for an id that was just created (the viewset looks the id up as a string against an ObjectId key). Unused by the frontends; behaviour identical on both targets.
* `send_notification` pushes **synchronously inside the HTTP request**, one by one, to every user of the chosen type; a large audience means a very long request. It is the natural first candidate for the Kafka notification consumer in Phase 13.
* The `Notifications` rows are stored before the audience is checked: a send to a type with no users answers 404 but leaves the row behind (the test removes its own).
* Backend log: nginx warns "upstream sent more data than specified in Content-Length" for the empty-list responses (HTTP 204 with a JSON body); identical for the monolith and the service.

## 5. Runtime footprint (measured after the full suite)

`auth-user` 108 · `property` 98 · `search` 106 · `project` 96 · `offers` 95 · `appointments` 70 · `billing` 98 · `notification` 108 · `media` 94 MiB = **≈ 870 MiB for nine services**. Fine for the 3.65 GB Docker VM, but Phase 12 plus Kafka will need a memory check before everything is started together.

## 6. Commands

```bash
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build --no-deps notification media
docker cp tests/contract/harness.py tests/contract/contract_media.py apnaghar-backend-1:/app/ && docker exec apnaghar-backend-1 python /app/contract_media.py
docker stop apnaghar-notification-1 apnaghar-media-1 ; docker start apnaghar-notification-1 apnaghar-media-1    # failure test / recovery
# rollback: delete the "PHASE 11" location blocks (or restore backups/nginx.conf.before-phase11.bak) and
docker exec apnaghar-nginx-1 nginx -s reload
```

## 7. Honest gaps / not tested

* **No real push notification was sent** (deliberate: no real user may be contacted). Firebase delivery itself is unchanged shared code and was not exercised; the 201 path ran with a temporary user that has no token.
* A person uploading photos in the **Add Property / Add Project screens** and the admin notification screen; only HTTP-level behaviour was verified. URLs are unchanged, so no frontend change is needed.
* Uploads larger than a few kilobytes (the test image is tiny); the gateway allows 100 MB and the media timeouts are 120 s.
* Image **files** removed from disk when an image row is deleted (the view deletes only the row; the test sweeps its own files).
* `notification-consumer` (Kafka) is still the Phase 13 stub.
* Several replicas and a MongoDB restart under load: Phase 17.

## 8. Files

**Created:** `services/notification/notification_service/{__init__,settings,urls,wsgi}.py`, `services/media/media_service/{__init__,settings,urls,wsgi}.py`, `tests/contract/{contract_notification,contract_media}.py`, `tests/contract/golden/{notification,media}.shapes.json`, `backups/nginx.conf.before-phase11.bak`, `backups/harness.py.before-phase11.bak`, this document.
**Modified:** `docker/nginx/nginx.conf` (three blocks), `compose.microservices.yaml` (two definitions), `tests/contract/harness.py` (callable path).
**Untouched:** all application source, `compose.yaml`, database content.

## 9. Next: Phase 12 – `admin-ops`, `analytics` and `leads` (needs your approval)

The last functional extractions: `admin-ops` (admin dashboard data, users, approvals, settings routes), `analytics` (counts/statistics/lead statistics) and `leads` (enquiries, contacts, views). I will also bring the **`get_home_data` aggregator decision** to you (it is the slowest route, 11–14 s, and stays in the monolith today). After Phase 12 the monolith contains only code that no service owns.

**Still waiting on your decisions:** (1) Agora credentials in the public repo (rotate; I can move them to environment variables and clean the repo with your explicit OK for the force-push); (2) quota policy; (3) `purchase_plan` payment-verification fix; (4) media routes authentication/ownership check; (5) valid Razorpay test keys.
