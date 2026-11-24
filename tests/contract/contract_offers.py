"""Contract test for the offers service (Phase 8): 9 routes, monolith vs service, lock-step (see harness.py).

Cache note: the public offer list (`get_offer`) is cached in Redis and the cache is SHARED by the monolith and the service. To make sure the service
really computes its own answer, the shared cache version is bumped between the two calls of every get_offer case.

Safety: writes target TEMPORARY rows only (prefix 'ctest', city 'Ctestville' so no real user can get a push notification, owner without an FCM token);
each target gets its own temporary property (one offer per property is allowed). Real data is only READ and never printed. Rows created are removed only
if they demonstrably reference the test's own ids; every model's row count must equal its pre-run count at the end.

    docker cp tests/contract/harness.py tests/contract/contract_offers.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_offers.py [--shapes /tmp/offers.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import PNG, Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402
from RealEstateApp_Api import redis_cache  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://offers:8000")
PASSWORD = "pw-contract-test-only"
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, regexes=[(r"(ctest_[a-z]+)_[A-Za-z0-9]{7}(\.png)", r"\1\2")])
DJ = get_user_model()
TRACKED = [M.Offer, M.Property, M.PropertyImage, M.Activity, M.Counts, M.Notifications, M.ViewProperty]
try:
    from Api.models import Notification as ApiNotification
    TRACKED.append(ApiNotification)
except Exception:   # noqa: BLE001
    pass


def fresh_cache(*_):
    redis_cache.bump("offers")          # make the NEXT call recompute from MongoDB instead of reading the shared cache


def setup_target(label, tag, mobile):
    admin_name = f"ctest_oadmin_{tag}"
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, f"{admin_name}@example.org", PASSWORD); a.is_staff = True; a.save()
    M.User.objects.filter(mobile_number=mobile).delete()
    u = M.User.objects.create(full_name=f"ctest owner {tag}", country_code="+91", mobile_number=mobile, otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    H.setvar(label, "admin", admin_name, "<ADMIN>")
    H.setvar(label, "uid", str(u._id), "<UID>")
    H.setvar(label, "mobile", mobile, "<MOBILE>")
    H.setvar(label, "name", f"ctest owner {tag}", "<NAME>")
    H.setvar(label, "pname", f"ctest property {tag}", "<PNAME>")
    r = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": PASSWORD}, timeout=60)
    H.setvar(label, "token", r.json().get("token"), "<TOKEN>")
    form = {"user_id": str(u._id), "property_name": f"ctest property {tag}", "mark_as_featured": "No", "building_type": "Residential", "property_type": "Apartment",
            "property_category_type": "Buy", "address": "1 Test Street", "amenities": "WiFi", "area": "1000", "area_in": "sq.ft", "carpet_area": "800", "carpet_area_unit": "sq.ft",
            "connect_to_name": "Tester", "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "city_name": "Ctestville", "property_price": "5000000"}
    r = requests.post(MONO + "/cust_api/post_property", data=form, files={"cover_image": ("ctest_cover.png", PNG, "image/png")}, headers={"Host": "localhost:8000"}, timeout=120)
    H.setvar(label, "pid", (r.json().get("data") or {}).get("_id"), "<PID>")


def got_offer(label, status, data):
    o = M.Offer.objects.filter(user_id=H.var(label, "uid")).first()
    if o:
        H.setvar(label, "oid", str(o._id), "<OID>")


before_counts = model_counts()
before_ids = snapshot_ids(TRACKED)
try:
    setup_target("mono", "a", "9999000061")
    setup_target("svc", "b", "9999000062")
    real_offer = next((o for o in M.Offer.objects.filter(deleted_at__isnull=True)[:30] if not (o.offer_name or "").startswith("ctest")), None)
    ruser = next((str(u._id) for u in M.User.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), FAKE)
    roid = str(real_offer._id) if real_offer else FAKE
    rprop = str(real_offer.property_id) if real_offer else FAKE
    ruser_offer = str(real_offer.user_id) if real_offer else ruser
    print(f"monolith={MONO}  service={SVC}  (temp owners/properties created; real offer available: {bool(real_offer)})\n")
    page = {"page": 1, "page_size": 5}
    J = lambda **k: (lambda label: {**k})    # noqa: E731

    print("== read-only parity on REAL data (cache bypassed between the two calls; values never printed)")
    H.case("api/get_offers (admin list)", "GET", "/api/get_offers", real=True)
    H.case("get_offer: public list", "POST", "/cust_api/get_offer", J(**page), real=True, after=fresh_cache)
    H.case("get_offer: public list, search", "POST", "/cust_api/get_offer", J(search="a", **page), real=True, after=fresh_cache)
    H.case("get_offer: public list, no match", "POST", "/cust_api/get_offer", J(search="zzzzqqqq", **page), real=True, after=fresh_cache)
    H.case("get_offer: a real owner's list", "POST", "/cust_api/get_offer", J(user_id=ruser_offer, **page), real=True, after=fresh_cache)
    H.case("check_offer_property: real", "POST", "/cust_api/check_offer_property", J(user_id=ruser_offer, property_id=rprop), real=True)
    H.case("get_offered_property: real", "POST", "/cust_api/get_offered_property", J(offer_id=roid, user_id=ruser_offer), real=True)
    H.case("get_offer_booking_info: real", "POST", "/cust_api/get_offer_booking_info", J(user_id=ruser, offer_id=roid), real=True)

    print("\n== validation and unknown-id behaviour (nothing is created or changed)")
    E = J
    H.case("check_offer_property: empty body", "POST", "/cust_api/check_offer_property", E())
    H.case("get_offered_property: empty body", "POST", "/cust_api/get_offered_property", E())
    H.case("get_offered_property: unknown offer", "POST", "/cust_api/get_offered_property", E(offer_id=FAKE, user_id=FAKE))
    H.case("get_offer_booking_info: unknown offer", "POST", "/cust_api/get_offer_booking_info", E(user_id=FAKE, offer_id=FAKE))
    H.case("delete_offer: missing user", "DELETE", "/cust_api/delete_offer", E())
    H.case("delete_offer: unknown offer", "DELETE", "/cust_api/delete_offer", E(user_id=FAKE, offer_auto_id=FAKE))
    H.case("update_offer: unknown offer", "POST", "/cust_api/update_offer", E(user_id=FAKE, offer_auto_id=FAKE, property_id=FAKE))
    H.case("update_offer_status (admin): unknown", "POST", "/api/update_offer_status", E(offer_id=FAKE, status="Approved"), token_var="token")

    print("\n== lifecycle of a TEMPORARY offer on a temporary property")
    H.case("add_offer: valid", "POST", "/cust_api/add_offer", lambda l: {"user_id": H.var(l, "uid"), "property_id": H.var(l, "pid"), "offer_name": "ctest offer", "offer_description": "ctest description"}, after=got_offer)
    H.case("add_offer: second offer on the same property is refused", "POST", "/cust_api/add_offer", lambda l: {"user_id": H.var(l, "uid"), "property_id": H.var(l, "pid"), "offer_name": "ctest offer 2"})
    H.case("check_offer_property: temp", "POST", "/cust_api/check_offer_property", lambda l: {"user_id": H.var(l, "uid"), "property_id": H.var(l, "pid")})
    H.case("get_offer: temp owner's list", "POST", "/cust_api/get_offer", lambda l: {"user_id": H.var(l, "uid"), **page}, after=fresh_cache)
    H.case("get_offered_property: temp", "POST", "/cust_api/get_offered_property", lambda l: {"offer_id": H.var(l, "oid"), "user_id": H.var(l, "uid")})
    H.case("get_offer_booking_info: temp", "POST", "/cust_api/get_offer_booking_info", lambda l: {"user_id": H.var(l, "uid"), "offer_id": H.var(l, "oid")})
    H.case("update_offer_status (admin): Approved", "POST", "/api/update_offer_status", lambda l: {"offer_id": H.var(l, "oid"), "status": "Approved"}, token_var="token", after=fresh_cache)
    H.case("get_offer: public list after approval (search)", "POST", "/cust_api/get_offer", lambda l: {"search": "ctest offer", **page}, after=fresh_cache)
    H.case("update_offer: rename", "POST", "/cust_api/update_offer", lambda l: {"user_id": H.var(l, "uid"), "offer_auto_id": H.var(l, "oid"), "property_id": H.var(l, "pid"), "offer_name": "ctest offer renamed"}, after=fresh_cache)
    H.case("get_offer: temp owner's list after rename", "POST", "/cust_api/get_offer", lambda l: {"user_id": H.var(l, "uid"), **page}, after=fresh_cache)
    H.case("delete_offer: temp", "DELETE", "/cust_api/delete_offer", lambda l: {"user_id": H.var(l, "uid"), "offer_auto_id": H.var(l, "oid")}, after=fresh_cache)
    H.case("delete_offer: again (gone)", "DELETE", "/cust_api/delete_offer", lambda l: {"user_id": H.var(l, "uid"), "offer_auto_id": H.var(l, "oid")})
    H.case("get_offer: temp owner's list after delete", "POST", "/cust_api/get_offer", lambda l: {"user_id": H.var(l, "uid"), **page}, after=fresh_cache)
    H.case("check_offer_property: after delete", "POST", "/cust_api/check_offer_property", lambda l: {"user_id": H.var(l, "uid"), "property_id": H.var(l, "pid")})
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    temp_ids = [H.var(l, k) for l in ("mono", "svc") for k in ("uid", "pid", "oid")]
    deleted, skipped = cleanup_new_rows(TRACKED, before_ids, temp_ids)
    for label in ("mono", "svc"):
        try:
            uid, admin = H.var(label, "uid"), H.var(label, "admin")
            if uid:
                from bson import ObjectId
                M.User.objects.filter(_id=ObjectId(uid)).delete()
            if admin:
                adm = DJ.objects.filter(username=admin).first()
                if adm:
                    LoginRecord.objects.filter(user=adm).delete(); adm.delete()
        except Exception:   # noqa: BLE001
            traceback.print_exc()
    redis_cache.bump("offers")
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
