"""Contract test for the analytics service (Phase 12): 7 routes (dashboard, activity feed, property/project view tracking), monolith vs service, lock-step (see harness.py).

Each target gets its own TEMPORARY owner, property and project (prefix 'ctest', city 'Ctestville', no push token). The view-tracking routes would push a notification
only to an owner WITH a token and on every 10th view; the temporary owner has no token, so nothing is ever sent. Real data is only READ and never printed. Everything created is removed only if it
demonstrably references the test's ids or markers; every model's row count must equal its pre-run count.

    docker cp tests/contract/harness.py tests/contract/contract_analytics.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_analytics.py [--shapes /tmp/analytics.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import PNG, Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://analytics:8000")
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, volatile={"id", "_id", "time_date", "created_at", "timestamp"},
            regexes=[(r"(ctest_[a-z]+)_[A-Za-z0-9]{7}(\.png)", lambda m: m.group(1) + m.group(2)), (r"ctest leads [ab]", "ctest leads X"), (r"ctest property [ab]", "ctest property X"), (r"ctest project [ab]", "ctest project X")])
TRACKED = [M.ViewProperty, M.ViewProject, M.Activity, M.Property, M.Project, M.PropertyImage, M.Counts, M.Notifications]
DJ = get_user_model()
admin_name = "ctest_analyticsadmin"


def setup_target(label, tag, mobile):
    M.User.objects.filter(mobile_number=mobile).delete()
    u = M.User.objects.create(full_name=f"ctest leads {tag}", country_code="+91", mobile_number=mobile, otp="4321", status="Verified", user_type="Builder", city="Ctestville")
    H.setvar(label, "uid", str(u._id), "<UID>")
    form = {"user_id": str(u._id), "property_name": f"ctest property {tag}", "mark_as_featured": "No", "building_type": "Residential", "property_type": "Apartment",
            "property_category_type": "Buy", "address": "1 Test Street", "amenities": "WiFi", "area": "1000", "area_in": "sq.ft", "carpet_area": "800", "carpet_area_unit": "sq.ft",
            "connect_to_name": "Tester", "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "city_name": "Ctestville", "property_price": "5000000"}
    r = requests.post(MONO + "/cust_api/post_property", data=form, files={"cover_image": ("ctest_cover.png", PNG, "image/png")}, headers={"Host": "localhost:8000"}, timeout=120)
    H.setvar(label, "pid", (r.json().get("data") or {}).get("_id"), "<PID>")
    pf = {"user_id": str(u._id), "project_name": f"ctest project {tag}", "building_type": "Residential", "city_name": "Ctestville", "address": "1 Test Street", "connect_to_name": "Tester",
          "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "mark_as_featured": "No"}
    r = requests.post(MONO + "/cust_api/post_project", data=pf, headers={"Host": "localhost:8000"}, timeout=120)
    H.setvar(label, "jid", (r.json().get("data") or {}).get("_id"), "<JID>")


before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
try:
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, "ctest_analyticsadmin@example.org", "pw-contract-test-only"); a.is_staff = True; a.save()
    tok = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": "pw-contract-test-only"}, timeout=60).json()["token"]
    for l in ("mono", "svc"):
        H.setvar(l, "tok", tok)
    setup_target("mono", "a", "9999000141"); setup_target("svc", "b", "9999000142")
    ruser = next((str(u._id) for u in M.User.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), FAKE)
    J = lambda **k: (lambda label: {**k})    # noqa: E731
    T = "tok"
    from datetime import datetime, timedelta
    TODAY = datetime.now().strftime("%Y-%m-%d"); WEEK = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    print(f"monolith={MONO}  service={SVC}  (temp admin, owner without push token, property and project per target)\n")

    print("== read-only parity on REAL data (values never printed)")
    H.case("get_activities (admin)", "GET", "/api/get_activities", token_var=T, real=True)
    H.case("get_dashboard: default period", "POST", "/api/get_dashboard", J(), token_var=T, real=True)
    H.case("get_dashboard: explicit wide period", "POST", "/api/get_dashboard", J(from_date="2020-01-01", to_date="2030-12-31"), token_var=T, real=True)
    H.case("get_view_property: real user", "POST", "/cust_api/get_view_property", J(user_id=ruser), real=True)
    H.case("get_view_project: real user", "POST", "/cust_api/get_view_project", J(user_id=ruser), real=True)
    H.case("get_views_data: real user, default week", "POST", "/cust_api/get_views_data", J(user_id=ruser), real=True)
    H.case("get_views_data: real user, explicit", "POST", "/cust_api/get_views_data", J(user_id=ruser, start_date=WEEK, end_date=TODAY), real=True)

    print("\n== validation and refusals (nothing is stored)")
    H.case("add_view_property: empty", "POST", "/cust_api/add_view_property", J())
    H.case("add_view_property: missing customer", "POST", "/cust_api/add_view_property", lambda l: {"property_id": H.var(l, "pid"), "user_id": H.var(l, "uid")})
    H.case("add_view_project: empty", "POST", "/cust_api/add_view_project", J())
    H.case("get_view_property: no user", "POST", "/cust_api/get_view_property", J())
    H.case("get_view_property: user without views", "POST", "/cust_api/get_view_property", lambda l: {"user_id": H.var(l, "uid")})
    H.case("get_view_project: no user", "POST", "/cust_api/get_view_project", J())
    H.case("get_view_project: user without views", "POST", "/cust_api/get_view_project", lambda l: {"user_id": H.var(l, "uid")})
    H.case("get_views_data: no user", "POST", "/cust_api/get_views_data", J())
    H.case("get_views_data: bad date", "POST", "/cust_api/get_views_data", lambda l: {"user_id": H.var(l, "uid"), "start_date": "31-12-2020", "end_date": "x"})
    H.case("get_dashboard: bad dates", "POST", "/api/get_dashboard", J(from_date="nope", to_date="nope"), token_var=T)

    print("\n== view tracking on TEMPORARY data")
    vp = lambda l: {"property_id": H.var(l, "pid"), "user_id": H.var(l, "uid"), "customer_id": H.var(l, "uid")}  # noqa: E731
    H.case("add_view_property: valid", "POST", "/cust_api/add_view_property", vp)
    H.case("add_view_property: same viewer again is refused", "POST", "/cust_api/add_view_property", vp)
    H.case("get_view_property: owner sees the viewed property", "POST", "/cust_api/get_view_property", lambda l: {"user_id": H.var(l, "uid")})
    vj = lambda l: {"project_id": H.var(l, "jid"), "user_id": H.var(l, "uid"), "customer_id": H.var(l, "uid")}  # noqa: E731
    H.case("add_view_project: valid", "POST", "/cust_api/add_view_project", vj)
    H.case("add_view_project: same viewer again is refused", "POST", "/cust_api/add_view_project", vj)
    H.case("get_view_project: owner sees the viewed project", "POST", "/cust_api/get_view_project", lambda l: {"user_id": H.var(l, "uid")})
    H.case("get_views_data: owner, today's view counted", "POST", "/cust_api/get_views_data", lambda l: {"user_id": H.var(l, "uid"), "start_date": WEEK, "end_date": TODAY})
    H.case("get_dashboard: period containing the temporary properties", "POST", "/api/get_dashboard", J(from_date=WEEK, to_date=TODAY), token_var=T, real=True)
    H.case("get_activities: latest ten include the temporary ones", "GET", "/api/get_activities", token_var=T, real=True)
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    ids = [H.var(l, k) for l in ("mono", "svc") for k in ("uid", "pid", "jid")]
    deleted, skipped = cleanup_new_rows(TRACKED, before_ids, ids)
    for label in ("mono", "svc"):
        v = H.var(label, "uid")
        if v:
            M.User.objects.filter(_id=ObjectId(v)).delete()
    adm = DJ.objects.filter(username=admin_name).first()
    if adm:
        LoginRecord.objects.filter(user=adm).delete(); adm.delete()
    swept = 0
    from django.conf import settings
    for dp, _dn, fn in os.walk(str(settings.MEDIA_ROOT)):
        for name in fn:
            if name.startswith("ctest_"):
                os.remove(os.path.join(dp, name)); swept += 1
    after = model_counts()
    diff = {k: (before_counts[k], after.get(k)) for k in before_counts if before_counts[k] != after.get(k)}
    print(f"{chr(10)}temporary rows removed: {deleted or 'none'} | skipped (not demonstrably ours, NOT deleted): {skipped or 'none'} | test files swept from media: {swept}")
    print("row counts identical before/after for all %d models: %s%s" % (len(before_counts), "YES" if not diff else "NO", "" if not diff else f"  {diff}"))
    ok = H.finish(extra_ok=[not diff], shapes_path=sys.argv[sys.argv.index("--shapes") + 1] if "--shapes" in sys.argv else None)
    sys.exit(0 if ok else 1)
