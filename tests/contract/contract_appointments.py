"""Contract test for the appointments service (Phase 9): 17 routes, monolith vs service, lock-step (see harness.py).

Each target gets its own TEMPORARY owner, customer, property and APPROVED offer (prefix 'ctest', city 'Ctestville'; no FCM tokens, so the virtual-tour
push code can never reach a real device). The whole appointment state machine is driven on both targets identically: create, refusals, accept,
reschedule, customer response, cancel, reject, complete, notifications, plus the virtual-tour routes. Real data is only READ and never printed.
Everything created is removed only if it demonstrably references the test's ids; every model's row count must equal its pre-run count.

    docker cp tests/contract/harness.py tests/contract/contract_appointments.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_appointments.py [--shapes /tmp/appointments.shapes.json]
"""
import os
import sys
import traceback
from datetime import datetime, timedelta

sys.path.insert(0, "/app")
from harness import PNG, Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import pytz  # noqa: E402
import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.conf import settings  # noqa: E402

from RealEstateApp_Api import models as M  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://appointments:8000")
FAKE = "000000000000000000000000"
IST = pytz.timezone("Asia/Kolkata")
D1 = (datetime.now(IST) + timedelta(days=2)).strftime("%Y-%m-%d")
D2 = (datetime.now(IST) + timedelta(days=3)).strftime("%Y-%m-%d")
PAST = (datetime.now(IST) - timedelta(days=2)).strftime("%Y-%m-%d")
H = Harness(MONO, SVC, volatile={"at", "accepted_at", "rejected_at", "completed_at", "cancelled_at", "proposed_at", "responded_at", "read_at", "timestamp", "agora_token", "id"},
            regexes=[(r"(ctest_[a-z]+)_[A-Za-z0-9]{7}(\.png)", lambda m: m.group(1) + m.group(2))])
TRACKED = [M.OfferAppointment, M.AppointmentNotification, M.VirtualTour, M.Offer, M.Property, M.PropertyImage, M.Activity, M.Counts, M.Notifications, M.ViewProperty]


