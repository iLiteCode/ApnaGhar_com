# ApnaGhar – Microservices: Phases 1–3 (analysis, API-to-service mapping, architecture design)

Status: **analysis and design only. No application code, Docker file or database was changed.** This document and
[`api_service_map.csv`](api_service_map.csv) are the only new files. Everything below was measured from the real source and the running
MongoDB (row counts are read-only `count()` calls). Items I could not verify are marked **(unverified)**.

Companion files: `ARCHITECTURE_MAP.md` (earlier audit), `INFRASTRUCTURE.md` (Mongo/Redis/Kafka notes), `api_service_map.csv` (all 200 routes).

---

## 1. Phase 1 – What exists today (measured)

| Area | Fact |
|---|---|
| Backend | One Django 3.1 + djongo project, 2 apps: `Api` (legacy **admin** API, 45 URL lines + 12 DRF routers) and `RealEstateApp_Api` (**customer** API, 155 URL lines). 200 routes, ~17.7 k lines Python; `views.py` alone is 9,143 lines with 120 view classes. No automated tests (`tests.py` is a stub). |
| Data | One MongoDB database `ApnaGhar`, 56 models / collections. Live data is small: users 5, property 36, project 10, offers 5, property_enquiry 2, activities 51, viewed_property 49, subscription_plans 3, purchase_plan_orders 1, notifications 4, virtual_tour_schedules 4. **The legacy `Api` app's own collections are essentially empty** (api_property, api_customer, api_feedback, api_notification, Inquiry … = 0; only api_loginrecord 13, property1 13, dynamic_pricing_keys 1 hold rows). The real business data lives in `RealEstateApp_Api`. |
| Identity | **Two unrelated auth worlds.** Admin: Django `auth` users + DRF Token (`Authorization: Token …`). Customer: a custom `users` collection and **no token at all**: 84 of the 188 explicit routes read `user_id` from the request body and trust it; only 6 routes declare any DRF permission class. |
| Frontends | Customer React app (101 distinct endpoints referenced in live, uncommented code) and Admin React app (74). 26 endpoints are used by both. 60 backend routes are not referenced by literal URL in either frontend (**static analysis only; some may be built dynamically**). |
| Gateway today | One Nginx container routes `/` → customer, `/admin/` → admin, `/cust_api/`, `/api/`, `/media/` → backend. Backend runs as 2 identical replicas. Redis is used for a few caches/rate limits. Kafka was provisioned earlier but the Django code does not use it. |
| External dependencies | Razorpay (5 admin-config + 3 payment views), MSG91 SMS/OTP, Firebase push (**17 views call it inline**), OpenAI/Anthropic (new, admin-managed), OpenStreetMap/Overpass (nearby places). |
| Prior prototype | `D:\ApnaGhar_Customer\apnaghar-microservices` (outside this workspace, no git): a strangler-pattern gateway + 7 services cloned from the **`Api` app only** (auth, location, property_legacy, enquiry, notification, transaction, pricing), `managed=False` models on the same collections, RabbitMQ (not Kafka), contract-comparison tests and a rollback generator. It never covered `RealEstateApp_Api`, where the real data is. |

## 2. Findings that shape the design (ranked)

1. **Data coupling is the main obstacle, not code size.** Of the 161 explicit routes whose code references any model, **99 read or write collections that would belong to a different service** (reads and writes are not distinguished by this static count; the biggest pairs are search→property 14, project→auth-user 11, offers→auth-user 7, offers→property 7). **13 views touch four or more services:**
   `GetProfileAPIView`, `DeleteProfileAPIView` (`delete_user`, six domains), `PostPropertyView`, `UpdatePropertyView`, `GetProjectDetailsView`, `AddOfferAPIView`, `GetOfferAPIView`, `UpdateOfferAPIView`, `PlanPurchaseAPIView`, `GetVirtualTour`, `PostProjectView`, `GetDashboardCombinedAPIView` (`get_home_data`), `CreateOfferAppointmentAPIView`.
   → Separating the database per service (true database-per-service) would require rewriting those views. **I recommend a phased "single MongoDB, strict write ownership" model (section 5), not a database split.**
