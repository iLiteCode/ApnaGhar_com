"""Cross-process cache check (Phase 8): the public offer list is cached in Redis and shared by the monolith and the offers service.
A write handled by ONE process must be visible at once to a read served by the OTHER (no manual cache bypass here).
Uses a TEMPORARY owner + property only and proves the database is unchanged afterwards.

    docker cp tests/contract/harness.py tests/contract/cache_invalidation_check.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/cache_invalidation_check.py"""
import os
import sys

sys.path.insert(0, "/app")
from harness import PNG, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from django.conf import settings  # noqa: E402

from RealEstateApp_Api import models as M  # noqa: E402

MONO, SVC = "http://backend:8000", "http://offers:8000"
H = {"Content-Type": "application/json", "Host": "localhost:8000"}
res = []


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (f"   [{detail}]" if detail else ""))


def names(base, search):
    r = requests.post(base + "/cust_api/get_offer", json={"search": search, "page": 1, "page_size": 20}, headers=H, timeout=60)
    return r.status_code, [o.get("offer_name") for o in (r.json().get("data") or [])] if r.status_code == 200 else []


TRACKED = [M.Offer, M.Property, M.Activity, M.Counts, M.Notifications, M.PropertyImage]
before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
u = pid = oid = None
try:
    M.User.objects.filter(mobile_number="9999000071").delete()
    u = M.User.objects.create(full_name="ctest cache owner", country_code="+91", mobile_number="9999000071", otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    uid = str(u._id)
    form = {"user_id": uid, "property_name": "ctest cache property", "mark_as_featured": "No", "building_type": "Residential", "property_type": "Apartment", "property_category_type": "Buy",
            "address": "1 Test Street", "amenities": "WiFi", "area": "1000", "area_in": "sq.ft", "carpet_area": "800", "carpet_area_unit": "sq.ft", "connect_to_name": "Tester",
            "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "city_name": "Ctestville", "property_price": "5000000"}
    pid = requests.post(MONO + "/cust_api/post_property", data=form, files={"cover_image": ("ctest_cover.png", PNG, "image/png")}, headers={"Host": "localhost:8000"}, timeout=120).json()["data"]["_id"]
    S = "ctest cacheoffer"
    # 1) warm the shared cache with BOTH processes: nothing matches yet
    check("before: monolith and service both see no matching offer", names(MONO, S)[1] == [] and names(SVC, S)[1] == [])
    # 2) the SERVICE creates the offer; the MONOLITH must see it immediately (cache invalidated across processes)
    r = requests.post(SVC + "/cust_api/add_offer", json={"user_id": uid, "property_id": pid, "offer_name": S, "offer_description": "d"}, headers=H, timeout=60)
    check("offer created through the offers SERVICE (201)", r.status_code == 201, str(r.status_code))
    oid = str(M.Offer.objects.filter(user_id=uid).first()._id)
    requests.post(MONO + "/api/login/", json={}, timeout=30)       # (no-op request to the monolith, keeps timing realistic)
    admin_ok = True
    # offers only appear in the public list once approved: approve through the legacy admin route on the SERVICE
    import django
    from django.contrib.auth import get_user_model
    DJ = get_user_model(); DJ.objects.filter(username="ctest_cacheadmin").delete()
    a = DJ.objects.create_user("ctest_cacheadmin", "ctest_cacheadmin@example.org", "pw-contract-test-only"); a.is_staff = True; a.save()
    tok = requests.post(MONO + "/api/login/", json={"username": "ctest_cacheadmin", "password": "pw-contract-test-only"}, timeout=60).json()["token"]
    r = requests.post(SVC + "/api/update_offer_status", json={"offer_id": oid, "status": "Approved"}, headers={**H, "Authorization": "Token " + tok}, timeout=60)
    check("offer approved through the SERVICE (admin route)", r.status_code == 200, str(r.status_code))
    code, got = names(MONO, S)
    check("the MONOLITH's cached list shows the service's write immediately", S in got, f"{code} {got}")
    code, got2 = names(SVC, S)
    check("the SERVICE's list shows it too", S in got2)
    # 3) the MONOLITH deletes it; the SERVICE must stop listing it immediately
    r = requests.delete(MONO + "/cust_api/delete_offer", json={"user_id": uid, "offer_auto_id": oid}, headers=H, timeout=60)
    check("offer deleted through the MONOLITH (200)", r.status_code == 200, str(r.status_code))
    check("the SERVICE's list no longer shows it", S not in names(SVC, S)[1])
    check("the MONOLITH's list no longer shows it", S not in names(MONO, S)[1])
finally:
    from django.contrib.auth import get_user_model
    from Api.models import LoginRecord
    deleted, skipped = cleanup_new_rows(TRACKED, before_ids, [str(u._id) if u else None, pid, oid])
    if u:
        u.delete()
    adm = get_user_model().objects.filter(username="ctest_cacheadmin").first()
    if adm:
        LoginRecord.objects.filter(user=adm).delete(); adm.delete()
    from RealEstateApp_Api import redis_cache
    redis_cache.bump("offers")
    for dp, _dn, fn in os.walk(str(settings.MEDIA_ROOT)):
        for name in fn:
            if name.startswith("ctest_"):
                os.remove(os.path.join(dp, name))
    after = model_counts()
    diff = {k: (before_counts[k], after.get(k)) for k in before_counts if before_counts[k] != after.get(k)}
    check("database row counts identical before/after", not diff and not skipped, f"removed {deleted}; skipped {skipped}; diff {diff}")
    print("\n%d/%d checks passed" % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
