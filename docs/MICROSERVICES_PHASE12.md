# Phase 12 – `admin-ops` (30 routes), `analytics` (7) and `leads` (15 + 2 routers); `get_home_data` decision

Status: **done and verified** (gaps in section 7). Phase 13 (Kafka) was approved by you and follows in `MICROSERVICES_PHASE13.md`.

## 1. What was built

| Part | Location |
|---|---|
| `admin-ops`: CMS pages, settings, descriptions, Razorpay/OTP/AI admin configuration, AI description generation | `services/admin_ops/admin_ops_service/` |
| `analytics`: dashboard, activity feed, property/project view tracking | `services/analytics/analytics_service/` |
| `leads`: enquiries, contacts, feedback, NRI leads, leads statistics + routers `api/Inquiry/` and `api/feedback/` (hand-added) | `services/leads/leads_service/` |
| Contract tests (100 / 27 / 49 checks) + snapshots | `tests/contract/contract_{admin_ops,analytics,leads}.py`, `golden/*.shapes.json` |
| Gateway: six blocks | `docker/nginx/nginx.conf` (backup `backups/nginx.conf.before-phase12.bak`) |
| Compose definitions | `compose.microservices.yaml` |

The existing view code runs unchanged behind its own URL config (admin-ops ≈ 133 MiB, analytics ≈ 129, leads ≈ 136).

## 2. Gateway rule used for every split

Routes that only **read** (or are idempotent / duplicate-checked) fall back to the monolith in migration mode. Routes that **write without a duplicate check** or **call an external provider** (Razorpay, SMS, AI) are never replayed, because a replay after a late 502 would store a duplicate lead, double-send, or pay the AI provider twice; a real outage gives the controlled JSON 503.
* admin-ops (a) public CMS reads, settings, descriptions, admin-config GETs → fallback. (b) all config writes/tests, CMS writes, `generate_property_description` (90 s timeout) → controlled 503.
* analytics: everything → fallback (view tracking has a duplicate check).
* leads (a) reads, `add_contact`, `delete_nri_leads`, `Inquiry` router → fallback. (b) `add_property_enquiry`, `add_project_enquiry`, `give_us_feedback`, `add_nri_leads`, `feedback` router → controlled 503.

## 3. Tests actually executed

| Test | Result |
|---|---|
| **admin-ops contract** (monolith vs service, status + JSON identical): every one of the 16 `admin_config` routes refuses no-token and non-staff callers; masked config reads; validation refusals that return **before any network call or write**; AI generation refusals; CMS and descriptions on temporary rows (create/update/list/delete); the saved configuration rows unchanged afterwards | **PASS 100/100** |
| **analytics contract:** real-data reads (dashboard, activity feed, views), validation, view tracking on a temporary owner **without a push token** (duplicate viewer refused) | **PASS 27/27** |
| **leads contract:** real-data reads incl. both routers, 17 validation cases, enquiries (property and by customer, search, filter, sort), contact + duplicate refusal, feedback, NRI lead create/list/details/delete/delete again | **PASS 49/49** |
| No side effects: row counts of all 64 models identical before/after each suite; stored configuration unchanged | **PASS** |
| Full regression after all of Phase 12: unit 19/19 then; auth-user 39, property 53, search 50, project 54, offers 31, appointments 63, cache check 9, billing 69, notification 21, media 30, analytics 27, admin-ops 100 | **PASS** (leads: first full-suite run aborted at check 12 with a MongoDB `NetworkTimeout` while the database was at ~90 % CPU under the sequential suites; re-run alone **49/49**) |
| Gateway routing (`up=` in the nginx log) for all three | **PASS** |
| **FAILURE TEST: stop admin-ops + analytics + leads together.** Public reads (about page, settings, activities, Inquiry list, NRI list, a leads read) still answered through the monolith (1.1–2.3 s); every write and provider call (`add_nri_leads`, both enquiries, feedback, AI description, `add_setting`, `admin_config/ai/save`, `add_about`, feedback router) returned the **controlled JSON 503 in ≈ 1 s**; **35 of 35 unrelated requests** (property list, offers, projects, login, plans) under continuous load were answered normally | **PASS** |
| **Recovery:** all three restarted → healthy → each served its own routes again. One request right after the restart failed and one fell back to the monolith because container IPs were reshuffled while nginx still held the old address (DNS cache `valid=5s`); see finding 7 | **PASS** with a note |

