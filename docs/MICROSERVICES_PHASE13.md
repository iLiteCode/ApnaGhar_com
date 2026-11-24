# Phase 13 – Kafka event communication (outbox, relay, consumers, dead-letter topics)

Status: **built and verified** (gaps and caveats in sections 5-6). Event emission is **OFF unless `EVENTS_ENABLED=true`** (see section 6, item 1).

## 1. How it works

```
service (appointments, property, offers, billing, auth-user)
   answers the request as before ──> EventEmitterMiddleware turns selected SUCCESSFUL responses into an envelope
        └─> appends one row to MongoDB `outbox_events` (status pending)          <- the only thing a request does; Kafka is never contacted
outbox-relay (own container) ─ claims pending rows (compare-and-set) ─> Kafka ─> marks "sent"   (retry + back-off; waits if Kafka is down)
Kafka topics ──> analytics-consumer      -> `analytics_event_log`        (one document per event, _id = event_id: idempotent by construction)
             └─> notification-consumer   -> `notification_deliveries`    (one record per event + recipient role; sends NOTHING to a device today)
   every consumer: manual commit after handling, `processed_events` idempotency marker, 3 bounded retries, then `<topic>.dlq` + `dead_letter_events`
```

No view code was changed: the emitter reads the response (and, for `delete_user`, the small JSON request body) in a middleware that is in the service's settings only.

| Event (topic) | Emitted when | Payload (ids and state only) |
|---|---|---|
| AppointmentCreated / Accepted / Rejected / Rescheduled / RescheduleResponded / Cancelled / Completed (`appointment-events`) | the matching appointments route answers with its success status | appointment, offer, property, customer, owner ids, status, date, time |
| PropertyCreated (`property-events`) | `post_property` → 201 | property id, user id, user type, approval |
| OfferCreated (`offer-events`) | `add_offer` → 201 | offer, property, user ids, status |
| PlanPurchased (`subscription-events`) / PaymentVerified (`payment-events`) | `purchase_plan` → 201 / `verify_payment` → 200 | purchase, user, plan ids / payment id |
| UserRegistered / UserDeleted (`user-events`) | `register_user` → 200 / `delete_user` → 200 | user id (+ type/status) |

Envelope: `event_id, event_type, topic, key, occurred_at, producer, correlation_id (= the request id of the HTTP call), schema_version, payload`. **No names, phone numbers, e-mail addresses, messages or secrets travel in events** (proved by the test).

## 2. What was created / changed

| Part | Location |
|---|---|
| Envelope + outbox writer, rules, middleware | `services/common/apnaghar_common/{events,event_rules}.py`, `middleware.py` (class `EventEmitterMiddleware` appended; backup `backups/middleware.py.before-phase13.bak`) |
| Relay (+ health check, image) | `services/outbox_relay/{relay.py,relay_health.py,Dockerfile}` |
| Consumers | `services/consumers/{consumer_base,analytics_consumer,notification_consumer}.py` |
| Topics (design topics + `.dlq` each; earlier dotted names kept) | `docker/kafka/create-topics.sh` |
| Producer settings (middleware + `EVENT_RULE_SET`, inert without the flag) | the settings of appointments, property, offers, billing, auth-user (backups `backups/phase13-settings/`) |
| Compose: relay, two consumers, `EVENTS_ENABLED` | `compose.microservices.yaml` (backup `…before-phase13.bak`) |
| Tests | `services/common/tests/test_events.py` (10), `tests/contract/{kafka_events_check,kafka_failure_helper,kafka_inject_check}.py` |

Runtime: Kafka ≈ 370 MiB (512 MiB cap, heap 256 MB), relay ≈ 20 MiB, consumers small.

## 3. Tests actually executed

