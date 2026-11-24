"""Which successful responses become which events (Phase 13). Rules are evaluated by EventEmitterMiddleware AFTER the view answered, from the response
(and, when `needs_request` is set, the small JSON request body). No view code is involved or modified.

A rule: (HTTP method, path, expected status, topic, event type, builder, needs_request).  builder(request_json, response_json) -> (key, payload) or None.
Rule sets are selected per service with settings.EVENT_RULE_SET.
"""

TOPIC_USER = "user-events"
TOPIC_PROPERTY = "property-events"
TOPIC_OFFER = "offer-events"
TOPIC_APPOINTMENT = "appointment-events"
TOPIC_PAYMENT = "payment-events"
TOPIC_SUBSCRIPTION = "subscription-events"


def _pick(src, *names):
    return {n: src.get(n) for n in names if isinstance(src, dict) and src.get(n) not in (None, "")}


def _data(resp):
    d = resp.get("data") if isinstance(resp, dict) else None
    return d if isinstance(d, dict) else {}


def appointment(req, resp):
    d = _data(resp)
    if not d.get("appointment_id"):
        return None
    return d["appointment_id"], _pick(d, "appointment_id", "offer_id", "property_id", "customer_id", "owner_id", "status", "appointment_date", "appointment_time")


def property_created(req, resp):
    d = _data(resp)
    if not d.get("_id"):
        return None
    return d["_id"], {"property_id": d["_id"], **_pick(d, "user_id", "user_type", "admin_approval")}


def offer_created(req, resp):
    d = _data(resp)
    if not d.get("_id"):
        return None
    return d["_id"], {"offer_id": d["_id"], **_pick(d, "property_id", "user_id", "status")}


def plan_purchased(req, resp):
    d = _data(resp)
    if not d.get("_id"):
        return None
    return d.get("user_id") or d["_id"], {"purchase_id": d["_id"], **_pick(d, "user_id", "plan_auto_id", "category_type", "plan_status", "no_of_units")}


def payment_verified(req, resp):
    if not isinstance(resp, dict) or not resp.get("transaction_id"):
        return None
    return resp["transaction_id"], {"payment_id": resp["transaction_id"], "payment_mode": resp.get("payment_mode", "")}


def user_registered(req, resp):
    d = _data(resp)
    uid = d.get("_id") or d.get("id") or d.get("user_id")
    if not uid:
        return None
    return uid, {"user_id": uid, **_pick(d, "user_type", "status")}


def user_deleted(req, resp):
    uid = (req or {}).get("user_id")
    return (uid, {"user_id": uid}) if uid else None


_APPT = [("POST", "/cust_api/create_offer_appointment", 201, "AppointmentCreated"), ("POST", "/cust_api/accept_offer_appointment", 200, "AppointmentAccepted"),
         ("POST", "/cust_api/reject_offer_appointment", 200, "AppointmentRejected"), ("POST", "/cust_api/reschedule_offer_appointment", 200, "AppointmentRescheduled"),
         ("POST", "/cust_api/respond_offer_reschedule", 200, "AppointmentRescheduleResponded"), ("POST", "/cust_api/cancel_offer_appointment", 200, "AppointmentCancelled"),
         ("POST", "/cust_api/complete_offer_appointment", 200, "AppointmentCompleted")]

RULE_SETS = {
    "appointments": [(m, p, s, TOPIC_APPOINTMENT, t, appointment, False) for m, p, s, t in _APPT],
    "property": [("POST", "/cust_api/post_property", 201, TOPIC_PROPERTY, "PropertyCreated", property_created, False)],
    "offers": [("POST", "/cust_api/add_offer", 201, TOPIC_OFFER, "OfferCreated", offer_created, False)],
    "billing": [("POST", "/cust_api/purchase_plan", 201, TOPIC_SUBSCRIPTION, "PlanPurchased", plan_purchased, False),
                ("POST", "/cust_api/verify_payment", 200, TOPIC_PAYMENT, "PaymentVerified", payment_verified, False)],
    "auth-user": [("POST", "/cust_api/register_user", 200, TOPIC_USER, "UserRegistered", user_registered, False),
                  ("POST", "/cust_api/delete_user", 200, TOPIC_USER, "UserDeleted", user_deleted, True)],
}
