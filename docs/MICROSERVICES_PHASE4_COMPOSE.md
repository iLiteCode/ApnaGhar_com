# Phase 4 – Docker Compose architecture (configuration only)

Added files: `compose.microservices.yaml`, `.env.microservices.example`, this document.
**Nothing was built, started or changed.** The existing `compose.yaml` is untouched and still describes the running stack.
Decisions in force: 12 services (D5), code under `services/` in this workspace (D1), JWT log-only first (D2), NGINX passive health + retries (D3).

## 1. What the overlay defines

17 new containers (12 services, 2 consumers, 1 outbox relay, Kafka and the one-shot `kafka-init`), all behind profile `ms`, so `docker compose up` ignores them:

| Tier | Container | Replicas (default) | Memory cap |
|---|---|---:|---:|
| critical | `auth-user`, `property`, `search` | 1 (scale up for HA) | 256 MB, 1 CPU |
| important | `project`, `offers`, `billing` | 1 | 192 MB, 0.5 CPU |
| optional | `appointments`, `leads`, `media`, `analytics`, `notification` | 1 | 160 MB, 0.5 CPU |
| optional | `admin-ops` | 1 | 192 MB |
| event backbone | `outbox-relay`, `notification-consumer`, `analytics-consumer` | 1 | 160 MB |
| infrastructure | `kafka` (KRaft, heap 256 MB), `kafka-init` (one-shot) | 1 | 512 MB |

Consumers run in **their own containers** (same image, different command), so a stuck or crashing consumer can never slow the HTTP side of a service.
Requirement coverage: independent containers ✔ · internal networking ✔ · restart policy ✔ · health + start-period ✔ · graceful stop (`stop_grace_period`, `init`) ✔ · resource limits ✔ · persistent volumes (`kafka_data`, media) ✔ · env-based config ✔ · no published ports except the gateway ✔.

## 2. Networks and isolation

```
 host ports 3000 / 4000 / 8000
        │
   [ nginx gateway ]──────────────  network "apnaghar" (existing)  ─────────── frontends, monolith, all services
                                          │
   services also attach to ──►  network "data" (internal: true, no internet, no host access) ◄── kafka, kafka-init, outbox-relay, consumers
```

* Only `nginx` publishes ports. Services listen on 8000 **inside** the network.
* Kafka is on `data` only: it is not on `apnaghar`, publishes no port, and has no internet route.
* Services that must call the internet (Razorpay, MSG91, Firebase, OpenAI, Overpass) keep egress through `apnaghar`.
* MongoDB is your existing local database (`host.docker.internal`), exactly as today. Write ownership per collection is a code rule (see the plan, section 5); a read-only Mongo user for `search` is a hardening step for Phase 7.

## 3. Health contract (implemented in the shared `apnaghar_common` library in Phase 5)

| Endpoint | Meaning | Used by |
|---|---|---|
| `GET /health/live` | process is up | process monitoring |
| `GET /health/ready` | process up **and MongoDB reachable** (and required config loaded) | Docker `healthcheck`, gateway routing |
| `GET /metrics` | request count/latency/error counters | Prometheus (Phase 16) |

`start_period: 40s` is the startup check window. Docker restarts a container that **exits** (crash/OOM); a container that merely hangs is only marked unhealthy. To restart hung containers an `autoheal` helper would need access to the Docker socket, so I did **not** add it by default (security trade-off); gunicorn `--timeout` and `--max-requests` are the first line of defence.

## 4. Memory budget on THIS machine (measured, not assumed)

Docker VM: **3.65 GB, 8 CPUs.** Measured now: the existing monolith backend ≈ 400 MB per replica (a full 17 k-line app with firebase/razorpay/grpc loaded); the earlier prototype's small services ≈ 105 MB each; Kafka 422 MB (default heap; capped to 256 MB heap here); MongoDB container 517 MB (not part of this stack: the database is on the host); frontends 25 MB; nginx 18 MB; redis 14 MB.