**Safety kept:** no test reached Razorpay, the SMS provider or the AI provider; the saved AI configuration (`ai:main`) was never read for use, written or tested; Settings were never created; no push token existed on any temporary user.

## 4. Mistakes I made and fixed during this phase (disclosed)

* My first leads run left **4 orphan `Feedback` activity rows** (the cleanup matched user/property ids but the feedback activity references the feedback id). Verified they were mine (the only rows of that type) and removed exactly them; the test now collects the feedback ids.
* My first admin-ops run left **8 blank CMS rows** (About/Terms/Privacy/FAQ were empty tables; an empty POST stores a blank page). Verified blank + new + tables previously empty, removed exactly those; the test now removes new blank rows.
* A compose edit script once duplicated part of `compose.microservices.yaml`; I rebuilt it from the correct segments and kept the damaged copy in `backups/compose.microservices.yaml.damaged-phase12.bak`.

## 5. Findings about the existing system (preserved, not fixed)

1. `add_about`, `add_term`, `add_privacy`, `add_faq` with an **empty body store a blank page** (no validation of `content`); any caller can create them, and any caller who knows an id can overwrite the content: these routes have **no authentication in practice** (the legacy `Api` views carry no permission check beyond the default).
2. `add_setting` (global free quotas etc.) is open to any caller and an empty body may create a settings row; the test therefore never creates one.
3. `generate_property_description` is open to every caller (rate limited 20/hour per user, 60/hour per IP by the existing code); it spends the AI quota.
4. The admin configuration endpoints (`admin_config/*`) are correctly token + staff protected; non-staff accounts get 403 (verified for all 16).
5. `get-about-us` / `get-faqs` / terms / privacy return **204 with a body when empty** (nginx logs "more data than Content-Length"); harmless, identical in the service.
6. The feedback activity row (`Activity` type `Feedback`) is created with empty user fields.
7. **Gateway DNS window:** after a container is recreated its IP can change; nginx keeps the old address for up to 5 s (`resolver valid=5s`), so a request in that window can fail or fall back. Recommendation for Phase 14: `valid=1s` (or fixed addresses).

## 6. `get_home_data` decision (needs your confirmation)

`get_home_data` is one request that reads **eight domains** (city property counts, offers, featured and non-featured projects, featured and recommended properties via the user's saved search, user-type counts, the user's quota and active plan) with sequential, per-item queries (11–14 s measured under load). Options:

| Option | What it means | Fault isolation | Risk / effort |
|---|---|---|---|
| **A. Keep in the monolith (recommended now)** | The code stays where it is; the monolith remains the safety net for every other route anyway | The home page does not depend on any new service, so any single service outage cannot break it | None; the slow query pattern stays |
| B. Home aggregator ("BFF") service | A thin service calls property / offers / project / billing in parallel with timeouts and per-section fallbacks (an empty section instead of a failed page) | Best: a down service empties one section only | Needs internal read endpoints on four services and a contract test of the combined response; one to two phases |
| C. Split it into several calls from the frontends | The apps call the section endpoints themselves | Good, parallel | Changes both React apps; not recommended |

**Recommendation:** A now; B in the gateway/performance phase after Kafka (Phase 14–15), together with the query optimisation, once you approve. Nothing changes today.

## 7. Honest gaps / not tested

* A person using the admin Settings screens (Razorpay / OTP / AI tabs), CMS editors and the dashboard; HTTP behaviour only. URLs unchanged.
* **No real provider call** (Razorpay, SMS, AI) and no real AI generation: deliberately avoided; `ai/verify`, `ai/test`, `razorpay/test|verify`, `otp/test|send_test` were only checked for refusals. They run the same shared code as before.
* A valid `add_setting` / `generate_property_description` / `razorpay|otp save` success path through the service.
* Real push notifications from view tracking (temporary owner without a token on purpose).
* Several replicas; MongoDB restart under load (Phase 17).

## 8. Files

**Created:** `services/{admin_ops,analytics,leads}/*_service/{__init__,settings,urls,wsgi}.py`, `tests/contract/contract_{admin_ops,analytics,leads}.py`, `tests/contract/golden/{admin_ops,analytics,leads}.shapes.json`, backups listed above, this document.
**Modified:** `docker/nginx/nginx.conf` (six blocks), `compose.microservices.yaml` (three definitions).
**Untouched:** all application source, `compose.yaml`, database content (the 12 stray rows my own tests created were removed, see section 4).
