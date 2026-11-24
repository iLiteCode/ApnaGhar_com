"""Contract test for the auth-user service (Phase 5).

For every one of the 20 auth-user routes the SAME request is sent, in lock-step, to the monolith and to the auth-user service, and
status code + JSON body (after masking per-target ids / tokens / timestamps) must be identical.

Safety rules (this test must never harm real data):
  * mutating requests only ever target TEMPORARY users created here (prefix 'ctest'); a stored OTP on those users means NO SMS is sent;
  * real users/properties are only READ (and their data is compared in memory, never printed or saved);
  * at the end every model's row count must equal its count before the run (proof of no side effects), then the temp rows are removed.

Run inside the backend container (it needs the docker network and the ORM):
    docker cp tests/contract/contract_auth_user.py apnaghar-backend-1:/app/contract_auth_user.py
    docker exec apnaghar-backend-1 python /app/contract_auth_user.py [--shapes /tmp/auth_user.shapes.json]
"""
import json
import os
import sys
import traceback

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "docker_settings")
import django  # noqa: E402

django.setup()
import requests  # noqa: E402
from django.apps import apps  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://auth-user:8000")
PASSWORD = "pw-contract-test-only"
OTP = "4321"
FAKE_ID = "000000000000000000000000"
VOLATILE = {"favorite_id", "created_at", "updated_at", "last_login", "date_joined", "login_time", "deleted_at", "token", "key", "last_updated", "created"}
from RealEstateApp_Api.models import Counts, PlanPurchase, Activity, Favorite, User as Cust  # noqa: E402
from Api.models import LoginRecord  # noqa: E402

DJ = get_user_model()
results, shapes = [], {}


def counts():
    out = {}
    for m in apps.get_models():
        try:
            out[m._meta.label] = m.objects.count()
        except Exception:   # noqa: BLE001
            out[m._meta.label] = "n/a"
    return out


def make_context(tag, mobile):
    admin_name = f"ctest_admin_{tag}"
    DJ.objects.filter(username=admin_name).delete()
    admin = DJ.objects.create_user(admin_name, f"{admin_name}@example.org", PASSWORD)
    admin.is_staff = True
    admin.save()
    Cust.objects.filter(mobile_number=mobile).delete()
    choice = Cust._meta.get_field("user_type").choices
    cust = Cust.objects.create(full_name=f"ctest customer {tag}", country_code="+91", mobile_number=mobile, otp=OTP, status="Verified",
                               user_type=(choice[0][0] if choice else "Buyer"))
    return {"tag": tag, "admin": admin_name, "mobile": mobile, "uid": str(cust._id), "token": None}


def mask(obj, ctx=None):
    """Replace the identifiers of BOTH temp users with the same placeholders (so lists that contain both compare equal); drop volatile keys."""
    swap = {}
    for c in (A, B):
        if c:
            swap.update({c["uid"]: "<UID>", c["mobile"]: "<MOBILE>", c["admin"]: "<ADMIN>", f"ctest customer {c['tag']}": "<NAME>", f"{c['admin']}@example.org": "<EMAIL>"})
            if c["token"]:
                swap[c["token"]] = "<TOKEN>"
    if isinstance(obj, dict):
        return {k: mask(v) for k, v in obj.items() if k not in VOLATILE}
    if isinstance(obj, list):
        return [mask(v) for v in obj]
    if isinstance(obj, str):
        for a, b in swap.items():
            obj = obj.replace(a, b)
        return obj
    return obj


def shape(v):
    if isinstance(v, dict):
        return {k: shape(x) for k, x in sorted(v.items())}
    if isinstance(v, list):
        return [shape(v[0])] if v else []
    return type(v).__name__


def call(base, method, path, ctx, body=None, auth=False, real=False):
    headers = {"Content-Type": "application/json", "Host": "localhost:8000"}   # what both would see behind the gateway
    if auth and ctx["token"]:
        headers["Authorization"] = f"Token {ctx['token']}"
    r = requests.request(method, base + path, json=body, headers=headers, timeout=60)
    try:
        data = r.json()
    except ValueError:
        data = {"__non_json__": r.text[:80]}
    return r.status_code, data


