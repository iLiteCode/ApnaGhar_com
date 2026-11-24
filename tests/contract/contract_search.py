"""Contract test for the search service (Phase 7): monolith vs service, lock-step (see harness.py).

Safety: real data is only READ and never printed. Search WRITES a history row (UserSearch) whenever a user_id is supplied, so every
real-data comparison is ANONYMOUS; history writes only ever target TEMPORARY users (prefix 'ctest'). Finally every model's row count must equal
its count before the run.

    docker cp tests/contract/harness.py tests/contract/contract_search.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_search.py [--shapes /tmp/search.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import Harness, model_counts  # noqa: E402

import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord  # noqa: E402
from RealEstateApp_Api.models import Property, RecentSearch, SaveSearch, User as Cust, UserSearch  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://search:8000")
PASSWORD = "pw-contract-test-only"
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, volatile={"saved_on"})
DJ = get_user_model()


def setup_target(label, tag, mobile):
    admin_name = f"ctest_sadmin_{tag}"
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, f"{admin_name}@example.org", PASSWORD); a.is_staff = True; a.save()
    Cust.objects.filter(mobile_number=mobile).delete()
    u = Cust.objects.create(full_name=f"ctest searcher {tag}", country_code="+91", mobile_number=mobile, otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    H.setvar(label, "admin", admin_name, "<ADMIN>")
    H.setvar(label, "uid", str(u._id), "<UID>")
    H.setvar(label, "mobile", mobile, "<MOBILE>")
    H.setvar(label, "name", f"ctest searcher {tag}", "<NAME>")
    r = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": PASSWORD}, timeout=60)   # DRF tokens are shared via the database
    H.setvar(label, "token", r.json().get("token"), "<TOKEN>")


def remember_sid(label, status, data):
    s = SaveSearch.objects.filter(user_id=H.var(label, "uid")).first()
    if s:
        H.setvar(label, "sid", str(s._id), "<SID>")


before = model_counts()
recent_before = {str(r._id) for r in RecentSearch.objects.all()}
try:
    setup_target("mono", "a", "9999000041")
    setup_target("svc", "b", "9999000042")
    real = next((p for p in Property.objects.filter(deleted_at__isnull=True)[:40] if not (p.property_name or "").startswith("ctest")), None)
    city = real.city_name if real else "Pune"
    cat = real.property_category_type if real else "Buy"
    bld = real.building_type if real else "Residential"
    ptype = real.property_type if real else "Apartment"
    kw = ((real.property_name or "a").split() or ["a"])[0] if real else "a"
    rpid = str(real._id) if real else FAKE
    rname = real.property_name if real else "x"
    ruser = next((str(u._id) for u in Cust.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), FAKE)
    print(f"monolith={MONO}  service={SVC}  (temp users created; real property available: {bool(real)})\n")
    page = {"page": 1, "page_size": 5}
    J = lambda **k: (lambda label: {**k})    # noqa: E731

    print("== read-only parity on REAL data, anonymous (compared in memory, values never printed)")
    H.case("get_citywise_property_count (list order not deterministic -> compared as a set)", "GET", "/cust_api/get_citywise_property_count", unordered=True)
    for name, body in [("city only", dict(city_name=city)), ("category+building", dict(property_category_type=cat, building_type=bld)),
                       ("city+category+building", dict(city_name=city, property_category_type=cat, building_type=bld)),
                       ("price range", dict(min_price=0, max_price=100000000)), ("featured only", dict(mark_as_featured="Yes")),
                       ("keyword", dict(search_keyword=kw)), ("2 BHK", dict(bhk_type="2 BHK")), ("no match", dict(search_keyword="zzzzqqqq"))]:
        H.case(f"filter_property: {name}", "POST", "/cust_api/filter_property", J(**body, **page), real=True)
    H.case("filter_property: with a real user (read)", "POST", "/cust_api/filter_property", J(user_id=ruser, city_name=city, **page), real=True)
    H.case("filter_property: empty body", "POST", "/cust_api/filter_property", J(), real=True)
    for name, body in [("city", dict(city_name=city)), ("keyword", dict(search_keywords=kw)), ("building+type", dict(building_type=bld, property_type=ptype)),
                       ("city+keyword sorted", dict(city_name=city, search_keywords=kw, sort_by="price_low_to_high")), ("no match", dict(search_keywords="zzzzqqqq"))]:
        H.case(f"search_properties: {name}", "POST", "/cust_api/search_properties", J(**body, **page), real=True)
    H.case("search_properties: empty body", "POST", "/cust_api/search_properties", J(), real=True)
    for name, body in [("empty", {}), ("city", dict(city_name=city)), ("category", dict(property_category_type=cat))]:
        H.case(f"property_search_filter: {name}", "POST", "/cust_api/property_search_filter", J(**body), real=True)
    for name, body in [("city+category", dict(city_name=city, property_category_type=cat)), ("with building type", dict(city_name=city, building_type=bld, property_category_type=cat)),
                       ("empty body", {})]:
        H.case(f"search_location: {name}", "POST", "/cust_api/search_location", J(**body), real=True)
    for q in (kw, city[:3], "zzzzqqqq", ""):
        H.case(f"search_suggestions: '{q[:6]}'", "POST", "/cust_api/search_suggestions", J(query=q), real=True)
    H.case("get_recent_search_properties: real user (read)", "POST", "/cust_api/get_recent_search_properties", J(user_id=ruser, **page), real=True)
    H.case("get_save_search: real user (read)", "POST", "/cust_api/get_save_search", J(user_id=ruser, **page), real=True)
    for p in ("/api/cities/", "/api/area/", "/api/map/"):
        H.case("legacy admin router list", "GET", p, token_var="token", real=True)

    print("\n== validation and unknown-id behaviour (nothing is created or changed)")
    H.case("add_recent_search_properties: empty body", "POST", "/cust_api/add_recent_search_properties", J())
    H.case("add_save_search_property: counts mismatch", "POST", "/cust_api/add_save_search_property", J(user_id=FAKE, property_id="a|b", property_name="x", building_type="y", property_category_type="z"))
    H.case("get_recent_search_properties: no user", "POST", "/cust_api/get_recent_search_properties", J())
    H.case("get_save_search: no user", "POST", "/cust_api/get_save_search", J())
    H.case("delete_save_search: missing id", "DELETE", "/cust_api/delete_save_search", J())
    H.case("delete_save_search: unknown id", "DELETE", "/cust_api/delete_save_search", J(saved_search_id=FAKE))

    print("\n== history lifecycle of a TEMPORARY user (writes only their own rows)")
    H.case("add_recent_search_properties: valid", "POST", "/cust_api/add_recent_search_properties", lambda l: {"user_id": H.var(l, "uid"), "property_id": rpid})
    H.case("get_recent_search_properties: temp user", "POST", "/cust_api/get_recent_search_properties", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("add_save_search_property: valid", "POST", "/cust_api/add_save_search_property",
           lambda l: {"user_id": H.var(l, "uid"), "search_by": "Normal", "property_id": rpid, "property_name": rname or "x", "building_type": bld, "property_category_type": cat,
                      "city_name": "Ctestville", "search_keyword": "ctest"}, after=remember_sid)
    H.case("get_save_search: temp user", "POST", "/cust_api/get_save_search", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("search_properties: temp user (writes history)", "POST", "/cust_api/search_properties", lambda l: {"user_id": H.var(l, "uid"), "search_keywords": kw, "city_name": city, **page}, real=True)
    H.case("property_search_filter: temp user (writes history)", "POST", "/cust_api/property_search_filter", lambda l: {"user_id": H.var(l, "uid"), "city_name": city}, real=True)
    H.case("search_suggestions: temp user", "POST", "/cust_api/search_suggestions", lambda l: {"query": kw, "user_id": H.var(l, "uid")}, real=True)
    H.case("get_save_search: temp user after searches", "POST", "/cust_api/get_save_search", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("delete_save_search: temp entry", "DELETE", "/cust_api/delete_save_search", lambda l: {"saved_search_id": H.var(l, "sid")})
    H.case("delete_save_search: again (gone)", "DELETE", "/cust_api/delete_save_search", lambda l: {"saved_search_id": H.var(l, "sid")})
    H.case("get_save_search: temp user empty", "POST", "/cust_api/get_save_search", lambda l: {"user_id": H.var(l, "uid"), **page})
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    removed = {}
    for label in ("mono", "svc"):
        uid, admin = H.var(label, "uid"), H.var(label, "admin")
        try:
            if uid:
                for model in (RecentSearch, SaveSearch, UserSearch):
                    n = 0
                    for val in (uid, ObjectId(uid)):
                        try:
                            n += model.objects.filter(user_id=val).count()
                            model.objects.filter(user_id=val).delete()
                        except Exception:   # noqa: BLE001
                            pass
                    removed[model.__name__] = removed.get(model.__name__, 0) + n
                Cust.objects.filter(_id=ObjectId(uid)).delete()
            if admin:
                adm = DJ.objects.filter(username=admin).first()
                if adm:
                    LoginRecord.objects.filter(user=adm).delete(); adm.delete()
        except Exception:   # noqa: BLE001
            traceback.print_exc()
    # the existing view accepts an EMPTY body and stores a blank recent-search row: remove exactly the rows created during this run
    for r in RecentSearch.objects.all():
        if str(r._id) not in recent_before:
            r.delete(); removed["RecentSearch(blank rows from the empty-body case)"] = removed.get("RecentSearch(blank rows from the empty-body case)", 0) + 1
    after = model_counts()
    diff = {k: (before[k], after.get(k)) for k in before if before[k] != after.get(k)}
    print(f"\ntemporary rows removed: {removed or 'none'}")
    print("row counts identical before/after for all %d models: %s%s" % (len(before), "YES" if not diff else "NO", "" if not diff else f"  {diff}"))
    ok = H.finish(extra_ok=[not diff], shapes_path=sys.argv[sys.argv.index("--shapes") + 1] if "--shapes" in sys.argv else None)
    sys.exit(0 if ok else 1)
