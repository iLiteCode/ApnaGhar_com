# Phase 9 – `appointments` service (17 routes)

Status: **done and verified** (gaps in section 7). Approval for Phase 10 (`billing`) is requested at the end.

## 0. SECURITY FINDING – action needed (found while reading the virtual-tour code)

`AddVirtualTour` (`RealEstateApp_Api/views.py`) has an **Agora video-call App ID and App Certificate hard-coded in the source** (two 32-character hex strings). My earlier secrets scan for the GitHub push did not have a pattern for 32-hex literals, so **they are present in the PUBLIC repo `iLiteCode/ApnaGhar_Main`** (verified by fetching the public file; values deliberately not copied here). The same code is in your working tree and in every service image built from it.

What I recommend, in order:
1. **Rotate** the Agora App Certificate (and treat the App ID as burned) in the Agora console. This is the only real fix; anything that was public must be assumed copied.
2. **Move the two values to environment variables** (a small change in `AddVirtualTour`, which I have NOT made because it modifies existing business code; say the word).
3. **Clean the public repo**: redact the file in the push copy and push a new commit. Because the secret is already in the repo's history, removing it from history needs a **force-push (history rewrite)** of the single existing commit; I will not do that without your explicit OK. Rotation makes it moot, but a rewrite stops casual discovery.
4. I also re-scanned the whole pushed tree for other 32–64-char hex literals: **only these two exist**.

(Earlier findings from the first push still apply: the Razorpay, OpenAI, MSG91, Firebase, MongoDB and Django secrets were redacted from the pushed copy but should still be rotated, because they existed in your local files.)

## 1. What was built

| Part | Location |
|---|---|
| `appointments` service: URL config **generated** from the monolith's `urls.py` (17 routes), settings, WSGI | `services/appointments/appointments_service/{urls,settings,wsgi}.py` |
| Contract test (63 checks) + value-free snapshot | `tests/contract/contract_appointments.py`, `tests/contract/golden/appointments.shapes.json` |
| Gateway block (+ controlled-unavailable switch) | `docker/nginx/nginx.conf` (backups: `backups/nginx.conf.before-phase9.bak`, `…phase9-active.bak`) |
| Compose definition | `compose.microservices.yaml` (service `appointments`) |

The service runs the existing view code unchanged behind its own URL config (≈ 89–101 MiB). It is in the **optional** tier: nothing else calls it. The 11 offer-appointment routes write only in-app notification rows (no push, e-mail or SMS, by design of that module); the 5 virtual-tour routes send push exactly as before (unchanged shared code).

## 2. Tests actually executed

| Test | Result |
|---|---|
| Shared-library unit tests | **PASS 19/19** |
| **Appointments contract: the SAME 63 checks to the monolith and the service, status + JSON identical.** Read-only parity on real data (lists, notifications, tours); **9+ refusals** (not logged in, unknown offer, owner booking own offer, past date, outside 08:00–21:00, bad time/phone/e-mail/name); and the **whole state machine on temporary data per target**: create → duplicate slot refused (409) → lists/history → stranger refused (401) → **customer may not accept (403)** → owner accepts → accepted twice (409) → in-app notifications and mark-read → owner proposes a new time → customer rejects → owner proposes again → bad decision refused (400) → customer accepts → full history → complete (409, appointment still in the future) → second appointment created and **cancelled** (owner may not cancel; cancelled twice 409) → third appointment **rejected** (reason required) → status-filtered lists; plus virtual tour: add (agora token generated), list as customer and owner, reschedule, accept, tours-by-date | **PASS 63/63** |
| No side effects: row counts of all 64 models identical before/after; removed 6 appointments, 20 notifications, 2 tours, 2 offers, 2 properties; no `ctest` file left | **PASS** |
| Earlier contracts re-run: auth-user 39, property 53, search 50, project 54, offers 31, cache check 9 | **PASS** |
| Gateway routing: appointment routes → appointments service; offers, project, search each → their own service; `get_home_data` → monolith | **PASS** |
| **FAILURE TEST 1, migration mode:** stop appointments → every appointment/virtual-tour request still answered through the monolith (identical statuses and bodies) | **PASS** |
| **FAILURE TEST 1, final-state mode:** stop appointments → **all four appointment routes answer the controlled JSON 503** "This feature is temporarily unavailable…" (≈ 1 s) | **PASS** |
| **Unrelated features during the whole test, under continuous load** (property list, search, offers, projects, login, ~1 minute across stop, outage and recovery): **70 requests, 70 OK, 0 unexpected** | **PASS** |
| **Recovery (test 5):** service restarted → healthy → served by the service again (≈ 0.01–0.18 s); config restored (6 monolith-fallback blocks) | **PASS** |

