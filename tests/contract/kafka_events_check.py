"""End-to-end check of the Phase 13 event pipeline against the REAL stack (services -> outbox -> relay -> Kafka -> consumers).

Needs: Kafka, outbox-relay, analytics-consumer, notification-consumer running and EVENTS_ENABLED=true on appointments, property, offers, billing, auth-user.
Uses TEMPORARY users/property/offer/plan only (prefix 'ctest', city 'Ctestville', no push token, so nothing reaches a device). Razorpay is never contacted
(local HMAC with fake secrets, written only if NO razorpay configuration exists). Every event the test caused is identified by the temporary ids in its
payload and removed from outbox_events / analytics_event_log / notification_deliveries / processed_events afterwards; the Kafka topics keep the (harmless)
messages for their retention period. Real events are never touched.

    docker cp tests/contract/kafka_events_check.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/kafka_events_check.py
"""
import hashlib
import hmac
import json
import os
import sys
import time
import traceback
from datetime import datetime, timedelta

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "docker_settings")
import django  # noqa: E402

django.setup()
import pytz  # noqa: E402
import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord  # noqa: E402
from harness import PNG, model_counts  # noqa: E402
from RealEstateApp_Api import config_manager as CM  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402

import pymongo  # noqa: E402

MONO = "http://backend:8000"
SVC = {"appointments": "http://appointments:8000", "property": "http://property:8000", "offers": "http://offers:8000", "billing": "http://billing:8000", "auth": "http://auth-user:8000"}
HOST = {"Host": "localhost:8000"}
IST = pytz.timezone("Asia/Kolkata")
D1 = (datetime.now(IST) + timedelta(days=2)).strftime("%Y-%m-%d")
D2 = (datetime.now(IST) + timedelta(days=3)).strftime("%Y-%m-%d")
mdb = pymongo.MongoClient(os.environ.get("MONGO_URI") or "mongodb://host.docker.internal:27017/", serverSelectionTimeoutMS=5000)[os.environ.get("MONGO_DB") or "ApnaGhar"]
res = []
temp_ids = set()


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (f"   [{detail}]" if detail else ""))


def post(base, path, body=None, **kw):
    r = requests.post(base + path, json=body, headers=HOST, timeout=120, **kw) if kw.get("files") is None and "data" not in kw else requests.post(base + path, headers=HOST, timeout=120, **kw)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {}


def mine():
    """Outbox rows whose payload references one of this test's temporary ids."""
    out = []
    for row in mdb["outbox_events"].find({"created_at": {"$gte": T0}}):
        body = row["body"]
        if any(t in body for t in temp_ids if t):
            out.append(row)
    return out


def wait_for(pred, timeout=30, step=0.5):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return pred()