def case(name, method, path, build=None, auth=False, real=False, after=None):
    """build(ctx) -> request body. `real` = compares data of a real user: nothing about the body is printed on failure."""
    out = {}
    for label, base, ctx in (("mono", MONO, A), ("svc", SVC, B)):
        body = build(ctx) if build else None
        out[label] = call(base, method, path, ctx, body, auth, real)
        if after:
            after(ctx, out[label])
    (sa, da), (sb, db) = out["mono"], out["svc"]
    ma, mb = mask(da, A), mask(db, B)
    ok = sa == sb and ma == mb
    results.append(ok)
    note = ""
    if not ok:
        note = "   status differs" if sa != sb else ("   body differs (values hidden)" if real else f"   mono={json.dumps(ma)[:160]} svc={json.dumps(mb)[:160]}")
    print(f"{'PASS' if ok else 'FAIL'}  {method:6} {path:34} {name:52} [{sa} vs {sb}]{note}")
    shapes[f"{method} {path} :: {name}"] = {"status": sa, "shape": shape(da)}


def set_token(ctx, resp):
    status, data = resp
    if status == 200 and isinstance(data, dict) and data.get("token"):
        ctx["token"] = data["token"]


before = counts()
A = B = None
real_uid = real_mobile = None
try:
    A, B = make_context("a", "9999000011"), make_context("b", "9999000012")
    # djongo cannot translate exclude(startswith=...), so the real user is picked in Python
    real = next((u for u in Cust.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), None)
    real_uid, real_mobile = (str(real._id), real.mobile_number) if real else (None, None)
    print(f"monolith={MONO}  service={SVC}  (temp users a/b created; real user available: {bool(real)})\n")

    print("== admin (legacy Api app, Django users + DRF Token)")
    case("wrong credentials", "POST", "/api/login/", lambda c: {"username": c["admin"], "password": "nope"})
    case("missing fields", "POST", "/api/login/", lambda c: {})
    case("valid login returns a token", "POST", "/api/login/", lambda c: {"username": c["admin"], "password": PASSWORD}, after=set_token)
    case("profile with token", "GET", "/api/profile/", auth=True)
    case("profile without token", "GET", "/api/profile/")
    case("get_users with token (real data)", "POST", "/api/get_users", lambda c: {}, auth=True, real=True)
    case("get_users without token", "POST", "/api/get_users", lambda c: {})
    case("update_user_status unknown user", "POST", "/api/update_user_status", lambda c: {"user_id": FAKE_ID, "status": "Verified"}, auth=True)
    case("change-password wrong old password", "PUT", "/api/change-password/", lambda c: {"old_password": "wrong", "new_password": "x" * 12}, auth=True)
    case("change-password without token", "PUT", "/api/change-password/", lambda c: {"old_password": "a", "new_password": "b"})
    case("Customer router list", "GET", "/Customer/", auth=True)
    case("logout with token", "POST", "/api/logout/", auth=True)
    case("logout again (token gone)", "POST", "/api/logout/", auth=True)

    print("\n== customer (RealEstateApp_Api, user_id in body)")
    case("register: empty body", "POST", "/cust_api/register_user", lambda c: {})
    case("register: invalid mobile (rejected, nothing created)", "POST", "/cust_api/register_user", lambda c: {"full_name": "ctest x", "mobile_number": "123", "country_code": "+91"})
    case("generate-otp: empty body (no SMS)", "POST", "/cust_api/generate-otp", lambda c: {})
    case("generate-login-otp: empty body (no SMS)", "POST", "/cust_api/generate-login-otp", lambda c: {})
    case("verify-otp: empty body", "POST", "/cust_api/verify-otp", lambda c: {})
    case("user_login: empty body", "POST", "/cust_api/user_login", lambda c: {})
    case("user_login: unknown mobile", "POST", "/cust_api/user_login", lambda c: {"mobile_number": "9999000099", "otp": "1234", "country_code": "+91"})
    case("user_login: wrong otp", "POST", "/cust_api/user_login", lambda c: {"mobile_number": c["mobile"], "otp": "0000", "country_code": "+91"})
    case("user_login: correct otp (temp user)", "POST", "/cust_api/user_login", lambda c: {"mobile_number": c["mobile"], "otp": OTP, "country_code": "+91"})
    case("get_profile: unknown user", "POST", "/cust_api/get_profile", lambda c: {"user_id": FAKE_ID})
    case("get_profile: temp user", "POST", "/cust_api/get_profile", lambda c: {"user_id": c["uid"]})
    case("get_profile_by_number: unknown", "POST", "/cust_api/get_profile_by_number", lambda c: {"mobile_number": "9999000098"})
    case("get_profile_by_number: temp user", "POST", "/cust_api/get_profile_by_number", lambda c: {"mobile_number": c["mobile"]})
    case("edit_profile: unknown user", "POST", "/cust_api/edit_profile", lambda c: {"user_id": FAKE_ID, "full_name": "x"})
    case("edit_profile: temp user", "POST", "/cust_api/edit_profile", lambda c: {"user_id": c["uid"], "full_name": f"ctest customer {c['tag']}", "city": "Testville"})
    case("add_to_favorite: unknown property", "POST", "/cust_api/add_to_favorite", lambda c: {"user_id": c["uid"], "property_id": FAKE_ID})
    case("remove_from_favorite: unknown", "DELETE", "/cust_api/remove_from_favorite", lambda c: {"user_id": c["uid"], "property_id": FAKE_ID})
    case("get_favorite_properties: temp user", "POST", "/cust_api/get_favorite_properties", lambda c: {"user_id": c["uid"]})
    case("delete_user: unknown", "POST", "/cust_api/delete_user", lambda c: {"user_id": FAKE_ID})
    case("restore_user: unknown", "POST", "/cust_api/restore_user", lambda c: {"user_id": FAKE_ID})
    case("delete_user: temp user (soft delete)", "POST", "/cust_api/delete_user", lambda c: {"user_id": c["uid"]})
    case("restore_user: temp user", "POST", "/cust_api/restore_user", lambda c: {"user_id": c["uid"]})
    if real_uid:
        print("\n== read-only parity on REAL data (compared in memory, values never printed)")
        case("get_profile: real user", "POST", "/cust_api/get_profile", lambda c: {"user_id": real_uid}, real=True)
        case("get_profile_by_number: real user", "POST", "/cust_api/get_profile_by_number", lambda c: {"mobile_number": real_mobile}, real=True)
        case("get_favorite_properties: real user", "POST", "/cust_api/get_favorite_properties", lambda c: {"user_id": real_uid}, real=True)
