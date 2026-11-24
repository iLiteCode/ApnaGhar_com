"""Log-only JWT check through the REAL gateway. Needs JWT_SIGNING_KEY in the environment of BOTH the auth-user container and this script.
Uses only temporary users (prefix 'ctest', stored OTP = no SMS) and proves the database is unchanged afterwards.
    docker exec -e JWT_SIGNING_KEY=<same key> apnaghar-backend-1 python /app/jwt_log_only_check.py"""
import os
import sys

sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "docker_settings")
import django  # noqa: E402

django.setup()
import jwt  # noqa: E402
import requests  # noqa: E402
from django.apps import apps  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord  # noqa: E402
from RealEstateApp_Api.models import Activity, Counts, PlanPurchase, User as Cust  # noqa: E402

GATEWAY = os.environ.get("GATEWAY", "http://nginx:8000")
KEY = os.environ["JWT_SIGNING_KEY"]
DJ = get_user_model()
H = {"Content-Type": "application/json", "Host": "localhost:8000"}
res = []


def check(name, ok, detail=""):
    res.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + name + (f"   [{detail}]" if detail else ""))


def counts():
    out = {}
    for m in apps.get_models():
        try:
            out[m._meta.label] = m.objects.count()
        except Exception:   # noqa: BLE001
            out[m._meta.label] = "n/a"
    return out


before = counts()
cust = admin = None
try:
    DJ.objects.filter(username="ctest_admin_jwt").delete()
    admin = DJ.objects.create_user("ctest_admin_jwt", "ctest_admin_jwt@example.org", "pw-contract-test-only"); admin.is_staff = True; admin.save()
    Cust.objects.filter(mobile_number="9999000021").delete()
    cust = Cust.objects.create(full_name="ctest jwt", country_code="+91", mobile_number="9999000021", otp="4321", status="Verified", user_type=Cust._meta.get_field("user_type").choices[0][0])

    r = requests.post(GATEWAY + "/cust_api/user_login", json={"mobile_number": "9999000021", "otp": "4321", "country_code": "+91"}, headers=H, timeout=60)
    token = r.headers.get("X-ApnaGhar-JWT")
    check("customer login: HTTP 200 and a JWT arrives in the X-ApnaGhar-JWT header", r.status_code == 200 and bool(token), f"{r.status_code}")
    check("customer login: JSON body unchanged (no jwt key added, same keys as before)", set(r.json()) == {"status", "message", "user"}, str(sorted(r.json())))
    claims = jwt.decode(token, KEY, algorithms=["HS256"], issuer="apnaghar-auth-user")
    check("customer JWT claims: sub = user id, role = customer, expires in the future", claims["sub"] == str(cust._id) and claims["role"] == "customer" and claims["exp"] > claims["iat"])

    r = requests.post(GATEWAY + "/api/login/", json={"username": "ctest_admin_jwt", "password": "pw-contract-test-only"}, headers=H, timeout=60)
    atoken = r.headers.get("X-ApnaGhar-JWT")
    check("admin login: token body unchanged and a JWT header is issued", r.status_code == 200 and list(r.json()) == ["token"] and bool(atoken))
    aclaims = jwt.decode(atoken, KEY, algorithms=["HS256"], issuer="apnaghar-auth-user")
    check("admin JWT claims: sub = username, role = admin", aclaims["sub"] == "ctest_admin_jwt" and aclaims["role"] == "admin")

    r = requests.post(GATEWAY + "/cust_api/user_login", json={"mobile_number": "9999000021", "otp": "0000", "country_code": "+91"}, headers=H, timeout=60)
    check("failed login issues NO jwt", r.status_code == 400 and "X-ApnaGhar-JWT" not in r.headers, f"{r.status_code}")

    ok_call = requests.post(GATEWAY + "/cust_api/get_profile", json={"user_id": str(cust._id)}, headers={**H, "Authorization": "Bearer " + token}, timeout=60)
    bad_call = requests.post(GATEWAY + "/cust_api/get_profile", json={"user_id": str(cust._id)}, headers={**H, "Authorization": "Bearer " + token[:-4] + "XXXX"}, timeout=60)
    none_call = requests.post(GATEWAY + "/cust_api/get_profile", json={"user_id": str(cust._id)}, headers=H, timeout=60)
    check("valid Bearer JWT: request succeeds", ok_call.status_code == 200)
    check("TAMPERED Bearer JWT: still NOT rejected (log-only mode), identical answer", bad_call.status_code == 200 and bad_call.json() == ok_call.json())
    check("no Authorization header at all: unchanged behaviour (existing frontends keep working)", none_call.status_code == 200 and none_call.json() == ok_call.json())

    r = requests.post(GATEWAY + "/cust_api/get_offer", json={}, headers=H, timeout=60)
    check("a route NOT migrated (monolith) is unaffected and issues no JWT", r.status_code == 200 and "X-ApnaGhar-JWT" not in r.headers)
    check("every response carries an X-Request-ID correlation header", bool(ok_call.headers.get("X-Request-ID")), ok_call.headers.get("X-Request-ID", "")[:8] + "...")
finally:
    for model in (Counts, PlanPurchase, Activity):
        try:
            if cust:
                model.objects.filter(user_id=cust._id).delete()
        except Exception:   # noqa: BLE001
            pass
    if cust:
        cust.delete()
    if admin:
        LoginRecord.objects.filter(user=admin).delete()
        admin.delete()
    after = counts()
    diff = {k: (before[k], after.get(k)) for k in before if before[k] != after.get(k)}
    check("database row counts identical before/after (temp rows removed)", not diff, str(diff) if diff else f"{len(before)} models")
    print("\n%d/%d checks passed" % (sum(res), len(res)))
    sys.exit(0 if all(res) else 1)
