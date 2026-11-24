"""Event envelope + transactional-outbox writer (Phase 13).

A service never talks to Kafka while it serves a request. After the business change succeeded it appends ONE row to the MongoDB collection
`outbox_events` (status "pending"); the separate outbox-relay process publishes the row to Kafka and marks it "sent". If Kafka or the relay is down,
the rows simply wait in MongoDB, so a user request is never slowed or failed by the event backbone.

Row layout (collection `outbox_events`, one document per event; `event_id` is unique):
    event_id, topic, key, event_type, body (the JSON envelope, as a string), status (pending|sending|sent|failed), attempts, created_at (UTC),
    next_attempt_at (UTC), claimed_at, sent_at, last_error
Envelope (what consumers receive as the Kafka message value):
    {"event_id", "event_type", "topic", "key", "occurred_at", "producer", "correlation_id", "schema_version": 1, "payload": {...}}
Payloads carry identifiers and state only - never names, phone numbers, e-mail addresses or secrets (consumers look those up if they really need them).
"""
import json
import logging
import os
import threading
import uuid
from datetime import datetime, timezone

log = logging.getLogger("apnaghar.events")

SCHEMA_VERSION = 1
OUTBOX = "outbox_events"
_lock = threading.Lock()
_client = None
_indexed = False


def enabled():
    return (os.environ.get("EVENTS_ENABLED") or "").strip().lower() in ("1", "true", "yes", "on")


def now_utc():
    return datetime.now(timezone.utc)


def make_event(topic, event_type, payload, key, producer, correlation_id=""):
    """Build the envelope (a plain dict). `key` decides the Kafka partition, so events about one entity stay in order."""
    return {"event_id": uuid.uuid4().hex, "event_type": event_type, "topic": topic, "key": str(key or ""), "occurred_at": now_utc().isoformat(),
            "producer": producer, "correlation_id": str(correlation_id or ""), "schema_version": SCHEMA_VERSION, "payload": payload}


def db():
    """The MongoDB database the services already use (same MONGO_URI / MONGO_DB as the Django settings). Short timeouts: a slow database must not hang a request."""
    global _client
    with _lock:
        if _client is None:
            import pymongo
            _client = pymongo.MongoClient(os.environ.get("MONGO_URI") or "mongodb://host.docker.internal:27017/", serverSelectionTimeoutMS=2000,
                                          connectTimeoutMS=2000, socketTimeoutMS=5000, appname="apnaghar-events")
        return _client[os.environ.get("MONGO_DB") or "ApnaGhar"]


def ensure_indexes(database=None):
    """Idempotent. Unique event_id makes a duplicate insert impossible; the compound index serves the relay's claim query."""
    global _indexed
    if _indexed:
        return
    d = database if database is not None else db()
    d[OUTBOX].create_index("event_id", unique=True, name="uniq_event_id")
    d[OUTBOX].create_index([("status", 1), ("next_attempt_at", 1), ("created_at", 1)], name="relay_claim")
    d["processed_events"].create_index([("event_id", 1), ("consumer", 1)], unique=True, name="uniq_event_consumer")
    _indexed = True


def write_outbox(event, database=None):
    """Append the event to the outbox. Returns True when stored. NEVER raises: an event problem must not break the request that caused it."""
    try:
        d = database if database is not None else db()
        ensure_indexes(d)
        d[OUTBOX].insert_one({
            "event_id": event["event_id"], "topic": event["topic"], "key": event["key"], "event_type": event["event_type"],
            "body": json.dumps(event, separators=(",", ":"), default=str), "status": "pending", "attempts": 0,
            "created_at": now_utc(), "next_attempt_at": now_utc(), "claimed_at": None, "sent_at": None, "last_error": ""})
        return True
    except Exception as exc:   # noqa: BLE001 - see docstring
        log.warning("outbox write failed (%s): event %s %s was NOT stored", type(exc).__name__, event.get("event_type"), event.get("event_id"))
        return False
