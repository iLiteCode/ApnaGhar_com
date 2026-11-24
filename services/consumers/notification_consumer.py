"""notification consumer (Phase 13): turns appointment events into notification DELIVERY RECORDS (`notification_deliveries`, unique per event + recipient role).

Today the appointment module still writes its own in-app notifications inside the request and the push notifications still go out inline, exactly as before;
this consumer therefore sends NOTHING to a device. It records who should be told what ("pending"), which is the durable hand-off point for moving push
delivery out of the request path later. PUSH_ON_EVENTS stays "false" until that move is explicitly approved and tested; with it on, delivery is not wired yet
and records are marked "push_not_configured" rather than pretending to send."""
import os

import pymongo

from consumer_base import Consumer

MESSAGES = {
    "AppointmentCreated": ("owner", "New appointment request"),
    "AppointmentAccepted": ("customer", "Your appointment was accepted"),
    "AppointmentRejected": ("customer", "Your appointment was declined"),
    "AppointmentRescheduled": ("customer", "A new time was proposed for your appointment"),
    "AppointmentRescheduleResponded": ("owner", "The customer answered your proposed time"),
    "AppointmentCancelled": ("owner", "An appointment was cancelled"),
    "AppointmentCompleted": ("customer", "Your appointment was marked completed"),
}


class NotificationConsumer(Consumer):
    name = "notification-consumer"
    topics = ["appointment-events"]

    def handle(self, event, db):
        payload = event.get("payload") or {}
        if payload.get("_poison"):
            raise RuntimeError("poison event")
        spec = MESSAGES.get(event["event_type"])
        if not spec:
            return
        role, title = spec
        user_id = payload.get("owner_id") if role == "owner" else payload.get("customer_id")
        state = "push_not_configured" if (os.environ.get("PUSH_ON_EVENTS") or "").lower() == "true" else "pending"
        try:
            db["notification_deliveries"].insert_one({"_id": f"{event['event_id']}:{role}", "event_id": event["event_id"], "event_type": event["event_type"], "recipient_role": role,
                                                      "recipient_user_id": user_id, "title": title, "appointment_id": payload.get("appointment_id"), "status": state,
                                                      "created_at": event.get("occurred_at")})
        except pymongo.errors.DuplicateKeyError:
            pass


if __name__ == "__main__":
    NotificationConsumer().run()
