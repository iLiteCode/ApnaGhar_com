"""Reusable Kafka consumer (Phase 13): consumer group, manual commits, idempotency, bounded retries, dead-letter topic.

Delivery semantics: AT LEAST ONCE. The offset is committed only after the event was handled (or dead-lettered). Handlers must be idempotent; the base
class also skips an event already recorded in `processed_events` for this consumer (unique index on event_id + consumer).
Failure handling per event: handler error -> up to MAX_RETRIES retries with back-off -> publish to `<topic>.dlq` (+ a row in `dead_letter_events`) -> commit.
A message that is not valid JSON/envelope goes straight to the dead-letter topic. If the dead-letter publish itself fails (Kafka trouble) the offset is NOT
committed, so the event is delivered again later: nothing is dropped silently.
Environment: MONGO_URI, MONGO_DB, KAFKA_BOOTSTRAP_SERVERS, CONSUMER_MAX_RETRIES, CONSUMER_RETRY_SECONDS, HEALTH_FILE, LOG_LEVEL.
"""
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone

import pymongo

HEALTH_FILE = os.environ.get("HEALTH_FILE", "/tmp/relay.alive")
MAX_RETRIES = int(os.environ.get("CONSUMER_MAX_RETRIES", "3"))
RETRY_SECONDS = float(os.environ.get("CONSUMER_RETRY_SECONDS", "0.5"))
log = logging.getLogger("consumer")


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


class Consumer:
    """Subclass and implement handle(event, db). `name` is the consumer-group id and the idempotency namespace."""
    name = "consumer"
    topics = []

    def __init__(self):
        self.stop = False
        self.bootstrap = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092").split(",")
        self.db = pymongo.MongoClient(os.environ.get("MONGO_URI") or "mongodb://host.docker.internal:27017/", serverSelectionTimeoutMS=5000,
                                      appname=self.name)[os.environ.get("MONGO_DB") or "ApnaGhar"]
        self.db["processed_events"].create_index([("event_id", 1), ("consumer", 1)], unique=True, name="uniq_event_consumer")
        self.dlq_producer = None

    # ---- to implement
    def handle(self, event, db):
        raise NotImplementedError

    # ---- plumbing
    def _dlq(self, msg, reason, event=None):
        from kafka import KafkaProducer
        if self.dlq_producer is None:
            self.dlq_producer = KafkaProducer(bootstrap_servers=self.bootstrap, acks="all", retries=0, max_block_ms=5000, request_timeout_ms=10000, client_id=self.name + "-dlq")
        body = json.dumps({"consumer": self.name, "reason": reason[:300], "failed_at": utc().isoformat(), "topic": msg.topic, "partition": msg.partition, "offset": msg.offset,
                           "original": msg.value.decode("utf-8", "replace")}).encode()
        self.dlq_producer.send(msg.topic + ".dlq", key=msg.key, value=body).get(timeout=10)
        self.db["dead_letter_events"].insert_one({"consumer": self.name, "topic": msg.topic, "partition": msg.partition, "offset": msg.offset, "reason": reason[:300],
                                                  "event_id": (event or {}).get("event_id"), "failed_at": utc()})
        log.error("dead-lettered %s offset %s: %s", msg.topic, msg.offset, reason[:120])

    def _process(self, msg):
        """Returns when the message is fully dealt with (handled, skipped as duplicate, or dead-lettered). Raises only if it could NOT be dealt with."""
        try:
            event = json.loads(msg.value.decode("utf-8"))
            if not isinstance(event, dict) or not event.get("event_id") or not event.get("event_type"):
                raise ValueError("not an event envelope")
        except Exception as exc:   # noqa: BLE001
            self._dlq(msg, f"malformed message: {type(exc).__name__}")
            return
        if self.db["processed_events"].find_one({"event_id": event["event_id"], "consumer": self.name}):
            log.info("duplicate %s %s skipped", event["event_type"], event["event_id"])
            return
        last = None
        for attempt in range(1, MAX_RETRIES + 2):
            try:
                self.handle(event, self.db)
                last = None
                break
            except Exception as exc:   # noqa: BLE001
                last = exc
                log.warning("handler failed for %s (attempt %d): %s", event["event_id"], attempt, type(exc).__name__)
                time.sleep(RETRY_SECONDS * attempt)
        if last is not None:
            self._dlq(msg, f"{type(last).__name__}: {last}", event)
            return
        try:
            self.db["processed_events"].insert_one({"event_id": event["event_id"], "consumer": self.name, "event_type": event["event_type"], "processed_at": utc()})
        except pymongo.errors.DuplicateKeyError:
            pass

    def run(self):
        from kafka import KafkaConsumer
        logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
        signal.signal(signal.SIGTERM, lambda *_: setattr(self, "stop", True))
        signal.signal(signal.SIGINT, lambda *_: setattr(self, "stop", True))
        start_heartbeat_thread()
        log.info("%s starting: topics=%s", self.name, self.topics)
        consumer = None
        while not self.stop:
            heartbeat()
            try:
                if consumer is None:
                    consumer = KafkaConsumer(*self.topics, bootstrap_servers=self.bootstrap, group_id=self.name, enable_auto_commit=False, auto_offset_reset="earliest",
                                             client_id=self.name, session_timeout_ms=15000, heartbeat_interval_ms=5000, request_timeout_ms=20000,
                                             api_version_auto_timeout_ms=5000, consumer_timeout_ms=1000)
                    log.info("connected to Kafka")
                batches = consumer.poll(timeout_ms=1000, max_records=20)
                for _tp, messages in batches.items():
                    for msg in messages:
                        self._process(msg)
                        consumer.commit()
                    heartbeat()
            except Exception as exc:   # noqa: BLE001 - Kafka/Mongo trouble: reconnect and try again; uncommitted messages are redelivered
                log.warning("consumer loop problem: %s: %s", type(exc).__name__, str(exc)[:200])
                if consumer is not None:
                    try:
                        consumer.close(autocommit=False)
                    except Exception:   # noqa: BLE001
                        pass
                    consumer = None
                for _ in range(5):
                    heartbeat()
                    time.sleep(1)
        if consumer is not None:
            consumer.close()
        log.info("%s stopped", self.name)