T0 = datetime.utcnow().replace(tzinfo=None)
T0 = datetime.now(pytz.utc) - timedelta(seconds=2)
before = model_counts()
DJ = get_user_model()
admin_name = "ctest_kafkaadmin"
wrote_cfg = False
plan_id = None
try:
    # ------------------------------------------------------------------ setup (temporary users; property and offer are created THROUGH the services)
    for mob in ("9999000201", "9999000202", "9999000203", "9999000204"):
        M.User.objects.filter(mobile_number=mob).delete()
    owner = M.User.objects.create(full_name="ctest kafka owner", country_code="+91", mobile_number="9999000201", otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    cust = M.User.objects.create(full_name="ctest kafka customer", country_code="+91", mobile_number="9999000202", otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    doomed = M.User.objects.create(full_name="ctest kafka doomed", country_code="+91", mobile_number="9999000203", otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    reg = M.User.objects.create(full_name="ctest kafka reg", country_code="+91", mobile_number="9999000204", otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    oid, cid, did, rid = (str(u._id) for u in (owner, cust, doomed, reg))
    temp_ids.update([oid, cid, did, rid])
    print(f"temporary users created; Kafka pipeline test started at {T0.isoformat()}\n")

    form = {"user_id": oid, "property_name": "ctest kafka property", "mark_as_featured": "No", "building_type": "Residential", "property_type": "Apartment", "property_category_type": "Buy",
            "address": "1 Test Street", "amenities": "WiFi", "area": "1000", "area_in": "sq.ft", "carpet_area": "800", "carpet_area_unit": "sq.ft", "connect_to_name": "Tester",
            "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "city_name": "Ctestville", "property_price": "5000000"}
    code, data = post(SVC["property"], "/cust_api/post_property", data=form, files={"cover_image": ("ctest_cover.png", PNG, "image/png")})
    pid = (data.get("data") or {}).get("_id"); temp_ids.add(pid)
    check("post_property through the PROPERTY service -> 201", code == 201 and pid, str(code))
    code, data = post(SVC["offers"], "/cust_api/add_offer", {"user_id": oid, "property_id": pid, "offer_name": "ctest kafka offer", "offer_description": "d"})
    fid = (data.get("data") or {}).get("_id"); temp_ids.add(fid)
    check("add_offer through the OFFERS service -> 201", code == 201 and fid, str(code))
    off = M.Offer.objects.get(_id=ObjectId(fid)); off.status = "Approved"; off.save()

    # ------------------------------------------------------------------ appointments: the full state machine through the APPOINTMENTS service
    def booking(t):
        return {"user_id": cid, "offer_id": fid, "property_id": pid, "appointment_date": D1, "appointment_time": t, "customer_name": "ctest private name", "customer_phone": "9999000081",
                "customer_email": "private@example.org", "customer_message": "ctest private note"}
    ap = SVC["appointments"]
    code, d = post(ap, "/cust_api/create_offer_appointment", booking("11:00")); a1 = (d.get("data") or {}).get("appointment_id"); temp_ids.add(a1)
    check("create appointment 1 -> 201", code == 201 and a1, str(code))
    code, d = post(ap, "/cust_api/create_offer_appointment", booking("11:00"))
    check("same slot again -> 409 (no event expected)", code == 409, str(code))
    code, d = post(ap, "/cust_api/accept_offer_appointment", {"user_id": oid, "appointment_id": a1}); check("owner accepts -> 200", code == 200, str(code))
    code, d = post(ap, "/cust_api/reschedule_offer_appointment", {"user_id": oid, "appointment_id": a1, "new_date": D2, "new_time": "15:00"}); check("owner proposes a new time -> 200", code == 200, str(code))
    code, d = post(ap, "/cust_api/respond_offer_reschedule", {"user_id": cid, "appointment_id": a1, "decision": "accept"}); check("customer accepts the proposal -> 200", code == 200, str(code))
    code, d = post(ap, "/cust_api/complete_offer_appointment", {"user_id": oid, "appointment_id": a1}); check("complete before it is due -> 409 (no event expected)", code == 409, str(code))
    code, d = post(ap, "/cust_api/create_offer_appointment", booking("12:00")); a2 = (d.get("data") or {}).get("appointment_id"); temp_ids.add(a2)
    code2, _ = post(ap, "/cust_api/cancel_offer_appointment", {"user_id": cid, "appointment_id": a2, "reason": "ctest change of plans"})
    check("appointment 2 created and cancelled by the customer", code == 201 and code2 == 200, f"{code} {code2}")
    code, d = post(ap, "/cust_api/create_offer_appointment", booking("13:00")); a3 = (d.get("data") or {}).get("appointment_id"); temp_ids.add(a3)
    code2, _ = post(ap, "/cust_api/reject_offer_appointment", {"user_id": oid, "appointment_id": a3, "reason": "ctest not available"})
    check("appointment 3 created and rejected by the owner", code == 201 and code2 == 200, f"{code} {code2}")

    # the MONOLITH path: same business action, but no event (documented migration-mode behaviour)
    n_before = len(mine())
    code, d = post(MONO, "/cust_api/create_offer_appointment", booking("14:00")); a4 = (d.get("data") or {}).get("appointment_id"); temp_ids.add(a4)
    post(MONO, "/cust_api/cancel_offer_appointment", {"user_id": cid, "appointment_id": a4, "reason": "ctest"})
    time.sleep(1)
    check("the same actions through the MONOLITH emit no event (documented)", code == 201 and len(mine()) == n_before, f"{n_before} -> {len(mine())}")

    # ------------------------------------------------------------------ user events
    code, d = post(SVC["auth"], "/cust_api/delete_user", {"user_id": did}); check("delete_user through the AUTH-USER service -> 200", code == 200, str(code))
    code, d = post(SVC["auth"], "/cust_api/register_user", {"mobile_number": "9999000204", "country_code": "+91", "full_name": "ctest kafka reg", "user_type": "Owner"})
    print(f"      (register_user answered {code}; data keys: {sorted((d.get('data') or {}).keys())[:6]})")
    reg_ok = code == 200

    # ------------------------------------------------------------------ billing events (Razorpay is never contacted)
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, "ctest_kafkaadmin@example.org", "pw-contract-test-only"); a.is_staff = True; a.save()
    tok = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": "pw-contract-test-only"}, timeout=60).json()["token"]
    r = requests.post(MONO + "/api/add_plan", data={"plan_name": "ctest kafka plan", "category_type": "Post Properties", "features": "f", "plan_price": "1000", "validity": "1", "validity_unit": "Month",
                                                     "offer_percentage": "10", "description": "d", "no_of_units": "5", "status": "Active"},
                      files={"plan_image": ("ctest_plan.png", PNG, "image/png")}, headers={**HOST, "Authorization": "Token " + tok}, timeout=60)
    plan_id = (r.json().get("data") or {}).get("_id"); temp_ids.add(plan_id)
    code, d = post(SVC["billing"], "/cust_api/purchase_plan", {"user_id": cid, "plan_auto_id": plan_id, "plan_name": "ctest kafka plan", "user_name": "ctest kafka customer", "payment_mode": "Test",
                                                                "transaction_id": "ctest_txn_kafka", "transaction_status": "Success", "no_of_units": "5"})
    purchase_id = (d.get("data") or {}).get("_id"); temp_ids.add(purchase_id)
    check("purchase_plan through the BILLING service -> 201", code == 201 and purchase_id, str(code))
    pay_ok = None
    if not CM.ApiConfiguration.objects.filter(config_key__startswith="razorpay:").exists():
        CM._write_row("razorpay:test", "razorpay", {"key_id": "rzp_test_ctestFAKEkafka"}, {"key_secret": "ctest-fake-secret-kafka", "webhook_secret": "ctest-fake-webhook"}, "ctest", validated=True)
        CM._write_row("razorpay:state", "razorpay", {"active_environment": "test", "enabled": True, "currency": "INR"}, {}, "ctest")
        wrote_cfg = True; time.sleep(1.2)
        sig = hmac.new(b"ctest-fake-secret-kafka", b"order_ctestKAFKA|pay_ctestKAFKA", hashlib.sha256).hexdigest()
        temp_ids.add("pay_ctestKAFKA")
        code, d = post(SVC["billing"], "/cust_api/verify_payment", {"razorpay_order_id": "order_ctestKAFKA", "razorpay_payment_id": "pay_ctestKAFKA", "razorpay_signature": sig})
        code2, _ = post(SVC["billing"], "/cust_api/verify_payment", {"razorpay_order_id": "order_ctestKAFKA", "razorpay_payment_id": "pay_ctestKAFKA", "razorpay_signature": "0" * 64})
        check("verify_payment: good signature 200, forged 400 (local HMAC, Razorpay never contacted)", code == 200 and code2 == 400, f"{code} {code2}")
        pay_ok = True
    else:
        print("SKIPPED verify_payment event: a razorpay configuration exists (not touched)")

    # ------------------------------------------------------------------ the pipeline: outbox -> relay -> Kafka -> consumers
    print("\n== pipeline")
    expected = {"AppointmentCreated": 3, "AppointmentAccepted": 1, "AppointmentRescheduled": 1, "AppointmentRescheduleResponded": 1, "AppointmentCancelled": 1, "AppointmentRejected": 1,
                "PropertyCreated": 1, "OfferCreated": 1, "UserDeleted": 1, "PlanPurchased": 1}
    if pay_ok:
        expected["PaymentVerified"] = 1
    if reg_ok:
        expected["UserRegistered"] = 1
    total = sum(expected.values())

    def counts():
        c = {}
        for r in mine():
            c[r["event_type"]] = c.get(r["event_type"], 0) + 1
        return c
    got = wait_for(lambda: counts() if sum(counts().values()) >= total else None, 20) or counts()
    check("outbox holds exactly the expected events (refused/duplicate requests and monolith calls produced none)", got == expected, f"got {got}")
    rows = mine()
    sent = wait_for(lambda: all(r["status"] == "sent" for r in mine()), 40)
    rows = mine()
    check("relay published every event to Kafka (status sent)", sent and all(r["status"] == "sent" and r["attempts"] == 0 for r in rows), f"{[r['status'] for r in rows]}")
    ids = [r["event_id"] for r in rows]
    logged = wait_for(lambda: mdb["analytics_event_log"].count_documents({"_id": {"$in": ids}}) == len(ids), 40)
    check("analytics consumer logged every event exactly once", logged and mdb["analytics_event_log"].count_documents({"_id": {"$in": ids}}) == len(ids), f"{mdb['analytics_event_log'].count_documents({'_id': {'$in': ids}})}/{len(ids)}")
    appt_ids = [r["event_id"] for r in rows if r["topic"] == "appointment-events"]
    deliveries = wait_for(lambda: mdb["notification_deliveries"].count_documents({"event_id": {"$in": appt_ids}}) == len(appt_ids), 40)
    check("notification consumer recorded one delivery intent per appointment event (nothing sent to a device)", deliveries, f"{mdb['notification_deliveries'].count_documents({'event_id': {'$in': appt_ids}})}/{len(appt_ids)}")
    check("every delivery is 'pending' (no push was made)", mdb["notification_deliveries"].count_documents({"event_id": {"$in": appt_ids}, "status": {"$ne": "pending"}}) == 0)
    created = [r for r in rows if r["event_type"] == "AppointmentCreated"][0]
    dl = mdb["notification_deliveries"].find_one({"event_id": created["event_id"]})
    check("AppointmentCreated is addressed to the OWNER", dl and dl["recipient_role"] == "owner" and dl["recipient_user_id"] == oid)
    acc = [r for r in rows if r["event_type"] == "AppointmentAccepted"][0]
    dl = mdb["notification_deliveries"].find_one({"event_id": acc["event_id"]})
    check("AppointmentAccepted is addressed to the CUSTOMER", dl and dl["recipient_role"] == "customer" and dl["recipient_user_id"] == cid)
    proc = mdb["processed_events"].count_documents({"event_id": {"$in": ids}})
    check("idempotency markers written (analytics 1 per event + notification 1 per appointment event)", proc == len(ids) + len(appt_ids), f"{proc} == {len(ids)}+{len(appt_ids)}")
    blob = " ".join(r["body"] for r in rows)
    check("no personal data travels in any event (names, phone, e-mail, message)", not any(x in blob for x in ("ctest private", "9999000081", "private@example.org", "9999000011", "ctest kafka")))
    lat = []
    for r in rows:
        ev = mdb["analytics_event_log"].find_one({"_id": r["event_id"]})
        if ev and r.get("sent_at") and r.get("created_at"):
            lat.append((r["sent_at"] - r["created_at"]).total_seconds())
    print(f"      outbox -> Kafka latency: min {min(lat):.2f}s  max {max(lat):.2f}s  (events {len(lat)})" if lat else "")
    env = json.loads(created["body"])
    check("envelope has id, type, topic, key, time, producer, correlation id, schema version, payload", all(k in env for k in ("event_id", "event_type", "topic", "key", "occurred_at", "producer", "correlation_id", "schema_version", "payload")) and env["correlation_id"], env["producer"])
except Exception:   # noqa: BLE001
    traceback.print_exc()
    res.append(False)
finally:
    rows = mine()
    eids = [r["event_id"] for r in rows]
    mdb["analytics_event_log"].delete_many({"_id": {"$in": eids}})
    mdb["notification_deliveries"].delete_many({"event_id": {"$in": eids}})
    mdb["processed_events"].delete_many({"event_id": {"$in": eids}})
    mdb["outbox_events"].delete_many({"event_id": {"$in": eids}})
    from harness import cleanup_new_rows, snapshot_ids   # noqa: E402,F401
    tracked = [M.OfferAppointment, M.AppointmentNotification, M.Offer, M.Property, M.PropertyImage, M.Activity, M.Counts, M.Notifications, M.PlanPurchase, M.SubscriptionPlan, M.ViewProperty]
    removed = {}
    for m in tracked:
        for r in m.objects.all():
            vals = " ".join(str(v) for v in r.__dict__.values())
            if any(t in vals for t in temp_ids if t) or "ctest kafka" in vals:
                r.delete(); removed[m.__name__] = removed.get(m.__name__, 0) + 1
    for u in M.User.objects.filter(full_name__startswith="ctest kafka"):
        u.delete()
    adm = DJ.objects.filter(username=admin_name).first()
    if adm:
        LoginRecord.objects.filter(user=adm).delete(); adm.delete()
    if wrote_cfg:
        CM.ApiConfiguration.objects.filter(config_key__in=["razorpay:test", "razorpay:state"], updated_by="ctest").delete(); CM.invalidate()
    for dp, _dn, fn in os.walk(str(settings.MEDIA_ROOT)):
        for name in fn:
            if name.startswith("ctest_"):
                os.remove(os.path.join(dp, name))
    after = model_counts()
    diff = {k: (before[k], after.get(k)) for k in before if before[k] != after.get(k)}
    leftover = mdb["outbox_events"].count_documents({"body": {"$regex": "ctest"}})
    print(f"\nremoved test events: {len(eids)} | removed temporary rows: {removed}")
    print(f"row counts identical before/after for all {len(before)} models: {'YES' if not diff else 'NO ' + str(diff)}; ctest events left in the outbox: {leftover}")
    res.append(not diff)
    print("\n%d/%d checks passed" % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
