"""Contract test for the billing service (Phase 10): 18 routes, monolith vs service, lock-step (see harness.py).

MONEY RULES honoured here: Razorpay is NEVER contacted. No order is created with real or fake keys, no payment is made. The signature checks use
HMAC vectors computed locally with FAKE secrets that are written to the (empty) configuration for the duration of the test and removed afterwards.
If any razorpay:* configuration row already exists (real keys saved by an admin), the signature section is SKIPPED and the keys are never touched.

Each target gets its own TEMPORARY customer (prefix 'ctest', city 'Ctestville', no FCM token), plan and purchase. The real DynamicPricingKeys row is only
READ; the write path is exercised on a temporary row. Everything created is removed only if it references the test's ids; every model's row count must
equal its pre-run count.

    docker cp tests/contract/harness.py tests/contract/contract_billing.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_billing.py [--shapes /tmp/billing.shapes.json]
"""
import hashlib
import hmac
import json
import os
import sys
import time
import traceback

sys.path.insert(0, "/app")
from harness import PNG, Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import DynamicPricingKeys, LoginRecord  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402
from RealEstateApp_Api import config_manager as CM  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://billing:8000")
FAKE = "000000000000000000000000"
FAKE_KEY_ID, FAKE_SECRET, FAKE_WEBHOOK = "rzp_test_ctestFAKEid0001", "ctest-fake-key-secret-not-real", "ctest-fake-webhook-secret"
H = Harness(MONO, SVC, volatile={"id", "_id", "plan_purchase_date", "plan_start_date", "plan_expiry_date", "timestamp"},
            regexes=[(r"(ctest_[a-z]+)_[A-Za-z0-9]{7}(\.png)", lambda m: m.group(1) + m.group(2))])
TRACKED = [M.SubscriptionPlan, M.PlanPurchase, M.Counts, M.Activity, DynamicPricingKeys, CM.ApiConfiguration, CM.RazorpayWebhookEvent, CM.ConfigurationAuditLog]
DJ = get_user_model()


def sign(order, payment, secret):
    return hmac.new(secret.encode(), f"{order}|{payment}".encode(), hashlib.sha256).hexdigest()


def raw_post(base, path, raw, signature=None, event_id=None):
    h = {"Host": "localhost:8000", "Content-Type": "application/json"}
    if signature is not None:
        h["X-Razorpay-Signature"] = signature
    if event_id:
        h["X-Razorpay-Event-Id"] = event_id
    r = requests.post(base + path, data=raw, headers=h, timeout=60)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {"__non_json__": r.text[:60]}


def check(name, ok, detail=""):
    H.results.append(bool(ok))
    print(("PASS  " if ok else "FAIL  ") + f"{name}" + (f"   [{detail}]" if detail else ""))


def setup_target(label, tag, mobile):
    M.User.objects.filter(mobile_number=mobile).delete()
    u = M.User.objects.create(full_name=f"ctest buyer {tag}", country_code="+91", mobile_number=mobile, otp="4321", status="Verified", user_type="Owner", city="Ctestville")
    H.setvar(label, "uid", str(u._id), "<USER>"); H.setvar(label, "uname", f"ctest buyer {tag}", "<UNAME>")


def plan_form(label, **over):
    f = {"plan_name": "ctest plan", "category_type": "Post Properties", "features": "ctest feature", "plan_price": "1000", "validity": "1", "validity_unit": "Month",
         "offer_percentage": "10", "description": "ctest description", "no_of_units": "5", "status": "Active"}
    f.update(over); return f


def got_plan(label, status, data):
    d = (data or {}).get("data") or {}
    if status == 201 and d.get("_id"):
        H.setvar(label, "plan", d["_id"], "<PLAN>")


def got_purchase(label, status, data):
    p = M.PlanPurchase.objects.filter(user_id=H.var(label, "uid")).order_by("-_id").first()
    if p:
        H.setvar(label, "pp", str(p._id), "<PURCHASE>")


def got_key(label, status, data):
    d = (data or {}).get("data") or {}
    if d.get("_id"):
        H.setvar(label, "dkey", d["_id"], "<DKEY>")