| Test | Result |
|---|---|
| Unit tests (envelope, rule builders, PII absence, outbox writer never raises, middleware: matching status only, flag off = nothing, non-JSON body and failing outbox leave the response untouched) | **PASS 29/29** (19 earlier + 10 new) |
| **End-to-end through the real stack** (property and offer created through their services, the full appointment state machine through the appointments service, `delete_user`, `register_user`, `purchase_plan`, `verify_payment` with local HMAC only): exactly the expected **14 events** in the outbox; refused/duplicate requests and the same actions through the **monolith** produced none; every event reached Kafka (`sent`, 0 retries); analytics logged each exactly once; notification recorded 8 delivery intents (all `pending`, owner/customer addressed correctly); idempotency markers as expected; no personal data in any event; outbox → Kafka latency 0.03–1.4 s | **PASS 25/25** |
| **Failure A, Kafka stopped ≈ 75 s:** appointment bookings kept answering 201; events stayed `pending` in MongoDB; relay and consumers stayed **healthy**; after Kafka returned **all 7 events** were published and consumed **exactly once**; unrelated requests under load 12/12 normal | **PASS** |
| **Failure B, relay stopped:** bookings answered 201, events waited `pending`; relay restarted → published and consumed exactly once | **PASS** |
| **Failure C, both consumers stopped:** events were published and **retained by Kafka**; consumers restarted → processed exactly once (nothing lost, nothing doubled) | **PASS** |
| **Idempotency and dead letters:** the same event delivered twice applied once (one marker per consumer); a poison event and a non-JSON message each dead-lettered by both consumers after bounded retries (on `appointment-events.dlq` with the original preserved, and in `dead_letter_events`); a valid event sent after them was still processed (nothing stuck) | **PASS 8/8** (the first attempt produced no checks because it started right after the consumers restarted; I did not capture why and re-ran it, which passed) |
| Contracts re-run with events ON for the five producer services | see section 4 |
| All test data removed; row counts of all 64 models identical before/after | **PASS** |

## 4. Contracts with events enabled

The five producer services were run with `EVENTS_ENABLED=true` and their full contract suites re-run against them: **auth-user 39/39, property 53/53, offers 31/31, appointments 63/63, billing 69/69, cross-process cache check 9/9; row counts of all 64 models identical before/after**. The emitter therefore changes no response, status or stored business data. The 17 events those runs created were then removed (only events whose referenced entities no longer exist; none kept).

## 5. Honest caveats

1. **The outbox is not atomic with the business write.** djongo has no multi-document transactions, so the event is written right AFTER the business change succeeded. If the process dies in that window the event is lost (the business change is not). The window is milliseconds; a reconciliation job (scan for entities without an event) would close it; not built.
2. **Only the services emit events.** A request that falls back to the monolith in migration mode produces no event (tested and pinned). Events are complete only when the services carry the traffic.
3. The **notification consumer sends nothing to a device**: push notifications still go out inline in the request, exactly as before; the consumer only records delivery intents (`pending`), which is the hand-off point for moving push out of the request later (`PUSH_ON_EVENTS` stays false; with it true, records say `push_not_configured`, not a pretend send).
4. `send_notification` (the slow synchronous push loop) is **not** moved to events yet; that is a behaviour change to approve separately.
5. A single Kafka broker with replication factor 1: it survives restarts (volume), not the loss of its disk.
6. One appointment booking took 11.75 s while Kafka was stopped **and** I was running a heavy unrelated request loop at the same moment; the others took 0.28–1.43 s (baseline with everything up: 1.11 s). The booking path writes only to MongoDB, so I attribute it to the concurrent load, but I did not isolate it.
7. UserRegistered fires for every successful `register_user` (that route also answers 200 for profile completion of an existing verified user).
8. Events from test runs stay in the Kafka topics until retention (7 days; 30 for dead letters); the MongoDB rows were removed.

## 6. Operating notes

1. **`EVENTS_ENABLED` is off by default.** I started the five services with `EVENTS_ENABLED=true` on the command line; a later plain `docker compose … up` recreates them with events OFF again. To keep it on, add `EVENTS_ENABLED=true` to your `.env` (I never edit `.env`).
2. Start order: `kafka` → `kafka-init` (creates 18 topics + dead-letter topics; ≈ 3 min because each call starts a JVM) → relay and consumers.
3. Inspect: `docker exec apnaghar-kafka-1 /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:9092 --topic appointment-events --from-beginning --max-messages 5`; MongoDB collections `outbox_events`, `analytics_event_log`, `notification_deliveries`, `processed_events`, `dead_letter_events`.
4. Rollback: unset `EVENTS_ENABLED` and recreate the five services; stop relay/consumers/Kafka (`--profile ms`); nothing else depends on them.

## 7. Files

**Created:** the files listed in section 2 (relay, consumers, events/event_rules, tests), this document.
**Modified:** `services/common/apnaghar_common/middleware.py` (class appended), five service `settings.py` files, `docker/kafka/create-topics.sh`, `compose.microservices.yaml`.
**Untouched:** all application source (views, models), `compose.yaml`, business data.
