"""Helper for the Kafka failure tests (driven from the shell, which stops/starts containers between the steps).
    prep            create a temporary owner, property and approved offer (through the services) and remember them in /tmp/kfail.json
    act             as a NEW temporary customer, book one appointment through the APPOINTMENTS service; prints status + response time
    status          for every appointment booked so far: how many outbox rows, their state, analytics log rows, notification delivery rows
    cleanup         remove everything this helper created (rows, events, files); prints the row-count check
Nothing real is touched: prefix 'ctest kfail', city 'Ctestville', no push tokens."""
import json
import os
import sys
import time
from datetime import datetime, timedelta

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "docker_settings")
import django  # noqa: E402

django.setup()
import pymongo  # noqa: E402
import pytz  # noqa: E402
import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.conf import settings  # noqa: E402

from harness import PNG, model_counts  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402

STATE = "/tmp/kfail.json"
HOST = {"Host": "localhost:8000"}
AP = "http://appointments:8000"
IST = pytz.timezone("Asia/Kolkata")
D1 = (datetime.now(IST) + timedelta(days=2)).strftime("%Y-%m-%d")
mdb = pymongo.MongoClient(os.environ.get("MONGO_URI") or "mongodb://host.docker.internal:27017/", serverSelectionTimeoutMS=5000)[os.environ.get("MONGO_DB") or "ApnaGhar"]


def load():
    return json.load(open(STATE)) if os.path.exists(STATE) else {"appts": [], "users": [], "before": None}


def save(s):
    json.dump(s, open(STATE, "w"))


def post(base, path, body=None, **kw):
    t = time.time()
    r = requests.post(base + path, json=body, headers=HOST, timeout=120) if not kw else requests.post(base + path, headers=HOST, timeout=120, **kw)
    try:
        d = r.json()
    except ValueError:
        d = {}
    return r.status_code, d, time.time() - t


cmd = sys.argv[1]
s = load()
if cmd == "prep":
    s = {"appts": [], "users": [], "before": model_counts()}
    M.User.objects.filter(full_name__startswith="ctest kfail").delete()
    o = M.User.objects.create(full_name="ctest kfail owner", country_code="+91", mobile_number="9999000301", otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    s["owner"] = str(o._id); s["users"].append(s["owner"])
    form = {"user_id": s["owner"], "property_name": "ctest kfail property", "mark_as_featured": "No", "building_type": "Residential", "property_type": "Apartment", "property_category_type": "Buy",
            "address": "1 Test Street", "amenities": "WiFi", "area": "1000", "area_in": "sq.ft", "carpet_area": "800", "carpet_area_unit": "sq.ft", "connect_to_name": "Tester",
            "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "city_name": "Ctestville", "property_price": "5000000"}
    c, d, _ = post("http://property:8000", "/cust_api/post_property", data=form, files={"cover_image": ("ctest_cover.png", PNG, "image/png")})
    s["pid"] = d["data"]["_id"]
    c, d, _ = post("http://offers:8000", "/cust_api/add_offer", {"user_id": s["owner"], "property_id": s["pid"], "offer_name": "ctest kfail offer", "offer_description": "d"})
    s["fid"] = d["data"]["_id"]
    off = M.Offer.objects.get(_id=ObjectId(s["fid"])); off.status = "Approved"; off.save()
    save(s); print("prepared", {k: s[k] for k in ("owner", "pid", "fid")})
elif cmd == "act":
    n = len(s["appts"]) + 1
    u = M.User.objects.create(full_name=f"ctest kfail customer {n}", country_code="+91", mobile_number=f"99990003{10 + n}", otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    cid = str(u._id); s["users"].append(cid)
    body = {"user_id": cid, "offer_id": s["fid"], "property_id": s["pid"], "appointment_date": D1, "appointment_time": "10:00", "customer_name": "ctest kfail", "customer_phone": "9999000081",
            "customer_email": "kfail@example.org", "customer_message": "m"}
    c, d, secs = post(AP, "/cust_api/create_offer_appointment", body)
    aid = (d.get("data") or {}).get("appointment_id")
    if aid:
        s["appts"].append(aid)
    save(s); print(f"booked appointment {n}: HTTP {c} in {secs:.2f}s -> {aid}")
elif cmd == "status":
    out = []
    for aid in s["appts"]:
        rows = list(mdb["outbox_events"].find({"body": {"$regex": aid}}))
        ids = [r["event_id"] for r in rows]
        out.append((aid[-6:], [r["status"] for r in rows], mdb["analytics_event_log"].count_documents({"_id": {"$in": ids}}), mdb["notification_deliveries"].count_documents({"event_id": {"$in": ids}})))
    print("appointment | outbox state(s) | analytics rows | notification rows")
    for o in out:
        print("  ", o)
    allsent = all(o[1] == ["sent"] for o in out); alllogged = all(o[2] == 1 and o[3] == 1 for o in out)
    print(f"SUMMARY events={len(out)} all_sent={allsent} all_consumed_exactly_once={alllogged}")
elif cmd == "cleanup":
    ids = []
    for aid in s["appts"]:
        ids += [r["event_id"] for r in mdb["outbox_events"].find({"body": {"$regex": aid}})]
    for coll, key in (("analytics_event_log", "_id"), ("notification_deliveries", "event_id"), ("processed_events", "event_id"), ("outbox_events", "event_id")):
        mdb[coll].delete_many({key: {"$in": ids}})
    removed = {}
    for m in (M.OfferAppointment, M.AppointmentNotification, M.Offer, M.Property, M.PropertyImage, M.Activity, M.Counts, M.Notifications):
        for r in m.objects.all():
            vals = " ".join(str(v) for v in r.__dict__.values())
            if "ctest kfail" in vals or any(t in vals for t in [s.get("pid"), s.get("fid")] + s["users"] + s["appts"] if t):
                r.delete(); removed[m.__name__] = removed.get(m.__name__, 0) + 1
    M.User.objects.filter(full_name__startswith="ctest kfail").delete()
    for dp, _dn, fn in os.walk(str(settings.MEDIA_ROOT)):
        for name in fn:
            if name.startswith("ctest_"):
                os.remove(os.path.join(dp, name))
    after = model_counts(); diff = {k: (s["before"][k], after.get(k)) for k in s["before"] if s["before"][k] != after.get(k)}
    print(f"removed {len(ids)} events and {removed}; row counts identical: {'YES' if not diff else 'NO ' + str(diff)}")
    os.remove(STATE)