def setup_target(label, tag, owner_mobile, cust_mobile):
    for mob in (owner_mobile, cust_mobile):
        M.User.objects.filter(mobile_number=mob).delete()
    o = M.User.objects.create(full_name=f"ctest owner {tag}", country_code="+91", mobile_number=owner_mobile, otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    c = M.User.objects.create(full_name=f"ctest customer {tag}", country_code="+91", mobile_number=cust_mobile, otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    H.setvar(label, "oid_user", str(o._id), "<OWNER>"); H.setvar(label, "cid", str(c._id), "<CUST>")
    H.setvar(label, "oname", f"ctest owner {tag}", "<ONAME>"); H.setvar(label, "cname", f"ctest customer {tag}", "<CNAME>")
    H.setvar(label, "omobile", owner_mobile, "<OMOBILE>"); H.setvar(label, "cmobile", cust_mobile, "<CMOBILE>")
    H.setvar(label, "pname", f"ctest property {tag}", "<PNAME>")
    form = {"user_id": str(o._id), "property_name": f"ctest property {tag}", "mark_as_featured": "No", "building_type": "Residential", "property_type": "Apartment",
            "property_category_type": "Buy", "address": "1 Test Street", "amenities": "WiFi", "area": "1000", "area_in": "sq.ft", "carpet_area": "800", "carpet_area_unit": "sq.ft",
            "connect_to_name": "Tester", "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "city_name": "Ctestville", "property_price": "5000000"}
    r = requests.post(MONO + "/cust_api/post_property", data=form, files={"cover_image": ("ctest_cover.png", PNG, "image/png")}, headers={"Host": "localhost:8000"}, timeout=120)
    pid = (r.json().get("data") or {}).get("_id"); H.setvar(label, "pid", pid, "<PID>")
    requests.post(MONO + "/cust_api/add_offer", json={"user_id": str(o._id), "property_id": pid, "offer_name": "ctest offer", "offer_description": "d"}, headers={"Host": "localhost:8000"}, timeout=60)
    off = M.Offer.objects.filter(user_id=str(o._id)).first()
    off.status = "Approved"; off.save()                         # appointments can only be booked on an APPROVED offer
    H.setvar(label, "fid", str(off._id), "<OFFER>")


def track(time_s, var):
    def cb(label, status, data):
        a = M.OfferAppointment.objects.filter(customer_id=H.var(label, "cid"), appointment_time=time_s).first()
        if a:
            H.setvar(label, var, str(a._id), f"<{var.upper()}>")
            H.setvar(label, var + "_pub", str(a.appointment_id), f"<{var.upper()}PUB>")
    return cb


def booking(time_s, date=None, **over):
    def build(l):
        b = {"user_id": H.var(l, "cid"), "offer_id": H.var(l, "fid"), "property_id": H.var(l, "pid"), "appointment_date": date or D1, "appointment_time": time_s,
             "customer_name": "ctest booker", "customer_phone": "9999000081", "customer_email": "booker@example.org", "customer_message": "ctest message"}
        b.update(over); return b
    return build


def by(role, var, **extra):
    uid = "oid_user" if role == "owner" else "cid"
    # the views look an appointment up by its PUBLIC id (APT-YYYYMMDD-XXXXXX), not by the internal object id
    return lambda l: {"user_id": H.var(l, uid), "appointment_id": H.var(l, var + "_pub"), **extra}


def got_tour(label, status, data):
    t = M.VirtualTour.objects.filter(user_id=H.var(label, "cid")).first()
    if t:
        H.setvar(label, "tid", str(t._id), "<TID>")


before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
try:
    setup_target("mono", "a", "9999000081", "9999000083")
    setup_target("svc", "b", "9999000082", "9999000084")
    ruser = next((str(u._id) for u in M.User.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), FAKE)
    print(f"monolith={MONO}  service={SVC}  (temp owner, customer, property and approved offer created per target; booking date {D1})\n")
    page = {"page": 1, "page_size": 5}
    J = lambda **k: (lambda label: {**k})    # noqa: E731

    print("== read-only parity on REAL data (values never printed)")
    H.case("get_my_offer_appointments: real user", "POST", "/cust_api/get_my_offer_appointments", J(user_id=ruser, **page), real=True)
    H.case("get_offer_appointment_requests: real user", "POST", "/cust_api/get_offer_appointment_requests", J(user_id=ruser, **page), real=True)
    H.case("get_appointment_notifications: real user", "POST", "/cust_api/get_appointment_notifications", J(user_id=ruser), real=True)
    H.case("get_virtual_tour_schedule: real user", "POST", "/cust_api/get_virtual_tour_schedule", J(user_id=ruser, **page), real=True)
    H.case("get_tours_data: real user", "POST", "/cust_api/get_tours_data", J(user_id=ruser, start_date="2020-01-01", end_date="2030-12-31"), real=True)

    print("\n== validation and refusals (nothing is created)")
    H.case("create: not logged in", "POST", "/cust_api/create_offer_appointment", J())
    H.case("create: unknown offer", "POST", "/cust_api/create_offer_appointment", lambda l: {**booking("11:00")(l), "offer_id": FAKE})
    H.case("create: owner books own offer", "POST", "/cust_api/create_offer_appointment", lambda l: {**booking("11:00")(l), "user_id": H.var(l, "oid_user")})
    H.case("create: date in the past", "POST", "/cust_api/create_offer_appointment", booking("11:00", date=PAST))
    H.case("create: outside opening hours", "POST", "/cust_api/create_offer_appointment", booking("23:00"))
    H.case("create: bad time format", "POST", "/cust_api/create_offer_appointment", booking("noon"))
    H.case("create: bad phone", "POST", "/cust_api/create_offer_appointment", booking("11:00", customer_phone="12345"))
    H.case("create: bad e-mail", "POST", "/cust_api/create_offer_appointment", booking("11:00", customer_email="not-an-email"))
    H.case("create: name too short", "POST", "/cust_api/create_offer_appointment", booking("11:00", customer_name="x"))
    H.case("accept: unknown appointment", "POST", "/cust_api/accept_offer_appointment", lambda l: {"user_id": H.var(l, "oid_user"), "appointment_id": FAKE})
    H.case("reject: unknown appointment", "POST", "/cust_api/reject_offer_appointment", lambda l: {"user_id": H.var(l, "oid_user"), "appointment_id": FAKE, "reason": "x"})
    H.case("reschedule: unknown appointment", "POST", "/cust_api/reschedule_offer_appointment", lambda l: {"user_id": H.var(l, "oid_user"), "appointment_id": FAKE, "new_date": D2, "new_time": "10:00"})
    H.case("cancel: unknown appointment", "POST", "/cust_api/cancel_offer_appointment", lambda l: {"user_id": H.var(l, "cid"), "appointment_id": FAKE})
    H.case("complete: unknown appointment", "POST", "/cust_api/complete_offer_appointment", lambda l: {"user_id": H.var(l, "oid_user"), "appointment_id": FAKE})
    H.case("respond_reschedule: unknown appointment", "POST", "/cust_api/respond_offer_reschedule", lambda l: {"user_id": H.var(l, "cid"), "appointment_id": FAKE, "decision": "accept"})
    H.case("history: unknown appointment", "POST", "/cust_api/get_offer_appointment_history", lambda l: {"user_id": H.var(l, "cid"), "appointment_id": FAKE})
    H.case("notifications: no user", "POST", "/cust_api/get_appointment_notifications", J())
    H.case("add_virtual_tour_schedule: empty body", "POST", "/cust_api/add_virtual_tour_schedule", J())
    H.case("reschedule_virtual_tour: unknown", "POST", "/cust_api/reschedule_virtual_tour", J(tour_schedule_id=FAKE, schedule_date=D2, timeslot="10:00", time_unit="AM"))
    H.case("update_tour_status: unknown", "POST", "/cust_api/update_tour_status", J(tour_schedule_id=FAKE, status="Accepted"))

    print("\n== appointment 1 (11:00): create -> refusals -> accept -> reschedule -> customer rejects -> reschedule -> customer accepts -> complete")
    H.case("create: valid", "POST", "/cust_api/create_offer_appointment", booking("11:00"), after=track("11:00", "a1"))
    H.case("create: same slot again is refused", "POST", "/cust_api/create_offer_appointment", booking("11:00"))
    H.case("my appointments: customer", "POST", "/cust_api/get_my_offer_appointments", lambda l: {"user_id": H.var(l, "cid"), **page})
    H.case("requests: owner", "POST", "/cust_api/get_offer_appointment_requests", lambda l: {"user_id": H.var(l, "oid_user"), **page})
    H.case("requests: owner, filtered PENDING", "POST", "/cust_api/get_offer_appointment_requests", lambda l: {"user_id": H.var(l, "oid_user"), "status": "PENDING", **page})
    H.case("history: customer", "POST", "/cust_api/get_offer_appointment_history", by("customer", "a1"))
    H.case("history: a stranger is refused", "POST", "/cust_api/get_offer_appointment_history", lambda l: {"user_id": H.var(l, "oid_user") if False else FAKE, "appointment_id": H.var(l, "a1_pub")})
    H.case("notifications: owner sees the request", "POST", "/cust_api/get_appointment_notifications", lambda l: {"user_id": H.var(l, "oid_user")})
    H.case("accept: the CUSTOMER may not", "POST", "/cust_api/accept_offer_appointment", by("customer", "a1"))
    H.case("accept: owner", "POST", "/cust_api/accept_offer_appointment", by("owner", "a1"))
    H.case("accept: again (already accepted)", "POST", "/cust_api/accept_offer_appointment", by("owner", "a1"))
    H.case("notifications: customer sees the acceptance", "POST", "/cust_api/get_appointment_notifications", lambda l: {"user_id": H.var(l, "cid")})
    H.case("mark notifications read: customer", "POST", "/cust_api/mark_appointment_notifications_read", lambda l: {"user_id": H.var(l, "cid")})
    H.case("notifications: customer after mark-read", "POST", "/cust_api/get_appointment_notifications", lambda l: {"user_id": H.var(l, "cid")})
    H.case("reschedule: owner proposes 15:00", "POST", "/cust_api/reschedule_offer_appointment", by("owner", "a1", new_date=D2, new_time="15:00", message="ctest proposal"))
    H.case("respond: customer rejects the proposal", "POST", "/cust_api/respond_offer_reschedule", by("customer", "a1", decision="reject", message="no"))
    H.case("reschedule: owner proposes 16:00", "POST", "/cust_api/reschedule_offer_appointment", by("owner", "a1", new_date=D2, new_time="16:00"))
    H.case("respond: bad decision is refused", "POST", "/cust_api/respond_offer_reschedule", by("customer", "a1", decision="maybe"))
    H.case("respond: customer accepts the proposal", "POST", "/cust_api/respond_offer_reschedule", by("customer", "a1", decision="accept"))
    H.case("history: full trail", "POST", "/cust_api/get_offer_appointment_history", by("owner", "a1"))
    H.case("complete: owner", "POST", "/cust_api/complete_offer_appointment", by("owner", "a1"))
    H.case("my appointments after completion", "POST", "/cust_api/get_my_offer_appointments", lambda l: {"user_id": H.var(l, "cid"), **page})

    print("\n== appointment 2 (12:00): create -> customer cancels      appointment 3 (13:00): create -> owner rejects")
    H.case("create 12:00", "POST", "/cust_api/create_offer_appointment", booking("12:00"), after=track("12:00", "a2"))
    H.case("cancel: owner may not (customer action)", "POST", "/cust_api/cancel_offer_appointment", by("owner", "a2", reason="x"))
    H.case("cancel: customer", "POST", "/cust_api/cancel_offer_appointment", by("customer", "a2", reason="ctest change of plans"))
    H.case("cancel: again", "POST", "/cust_api/cancel_offer_appointment", by("customer", "a2", reason="again"))
    H.case("create 13:00", "POST", "/cust_api/create_offer_appointment", booking("13:00"), after=track("13:00", "a3"))
    H.case("reject: without a reason", "POST", "/cust_api/reject_offer_appointment", by("owner", "a3"))
    H.case("reject: owner with a reason", "POST", "/cust_api/reject_offer_appointment", by("owner", "a3", reason="ctest not available"))
    H.case("my appointments by status CANCELLED", "POST", "/cust_api/get_my_offer_appointments", lambda l: {"user_id": H.var(l, "cid"), "status": "CANCELLED", **page})
    H.case("notifications: customer (several)", "POST", "/cust_api/get_appointment_notifications", lambda l: {"user_id": H.var(l, "cid")})

    print("\n== virtual-tour scheduling")
    H.case("add_virtual_tour_schedule: valid", "POST", "/cust_api/add_virtual_tour_schedule",
           lambda l: {"user_id": H.var(l, "cid"), "property_owner_id": H.var(l, "oid_user"), "property_id": H.var(l, "pid"), "channel_name": "ctestchan", "schedule_date": D1,
                      "timeslot": "10:00", "time_unit": "AM", "tour_type": "Property"}, after=got_tour)
    H.case("get_virtual_tour_schedule: customer", "POST", "/cust_api/get_virtual_tour_schedule", lambda l: {"user_id": H.var(l, "cid"), **page})
    H.case("get_virtual_tour_schedule: owner", "POST", "/cust_api/get_virtual_tour_schedule", lambda l: {"property_owner_id": H.var(l, "oid_user"), **page})
    H.case("reschedule_virtual_tour", "POST", "/cust_api/reschedule_virtual_tour", lambda l: {"tour_schedule_id": H.var(l, "tid"), "schedule_date": D2, "timeslot": "11:00", "time_unit": "AM"})
    H.case("update_tour_status: Accepted", "POST", "/cust_api/update_tour_status", lambda l: {"tour_schedule_id": H.var(l, "tid"), "status": "Accepted"})
    H.case("get_tours_data: customer", "POST", "/cust_api/get_tours_data", lambda l: {"user_id": H.var(l, "cid"), "start_date": D1, "end_date": D2})
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    ids = [H.var(l, k) for l in ("mono", "svc") for k in ("oid_user", "cid", "pid", "fid", "a1", "a2", "a3", "a1_pub", "a2_pub", "a3_pub", "tid")]
    deleted, skipped = cleanup_new_rows(TRACKED, before_ids, ids)
    for label in ("mono", "svc"):
        for k in ("oid_user", "cid"):
            v = H.var(label, k)
            if v:
                M.User.objects.filter(_id=ObjectId(v)).delete()
    swept = 0
    for dp, _dn, fn in os.walk(str(settings.MEDIA_ROOT)):
        for name in fn:
            if name.startswith("ctest_"):
                os.remove(os.path.join(dp, name)); swept += 1
    after = model_counts()
    diff = {k: (before_counts[k], after.get(k)) for k in before_counts if before_counts[k] != after.get(k)}
    print(f"\ntemporary rows removed: {deleted or 'none'} | skipped (not demonstrably ours, NOT deleted): {skipped or 'none'} | test files swept from media: {swept}")
    print("row counts identical before/after for all %d models: %s%s" % (len(before_counts), "YES" if not diff else "NO", "" if not diff else f"  {diff}"))
    ok = H.finish(extra_ok=[not diff], shapes_path=sys.argv[sys.argv.index("--shapes") + 1] if "--shapes" in sys.argv else None)
    sys.exit(0 if ok else 1)
