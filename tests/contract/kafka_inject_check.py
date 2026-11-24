"""Idempotency + dead-letter check, run INSIDE the event-runtime container (it has Kafka and MongoDB access):
    docker cp tests/contract/kafka_inject_check.py apnaghar-outbox-relay-1:/tmp/ && docker exec apnaghar-outbox-relay-1 python /tmp/kafka_inject_check.py
Publishes to appointment-events (1) the SAME valid event twice (a redelivery), (2) a poison event whose handlers always fail, (3) a message that is not JSON.
Expected: the duplicate is applied once; the poison event and the malformed message each end up on appointment-events.dlq and in dead_letter_events for both
consumers; the consumers keep running and a later valid event is still processed (nothing is stuck behind the poison message).
Everything it created in MongoDB is removed afterwards (its ids all start with 'ctest-inject')."""
import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone

import pymongo
from kafka import KafkaConsumer, KafkaProducer

db = pymongo.MongoClient(os.environ.get("MONGO_URI") or "mongodb://host.docker.internal:27017/", serverSelectionTimeoutMS=5000)[os.environ.get("MONGO_DB") or "ApnaGhar"]
bs = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092").split(",")
res = []
TOPIC = "appointment-events"
RUN = uuid.uuid4().hex[:8]


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (f"   [{detail}]" if detail else ""))


def env(eid, etype="AppointmentCreated", payload=None):
    return {"event_id": eid, "event_type": etype, "topic": TOPIC, "key": "ctest-inject", "occurred_at": datetime.now(timezone.utc).isoformat(), "producer": "test", "correlation_id": "inject",
            "schema_version": 1, "payload": payload if payload is not None else {"appointment_id": "APT-CTEST-INJECT", "owner_id": "ctest-inject-owner", "customer_id": "ctest-inject-customer"}}


def wait(pred, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(1)
    return pred()


dup, poison, good = f"ctest-inject-dup-{RUN}", f"ctest-inject-poison-{RUN}", f"ctest-inject-good-{RUN}"
t0 = datetime.now(timezone.utc)
p = KafkaProducer(bootstrap_servers=bs, acks="all", client_id="inject-test")
try:
    for _ in range(2):                                                    # the same event delivered twice
        p.send(TOPIC, key=b"ctest-inject", value=json.dumps(env(dup)).encode()).get(timeout=15)
    p.send(TOPIC, key=b"ctest-inject", value=json.dumps(env(poison, payload={"_poison": True, "appointment_id": "APT-CTEST-INJECT"})).encode()).get(timeout=15)
    p.send(TOPIC, key=b"ctest-inject", value=b"this is definitely not json {{{").get(timeout=15)
    p.send(TOPIC, key=b"ctest-inject", value=json.dumps(env(good, "AppointmentAccepted")).encode()).get(timeout=15)   # sent AFTER the bad ones
    p.flush()
    print("published: 1 valid event twice, 1 poison event, 1 malformed message, 1 valid event after them\n")

    ok = wait(lambda: db["analytics_event_log"].count_documents({"_id": {"$in": [dup, good]}}) == 2 and db["notification_deliveries"].count_documents({"event_id": {"$in": [dup, good]}}) == 2, 60)
    check("a valid event sent AFTER the poison/malformed messages is still processed (nothing is stuck)", ok)
    check("duplicate delivery applied once by analytics", db["analytics_event_log"].count_documents({"_id": dup}) == 1)
    check("duplicate delivery applied once by notification", db["notification_deliveries"].count_documents({"event_id": dup}) == 1)
    check("exactly one idempotency marker per consumer for the duplicated event", db["processed_events"].count_documents({"event_id": dup}) == 2)
    ok = wait(lambda: db["dead_letter_events"].count_documents({"failed_at": {"$gte": t0}, "$or": [{"event_id": poison}, {"event_id": None}]}) >= 4, 90)
    rows = list(db["dead_letter_events"].find({"failed_at": {"$gte": t0}, "$or": [{"event_id": poison}, {"event_id": None}]}))
    check("poison event dead-lettered by BOTH consumers (after bounded retries)", sum(1 for r in rows if r.get("event_id") == poison) == 2, str([r["consumer"] for r in rows if r.get("event_id") == poison]))
    check("malformed message dead-lettered by BOTH consumers", sum(1 for r in rows if r.get("event_id") is None and "malformed" in r["reason"]) == 2)
    check("poison event left no analytics/notification record", db["analytics_event_log"].count_documents({"_id": poison}) == 0 and db["notification_deliveries"].count_documents({"event_id": poison}) == 0)
    # the dead-letter TOPIC really holds them
    c = KafkaConsumer(TOPIC + ".dlq", bootstrap_servers=bs, group_id=None, auto_offset_reset="earliest", enable_auto_commit=False, consumer_timeout_ms=8000)
    found = {"poison": 0, "malformed": 0}
    for m in c:
        body = m.value.decode("utf-8", "replace")
        if poison in body:
            found["poison"] += 1
        if "this is definitely not json" in body:
            found["malformed"] += 1
    c.close()
    check("both are present on the dead-letter topic appointment-events.dlq (original message preserved)", found["poison"] >= 2 and found["malformed"] >= 2, str(found))
finally:
    ids = [dup, poison, good]
    db["analytics_event_log"].delete_many({"_id": {"$in": ids}})
    db["notification_deliveries"].delete_many({"event_id": {"$in": ids}})
    db["processed_events"].delete_many({"event_id": {"$in": ids}})
    n = db["dead_letter_events"].delete_many({"failed_at": {"$gte": t0}, "$or": [{"event_id": poison}, {"event_id": None, "topic": TOPIC}]}).deleted_count
    print(f"\ncleanup: removed the test's MongoDB rows (dead-letter rows: {n}); the Kafka topics keep the messages until retention expires")
    print("\n%d/%d checks passed" % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