2. **Subscription quotas gate writes.** `post_property`, `post_project`, `add_offer`, featured flags and `purchase_plan` read and decrement `counts` / `purchase_plan_orders`. Property/Project/Offers therefore have a *synchronous* dependency on Billing. That one dependency needs an explicit failure policy (section 7).
3. **Push notifications are inline.** 17 views call Firebase directly inside the request. Moving them to events (Kafka + Notification service) is both the biggest resilience win and a behaviour change to preserve (same messages, now asynchronous).
4. **Customer API has no authentication.** Any caller can act as any `user_id`. The requested "JWT validation / RBAC" is not a refactor of something that exists; it is a **new security layer** and it cannot be enforced without changing how the frontends call the API (decision D2).
5. **Five dead duplicate URL declarations** (`search_location` ×3, `filter_property` ×2, `search_properties` ×2, `get_citywise_property_count` ×2): Django serves only the first. Harmless, but the service split must not "resurrect" the second ones.
6. **Hard-coded hosts in frontends** (`admin/src/Api/Config.jsx`, `Axios.jsx`, `ApnaGhar-Customer/src/containers/Axois.jsx`) must be traced before the gateway can be the single entry point (noted in `ARCHITECTURE_MAP.md`; still open).
7. **Existing secrets issue** (earlier turns): several secrets were hard-coded in source; rotate them before services are given their own env files.

## 3. Phase 2 – API-to-service mapping (summary; full list in `api_service_map.csv`)

Your list had 12 services. The code supports a slightly different set: **Authentication+User are one data domain; Payment+Subscription are one transaction chain; and two real domains are missing from your list – Projects (27 routes) and Leads/Enquiries (17).** Proposed: **12 deployable services**.

| # | Service | Routes | Tier | Owns (collections) | Notes |
|---|---|---:|---|---|---|
| 1 | **auth-user** | 20 | critical | `users`, `mobile_otp_state`, `favourite_property`, `favourite_project`, `api_loginrecord`, Django auth/Token tables | Customer register/OTP/login + profile + favourites; admin login/profile/logout. Keeps both auth schemes. |
| 2 | **property** | 26 | critical | `property`, `property_images` (metadata), `property_aminities`, `nearby_cache` | CRUD, details, listings, status, amenities, nearby places. |
| 3 | **search** | 20 | critical | `recent_search_property`, `save_search_property`, `user_search_history` | Read-only over `property`/`project`; keeps working if Property service is down (section 7). |
| 4 | **project** | 27 | important | `project`, `project_images`, `project_properties`, `upcoming_projects`, `top_developers`, `advertisements`, `developer_enquiry` | Missing from your list; 27 routes. |
| 5 | **offers** | 10 | important | `offers` | Hot Deals / Exclusive Offers. |
| 6 | **appointments** | 16 | optional | `offer_appointments`, `appointment_notifications`, `virtual_tour_schedules` | Includes virtual-tour scheduling (same booking pattern). |
| 7 | **billing** | 18 | important | `subscription_plans`, `purchase_plan_orders`, `counts`, `dynamic_pricing_keys`, `razorpay_webhook_events` | Payment + Subscription merged (verify → purchase is one chain). Can split later. |
| 8 | **leads** | 17 | optional | `property_enquiry`, `project_enquiry`, `contact_property`, `contacted_property`, `customer_feedback`, `nrileads` | Missing from your list. |
| 9 | **notification** | 3 | optional | `notifications` | Event consumer + in-app list; owns Firebase push. |
| 10 | **media** | 6 | optional (uploads) | files under `media/` | Uploads/removal only. **Reading images stays on Nginx static**, so images keep showing if this service is down. |
| 11 | **analytics** | 7 | optional | `activities`, `viewed_property`, `viewed_project` | Dashboard + view counters; consumes events. |
| 12 | **admin-ops** | 30 | optional (admin side) | `api_configurations`, `configuration_audit_log`, `settings`, `faqs`, `privacy_policy`, `term_conditions`, `about_us`, `description_suggestions` | Platform config (Razorpay/OTP/AI keys), CMS pages, AI description generation, admin-only endpoints. |

Counts above are explicit routes + routers assigned by `api_service_map.csv`; the 5 dead duplicates are included.
The admin-facing routes of a domain (e.g. `api/get_plans`, `api/get_offers`) are assigned to **that domain's service**, not to admin-ops, so admin screens and customer screens use the same owner; those services must accept both auth schemes.

## 4. Phase 3 – Target architecture

```
 Customer React (3000)        Admin React (/admin)
          \                        /
           v                      v
       ┌──────────── NGINX gateway ────────────┐   static: /media/ served directly from the media volume
       │  routing · timeouts · retry · rate    │
       │  limit · JSON 503 for a down service  │
       └─┬────┬────┬────┬────┬────┬────┬────┬──┘
         v    v    v    v    v    v    v    v
   auth-user property search project offers billing appointments leads … (each: N replicas, own container, /health /ready)
         │       │      │      │       │       │         │          │
         └───────┴──────┴──────┴───┬───┴───────┴─────────┴──────────┘
                                   v
        MongoDB "ApnaGhar" (one database, strict WRITE ownership per collection – section 5)
                                   ^
   services write events to an `outbox_events` collection ──> relay ──> Kafka ──> notification · analytics · leads · billing
```

