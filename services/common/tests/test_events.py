"""Unit tests for the Phase 13 event plumbing (no MongoDB, no Kafka needed):
    docker exec -e PYTHONPATH=/tmp/common apnaghar-backend-1 python -m unittest discover -s /tmp/common/tests"""
import json
import os
import unittest

from django.conf import settings

if not settings.configured:
    settings.configure(DEBUG=True, ALLOWED_HOSTS=["*"], EVENT_RULE_SET="appointments", SECRET_KEY="x", USE_TZ=True)

from django.http import HttpResponse, JsonResponse  # noqa: E402
from django.test import RequestFactory, override_settings  # noqa: E402

from apnaghar_common import event_rules, events  # noqa: E402
from apnaghar_common.middleware import EventEmitterMiddleware  # noqa: E402

APPT = {"data": {"appointment_id": "APT-20300101-AAAAAA", "offer_id": "o1", "property_id": "p1", "customer_id": "c1", "owner_id": "w1", "status": "PENDING",
                 "appointment_date": "2030-01-01", "appointment_time": "11:00", "customer_name": "Secret Name", "customer_phone": "9999999999", "customer_email": "a@b.c",
                 "customer_message": "private note", "owner_phone": "8888888888"}}


class FakeColl:
    def __init__(self, fail=False):
        self.rows, self.fail, self.indexes = [], fail, []

    def insert_one(self, row):
        if self.fail:
            raise RuntimeError("mongo down")
        self.rows.append(row)

    def create_index(self, *a, **k):
        self.indexes.append((a, k))


class FakeDb(dict):
    def __missing__(self, key):
        self[key] = FakeColl(self.fail)
        return self[key]

    def __init__(self, fail=False):
        super().__init__()
        self.fail = fail


class EnvelopeTests(unittest.TestCase):
    def test_envelope_fields(self):
        e = events.make_event("appointment-events", "AppointmentCreated", {"a": 1}, "K1", "appointments", "rid")
        self.assertEqual({"event_id", "event_type", "topic", "key", "occurred_at", "producer", "correlation_id", "schema_version", "payload"}, set(e))
        self.assertEqual(1, e["schema_version"])
        self.assertEqual("K1", e["key"])
        self.assertNotEqual(e["event_id"], events.make_event("t", "T", {}, "k", "p")["event_id"])

    def test_outbox_row_layout_and_json_body(self):
        d = FakeDb()
        e = events.make_event("t", "T", {"x": "y"}, "k", "p")
        self.assertTrue(events.write_outbox(e, d))
        row = d["outbox_events"].rows[0]
        self.assertEqual(("pending", 0, e["event_id"]), (row["status"], row["attempts"], row["event_id"]))
        self.assertEqual(e, json.loads(row["body"]))

    def test_outbox_failure_never_raises(self):
        events._indexed = True
        self.assertFalse(events.write_outbox(events.make_event("t", "T", {}, "k", "p"), FakeDb(fail=True)))


class RuleTests(unittest.TestCase):
    def test_appointment_payload_has_ids_only(self):
        key, payload = event_rules.appointment(None, APPT)
        self.assertEqual("APT-20300101-AAAAAA", key)
        blob = json.dumps(payload)
        for secret in ("Secret Name", "9999999999", "a@b.c", "private note", "8888888888"):
            self.assertNotIn(secret, blob)
        self.assertEqual({"appointment_id", "offer_id", "property_id", "customer_id", "owner_id", "status", "appointment_date", "appointment_time"}, set(payload))

    def test_missing_ids_give_no_event(self):
        for fn in (event_rules.appointment, event_rules.property_created, event_rules.offer_created, event_rules.plan_purchased, event_rules.user_registered):
            self.assertIsNone(fn(None, {"data": {}}))
            self.assertIsNone(fn(None, {}))
        self.assertIsNone(event_rules.payment_verified(None, {"status": 1}))
        self.assertIsNone(event_rules.user_deleted({}, {}))

    def test_others(self):
        self.assertEqual("P1", event_rules.property_created(None, {"data": {"_id": "P1", "user_id": "U1", "address": "must not travel"}})[0])
        self.assertNotIn("address", event_rules.property_created(None, {"data": {"_id": "P1", "address": "x"}})[1])
        self.assertEqual(("pay_1", {"payment_id": "pay_1", "payment_mode": "Razorpay"}), event_rules.payment_verified(None, {"transaction_id": "pay_1", "payment_mode": "Razorpay"}))
        self.assertEqual(("U9", {"user_id": "U9"}), event_rules.user_deleted({"user_id": "U9"}, {}))

    def test_every_rule_set_is_well_formed(self):
        for name, rules in event_rules.RULE_SETS.items():
            for m, p, status, topic, etype, builder, needs in rules:
                self.assertIn(m, ("POST", "GET"))
                self.assertTrue(p.startswith("/"))
                self.assertTrue(topic.endswith("-events"), (name, topic))
                self.assertTrue(callable(builder))


class MiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.ov = override_settings(EVENT_RULE_SET="appointments")
        self.ov.enable()
        self.captured = []
        self._orig = events.write_outbox
        events.write_outbox = lambda e, d=None: self.captured.append(e) or True
        os.environ["EVENTS_ENABLED"] = "true"
        self.rf = RequestFactory()

    def tearDown(self):
        self.ov.disable()
        events.write_outbox = self._orig
        os.environ.pop("EVENTS_ENABLED", None)

    def run_mw(self, response, path="/cust_api/create_offer_appointment", method="post", **kw):
        mw = EventEmitterMiddleware(lambda request: response)
        req = getattr(self.rf, method)(path, **kw)
        req.request_id = "rid-1"
        return mw(req)

    def test_emits_on_matching_status(self):
        r = JsonResponse(APPT, status=201)
        self.assertIs(r, self.run_mw(r))
        self.assertEqual(1, len(self.captured))
        e = self.captured[0]
        self.assertEqual(("appointment-events", "AppointmentCreated", "rid-1"), (e["topic"], e["event_type"], e["correlation_id"]))

    def test_no_event_for_other_status_path_method_or_flag(self):
        self.run_mw(JsonResponse({"message": "no"}, status=409))
        self.run_mw(JsonResponse(APPT, status=200))                       # create expects 201
        self.run_mw(JsonResponse(APPT, status=201), path="/cust_api/other")
        self.run_mw(JsonResponse(APPT, status=201), method="get")
        os.environ["EVENTS_ENABLED"] = "false"
        self.run_mw(JsonResponse(APPT, status=201))
        self.assertEqual([], self.captured)

    def test_response_is_never_changed_or_broken(self):
        body = b"<html>not json</html>"
        r = HttpResponse(body, status=201)
        self.assertEqual(body, self.run_mw(r).content)                    # non-JSON body: skipped quietly
        events.write_outbox = lambda e, d=None: (_ for _ in ()).throw(RuntimeError("boom"))
        r2 = JsonResponse(APPT, status=201)
        self.assertIs(r2, self.run_mw(r2))                                # a failing outbox write cannot break the response
        self.assertEqual(201, r2.status_code)


if __name__ == "__main__":
    unittest.main()
