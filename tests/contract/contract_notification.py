"""Contract test for the notification service (Phase 11): 3 routes (api/get_notifications, api/send_notification, DRF router api/notifications/),
monolith vs service, lock-step (see harness.py).

SAFETY: send_notification pushes to every user whose user_type is in `send_to`. The test therefore only ever uses a made-up user_type ('ctest_type')
carried by ONE temporary user that has NO push token; a send to a real user type is never made. Real data is only READ.

    docker cp tests/contract/harness.py tests/contract/contract_notification.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_notification.py [--shapes /tmp/notification.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord, Notification  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://notification:8000")
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, volatile={"id", "_id", "timestamp"})
TRACKED = [M.Notifications, Notification]
DJ = get_user_model()
admin_name = "ctest_notifadmin"
before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
temp_user = None
try:
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, "ctest_notifadmin@example.org", "pw-contract-test-only"); a.is_staff = True; a.save()
    tok = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": "pw-contract-test-only"}, timeout=60).json()["token"]
    for l in ("mono", "svc"):
        H.setvar(l, "tok", tok)
    M.User.objects.filter(mobile_number="9999000101").delete()
    temp_user = M.User.objects.create(full_name="ctest notif target", country_code="+91", mobile_number="9999000101", otp="4321", status="Verified", user_type="ctest_type", city="Ctestville")
    print(f"monolith={MONO}  service={SVC}  (temp admin + one temp user of type 'ctest_type' without a push token)\n")
    J = lambda **k: (lambda label: {**k})    # noqa: E731
    T = "tok"

    print("== read-only parity on REAL data (values never printed)")
    H.case("get_notifications", "GET", "/api/get_notifications", token_var=T, real=True)
    H.case("get_notifications: no token", "GET", "/api/get_notifications")
    H.case("router list: no token (refused)", "GET", "/api/notifications/")
    H.case("router list: admin token", "GET", "/api/notifications/", token_var=T, real=True, unordered=True)
    H.case("router list_notifications action", "GET", "/api/notifications/list_notifications/", token_var=T, real=True, unordered=True)
    H.case("router: unknown id", "GET", f"/api/notifications/{FAKE}/", token_var=T)

    print("\n== send_notification: validation and a send that reaches only the temporary user")
    H.case("send: empty body", "POST", "/api/send_notification", J(), token_var=T)
    H.case("send: missing message", "POST", "/api/send_notification", J(notification_title="ctest title"), token_var=T)
    H.case("send: no user of that type -> 404", "POST", "/api/send_notification", J(notification_title="ctest title", message="ctest message", send_to="ctest_nobody"), token_var=T)
    H.case("send: temp user type (no push token) -> 201", "POST", "/api/send_notification", J(notification_title="ctest title", message="ctest message", send_to="ctest_type"), token_var=T)
    H.case("get_notifications now lists them", "GET", "/api/get_notifications", token_var=T, real=True)

    print("\n== DRF router CRUD on a TEMPORARY row")

    def got(label, status, data):
        if isinstance(data, dict) and data.get("_id"):
            H.setvar(label, "nid", data["_id"], "<NID>")
    nid = lambda l: f"/api/notifications/{H.var(l, 'nid')}/"    # noqa: E731
    H.case("router create: invalid", "POST", "/api/notifications/", J(), token_var=T)
    H.case("router create", "POST", "/api/notifications/", J(title="ctest router title", message="ctest router message"), token_var=T, after=got)
    H.case("router retrieve", "GET", nid, token_var=T)
    H.case("router retrieve_notification action", "GET", lambda l: nid(l) + "retrieve_notification/", token_var=T)
    H.case("router update (PATCH)", "PATCH", nid, J(title="ctest router title v2"), token_var=T)
    H.case("router update (PUT, incomplete -> refused)", "PUT", nid, J(title="only title"), token_var=T)
    H.case("router list shows the temporary row", "GET", "/api/notifications/", token_var=T, real=True, unordered=True)
    H.case("router delete", "DELETE", nid, token_var=T)
    H.case("router retrieve after delete", "GET", nid, token_var=T)
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    ids = [H.var(l, "nid") for l in ("mono", "svc")] + ["ctest title", "ctest message", "ctest router"]
    deleted, skipped = cleanup_new_rows(TRACKED, before_ids, ids)
    if temp_user:
        temp_user.delete()
    adm = DJ.objects.filter(username=admin_name).first()
    if adm:
        LoginRecord.objects.filter(user=adm).delete(); adm.delete()
    after = model_counts()
    diff = {k: (before_counts[k], after.get(k)) for k in before_counts if before_counts[k] != after.get(k)}
    print(f"{chr(10)}temporary rows removed: {deleted or 'none'} | skipped (not demonstrably ours, NOT deleted): {skipped or 'none'}")
    print("row counts identical before/after for all %d models: %s%s" % (len(before_counts), "YES" if not diff else "NO", "" if not diff else f"  {diff}"))
    ok = H.finish(extra_ok=[not diff], shapes_path=sys.argv[sys.argv.index("--shapes") + 1] if "--shapes" in sys.argv else None)
    sys.exit(0 if ok else 1)
