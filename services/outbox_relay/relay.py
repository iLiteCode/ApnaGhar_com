"""Outbox relay (Phase 13): publishes rows of MongoDB `outbox_events` to Kafka, in creation order, at least once.

* Claim = compare-and-set (`find_one_and_update` pending -> sending), so several relay replicas can run without publishing a row twice at the same time.
* Success: status "sent". Failure (Kafka down, timeout): status back to "pending" with attempts+1 and an exponential back-off (max 60 s); nothing is lost,
  the rows just wait. A row stuck in "sending" (relay crashed mid-publish) is released after STALE_CLAIM_SECONDS.
* The relay survives Kafka being down or not yet started: it keeps retrying to connect and keeps its health file fresh (Kafka outage is not a relay fault).
* Sent rows are purged after RETAIN_SENT_DAYS days.
Environment: MONGO_URI, MONGO_DB, KAFKA_BOOTSTRAP_SERVERS, RELAY_BATCH_SIZE, RELAY_POLL_SECONDS, STALE_CLAIM_SECONDS, RETAIN_SENT_DAYS, LOG_LEVEL.
"""
import logging
import os
import signal
import socket
import sys
import time
from datetime import datetime, timedelta, timezone

import pymongo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

log = logging.getLogger("outbox-relay")
OUTBOX = "outbox_events"
HEALTH_FILE = os.environ.get("HEALTH_FILE", "/tmp/relay.alive")
BATCH = int(os.environ.get("RELAY_BATCH_SIZE", "100"))
POLL = float(os.environ.get("RELAY_POLL_SECONDS", "1"))
STALE = int(os.environ.get("STALE_CLAIM_SECONDS", "60"))
RETAIN_DAYS = int(os.environ.get("RETAIN_SENT_DAYS", "7"))
MAX_ATTEMPTS = int(os.environ.get("RELAY_MAX_ATTEMPTS", "1000"))
WHO = f"{socket.gethostname()}:{os.getpid()}"
_stop = False


def utc():
    return datetime.now(timezone.utc)


def heartbeat():
    try:
        with open(HEALTH_FILE, "w") as fh:
            fh.write(str(time.time()))
    except OSError:
        pass


def start_heartbeat_thread(interval=5):
    """The health file proves the PROCESS is alive and scheduling, independent of Kafka: a Kafka outage makes the client calls block for a long time,
    and that must not make Docker report the container unhealthy (it is expected to wait and retry)."""
    import threading

    def beat():
        while True:
            heartbeat()
            time.sleep(interval)
    threading.Thread(target=beat, daemon=True, name="heartbeat").start()


def connect_mongo():
    client = pymongo.MongoClient(os.environ.get("MONGO_URI") or "mongodb://host.docker.internal:27017/", serverSelectionTimeoutMS=5000, appname="outbox-relay")
    return client[os.environ.get("MONGO_DB") or "ApnaGhar"]


def make_producer():
    from kafka import KafkaProducer
    return KafkaProducer(bootstrap_servers=os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092").split(","), acks="all", retries=0, linger_ms=5,
                         max_block_ms=5000, request_timeout_ms=10000, api_version_auto_timeout_ms=5000, client_id="outbox-relay")


def release_stale(coll):
    cutoff = utc() - timedelta(seconds=STALE)
    n = coll.update_many({"status": "sending", "claimed_at": {"$lt": cutoff}}, {"$set": {"status": "pending", "last_error": "claim expired (relay stopped mid-publish)"}}).modified_count
    if n:
        log.warning("released %d stale claim(s)", n)


def claim_one(coll):
    return coll.find_one_and_update({"status": "pending", "next_attempt_at": {"$lte": utc()}},
                                    {"$set": {"status": "sending", "claimed_at": utc(), "claimed_by": WHO}},
                                    sort=[("created_at", pymongo.ASCENDING)], return_document=pymongo.ReturnDocument.AFTER)


def publish_batch(coll, producer):
    sent = 0
    for _ in range(BATCH):
        row = claim_one(coll)
        if row is None:
            break
        try:
            fut = producer.send(row["topic"], key=str(row.get("key", "")).encode(), value=row["body"].encode(),
                                headers=[("event_id", row["event_id"].encode()), ("event_type", row["event_type"].encode())])
            fut.get(timeout=10)
        except Exception as exc:   # noqa: BLE001 - any publish problem: put the row back, back off, keep order by stopping the batch
            attempts = int(row.get("attempts", 0)) + 1
            state = "failed" if attempts >= MAX_ATTEMPTS else "pending"
            coll.update_one({"_id": row["_id"]}, {"$set": {"status": state, "attempts": attempts, "last_error": f"{type(exc).__name__}: {exc}"[:300],
                                                           "next_attempt_at": utc() + timedelta(seconds=min(2 ** min(attempts, 6), 60))}})
            log.warning("publish failed for %s (%s), attempt %d; will retry", row["event_id"], type(exc).__name__, attempts)
            raise
        coll.update_one({"_id": row["_id"]}, {"$set": {"status": "sent", "sent_at": utc()}})
        sent += 1
    if sent:
        producer.flush(timeout=10)
        log.info("published %d event(s)", sent)
    return sent


def main():
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
    signal.signal(signal.SIGTERM, lambda *_: globals().__setitem__("_stop", True))
    signal.signal(signal.SIGINT, lambda *_: globals().__setitem__("_stop", True))
    start_heartbeat_thread()
    db = connect_mongo()
    coll = db[OUTBOX]
    coll.create_index("event_id", unique=True, name="uniq_event_id")
    coll.create_index([("status", 1), ("next_attempt_at", 1), ("created_at", 1)], name="relay_claim")
    producer, last_purge = None, 0
    log.info("relay started (batch=%d, poll=%.1fs, kafka=%s)", BATCH, POLL, os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"))
    while not _stop:
        heartbeat()
        try:
            if producer is None:
                producer = make_producer()
                log.info("connected to Kafka")
            release_stale(coll)
            published = publish_batch(coll, producer)
            if time.time() - last_purge > 3600:
                coll.delete_many({"status": "sent", "sent_at": {"$lt": utc() - timedelta(days=RETAIN_DAYS)}})
                last_purge = time.time()
            if not published:
                time.sleep(POLL)
        except Exception as exc:   # noqa: BLE001 - Kafka/Mongo trouble: wait and retry, never exit
            log.warning("relay cycle failed: %s: %s", type(exc).__name__, str(exc)[:200])
            if producer is not None:
                try:
                    producer.close(timeout=2)
                except Exception:   # noqa: BLE001
                    pass
                producer = None
            for _ in range(5):
                heartbeat()
                time.sleep(1)
    if producer is not None:
        producer.close(timeout=5)
    log.info("relay stopped")


if __name__ == "__main__":
    main()
