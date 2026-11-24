# Phase 5 – Contract tests, shared library, `auth-user` service, gateway routing

Status: **done and verified** (details and honest gaps below). Approval for Phase 6 is requested at the end.

## 1. What was built

| Part | Location | Notes |
|---|---|---|
| Shared library `apnaghar_common` | `services/common/apnaghar_common/` | request-id + JSON logging, `/health/live` + `/health/ready`, log-only JWT, circuit-breaker HTTP client. **No business logic.** |
| `auth-user` service | `services/auth_user/` | own URL config (20 routes), settings, JWT rules, Dockerfile, health endpoints |
| Contract tests | `tests/contract/` | `contract_auth_user.py` (39 checks), `jwt_log_only_check.py` (12), value-free response snapshot `golden/auth_user.shapes.json` |
| Shared-library unit tests | `services/common/tests/test_common.py` | 19 tests |
| Gateway routing | `docker/nginx/nginx.conf` (backup: `backups/nginx.conf.before-phase5.bak`) | 20 exact routes → `auth-user`, fallback to the monolith |
| Compose | `compose.microservices.yaml` | `auth-user` now buildable/startable (named build contexts, Firebase mount, CORS vars) |

## 2. The key design choice (please read)

The `auth-user` service **does not contain a copy of the views.** Its image holds the existing backend packages (`Admin`, `Api`, `RealEstateApp_Api`) unchanged plus its **own URL configuration** that exposes only the 20 auth/user routes. So:

* **No duplicated business logic** and no drift: the service runs the very same view/serializer/model code as today.
* It is a **separate container**: own process, own health, own restarts, own scaling (`AUTH_USER_REPLICAS`), own logs. This is what delivers fault isolation.
* It uses **~124 MiB** (measured) versus ~409 MiB for the 3-worker monolith container, because it runs one worker with 4 threads.
* **Trade-off:** the code is still one codebase. The service images are built from it, so a change to a shared model affects every service image. Physically moving the views into `services/auth_user/` (and deleting them from the monolith) is a later clean-up step, only after this migration has run stably; the original code is deliberately preserved until then.

## 3. How requests flow now

```
browser → nginx :8000 ──┬─ the 20 auth/user URLs ──► auth-user (172.20.0.x)  ──► MongoDB
                        │        (connection refused / 502 / 503 / name not found → replayed on the monolith)
                        └─ every other URL ───────► monolith (2 replicas)    ──► MongoDB
```
* A **variable upstream + Docker DNS resolver** means nginx starts, and keeps serving everything else, even if `auth-user` does not exist.
* Read timeouts (504) are **not** replayed (the first attempt may have executed).
* Each request gets an `X-Request-ID`; it appears in the nginx log (`rid=`), in the service's JSON log (`request_id`) and in the response header, so one request can be traced across components.

**Rollback (instant):** remove the `PHASE 5` location block from `docker/nginx/nginx.conf` (or `cp backups/nginx.conf.before-phase5.bak docker/nginx/nginx.conf`) and `docker exec apnaghar-nginx-1 nginx -s reload`. Stopping `auth-user` alone also works: traffic falls back automatically.

## 4. Tests actually executed

