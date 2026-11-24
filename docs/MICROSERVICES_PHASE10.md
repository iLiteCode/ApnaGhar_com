# Phase 10 – `billing` service (18 routes: plans, purchases, quota counts, dynamic pricing, Razorpay)

Status: **done and verified** (gaps in section 7). Approval for Phase 11 (`notification` + `media`) is requested at the end.

## 1. What was built

| Part | Location |
|---|---|
| `billing` service: URL config generated from the monolith's `urls.py` (17 routes) + the `api/voice/` invoice router added by hand (18th) | `services/billing/billing_service/{urls,settings,wsgi}.py` |
| Contract test (69 checks) + value-free snapshot | `tests/contract/contract_billing.py`, `tests/contract/golden/billing.shapes.json` |
| Gateway: two blocks (money-moving routes / read+admin routes) | `docker/nginx/nginx.conf` (backup: `backups/nginx.conf.before-phase10.bak`) |
| Compose definition (named build contexts, media + Firebase mounts, **same `CONFIG_ENCRYPTION_KEY(S)` as the monolith**) | `compose.microservices.yaml` (service `billing`) |

The service runs the existing view code unchanged (≈ 128–157 MiB). It reads the same encrypted admin-managed Razorpay configuration (`api_configurations`) as the monolith: inside the service the config is readable (`source = settings`, `enabled = False` today, because no Razorpay keys are saved yet).

## 2. Money-safety design of the gateway (the important decision of this phase)

A stopped service normally falls back to the monolith (migration mode). For money that is **not safe to do blindly**: a 502 can arrive *after* the service already wrote a purchase or created a Razorpay order, and replaying it into the monolith would duplicate it. So:

* **Money-moving routes** (`purchase_plan`, `create_razorpay_order`, `verify_payment`, `razorpay_webhook`, `update_plan_status`, `add_count`): only a failed *connect* is retried (nothing was sent); a real outage returns the **controlled JSON 503** ("temporarily unavailable"). Razorpay retries webhooks on non-2xx, so nothing is lost. A *deliberate* 503 from the service (for example "Online payments are currently disabled", "Webhook is not configured") passes through untouched.
* **Read and admin routes** (plans, history, dynamic pricing, property count, invoice router): idempotent, so the monolith still answers while billing is down.

## 3. Tests actually executed

| Test | Result |
|---|---|
| Shared-library unit tests | **PASS 19/19** |
| **Billing contract, the same checks sent to the monolith and the service, status + JSON identical:** real-data read parity (plans, customer plans, dynamic pricing, purchase history, property count, no token); 21 validation/refusal cases; full lifecycle on temporary data (plan with image → details → price/offer recompute → bad price → quota row created and added to → purchase (starts now) → second purchase (scheduled Pending) → customer history → admin history → status change → public list → delete → delete again 404); dynamic pricing write path on a **temporary row** (the real row was never modified) | **PASS 52/52** |
| **Signature vectors, local HMAC only, FAKE secrets, Razorpay never contacted**, run against both targets: correct signature accepted; signature made with another secret refused; signature does not transfer to another payment; webhook: correct body accepted, **replay idempotent** ("Already processed"), forged / missing signature refused, body modified after signing refused; exactly one stored event per target | **PASS 17/17** |
| No side effects: row counts of all 64 models identical before/after; temporary rows removed (4 purchases, 2 counts, 4 activities, 2 pricing rows); the two fake config rows removed; **`ai:main` and every other configuration row intact**; no `ctest` file left | **PASS** |
| Earlier suites re-run: auth-user 39, property 53, search 50, project 54, offers 31, appointments 63, cache check 9, JWT log-only 12 (auth-user recreated with a temporary key for this check, then restored without it) | **PASS** |
| Gateway routing (confirmed by `up=` in the nginx log): all billing routes → billing container | **PASS** |
| **FAILURE TEST (billing stopped):** read/admin routes still answered **200 through the monolith**; all six money-moving routes answered the **controlled JSON 503**; nothing was replayed into the monolith | **PASS** |
| **Unrelated features during the outage, under continuous load** (property list, offers, projects, login): all answered normally. My probe also called one POST-only route with GET (405 both before and during the outage), which I counted as probe error, not a failure | **PASS** |
| **Recovery:** billing restarted → healthy → served by the service again | **PASS** |