except Exception:   # noqa: BLE001
    traceback.print_exc()
    results.append(False)
finally:
    # remove ONLY the temporary rows this run created
    removed = {}
    for ctx in (A, B):
        if not ctx:
            continue
        try:
            u = Cust.objects.filter(mobile_number=ctx["mobile"]).first()
            if u:
                for model in (Counts, PlanPurchase, Activity, Favorite):
                    try:
                        n = model.objects.filter(user_id=u._id).count()
                        model.objects.filter(user_id=u._id).delete()
                        removed[model.__name__] = removed.get(model.__name__, 0) + n
                    except Exception:   # noqa: BLE001
                        pass
                u.delete()
            adm = DJ.objects.filter(username=ctx["admin"]).first()
            if adm:
                n = LoginRecord.objects.filter(user=adm).count()
                LoginRecord.objects.filter(user=adm).delete()
                removed["LoginRecord"] = removed.get("LoginRecord", 0) + n
                adm.delete()
        except Exception:   # noqa: BLE001
            traceback.print_exc()
    after_counts = counts()
    diff = {k: (before[k], after_counts[k]) for k in before if before[k] != after_counts.get(k)}
    print(f"\ntemporary rows removed: {removed or 'none'}")
    print("row counts identical before/after for all %d models: %s%s" % (len(before), "YES" if not diff else "NO", "" if not diff else f"  {diff}"))
    results.append(not diff)
    if "--shapes" in sys.argv:
        path = sys.argv[sys.argv.index("--shapes") + 1]
        json.dump(shapes, open(path, "w"), indent=1, sort_keys=True)
        print("response shapes (no values) written to", path)
    print("\n%d/%d checks passed" % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)
