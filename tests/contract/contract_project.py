"""Contract test for the project service (Phase 8): 27 routes, monolith vs service, lock-step (see harness.py).

Safety: all writes target TEMPORARY rows (prefix 'ctest', city 'Ctestville' so no real user can receive a push notification, owner without an FCM token).
Real data is only READ and never printed. Rows created during the run are removed only if they demonstrably reference the test's own temporary ids;
at the end every model's row count must equal its pre-run count and uploaded test files (names containing 'ctest') are swept from the media folder.

    docker cp tests/contract/harness.py tests/contract/contract_project.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_project.py [--shapes /tmp/project.shapes.json]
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

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://project:8000")
PASSWORD = "pw-contract-test-only"
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, regexes=[(r"(ctest_[a-z]+)_[A-Za-z0-9]{7}(\.png)", r"\1\2")])
DJ = get_user_model()
TRACKED = [M.Project, M.ProjectProperty, M.ProjectImage, M.FavoriteProjects, M.Advertisement, M.Activity, M.Counts, M.Notifications, M.ViewProject]
try:
    from Api.models import Notification as ApiNotification
    TRACKED.append(ApiNotification)
except Exception:   # noqa: BLE001
    pass


def setup_target(label, tag, mobile):
    admin_name = f"ctest_jadmin_{tag}"
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, f"{admin_name}@example.org", PASSWORD); a.is_staff = True; a.save()
    M.User.objects.filter(mobile_number=mobile).delete()
    u = M.User.objects.create(full_name=f"ctest builder {tag}", country_code="+91", mobile_number=mobile, otp="4321", status="Verified", user_type="Builder", city="Ctestville")
    H.setvar(label, "admin", admin_name, "<ADMIN>")
    H.setvar(label, "uid", str(u._id), "<UID>")
    H.setvar(label, "mobile", mobile, "<MOBILE>")
    H.setvar(label, "name", f"ctest builder {tag}", "<NAME>")
    r = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": PASSWORD}, timeout=60)   # DRF tokens are shared via the database
    H.setvar(label, "token", r.json().get("token"), "<TOKEN>")


def project_form(label, **over):
    f = {"user_id": H.var(label, "uid"), "project_name": "ctest project", "building_type": "Residential", "city_name": "Ctestville", "address": "1 Test Street",
         "connect_to_name": "Tester", "connect_to_no": "9999000011", "country": "India", "state": "Maharashtra", "zip_code": "411001", "mark_as_featured": "No"}
    f.update(over)
    return f


def got_project(label, status, data):
    pid = (data.get("data") or {}).get("_id") if isinstance(data, dict) else None
    if status == 201 and pid:
        H.setvar(label, "pid", pid, "<PID>")


def got_pp(label, status, data):
    if status == 201 and isinstance(data, dict) and data.get("property_id"):
        H.setvar(label, "ppid", data["property_id"], "<PPID>")


def got_fav(label, status, data):
    f = M.FavoriteProjects.objects.filter(user_id=H.var(label, "uid")).first()
    if f:
        H.setvar(label, "favid", str(f._id), "<FAVID>")


def got_adv(label, status, data):
    a = M.Advertisement.objects.filter(user_id=H.var(label, "uid")).first()
    if a:
        H.setvar(label, "advid", str(a._id), "<ADVID>")


ORPHAN = {"mono": "00000000000000000000000a", "svc": "00000000000000000000000b"}
before_counts = model_counts()
before_ids = snapshot_ids(TRACKED)
try:
    setup_target("mono", "a", "9999000051")
    setup_target("svc", "b", "9999000052")
    real = next((p for p in M.Project.objects.filter(deleted_at__isnull=True)[:30] if not (p.project_name or "").startswith("ctest")), None)
    rprop = next((p for p in M.Property.objects.filter(deleted_at__isnull=True)[:30] if not (p.property_name or "").startswith("ctest")), None)
    ruser = next((str(u._id) for u in M.User.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), FAKE)
    rpid = str(real._id) if real else FAKE
    rcity = (real.city_name if real else "Pune")
    rprop_id = str(rprop._id) if rprop else FAKE
    print(f"monolith={MONO}  service={SVC}  (temp builders/admins created; real project available: {bool(real)})\n")
    page = {"page": 1, "page_size": 5}
    J = lambda **k: (lambda label: {**k})    # noqa: E731

    print("== read-only parity on REAL data (compared in memory, values never printed)")
    for p in ("/api/top_developers", "/api/recently_posted_project"):
        H.case("legacy admin GET", "GET", p, real=True)
    if real:
        H.case("get_project_details", "POST", "/cust_api/get_project_details", J(project_id=rpid, user_id=ruser), real=True)
        H.case("get_project_property", "POST", "/cust_api/get_project_property", J(project_id=rpid), real=True)
    for name, path, body in [("get_project_list", "get_project_list", dict(user_id=ruser, **page)), ("get_project_list sorted", "get_project_list", dict(user_id=ruser, sort_by="price_low_to_high", **page)),
                             ("get_project_list_admin", "get_project_list_admin", dict(**page)), ("all_project_list", "all_project_list", dict(user_id=ruser, **page)),
                             ("my_project_search", "my_project_search", dict(user_id=ruser, search_keyword="a", **page)), ("my_project_filter", "my_project_filter", dict(user_id=ruser, city_name=rcity)),
                             ("my_project_search_filter", "my_project_search_filter", dict(user_id=ruser, search_keyword="", **page)),
                             ("my_project_search_filter_admin", "my_project_search_filter_admin", dict(user_id=ruser, search_keyword="", **page)),
                             ("get_favorite_projects", "get_favorite_projects", dict(user_id=ruser, **page)), ("agent_project_list", "agent_project_list", dict(user_id=ruser, **page)),
                             ("get_advertisement", "get_advertisement", dict(user_id=ruser, **page))]:
        H.case(name, "POST", f"/cust_api/{path}", J(**body), real=True)

    print("\n== validation and unknown-id behaviour (nothing is created or changed)")
    E = J
    H.case("post_project: empty body", "POST", "/cust_api/post_project", E())
    H.case("edit_project: unknown project", "POST", "/cust_api/edit_project", E(project_id=FAKE, project_name="x"))
    H.case("delete_project: missing id", "DELETE", "/cust_api/delete_project", E())
    H.case("delete_project: unknown id", "DELETE", "/cust_api/delete_project", E(project_id=FAKE))
    H.case("get_project_details: missing id", "POST", "/cust_api/get_project_details", E())
    H.case("get_project_details: unknown id", "POST", "/cust_api/get_project_details", E(project_id=FAKE, user_id=FAKE))
    H.case("add_project_property: missing project", "POST", "/cust_api/add_project_property", E())
    H.case("add_project_property: unknown project", "POST", "/cust_api/add_project_property", E(project_id=FAKE, area="1", price="1"))
    H.case("remove_project_property: unknown", "DELETE", "/cust_api/remove_project_property", E(project_property_id=FAKE))
    # the monolith stores the favourite BEFORE it checks the user exists (existing bug: orphan row + 404), so each target gets its own fake ids
    H.case("add_favorite_project: unknown user+project (stores an orphan row, then 404)", "POST", "/cust_api/add_favorite_project", lambda l: {"user_id": ORPHAN[l], "project_id": ORPHAN[l]})
    H.case("remove_favorite_project: unknown", "DELETE", "/cust_api/remove_favorite_project", E(favorite_id=FAKE))
    H.case("change_project_status: missing", "POST", "/cust_api/change_project_status", E())
    H.case("change_project_status: unknown project", "POST", "/cust_api/change_project_status", E(Project_id=FAKE, user_id=FAKE, available_status="Sold"))
    H.case("add_advertisement: empty body", "POST", "/cust_api/add_advertisement", E(), files=lambda l: {})
    H.case("update_advertisement: unknown", "POST", "/cust_api/update_advertisement", E(user_id=FAKE, advertisement_id=FAKE))
    H.case("delete_advertisement: unknown", "DELETE", "/cust_api/delete_advertisement", E(user_id=FAKE, advertisement_id=FAKE))
    H.case("update_project_status (admin): unknown", "POST", "/api/update_project_status", E(project_id=FAKE, admin_approval="Approved"), token_var="token")
    H.case("update_developer_status (admin): unknown", "POST", "/api/update_developer_status", E(user_id=FAKE, approval_status="Approved", priority_count=1), token_var="token")

    print("\n== lifecycle of a TEMPORARY project (create -> read -> list -> edit -> status -> approve -> unit -> favourite -> advertisement -> delete)")
    H.case("post_project: valid", "POST", "/cust_api/post_project", lambda l: project_form(l), after=got_project)
    H.case("get_project_details: temp project", "POST", "/cust_api/get_project_details", lambda l: {"project_id": H.var(l, "pid"), "user_id": H.var(l, "uid")})
    H.case("get_project_list: temp builder", "POST", "/cust_api/get_project_list", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("all_project_list: temp builder", "POST", "/cust_api/all_project_list", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("my_project_search_filter: temp builder", "POST", "/cust_api/my_project_search_filter", lambda l: {"user_id": H.var(l, "uid"), "search_keyword": "ctest", **page})
    H.case("agent_project_list: temp builder", "POST", "/cust_api/agent_project_list", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("edit_project: rename", "POST", "/cust_api/edit_project", lambda l: {"project_id": H.var(l, "pid"), "project_name": "ctest project renamed"})
    H.case("change_project_status: Sold", "POST", "/cust_api/change_project_status", lambda l: {"Project_id": H.var(l, "pid"), "user_id": H.var(l, "uid"), "available_status": "Sold"})
    H.case("update_project_status (admin): Approved", "POST", "/api/update_project_status", lambda l: {"project_id": H.var(l, "pid"), "admin_approval": "Approved"}, token_var="token")
    H.case("add_project_property: valid unit", "POST", "/cust_api/add_project_property", lambda l: {"project_id": H.var(l, "pid"), "area": "900", "price": "4500000"}, after=got_pp)
    H.case("get_project_property: temp project", "POST", "/cust_api/get_project_property", lambda l: {"project_id": H.var(l, "pid")})
    H.case("remove_project_property: temp unit", "DELETE", "/cust_api/remove_project_property", lambda l: {"project_property_id": H.var(l, "ppid")})
    H.case("add_favorite_project: temp", "POST", "/cust_api/add_favorite_project", lambda l: {"user_id": H.var(l, "uid"), "project_id": H.var(l, "pid")}, after=got_fav)
    H.case("get_favorite_projects: temp user", "POST", "/cust_api/get_favorite_projects", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("remove_favorite_project: temp", "DELETE", "/cust_api/remove_favorite_project", lambda l: {"favorite_id": H.var(l, "favid")})
    H.case("add_advertisement: valid (2 images)", "POST", "/cust_api/add_advertisement",
           lambda l: {"user_id": H.var(l, "uid"), "adv_name": "ctest advert", "adv_time": "10", "property_id": rprop_id},
           files=lambda l: {"adv_large_image": ("ctest_large.png", PNG, "image/png"), "adv_mobile_image": ("ctest_mobile.png", PNG, "image/png")}, after=got_adv)
    H.case("get_advertisement: temp user", "POST", "/cust_api/get_advertisement", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("delete_advertisement: temp", "DELETE", "/cust_api/delete_advertisement", lambda l: {"user_id": H.var(l, "uid"), "advertisement_id": H.var(l, "advid")})
    H.case("delete_project: temp", "DELETE", "/cust_api/delete_project", lambda l: {"project_id": H.var(l, "pid")})
    H.case("get_project_details after delete", "POST", "/cust_api/get_project_details", lambda l: {"project_id": H.var(l, "pid"), "user_id": H.var(l, "uid")})
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    temp_ids = [H.var(l, k) for l in ("mono", "svc") for k in ("uid", "pid", "ppid", "favid", "advid")] + list(ORPHAN.values())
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