| Scenario | Estimate (typical use) | Fits in 3.65 GB? |
|---|---:|---|
| Today's stack (monolith ×2 + nginx + frontends + redis) | ≈ 0.86 GB | yes |
| Target, 1 replica each: 15 application containers (12 services + 2 consumers + relay) × ~130 MB + Kafka ~350 MB + infra ~60 MB | ≈ 2.4 GB | **yes** |
| Same + monolith ×1 kept for instant rollback during migration | ≈ 2.8 GB | yes |
| Same + HA replicas (property ×3, search ×2, auth-user ×2 = +4 × 130 MB) | ≈ 3.3 GB | **tight** (≈ 0.4 GB headroom) |
| All containers at their hard cap at the same time (sum of caps = 3,328 MB + monolith) | ≈ 3.7 GB | **no** (caps are ceilings, not expected use) |

Conclusions: run with **1 replica each** day to day and scale only the service under test for failure tests 3 and 5 (`up -d --scale property=3`). Stop the leftover prototype containers (`apnaghar-auth`, `apnaghar-enquiry`, `apnaghar-kafka`, `apnaghar-mongodb`, ≈ 1.1 GB) before running the new stack; they are not part of this compose file. Per-service figures will be re-measured as each service is built; if reality exceeds the budget I will say so and propose merging optional services before adding more. (Raising the Docker VM memory would help but you declined the `.wslconfig` change earlier, so I will not touch it.)

## 5. Commands

```bash
# 0. validate (builds/starts nothing)
docker compose -f compose.yaml -f compose.microservices.yaml --profile ms config -q
# 1. the existing stack is unchanged
docker compose up -d
# 2. later, per phase, one service at a time (example)
docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --build kafka kafka-init auth-user
# 3. scale a service for high-availability tests
docker compose -f compose.yaml -f compose.microservices.yaml --profile ms up -d --scale property=3 property
# 4. failure test: stop one service, check the rest, start it again
docker compose -f compose.yaml -f compose.microservices.yaml stop appointments
docker compose -f compose.yaml -f compose.microservices.yaml --profile ms start appointments
```

## 6. Verified in this phase (actually executed)

* `docker compose -f compose.yaml config` → the same 5 services as before (**PASS**).
* Overlay without the profile → still those 5 services; the 17 new containers are hidden (**PASS**).
* Overlay with `--profile ms config -q` → valid, 22 services total (**PASS**); resolved output shows every service has a health check and restart policy, only nginx publishes ports, `data` is `internal: true`, Kafka is only on `data` (**PASS**).
* **NOT TESTED / not possible yet:** starting any new service (their code does not exist until Phase 5+); real memory use of the new services; Kafka start with the new settings (done when the first producer exists).

## 7. Known gaps handled in later phases (so they are not forgotten)

1. The current `nginx` service `depends_on` the monolith being healthy. For fault tolerance the gateway must start and serve even when upstreams are down → removed/reworked in **Phase 14**, together with variable upstreams, passive health, retries and JSON 503 pages.
2. `docker/kafka/create-topics.sh` still lists the old 8 topics → replaced by the 9 topic families (+ `.dlq`) in **Phase 13**.
3. Service build contexts (`services/<name>/`) and the shared library are created from **Phase 5** on.

## 8. Next: Phase 5 (needs your approval)

1. **Contract tests first**: record the current status code + JSON shape of every route against the running monolith (read-only), so each extraction can be proven identical.
2. Create `services/common` (`apnaghar_common`: env settings, `/health/*`, request-id + JSON logging, circuit-breaker HTTP client, outbox helper) and the `auth-user` service by moving the verbatim auth/user views (20 routes), keeping both auth schemes and issuing a log-only JWT.
3. Gateway route for those 20 URLs → `auth-user`, everything else still → monolith (instant rollback = remove the route).