## 4. Findings about the existing system (preserved, not fixed)

* **`purchase_plan` grants a plan without verifying a payment.** It takes `transaction_id` and `transaction_status` from the request body; `verify_payment` is a separate stateless call and nothing links the two. Anyone who knows a `user_id` and a plan id can call `purchase_plan` directly and receive the plan and its quota. This is the most serious finding so far and is **pre-existing**. Recommended fix (needs your approval, changes business behaviour): store the Razorpay order id at order creation, and make `purchase_plan` require a verified `(order, payment, signature)` triple for paid plans.
* The admin plan routes (`add_plan`, `update_plan`, `delete_plan`, `add_dynamic_pricing_keys`) and `get_plans` answered **identically with and without an admin token** in the contract run for the read case; write routes were exercised with a token. Whether the write routes reject anonymous callers was not part of this parity test (identical on both targets by construction).
* `plan_purchase_history` (admin) and `Plan_purchased_History` rewrite `plan_status` to "Expired" on read (a GET that writes), unchanged.
* The quota (`counts`) is still updated directly by shared code in `post_property`, `post_project` and `add_offer`. The "free posts fail-open / paid actions refused" policy is **still not implemented**, because that code is shared and still runs in-process; it needs your decision before any change.

## 5. Runtime footprint

`auth-user` 92 · `property` 100 · `search` 125 · `project` 112 · `offers` 110 · `appointments` 81 · `billing` 128 MiB = **≈ 750 MiB for seven services**.

## 6. Commands

```bash
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build --no-deps billing
python services/tools/gen_service_urls.py billing --out services/billing/billing_service/urls.py   # then re-add the api/voice router (hand-written)
docker cp tests/contract/harness.py tests/contract/contract_billing.py apnaghar-backend-1:/app/ && docker exec apnaghar-backend-1 python /app/contract_billing.py
docker stop apnaghar-billing-1 ; docker start apnaghar-billing-1        # failure test / recovery
# rollback: delete the two "PHASE 10" location blocks (or restore backups/nginx.conf.before-phase10.bak) and
docker exec apnaghar-nginx-1 nginx -s reload
```

## 7. Honest gaps / not tested

* **No real Razorpay call was made.** `create_razorpay_order` against Razorpay, a checkout in the browser, and a real captured-payment webhook were not tested: the test keys you gave earlier were rejected by Razorpay and nothing was ever charged. With the payments switch off, `create_razorpay_order` was only verified up to the controlled 503. Needed: valid **test-mode** keys saved in Admin → Razorpay settings.
* A human buying a plan in the customer UI, and the admin Plans / Dynamic Pricing screens.
* The invoice PDF route (`api/voice/<id>/generate_pdf`) was checked only for routing (list returns 200).
* Concurrent purchases by one user (no database transactions; unchanged shared code).
* `get_user_property_count` is a property statistic and arguably belongs to property/analytics; it stays in billing as mapped, which only matters for the route table.
* Several billing replicas, MongoDB restart under load: left for the Phase 17 failure suite.
* Response times during the outage were not measured this time (earlier phases measured ≈ 1 s).

## 8. Files

**Created:** `services/billing/billing_service/{__init__,settings,urls,wsgi}.py`, `tests/contract/contract_billing.py`, `tests/contract/golden/billing.shapes.json`, `backups/nginx.conf.before-phase10.bak`, this document.
**Modified:** `docker/nginx/nginx.conf` (two blocks), `compose.microservices.yaml` (billing definition).
**Untouched:** all application source, `compose.yaml`, database content, saved configuration rows.

## 9. Next: Phase 11 – `notification` and `media` services (needs your approval)

`notification`: in-app notification and push routes (Firebase), later a Kafka consumer for `AppointmentCreated`-style events. `media`: image and file upload routes (property/project images, floor plans), reusing the shared media volume that nginx already serves. Same method: contract tests first, service, gateway block, failure test, regression.

**Still waiting on your decisions:** (1) the Agora credentials in the public repo (rotate; I can move them to environment variables and clean the repo, with your explicit OK for the force-push); (2) the quota policy; (3) the `purchase_plan` payment-verification fix above; (4) valid Razorpay test keys for real payment-flow testing.
