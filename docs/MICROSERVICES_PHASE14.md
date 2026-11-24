# Phase 14 – NGINX API gateway and load balancing

Status: **done and verified** (gaps in section 5).

NGINX was already the gateway (Phases 5-12 added a route block per service with monolith fallback / controlled 503). This phase hardens it and proves the load balancing.

## 1. Changes (all in `docker/nginx/nginx.conf`, backup `backups/nginx.conf.before-phase14.bak`)

| Change | Why |
|---|---|
| **DNS cache 5 s → 1 s** (`resolver … valid=1s`) | A recreated container gets a new IP; with 5 s the gateway sent requests to the old address (seen in the Phase 12 recovery). |
| **The monolith is resolved lazily** (`set $monolith http://backend:8000; proxy_pass $monolith;` instead of a static `upstream backend_pool`) | With a static upstream nginx **refused to start** if the name `backend` did not resolve, so a monolith outage also took the gateway, the services and both websites down at the next gateway restart. Now it starts regardless. |
| **Rate limit** on the credential/OTP routes (`limit_req` 10 requests/s per client address, burst 30, HTTP 429) | Brute-force / OTP-abuse guard. |
| **Security headers** `X-Content-Type-Options: nosniff`, `Referrer-Policy` on the API server | Basic hardening; no behaviour change. |
| `/gateway/health` (JSON, no upstream) and an **internal-only monitoring server on port 8081** (`/status` = nginx connection counters, `/health`); compose does not publish 8081 | Used by Phase 16. (My first version put the counters on the public port, restricted to private addresses; a host request arrives from a Docker address, so it was still reachable; I moved it to the unpublished port.) |
| `compose.microservices.yaml`: `nginx.depends_on` overridden to the two frontends only (the base `compose.yaml` still lists the monolith; untouched) | The gateway no longer waits for the monolith at start-up. |

Load balancing: each service name resolves (Docker DNS) to **every replica**; nginx spreads requests over them and, with `proxy_next_upstream error timeout http_502 http_503`, retries the next replica when one refuses the connection. Replicas are set with `PROPERTY_REPLICAS`, `SEARCH_REPLICAS`, `AUTH_USER_REPLICAS` (default 1; I ran 2 each). The monolith keeps its two replicas.

## 2. Tests actually executed

| Test | Result |
|---|---|
| `nginx -t` on the new configuration, then reload | **PASS** |
| **Route smoke test** (`tests/gateway/route_smoke.py`): one harmless request per gateway block, container identified from the nginx access log: auth-user, property, search, project, offers, appointments, billing, notification, media, admin-ops, analytics, leads, and `get_home_data` → monolith | **PASS 13/13** |
| **Rate limit:** 120 login attempts, 30 in parallel → 52 answered 429, the rest 400 (normal validation); a request at normal pace afterwards → 400 (not limited); a non-limited route (property list) under the same parallelism → 60/60 HTTP 200 | **PASS** |
| **Security headers and gateway health** present; `/gateway/status` no longer on the public port (404); counters readable from inside the network on :8081; nginx container publishes only 3000/4000/8000 | **PASS** |
| **Load balancing, two replicas each:** 30 requests per service through the gateway → property 17/13, search 16/14, auth-user 18/11 (both replicas used) | **PASS** |
| **Replica failure under continuous load:** property-1, search-1 and auth-user-1 stopped at once for 20 s while requests ran against all three services: **0 failed or timed-out requests**; the gateway log shows the refused connection being retried on the other replica; replicas healthy again after start | **PASS** |
| **Gateway starts without the monolith:** both monolith replicas stopped, nginx container restarted → it came up and served property list, offers, search, and both websites (200 / 302); the monolith-only route `get_home_data` answered 502 until the monolith returned, then 200 | **PASS** |
| Memory with six replicas: 2.2 GB → 2.5 GB of the 3.7 GB Docker VM (Kafka and the event runtime included) | measured |

## 3. Findings

1. `get_subscription_plans` answers **405** to POST (it is GET-only); the smoke test uses GET. No change.
2. After the monolith restart the first `get_home_data` took ≈ 25 s, then ≈ 5 s (the known slow aggregator, now warm); one first request through Docker Desktop's localhost relay on the Windows host intermittently hangs for the full client timeout and works on retry. That is the Docker Desktop port proxy, not nginx (the same requests from inside the network are immediate); I ran the load tests from inside the network for that reason.
3. The 429 rate limit counts per client address; behind a single reverse proxy or NAT all users share one address. Put the real client address in `X-Forwarded-For`/`set_real_ip_from` before relying on it in production.
4. Open-source NGINX has no **active** health checks; passive retries plus Docker health checks are what is in place (decision D3, unchanged).

## 4. Rollback

Restore `backups/nginx.conf.before-phase14.bak` and `backups/compose.microservices.yaml.before-phase14.bak`, then `docker exec apnaghar-nginx-1 nginx -s reload` (or recreate nginx for the compose change). Scale back with `PROPERTY_REPLICAS=1 SEARCH_REPLICAS=1 AUTH_USER_REPLICAS=1 … up -d --no-deps property search auth-user`.

## 5. Honest gaps / not tested

* TLS/HTTPS termination and public hostnames: nothing in this workspace defines a domain or certificates; not configured.
* The same replica test for project, offers, appointments, billing and the other services (they run as one replica; the mechanism is identical).
* Rate limiting on admin login behind the admin site's own proxy path; and a distributed (multi-gateway) limit.
* Several gateway instances, and the CPU/throughput limits of one gateway (no load test beyond the figures above).
* The request-tracing header (`X-Request-ID`) is not echoed by the monolith; correlation works through the services only.

## 6. Files

**Modified:** `docker/nginx/nginx.conf`, `compose.microservices.yaml` (nginx `depends_on` override). **Created:** `tests/gateway/route_smoke.py`, this document, backups. **Untouched:** `compose.yaml`, application source, business data.