Principles: (1) the request path for browsing (home, listings, details, search, offers, images) must touch **only** its own service + MongoDB – never Kafka, never an optional service; (2) anything optional is reached by **events** or by a **timeout-bounded call with a defined fallback**; (3) one writer per collection.

## 5. MongoDB ownership strategy (phased, no data copy)

* **Phase A (this plan):** keep the single database and all existing collections untouched. Each collection has exactly one *owner service* (table above) that may write it. Other services may **read** it (read-only Mongo user / code convention) only for the three *query* services: `search`, `analytics`, and the home/list read paths of `offers` and `project`.
* **Cross-owner writes go through the owner:** e.g. Property needs a quota decrement → calls Billing `POST /internal/quota/consume`; `delete_user` cascades via events (`UserDeleted`) that Property/Project/Offers/Leads consume and soft-delete their own data (today one view does all of it).
* **Phase B (optional, later):** per-service databases only for the clean, low-coupling services (notification, media, analytics, admin-ops), via copy-then-cutover with a rollback; not before Phase 17 passes.
* New infrastructure collections: `outbox_events` (per publisher), `processed_events` (unique index on `event_id` + consumer, for idempotency), `dead_letter_events`.
* The legacy `Api` collections that are empty stay as they are (no deletion).

## 6. Event design (Kafka)

Broker: the existing single-node KRaft config (`docker/kafka`, `create-topics.sh`, topics + `.dlq`). Pattern: **transactional outbox** (write the event row in the same Mongo operation sequence as the business change, relay publishes, marks sent) – djongo has no multi-document transactions, so the outbox uses a status field with a compare-and-set claim, as `config_manager.py` already does.

| Topic | Producer | Events | Consumers |
|---|---|---|---|
| `user-events` | auth-user | UserRegistered, UserUpdated, UserDeleted | property, project, offers, leads (cascade), analytics |
| `property-events` | property | PropertyCreated/Updated/Deleted/StatusChanged | notification, analytics, search (cache bust) |
| `offer-events` | offers | OfferCreated/Updated/Expired | notification, analytics |
| `appointment-events` | appointments | AppointmentCreated/Accepted/Rejected/Rescheduled/Cancelled/Completed | notification, analytics |
| `payment-events` | billing | PaymentVerified, PaymentFailed | billing (activate plan), notification, analytics |
| `subscription-events` | billing | PlanPurchased, PlanExpired | notification, analytics |
| `notification-events` | any | NotificationRequested | notification |
| `search-events` | search | SearchPerformed (sampled) | analytics |
| `admin-events` | admin-ops | ConfigChanged | all (cache invalidation – replaces the Redis version bump) |

Reliability: at-least-once delivery, consumer idempotency by `event_id`, bounded retries with backoff, then `<topic>.dlq`; every event carries `correlation_id`.

## 7. Fault-isolation design – how each of your failure tests is satisfied by construction

