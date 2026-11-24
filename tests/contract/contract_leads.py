"""Contract test for the leads service (Phase 12): 15 routes + the DRF routers api/Inquiry/ and api/feedback/, monolith vs service, lock-step (see harness.py).

Each target gets its own TEMPORARY owner, property and project (prefix 'ctest', city 'Ctestville', no push token). The routes under test store enquiries,
contacts, feedback and NRI leads and send nothing to anyone. Real data is only READ and never printed. Everything created is removed only if it
demonstrably references the test's ids or markers; every model's row count must equal its pre-run count.

    docker cp tests/contract/harness.py tests/contract/contract_leads.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_leads.py [--shapes /tmp/leads.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import PNG, Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import Feedback as AdminFeedback, Inquiry, LoginRecord  # noqa: E402
from RealEstateApp_Api import models as M  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://leads:8000")
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, volatile={"id", "_id", "time_date", "created_at", "timestamp"},
            regexes=[(r"(ctest_[a-z]+)_[A-Za-z0-9]{7}(\.png)", lambda m: m.group(1) + m.group(2)), (r"ctest leads [ab]", "ctest leads X"), (r"ctest property [ab]", "ctest property X"), (r"ctest project [ab]", "ctest project X")])
TRACKED = [M.PropertyEnquiry, M.ProjectEnquiry, M.Contact, M.Feedback, M.NRILeads, M.Activity, M.Property, M.Project, M.PropertyImage, M.Counts, M.Notifications, AdminFeedback, Inquiry]
DJ = get_user_model()
admin_name = "ctest_leadsadmin"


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


def got_nri(label, status, data):
    row = M.NRILeads.objects.filter(name="ctest nri lead").order_by("-_id").first()
    if row:
        H.setvar(label, "nid", str(row._id), "<NID>")
        row.name = f"ctest nri lead {label}"; row.save()      # distinguish the two targets' rows for the cleanup below


before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
try:
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, "ctest_leadsadmin@example.org", "pw-contract-test-only"); a.is_staff = True; a.save()
    tok = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": "pw-contract-test-only"}, timeout=60).json()["token"]
    for l in ("mono", "svc"):
        H.setvar(l, "tok", tok)
    setup_target("mono", "a", "9999000121"); setup_target("svc", "b", "9999000122")
    ruser = next((str(u._id) for u in M.User.objects.filter(deleted_at__isnull=True)[:20] if not (u.full_name or "").startswith("ctest")), FAKE)
    J = lambda **k: (lambda label: {**k})    # noqa: E731
    T = "tok"
    page = {"page": 1, "page_size": 5}
    print(f"monolith={MONO}  service={SVC}  (temp admin, owner, property and project per target; nothing is sent to anyone)\n")

    print("== read-only parity on REAL data (values never printed)")
    H.case("get_property_enquiries (admin)", "POST", "/api/get_property_enquiries", J(), token_var=T, real=True, unordered=True)
    H.case("get_property_enquiry (admin, GET)", "GET", "/api/get_property_enquiry", token_var=T, real=True, unordered=True)
    H.case("get_feedbacks (admin)", "GET", "/api/get_feedbacks", token_var=T, real=True, unordered=True)
    H.case("get_nri_leads", "GET", "/cust_api/get_nri_leads", real=True, unordered=True)
    H.case("router Inquiry list", "GET", "/api/Inquiry/", real=True, unordered=True)
    H.case("router feedback list: no token (refused)", "GET", "/api/feedback/")
    H.case("router feedback list: admin token", "GET", "/api/feedback/", token_var=T, real=True, unordered=True)
    H.case("get_property_enquiry: real user", "POST", "/cust_api/get_property_enquiry", J(user_id=ruser, **page), real=True)
    H.case("get_project_enquiry: real user", "POST", "/cust_api/get_project_enquiry", J(user_id=ruser, **page), real=True)
    H.case("get_contact: real user", "POST", "/cust_api/get_contact", J(user_id=ruser), real=True)
    H.case("get_leads_data: real user", "POST", "/cust_api/get_leads_data", J(user_id=ruser, start_date="2020-01-01", end_date="2030-12-31"), real=True)

    print("\n== validation and refusals (nothing is stored)")
    H.case("add_property_enquiry: no user", "POST", "/cust_api/add_property_enquiry", J(property_id=FAKE))
    H.case("add_property_enquiry: unknown property", "POST", "/cust_api/add_property_enquiry", J(user_id=FAKE, property_id=FAKE))
    H.case("add_property_enquiry: missing fields", "POST", "/cust_api/add_property_enquiry", lambda l: {"user_id": H.var(l, "uid"), "property_id": H.var(l, "pid")})
    H.case("add_project_enquiry: no user", "POST", "/cust_api/add_project_enquiry", J(project_id=FAKE))
    H.case("add_project_enquiry: unknown project", "POST", "/cust_api/add_project_enquiry", J(user_id=FAKE, project_id=FAKE))
    H.case("add_project_enquiry: missing fields", "POST", "/cust_api/add_project_enquiry", lambda l: {"user_id": H.var(l, "uid"), "project_id": H.var(l, "jid")})
    H.case("add_contact: empty", "POST", "/cust_api/add_contact", J())
    H.case("give_us_feedback: empty", "POST", "/cust_api/give_us_feedback", J())
    H.case("add_nri_leads: empty", "POST", "/cust_api/add_nri_leads", J())
    H.case("get_nri_leads_details: no id", "POST", "/cust_api/get_nri_leads_details", J())
    H.case("get_nri_leads_details: unknown", "POST", "/cust_api/get_nri_leads_details", J(lead_id=FAKE))
    H.case("delete_nri_leads: no id", "POST", "/cust_api/delete_nri_leads", J())
    H.case("delete_nri_leads: unknown", "POST", "/cust_api/delete_nri_leads", J(lead_id=FAKE))
    H.case("get_project_enquiry: no ids", "POST", "/cust_api/get_project_enquiry", J())
    H.case("get_leads_data: no user", "POST", "/cust_api/get_leads_data", J())
    H.case("get_leads_data: bad date", "POST", "/cust_api/get_leads_data", lambda l: {"user_id": H.var(l, "uid"), "start_date": "31-12-2020", "end_date": "x"})
    H.case("get_contact: user without contacts", "POST", "/cust_api/get_contact", lambda l: {"user_id": H.var(l, "uid")})

    print("\n== lifecycle on TEMPORARY data")
    enq = lambda l: {"user_id": H.var(l, "uid"), "customer_id": H.var(l, "uid"), "property_id": H.var(l, "pid"), "name": "ctest enquirer", "contact_number": "9999000131", "message": "ctest enquiry message"}  # noqa: E731
    H.case("add_property_enquiry: valid", "POST", "/cust_api/add_property_enquiry", enq)
    H.case("get_property_enquiry: by user", "POST", "/cust_api/get_property_enquiry", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("get_property_enquiry: by customer", "POST", "/cust_api/get_property_enquiry", lambda l: {"customer_id": H.var(l, "uid"), **page})
    H.case("get_property_enquiry: search no match", "POST", "/cust_api/get_property_enquiry", lambda l: {"user_id": H.var(l, "uid"), "search": "zzzz-nothing", **page})
    H.case("get_property_enquiry: filter city + sort", "POST", "/cust_api/get_property_enquiry", lambda l: {"user_id": H.var(l, "uid"), "city_name": "Ctestville", "sortby": "oldest", **page})
    penq = lambda l: {"user_id": H.var(l, "uid"), "customer_id": H.var(l, "uid"), "project_id": H.var(l, "jid"), "name": "ctest enquirer", "contact_number": "9999000131", "message": "ctest project enquiry"}  # noqa: E731
    H.case("add_project_enquiry: valid", "POST", "/cust_api/add_project_enquiry", penq)
    H.case("get_project_enquiry: by user", "POST", "/cust_api/get_project_enquiry", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("get_project_enquiry: by customer + search", "POST", "/cust_api/get_project_enquiry", lambda l: {"customer_id": H.var(l, "uid"), "search": "ctest", **page})
    H.case("add_contact: valid", "POST", "/cust_api/add_contact", lambda l: {"user_id": H.var(l, "uid"), "property_id": H.var(l, "pid")})
    H.case("add_contact: same again is refused", "POST", "/cust_api/add_contact", lambda l: {"user_id": H.var(l, "uid"), "property_id": H.var(l, "pid")})
    H.case("get_contact: now lists the property", "POST", "/cust_api/get_contact", lambda l: {"user_id": H.var(l, "uid")})
    H.case("give_us_feedback: valid", "POST", "/cust_api/give_us_feedback", J(rating="5", name="ctest feedback", email="ctest@example.org", contact_number="9999000132", property_name="ctest property", feedback_msg="ctest feedback text"))
    H.case("get_feedbacks lists it", "GET", "/api/get_feedbacks", token_var=T, real=True, unordered=True)
    H.case("get_leads_data: owner with enquiries", "POST", "/cust_api/get_leads_data", lambda l: {"user_id": H.var(l, "uid"), "start_date": "2020-01-01", "end_date": "2030-12-31"})
    H.case("get_property_enquiries (admin) lists them", "POST", "/api/get_property_enquiries", J(), token_var=T, real=True, unordered=True)
    H.case("add_nri_leads: valid", "POST", "/cust_api/add_nri_leads", J(name="ctest nri lead", phone="9999000133", email="nri@example.org", service="Legal"), after=got_nri)
    H.case("get_nri_leads lists it", "GET", "/cust_api/get_nri_leads", real=True, unordered=True)
    H.case("get_nri_leads_details", "POST", "/cust_api/get_nri_leads_details", lambda l: {"lead_id": H.var(l, "nid")})
    H.case("delete_nri_leads", "POST", "/cust_api/delete_nri_leads", lambda l: {"lead_id": H.var(l, "nid")})
    H.case("delete_nri_leads: again", "POST", "/cust_api/delete_nri_leads", lambda l: {"lead_id": H.var(l, "nid")})
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    fb_ids = [str(r.pk) for r in M.Feedback.objects.all() if str(r.pk) not in before_ids[M.Feedback] and "ctest" in (r.name or "")]   # their Activity rows reference the feedback id
    ids = [H.var(l, k) for l in ("mono", "svc") for k in ("uid", "pid", "jid", "nid")] + fb_ids + ["ctest feedback", "ctest nri lead", "ctest enquirer"]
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