## 3. Business rules the contract test pinned down (so a future change cannot alter them silently)

Appointments only on an **approved** offer; owner ≠ customer; booking window 08:00–21:00 IST, ≥ 30 min ahead, ≤ 90 days; 10-digit phone; at most 3 active appointments per customer per offer; identical slot refused; only the appointment's own customer/owner may act (others get 404, wrong role 403); each status change is a compare-and-set so concurrent actions cannot both win; completion refused until the appointment is due.

## 4. Findings (preserved, not fixed)

* The offer-appointment routes are **not authenticated beyond `user_id`** (like the rest of the customer API); the role check compares that id with the appointment's customer/owner. This is the pre-existing model; the log-only JWT of Phase 5 is the path to tightening it.
* `add_virtual_tour_schedule` with an empty body returns **HTTP 500** on both (an unhandled error path in the monolith code).
* The Agora token is generated from the hard-coded credentials (section 0).

## 5. Kafka note

You suggested this service as the first event producer (`AppointmentCreated` → notification/analytics). I deliberately did **not** add Kafka here: the appointment module writes its in-app notifications itself and nothing consumes events yet. The outbox + topics + consumers are one coherent step in **Phase 13**, where `appointments` will be the first producer, so that retries, the dead-letter topic and idempotency are designed once and tested with a real consumer.

## 6. Runtime footprint (measured, idle after the full suite)

`auth-user` 87 · `property` 117 · `search` 110 · `project` 127 · `offers` 126 · `appointments` 89 MiB = **≈ 655 MiB for six services**; monolith ≈ 350 MiB per replica.

## 7. Honest gaps / not tested

* A human booking and managing appointments in the **customer/admin UI** (OffersForYou → Book Now, owner dashboard); only HTTP-level behaviour was verified. URLs are unchanged, so no frontend change was needed.
* **Real push notifications** from the virtual-tour routes (temporary users have no FCM token on purpose).
* **Concurrency races** (two simultaneous accepts): the compare-and-set code is unchanged shared code; I did not stress it from two processes.
* The Agora token itself was not validated against Agora's servers.
* Several replicas, MongoDB restart under load: left for the Phase 17 failure suite.

## 8. Commands

```bash
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build --no-deps appointments
python services/tools/gen_service_urls.py appointments --out services/appointments/appointments_service/urls.py
docker cp tests/contract/harness.py tests/contract/contract_appointments.py apnaghar-backend-1:/app/ && docker exec apnaghar-backend-1 python /app/contract_appointments.py
docker stop apnaghar-appointments-1 ; docker start apnaghar-appointments-1      # failure test 1 / recovery
# rollback: delete the "PHASE 9" location block (or restore backups/nginx.conf.before-phase9.bak) and
docker exec apnaghar-nginx-1 nginx -s reload
```

## 9. Files

**Created:** `services/appointments/appointments_service/{__init__,settings,urls,wsgi}.py`, `tests/contract/contract_appointments.py`, `tests/contract/golden/appointments.shapes.json`, this document.
**Modified:** `docker/nginx/nginx.conf` (one block), `compose.microservices.yaml` (appointments definition).
**Untouched:** all application source, `compose.yaml`, database content.

## 10. Next: Phase 10 – `billing` (payments + subscriptions, 18 routes) (needs your approval)

The highest-risk extraction so far: **real money**. Routes: plans (add/get/update/delete), plan purchase and history, quota counts (`add_count`, `get_user_property_count`), dynamic pricing keys, and the Razorpay order/verify/webhook endpoints. Constraints I will honour: Razorpay **test mode only**, no live charge ever; the encrypted admin-managed Razorpay configuration (`api_configurations`) must keep working; webhook signature verification and idempotency must be proven. This is also where the **quota policy** finally matters, because `post_property`, `post_project` and `add_offer` update the same `counts` data: the service split will keep those writes working exactly as today, and I will bring back the "free posts fail-open / paid actions refused when billing is down" decision for you to confirm before any code moves. Plan: contract tests (including signature-verification vectors with a mock Razorpay), the service, gateway block with fallback, failure test, and a payment-flow test in Razorpay test mode only if you provide valid test credentials (the pair you gave earlier was rejected by Razorpay).