| Your test | Why the rest keeps working | Visible effect |
|---|---|---|
| Appointment service down | Nothing synchronous depends on it. | Only appointment screens show "temporarily unavailable" (gateway JSON 503). Offers, search, listings unaffected. |
| Notification service down | Producers only write outbox events; they never call it. Kafka retains events. | Push/in-app notices are delayed, then delivered on recovery. |
| One property replica down | Gateway retries the next replica (`proxy_next_upstream`), failed replica is skipped. | None. |
| Search service down | Property details/offers/home use their own services. | Search shows a controlled message. (Home data is moved off search's dependency list.) |
| Kafka down | Browsing never touches Kafka; writers append to the outbox and the relay catches up. | Event-driven side effects delayed; nothing lost. |
| MongoDB restart | Services use bounded reconnect/backoff; `/ready` fails until Mongo answers, so the gateway stops routing and resumes automatically. | Short 503 window. |
| One frontend down | Frontends are separate static containers; both use the gateway only. | Other frontend unaffected. |

**The one synchronous critical dependency** is Property/Project/Offers → Billing for quota. Policy to confirm with you (decision D4): if Billing is unreachable, **fail closed** (refuse the post with a clear message) or **fail open** (allow and reconcile later). Failing open is friendlier but can let quota be exceeded; I recommend fail closed for *paid* actions (featured), fail open with reconciliation for *free* posts.

## 8. Gateway and load balancing

* NGINX stays the API gateway (as you asked). **Open-source NGINX has no active health checks**, so I will use: Docker DNS re-resolution (`resolver 127.0.0.11` with variable upstreams / `resolve`), **passive** health (`max_fails`, `fail_timeout`), `proxy_next_upstream error timeout http_502 http_503`, short connect/read timeouts, per-service `error_page` returning JSON 503, and container `HEALTHCHECK`s so Docker restarts unhealthy containers. Replicas: property ×2–3, search ×2, auth-user ×2, others ×1.
* If you want true active checks (probe `/ready` every few seconds and eject), that needs Traefik or HAProxy instead of plain NGINX (decision D3).
* Old URLs stay valid: `/cust_api/…` and `/api/…` are routed to the owning service by exact path, so **the frontends need no URL change** (strangler pattern). Anything not yet migrated keeps going to the existing monolith container, which is also the instant rollback.

## 9. Security design

* Service-to-service: internal Docker network only (no published ports except the gateway), a shared HMAC/JWT **service token** for `/internal/*` endpoints.
* End users: admin keeps DRF Token. For customers, a JWT would be **issued at login but not required** at first (log-only mode, to measure), then enforced per route once the frontends send it (decision D2).
* Secrets: per-service env files from `.env.example`; encryption key for stored credentials unchanged (`CONFIG_ENCRYPTION_KEY`).
* Correlation ID: gateway injects `X-Request-ID`; services log it as structured JSON.

## 10. Reusing existing work (no duplicate project)

The prototype's gateway generator, contract-compare tool and per-service rollback are good ideas and are **reused**; its 7 services cover the nearly-empty legacy `Api` collections and use RabbitMQ, so they are **not** the starting point for the real data. Decision D1: build the new services inside **this workspace** (`services/`), copying the useful tooling from the prototype, rather than continuing the separate folder.

## 11. Risks

| Risk | Mitigation |
|---|---|
| Behaviour drift while extracting 9,000 lines of untested views | **Contract tests first** (record current status + JSON shape per route from the running monolith, replay against each new service) before any extraction. |
| Cross-domain views (`delete_user`, `get_home_data`, `get_profile`) | Keep them in their current service until events/aggregation exist; aggregate reads via read-only joins in `search`/`analytics`. |
| djongo (Django 3.1) limits | No transactions → outbox + compare-and-set; no Django upgrade as part of this work. |
| Customer API is unauthenticated | Flagged; fixed only via D2, never silently. |
| 8–12 containers on a ~3.65 GB Docker VM | Resource limits, 1 replica for optional services, build images one at a time; the full stack may not fit on this machine (**to be measured in Phase 4**). |
| Hard-coded frontend hosts | Trace and decide in Phase 15. |

## 12. Phase plan (each needs your approval; each ends with tests + rollback)

| Phase | Deliverable | Gate |
|---|---|---|
| 1–3 | This document + route map | **← you are here – awaiting approval** |
| 4 | Compose architecture (config only), resource budget on this machine, networks, health checks | `docker compose config` valid; memory budget shown |
| 5 | **Contract tests** for the monolith, then auth-user extracted | contract diff = 0 |
| 6 | property | contract + failure test 3 |
| 7 | search | failure test 4 |
| 8 | project, offers | |
| 9 | appointments | failure test 1 |
| 10 | billing | payment flow on test credentials |
| 11 | notification, media | failure test 2 |
| 12 | admin-ops, analytics | |
| 13 | Kafka outbox/consumers/DLQ | failure test 6 |
| 14 | Gateway + LB | failure tests 3, 5 |
| 15 | Frontend URL clean-up | both frontends regression |
| 16 | Monitoring (Prometheus/Grafana only if memory allows) | |
| 17 | Full failure suite (tests 1–8) and migration/rollback guide | |

## 13. Decisions needed from you

* **D1** – Build in this workspace under `services/` (recommended) or continue the separate `apnaghar-microservices` folder?
* **D2** – Customer authentication: add JWT in log-only mode first, enforce later (recommended), or enforce immediately (requires editing ~84 frontend calls)?
* **D3** – Gateway health checks: NGINX with passive checks + retry (recommended, matches your stack) or Traefik/HAProxy with active checks?
* **D4** – Quota dependency policy when Billing is down: fail closed for paid actions / fail open + reconcile for free posts (recommended), or always fail closed?
* **D5** – Confirm the 12-service split (Auth+User merged, Payment+Subscription merged, **Projects** and **Leads** added).
