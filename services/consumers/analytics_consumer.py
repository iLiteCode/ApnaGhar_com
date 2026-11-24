"""analytics consumer (Phase 13): keeps an append-only, idempotent event log for analytics in `analytics_event_log` (one document per event, _id = event_id,
so a redelivered event can never be counted twice). Reads every business topic; changes no business collection."""
import pymongo

from consumer_base import Consumer

TOPICS = ["user-events", "property-events", "offer-events", "appointment-events", "payment-events", "subscription-events"]


class AnalyticsConsumer(Consumer):
    name = "analytics-consumer"
    topics = TOPICS

    def handle(self, event, db):
        if (event.get("payload") or {}).get("_poison"):          # used by the failure test to prove the dead-letter path
            raise RuntimeError("poison event")
        try:
            db["analytics_event_log"].insert_one({"_id": event["event_id"], "event_type": event["event_type"], "topic": event.get("topic"), "key": event.get("key"),
                                                  "occurred_at": event.get("occurred_at"), "producer": event.get("producer"), "correlation_id": event.get("correlation_id"),
                                                  "payload": event.get("payload")})
        except pymongo.errors.DuplicateKeyError:
            pass


if __name__ == "__main__":
    AnalyticsConsumer().run()
