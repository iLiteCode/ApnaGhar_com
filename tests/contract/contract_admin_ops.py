"""Contract test for the admin-ops service (Phase 12): 30 routes (CMS pages, platform settings, descriptions, admin configuration of Razorpay / OTP / AI,
AI description generation), monolith vs service, lock-step (see harness.py).

HARD SAFETY RULES (this service holds the platform's secrets):
  * No call is made that reaches Razorpay, the SMS provider or the AI provider: only refusals that return BEFORE any network call, and only while the
    matching configuration is absent (each such group is skipped, and says so, if a real configuration exists).
  * The saved AI configuration ('ai:main') is never written; `ai/verify`, `ai/test` and a real description generation are NOT called with a token.
  * Settings (free counts etc.) are never created or changed; only unknown/invalid ids are used on add_setting.
  * CMS pages and descriptions are created as clearly marked temporary rows ('ctest cms ...') and removed.
Real data is only READ and never printed. Row counts of all models must equal their pre-run counts.

    docker cp tests/contract/harness.py tests/contract/contract_admin_ops.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_admin_ops.py [--shapes /tmp/admin_ops.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord  # noqa: E402
from RealEstateApp_Api import config_manager as CM  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://admin-ops:8000")
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, volatile={"id", "_id", "timestamp", "when", "created_at", "updated_at", "validated_at"})
TRACKED = [M.AboutUs, M.TermCondition, M.PrivacyPolicy, M.FAQ, M.Descriptions, CM.ConfigurationAuditLog]
DJ = get_user_model()
admin_name, plain_name = "ctest_opsadmin", "ctest_opsplain"
PW = "pw-contract-test-only"
CFG_KEYS = set(CM.ApiConfiguration.objects.values_list("config_key", flat=True))
before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
try:
    for name, staff in ((admin_name, True), (plain_name, False)):
        DJ.objects.filter(username=name).delete()
        u = DJ.objects.create_user(name, f"{name}@example.org", PW); u.is_staff = staff; u.save()
    for var, name in (("tok", admin_name), ("tok2", plain_name)):
        r = requests.post(MONO + "/api/login/", json={"username": name, "password": PW}, timeout=60)
        tok = r.json().get("token") if r.status_code == 200 else None
        for l in ("mono", "svc"):
            H.setvar(l, var, tok)
    have_plain = bool(H.var("mono", "tok2"))
    J = lambda **k: (lambda label: {**k})    # noqa: E731
    T, T2 = "tok", "tok2"
    print(f"monolith={MONO}  service={SVC}  (temp staff + non-staff admin accounts; stored configuration rows present: {sorted(CFG_KEYS)})")
    print("no call below can reach Razorpay, the SMS provider or the AI provider\n")

    CFG_ROUTES = [("GET", "razorpay"), ("POST", "razorpay/save"), ("POST", "razorpay/test"), ("POST", "razorpay/state"), ("POST", "razorpay/verify"),
                  ("GET", "otp"), ("POST", "otp/save"), ("POST", "otp/test"), ("POST", "otp/send_test"), ("POST", "otp/state"), ("GET", "audit"),
                  ("GET", "ai"), ("POST", "ai/save"), ("POST", "ai/verify"), ("POST", "ai/test"), ("POST", "ai/state")]

    print("== admin_config: every route refuses callers without a token, and non-staff accounts (nothing executes)")
    for m, p in CFG_ROUTES:
        H.case(f"{p}: no token", m, f"/cust_api/admin_config/{p}", None if m == "GET" else J())
    if have_plain:
        for m, p in CFG_ROUTES:
            H.case(f"{p}: non-staff account", m, f"/cust_api/admin_config/{p}", None if m == "GET" else J(), token_var=T2)

    print("\n== admin_config: staff READ parity on the real configuration (secrets are masked; values never printed)")
    for p in ("razorpay", "otp", "ai", "audit"):
        H.case(f"GET {p}", "GET", f"/cust_api/admin_config/{p}", token_var=T, real=True)

    print("\n== admin_config: validation refusals that return before any network call or write")
    H.case("razorpay/save: bad environment", "POST", "/cust_api/admin_config/razorpay/save", J(environment="staging"), token_var=T)
    H.case("ai/save: unknown provider", "POST", "/cust_api/admin_config/ai/save", J(provider="ctest-nobody", api_key="x" * 20), token_var=T)
    H.case("ai/save: bad model name", "POST", "/cust_api/admin_config/ai/save", J(provider="openai", model="bad model!", api_key="x" * 20), token_var=T)
    H.case("ai/save: key too short", "POST", "/cust_api/admin_config/ai/save", J(provider="openai", api_key="abc"), token_var=T)
    H.case("ai/save: key with spaces", "POST", "/cust_api/admin_config/ai/save", J(provider="openai", api_key="has some spaces in it"), token_var=T)
    H.case("ai/state: enabled missing", "POST", "/cust_api/admin_config/ai/state", J(), token_var=T)
    H.case("otp/save: bad otp length", "POST", "/cust_api/admin_config/otp/save", J(otp_length=7), token_var=T)
    H.case("otp/state: enabled missing", "POST", "/cust_api/admin_config/otp/state", J(), token_var=T)
    H.case("otp/send_test: invalid mobile number", "POST", "/cust_api/admin_config/otp/send_test", J(mobile_number="123"), token_var=T)
    H.case("razorpay/state: nothing to change", "POST", "/cust_api/admin_config/razorpay/state", J(), token_var=T)
    H.case("razorpay/state: bad environment", "POST", "/cust_api/admin_config/razorpay/state", J(active_environment="staging"), token_var=T)
    H.case("razorpay/state: bad currency", "POST", "/cust_api/admin_config/razorpay/state", J(currency="rupees"), token_var=T)
    if not any(k.startswith("razorpay:") for k in CFG_KEYS):
        H.case("razorpay/test: no key", "POST", "/cust_api/admin_config/razorpay/test", J(), token_var=T)
        H.case("razorpay/test: stored test credentials absent", "POST", "/cust_api/admin_config/razorpay/test", J(environment="test"), token_var=T)
        H.case("razorpay/state: no credentials saved yet", "POST", "/cust_api/admin_config/razorpay/state", J(enabled="true"), token_var=T)
        H.case("razorpay/verify: checklist without keys (no connection test)", "POST", "/cust_api/admin_config/razorpay/verify", J(), token_var=T)
    else:
        print("SKIPPED razorpay/test, state, verify: a razorpay configuration exists (they would contact Razorpay)")
    if "otp:main" not in CFG_KEYS:
        H.case("otp/test: nothing stored", "POST", "/cust_api/admin_config/otp/test", J(), token_var=T)
        H.case("otp/send_test: no configuration saved (nothing is sent)", "POST", "/cust_api/admin_config/otp/send_test", J(mobile_number="9999000151"), token_var=T)
        H.case("otp/state: no configuration saved", "POST", "/cust_api/admin_config/otp/state", J(enabled="true"), token_var=T)
    else:
        print("SKIPPED otp/test, send_test, state: an OTP configuration exists (they would contact the SMS provider)")

    print("\n== AI description generation: refusals only (a real generation would call the provider with the saved key)")
    H.case("generate_property_description: empty prompt", "POST", "/cust_api/generate_property_description", J())
    H.case("generate_property_description: prompt too long", "POST", "/cust_api/generate_property_description", J(prompt="x" * 4001))

    print("\n== CMS pages and platform settings: real-data reads")
    for p in ("get-faqs", "get-privacy-policy", "get-about-us", "get-term-conditions", "get_setting"):
        H.case(p, "GET", f"/cust_api/{p}", real=True, unordered=True)
    H.case("get_descriptions: real category", "POST", "/cust_api/get_descriptions", J(category_type="Buy"), real=True, unordered=True)

    print("\n== validation (nothing is stored)")
    for api, key in (("add_about", "about_id"), ("add_term", "term_id"), ("add_privacy", "privacy_id"), ("add_faq", "faq_id")):
        H.case(f"{api}: invalid id", "POST", f"/api/{api}", J(**{key: "zzz"}), token_var=T)
        H.case(f"{api}: unknown id", "POST", f"/api/{api}", J(**{key: FAKE, "content": "ctest cms"}), token_var=T)
        H.case(f"{api}: empty body", "POST", f"/api/{api}", J(), token_var=T)
    H.case("add_setting: unknown setting id", "POST", "/cust_api/add_setting", J(setting_id=FAKE))
    H.case("get_descriptions: no category", "POST", "/cust_api/get_descriptions", J())
    H.case("delete_description: no id", "DELETE", "/cust_api/delete_description", J())
    H.case("delete_description: invalid id", "DELETE", "/cust_api/delete_description", J(description_id="zzz"))
    H.case("delete_description: unknown id", "DELETE", "/cust_api/delete_description", J(description_id=FAKE))
    H.case("add_description: empty", "POST", "/cust_api/add_description", J())

    print("\n== CMS pages on TEMPORARY rows: create -> list -> update -> list")
    ids = {}

    def got(var):
        def cb(label, status, data):
            d = data.get("data") if isinstance(data, dict) else None
            if isinstance(d, dict) and d.get("_id"):
                H.setvar(label, var, d["_id"], f"<{var.upper()}>")
        return cb
    for api, key, var in (("add_about", "about_id", "about"), ("add_term", "term_id", "term"), ("add_privacy", "privacy_id", "priv"), ("add_faq", "faq_id", "faq")):
        H.case(f"{api}: create", "POST", f"/api/{api}", J(content=f"ctest cms {var}"), token_var=T, after=got(var))
        H.case(f"{api}: update that row", "POST", f"/api/{api}", lambda l, key=key, var=var: {key: H.var(l, var), "content": f"ctest cms {var} v2"}, token_var=T)
    for p in ("get-faqs", "get-privacy-policy", "get-about-us", "get-term-conditions"):
        H.case(f"{p}: lists the temporary rows", "GET", f"/cust_api/{p}", real=True, unordered=True)

    print("\n== descriptions on TEMPORARY rows")
    H.case("add_description", "POST", "/cust_api/add_description", J(category_type="ctest cms category", description="ctest cms description"), after=got("desc"))
    H.case("get_descriptions: temp category", "POST", "/cust_api/get_descriptions", J(category_type="ctest cms category"), unordered=True)
    H.case("delete_description", "DELETE", "/cust_api/delete_description", lambda l: {"description_id": H.var(l, "desc")})
    H.case("delete_description: again", "DELETE", "/cust_api/delete_description", lambda l: {"description_id": H.var(l, "desc")})
    H.case("get_descriptions: temp category now empty", "POST", "/cust_api/get_descriptions", J(category_type="ctest cms category"))
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    cms_ids = [H.var(l, k) for l in ("mono", "svc") for k in ("about", "term", "priv", "faq", "desc")]
    # an EMPTY POST to add_about/add_term/add_privacy/add_faq stores a blank page (existing behaviour, pinned by the "empty body" cases): remove exactly the
    # blank rows that did not exist before this run
    for m in (M.AboutUs, M.TermCondition, M.PrivacyPolicy, M.FAQ):
        for r in m.objects.all():
            if str(r.pk) not in before_ids[m] and not (r.content or "").strip():
                r.delete()
    deleted, skipped = cleanup_new_rows(TRACKED, before_ids, cms_ids + ["ctest cms", admin_name, plain_name])
    for name in (admin_name, plain_name):
        u = DJ.objects.filter(username=name).first()
        if u:
            LoginRecord.objects.filter(user=u).delete(); u.delete()
    after_cfg = set(CM.ApiConfiguration.objects.values_list("config_key", flat=True))
    H.results.append(after_cfg == CFG_KEYS)
    print(("PASS" if after_cfg == CFG_KEYS else "FAIL") + f"  stored configuration rows unchanged: {sorted(after_cfg)}")
    after = model_counts()
    diff = {k: (before_counts[k], after.get(k)) for k in before_counts if before_counts[k] != after.get(k)}
    print(f"{chr(10)}temporary rows removed: {deleted or 'none'} | skipped (not demonstrably ours, NOT deleted): {skipped or 'none'}")
    print("row counts identical before/after for all %d models: %s%s" % (len(before_counts), "YES" if not diff else "NO", "" if not diff else f"  {diff}"))
    ok = H.finish(extra_ok=[not diff], shapes_path=sys.argv[sys.argv.index("--shapes") + 1] if "--shapes" in sys.argv else None)
    sys.exit(0 if ok else 1)