| Test | Result |
|---|---|
| Shared library unit tests (JWT tamper/expiry/alg=none/wrong key/wrong issuer, request-id header injection, no query string or token in logs, circuit breaker open→half-open→closed, retries bounded, fail-fast when open, health 503 without leaking connection details) | **PASS 19/19** |
| Contract test: the SAME 39 requests sent in lock-step to the monolith and to `auth-user`: status code and JSON body identical (covers all 20 routes: wrong/missing credentials, valid admin login, token flows, customer register/OTP validation, `user_login` success path, profile read/edit, soft delete + restore, favourites, and read-only parity on a **real** user's data compared in memory only) | **PASS 39/39** |
| The contract test leaves no trace: row counts of all 64 models identical before and after, temp rows removed (only rows it created) | **PASS** |
| Log-only JWT through the real gateway with a throwaway key: header issued on customer + admin login only, body unchanged, claims correct, failed login → no JWT, **tampered token not rejected**, no header → unchanged behaviour, non-migrated route unaffected, no key or token in any log | **PASS 12/12** |
| Gateway: migrated routes served by auth-user, non-migrated by the monolith (confirmed by `up=` in the nginx log) | **PASS** |
| **Failure test:** stop `auth-user` → the same statuses still returned (via monolith), customer/admin sites and `get_offer` unaffected; ≈ +1 s per request during the outage (DNS miss capped by `resolver_timeout 1s`; it was ≈ 4 s before I capped it) | **PASS** |
| **Recovery test:** start `auth-user` → healthy → traffic returns to it within ≈ 6 s | **PASS** |
| Service memory | 123.6 MiB (cap 256 MiB) |

**NOT TESTED:** (a) a human logging in through the customer or admin **browser UI** (needs a real OTP/credentials; the HTTP-level login flow was tested end to end); (b) behaviour when MongoDB itself is restarted (planned for the full failure suite, Phase 17); (c) multiple `auth-user` replicas; (d) JWT `enforce` mode (not implemented by design in this phase).

## 5. Existing behaviours the contract test PRESERVED (not fixed, because "identical" was the requirement)

* `GET /Customer/` (legacy DRF router) answers **HTTP 500 on the monolith and on the service**; it is an existing bug.
* `add_to_favorite` accepts a **non-existent property id** and creates a favourite row (both targets); there is no validation.
* `get_users` and `get_profile*` build absolute image URLs from the request `Host`; the service and monolith agree when behind the same gateway host.
* Customer routes still trust `user_id` from the body; JWT is issued but nothing requires it yet (decision D2).

## 6. Enabling the JWT (log-only) later

Add a strong value to `.env` and recreate the service: `JWT_SIGNING_KEY=<python -c "import secrets;print(secrets.token_urlsafe(48))">`, then
`docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --no-deps --force-recreate auth-user`.
Keys shorter than 32 characters are ignored (JWT stays off). It stays off by default.

## 7. Commands

```bash
# build + start the service (with the monolith already running)
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build --no-deps auth-user
# run the tests
docker cp tests/contract/contract_auth_user.py apnaghar-backend-1:/app/ && docker exec apnaghar-backend-1 python /app/contract_auth_user.py
docker cp services/common apnaghar-backend-1:/tmp/common && docker exec -e PYTHONPATH=/tmp/common apnaghar-backend-1 python -m unittest discover -s /tmp/common/tests -v
# stop / start (failure test)
docker stop apnaghar-auth-user-1 ; docker start apnaghar-auth-user-1
# nginx reload after editing docker/nginx/nginx.conf
docker exec apnaghar-nginx-1 nginx -s reload
```

## 8. Files

**Created:** `services/common/apnaghar_common/{__init__,jsonlog,jwt_tokens,middleware,health,resilience}.py`, `services/common/tests/test_common.py`,
`services/auth_user/Dockerfile`, `services/auth_user/auth_user_service/{__init__,settings,urls,jwt_rules,wsgi}.py`,
`tests/contract/{contract_auth_user,jwt_log_only_check}.py`, `tests/contract/golden/auth_user.shapes.json`, this document.
**Modified:** `docker/nginx/nginx.conf` (new location block + `rid=` in the log format; backed up), `compose.microservices.yaml` (auth-user definition, CORS vars, 1 worker default).
**Untouched:** all existing backend/frontend source, `compose.yaml`, the database content.

## 9. Next: Phase 6 – `property` service (needs your approval)

26 routes (create/edit/delete, details, listings, status, amenities, nearby places). It is the first service with the **synchronous quota dependency on billing** (`post_property`, `edit_property` decrement `counts`), so I need the decision I flagged earlier:
**when billing is unreachable, should a free property post still be allowed (and reconciled later) while paid/featured actions are refused (recommended), or should every post be refused?**
Plan: contract tests for the 26 routes first, then the service, gateway routes with monolith fallback, and failure test 3 (stop one replica).