before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
admin_name = "ctest_billadmin"
wrote_cfg = False
try:
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, "ctest_billadmin@example.org", "pw-contract-test-only"); a.is_staff = True; a.save()
    tok = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": "pw-contract-test-only"}, timeout=60).json()["token"]
    for l in ("mono", "svc"):
        H.setvar(l, "tok", tok)
    setup_target("mono", "a", "9999000091"); setup_target("svc", "b", "9999000092")
    ruser = next((str(u._id) for u in M.User.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), FAKE)
    print(f"monolith={MONO}  service={SVC}  (temp customer + plan per target; Razorpay is never contacted)\n")
    J = lambda **k: (lambda label: {**k})    # noqa: E731
    T = "tok"

    print("== read-only parity on REAL data (values never printed)")
    H.case("get_plans (admin)", "GET", "/api/get_plans", token_var=T, real=True, unordered=True)
    H.case("get_subscription_plans (customer)", "GET", "/cust_api/get_subscription_plans", real=True, unordered=True)
    H.case("get_dynamic_pricing_keys", "GET", "/api/get_dynamic_pricing_keys", token_var=T, real=True, unordered=True)
    H.case("plan_purchase_history (admin, all)", "GET", "/api/plan_purchase_history", token_var=T, real=True, unordered=True)
    H.case("Plan_purchased_History: real user", "POST", "/cust_api/Plan_purchased_History", J(user_id=ruser), real=True, unordered=True)
    H.case("get_user_property_count", "GET", "/cust_api/get_user_property_count", real=True)
    H.case("get_plans: no token", "GET", "/api/get_plans")

    print("\n== validation and refusals (nothing is created)")
    H.case("get_plan_details: no id", "POST", "/api/get_plan_details", J(), token_var=T)
    H.case("get_plan_details: invalid id", "POST", "/api/get_plan_details", J(plan_id="not-an-id"), token_var=T)
    H.case("get_plan_details: unknown id", "POST", "/api/get_plan_details", J(plan_id=FAKE), token_var=T)
    H.case("update_plan: no id", "POST", "/api/update_plan", J(), token_var=T)
    H.case("update_plan: invalid id", "POST", "/api/update_plan", J(plan_id="zzz"), token_var=T)
    H.case("update_plan: unknown id", "POST", "/api/update_plan", J(plan_id=FAKE), token_var=T)
    H.case("delete_plan: no id", "DELETE", "/api/delete_plan", J(), token_var=T)
    H.case("delete_plan: invalid id", "DELETE", "/api/delete_plan", J(plan_id="zzz"), token_var=T)
    H.case("delete_plan: unknown id", "DELETE", "/api/delete_plan", J(plan_id=FAKE), token_var=T)
    H.case("add_plan: empty body", "POST", "/api/add_plan", J(), token_var=T)
    H.case("add_plan: bad validity unit / price", "POST", "/api/add_plan", lambda l: plan_form(l, plan_price="abc", validity_unit="Fortnight"), files=lambda l: {}, token_var=T)
    H.case("add_dynamic_pricing_keys: invalid key id", "POST", "/api/add_dynamic_pricing_keys", J(key_id="zzz", keys="x"), token_var=T)
    H.case("add_dynamic_pricing_keys: unknown key id", "POST", "/api/add_dynamic_pricing_keys", J(key_id=FAKE, keys="x"), token_var=T)
    H.case("purchase_plan: unknown plan", "POST", "/cust_api/purchase_plan", lambda l: {"user_id": H.var(l, "uid"), "plan_auto_id": FAKE})
    H.case("purchase_plan: empty body", "POST", "/cust_api/purchase_plan", J())
    H.case("Plan_purchased_History: no purchases", "POST", "/cust_api/Plan_purchased_History", lambda l: {"user_id": H.var(l, "uid")})
    H.case("update_plan_status: unknown purchase", "POST", "/cust_api/update_plan_status", J(plan_purchased_auto_id=FAKE, plan_status="Active"))
    H.case("create_razorpay_order: missing fields", "POST", "/cust_api/create_razorpay_order", J())
    H.case("create_razorpay_order: unknown plan", "POST", "/cust_api/create_razorpay_order", lambda l: {"user_id": H.var(l, "uid"), "plan_auto_id": FAKE})
    H.case("verify_payment: missing parameters", "POST", "/cust_api/verify_payment", J(razorpay_order_id="order_x"))
    H.case("verify_payment: forged signature", "POST", "/cust_api/verify_payment", J(razorpay_order_id="order_ctest", razorpay_payment_id="pay_ctest", razorpay_signature="0" * 64))
    H.case("add_count: not valid", "POST", "/cust_api/add_count", J())
    H.case("razorpay_webhook: unsigned body", "POST", "/cust_api/razorpay_webhook", J(event="x"))

    print("\n== plan lifecycle (admin) on a TEMPORARY plan: add -> details -> list -> update -> purchase -> history -> status -> delete")
    H.case("add_plan (with image)", "POST", "/api/add_plan", lambda l: plan_form(l), files=lambda l: {"plan_image": ("ctest_plan.png", PNG, "image/png")}, token_var=T, after=got_plan)
    H.case("get_plan_details", "POST", "/api/get_plan_details", lambda l: {"plan_id": H.var(l, "plan")}, token_var=T)
    H.case("update_plan: price and offer recompute the final price", "POST", "/api/update_plan", lambda l: {"plan_id": H.var(l, "plan"), "plan_price": "2000", "offer_percentage": "25", "plan_name": "ctest plan v2"}, token_var=T)
    H.case("update_plan: bad price", "POST", "/api/update_plan", lambda l: {"plan_id": H.var(l, "plan"), "plan_price": "abc"}, token_var=T)
    H.case("get_plan_details after update", "POST", "/api/get_plan_details", lambda l: {"plan_id": H.var(l, "plan")}, token_var=T)
    H.case("create_razorpay_order: payments not configured -> controlled 503 (no network)", "POST", "/cust_api/create_razorpay_order", lambda l: {"user_id": H.var(l, "uid"), "plan_auto_id": H.var(l, "plan")})
    H.case("add_count: creates the quota row", "POST", "/cust_api/add_count", lambda l: {"user_id": H.var(l, "uid"), "free_view_count": 3, "free_post_count": 2})
    H.case("add_count: adds to the existing row", "POST", "/cust_api/add_count", lambda l: {"user_id": H.var(l, "uid"), "free_view_count": 1, "paid_post_count": 4})
    H.case("purchase_plan (first: starts now, sets quota)", "POST", "/cust_api/purchase_plan",
           lambda l: {"user_id": H.var(l, "uid"), "plan_auto_id": H.var(l, "plan"), "plan_name": "ctest plan v2", "user_name": H.var(l, "uname"), "payment_mode": "Test",
                      "transaction_id": "ctest_txn_1", "transaction_status": "Success", "no_of_units": "5"}, after=got_purchase)
    H.case("purchase_plan (second: scheduled Pending)", "POST", "/cust_api/purchase_plan",
           lambda l: {"user_id": H.var(l, "uid"), "plan_auto_id": H.var(l, "plan"), "plan_name": "ctest plan v2", "user_name": H.var(l, "uname"), "payment_mode": "Test",
                      "transaction_id": "ctest_txn_2", "transaction_status": "Success", "no_of_units": "5"})
    H.case("Plan_purchased_History: customer (2 rows)", "POST", "/cust_api/Plan_purchased_History", lambda l: {"user_id": H.var(l, "uid")}, unordered=True)
    H.case("plan_purchase_history (admin) still answers", "GET", "/api/plan_purchase_history", token_var=T, real=True, unordered=True)
    H.case("update_plan_status", "POST", "/cust_api/update_plan_status", lambda l: {"plan_purchased_auto_id": H.var(l, "pp"), "plan_status": "Expired"})
    H.case("get_subscription_plans lists the temporary plan", "GET", "/cust_api/get_subscription_plans", real=True, unordered=True)
    H.case("add_count after purchase", "POST", "/cust_api/add_count", lambda l: {"user_id": H.var(l, "uid"), "offer_count": 1})

    print("\n== dynamic pricing keys: write path on a TEMPORARY row (the real row is never changed)")
    H.case("add_dynamic_pricing_keys: new row", "POST", "/api/add_dynamic_pricing_keys", J(keys="ctest pricing keys"), token_var=T, after=got_key)
    H.case("add_dynamic_pricing_keys: update that row", "POST", "/api/add_dynamic_pricing_keys", lambda l: {"key_id": H.var(l, "dkey"), "keys": "ctest pricing keys v2"}, token_var=T)
    H.case("get_dynamic_pricing_keys after write", "GET", "/api/get_dynamic_pricing_keys", token_var=T, real=True, unordered=True)

    print("\n== signature vectors (local HMAC only; FAKE secrets; Razorpay never contacted)")
    if M_rows := CM.ApiConfiguration.objects.filter(config_key__startswith="razorpay:").count():
        print(f"SKIPPED: {M_rows} razorpay configuration row(s) already exist (real keys); they are not touched")
    else:
        CM._write_row("razorpay:test", "razorpay", {"key_id": FAKE_KEY_ID}, {"key_secret": FAKE_SECRET, "webhook_secret": FAKE_WEBHOOK}, "ctest", validated=True)
        CM._write_row("razorpay:state", "razorpay", {"active_environment": "test", "enabled": True, "currency": "INR"}, {}, "ctest")
        wrote_cfg = True
        time.sleep(1.2)
        order, pay = "order_ctestAAAA", "pay_ctestBBBB"
        good, wrong = sign(order, pay, FAKE_SECRET), sign(order, pay, "some-other-secret")
        for label, base in (("monolith", MONO), ("billing service", SVC)):
            body = {"razorpay_order_id": order, "razorpay_payment_id": pay}
            ok_r = requests.post(base + "/cust_api/verify_payment", json={**body, "razorpay_signature": good}, headers={"Host": "localhost:8000"}, timeout=60)
            check(f"verify_payment: correct signature accepted [{label}]", ok_r.status_code == 200 and ok_r.json().get("status") == 1 and ok_r.json().get("transaction_status") == "Success", str(ok_r.status_code))
            bad_r = requests.post(base + "/cust_api/verify_payment", json={**body, "razorpay_signature": wrong}, headers={"Host": "localhost:8000"}, timeout=60)
            check(f"verify_payment: signature made with another secret refused [{label}]", bad_r.status_code == 400, str(bad_r.status_code))
            tamper = requests.post(base + "/cust_api/verify_payment", json={**body, "razorpay_payment_id": "pay_ctestTAMPER", "razorpay_signature": good}, headers={"Host": "localhost:8000"}, timeout=60)
            check(f"verify_payment: signature does not transfer to another payment [{label}]", tamper.status_code == 400, str(tamper.status_code))
        # webhook: signature over the RAW body with the webhook secret; replay is idempotent
        for label, base in (("monolith", MONO), ("billing service", SVC)):
            raw = json.dumps({"event": "payment.captured", "ctest": label}).encode()
            eid = f"ctest_evt_{label[:4]}"
            s_ok = raw_post(base, "/cust_api/razorpay_webhook", raw, hmac.new(FAKE_WEBHOOK.encode(), raw, hashlib.sha256).hexdigest(), eid)
            check(f"webhook: correctly signed body accepted [{label}]", s_ok[0] == 200 and s_ok[1].get("message") == "Received.", str(s_ok))
            s_dup = raw_post(base, "/cust_api/razorpay_webhook", raw, hmac.new(FAKE_WEBHOOK.encode(), raw, hashlib.sha256).hexdigest(), eid)
            check(f"webhook: replay of the same event is idempotent [{label}]", s_dup[0] == 200 and s_dup[1].get("message") == "Already processed.", str(s_dup))
            s_bad = raw_post(base, "/cust_api/razorpay_webhook", raw, "0" * 64, eid + "x")
            check(f"webhook: forged signature refused (400) [{label}]", s_bad[0] == 400, str(s_bad))
            s_none = raw_post(base, "/cust_api/razorpay_webhook", raw, None, eid + "y")
            check(f"webhook: missing signature refused (400) [{label}]", s_none[0] == 400, str(s_none))
            s_mod = raw_post(base, "/cust_api/razorpay_webhook", raw + b" ", hmac.new(FAKE_WEBHOOK.encode(), raw, hashlib.sha256).hexdigest(), eid + "z")
            check(f"webhook: body changed after signing refused [{label}]", s_mod[0] == 400, str(s_mod))
        rows = CM.RazorpayWebhookEvent.objects.filter(event_id__startswith="ctest_evt_").count()
        check("webhook: exactly one stored event per target (idempotent)", rows == 2, f"{rows} rows")
        # plain "Razorpay is configured" path stays free of network use: do not call create_razorpay_order here.

    print("\n== plan deletion")
    H.case("delete_plan", "DELETE", "/api/delete_plan", lambda l: {"plan_id": H.var(l, "plan")}, token_var=T)
    H.case("get_plan_details after delete", "POST", "/api/get_plan_details", lambda l: {"plan_id": H.var(l, "plan")}, token_var=T)
    H.case("delete_plan again", "DELETE", "/api/delete_plan", lambda l: {"plan_id": H.var(l, "plan")}, token_var=T)
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    if wrote_cfg:       # remove ONLY the two temporary rows this run wrote (never any other configuration)
        CM.ApiConfiguration.objects.filter(config_key__in=["razorpay:test", "razorpay:state"], updated_by="ctest").delete()
        CM.RazorpayWebhookEvent.objects.filter(event_id__startswith="ctest_evt_").delete()
        CM.invalidate()
    ids = [H.var(l, k) for l in ("mono", "svc") for k in ("uid", "plan", "pp", "dkey")] + [admin_name]
    deleted, skipped = cleanup_new_rows([m for m in TRACKED if m not in (CM.ApiConfiguration,)], before_ids, ids)
    for label in ("mono", "svc"):
        v = H.var(label, "uid")
        if v:
            M.User.objects.filter(_id=ObjectId(v)).delete()
    adm = DJ.objects.filter(username=admin_name).first()
    if adm:
        LoginRecord.objects.filter(user=adm).delete(); adm.delete()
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
