"""Contract test for the property service (Phase 6): 26 routes, monolith vs service, lock-step (see harness.py).

Safety: all writes target TEMPORARY rows (prefix 'ctest', city 'Ctestville' so no real user can receive a push notification, owner without an FCM token);
real properties/users are only READ and never printed. At the end every model's row count must equal its pre-run count, and uploaded
test files (only names containing 'ctest') are removed from the media folder.

    docker cp tests/contract/harness.py tests/contract/contract_property.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_property.py [--shapes /tmp/property.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import PNG, Harness, model_counts  # noqa: E402

import requests  # noqa: E402
from django.conf import settings  # noqa: E402
from django.contrib.auth import get_user_model  # noqa: E402

from Api.models import LoginRecord  # noqa: E402
from RealEstateApp_Api.models import Activity, Amenity, Counts, Favorite, PlanPurchase, Property, PropertyImage, User as Cust, ViewProperty  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://auth-user:8000".replace("auth-user", "property"))
PASSWORD = "pw-contract-test-only"
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, volatile={"favorite_id"},
            regexes=[(r"(ctest_(?:cover|icon))_[A-Za-z0-9]{7}(\.png)", r"\1\2")])
DJ = get_user_model()
created_files = []


def setup_target(label, tag, mobile):
    admin_name = f"ctest_padmin_{tag}"
    DJ.objects.filter(username=admin_name).delete()
    a = DJ.objects.create_user(admin_name, f"{admin_name}@example.org", PASSWORD); a.is_staff = True; a.save()
    Cust.objects.filter(mobile_number=mobile).delete()
    u = Cust.objects.create(full_name=f"ctest owner {tag}", country_code="+91", mobile_number=mobile, otp="4321", status="Verified",
                            user_type="Owner", city="Ctestville")
    H.setvar(label, "admin", admin_name, "<ADMIN>")
    H.setvar(label, "uid", str(u._id), "<UID>")
    H.setvar(label, "mobile", mobile, "<MOBILE>")
    H.setvar(label, "name", f"ctest owner {tag}", "<NAME>")
    # DRF tokens live in the shared database, so one login (served by the monolith) gives a token valid on both targets
    r = requests.post(MONO + "/api/login/", json={"username": admin_name, "password": PASSWORD}, timeout=60)
    H.setvar(label, "token", r.json().get("token"), "<TOKEN>")


def prop_form(label, **over):
    f = {"user_id": H.var(label, "uid"), "property_name": f"ctest property {label}", "mark_as_featured": "No", "building_type": "Residential",
         "property_type": "Apartment", "property_category_type": "Buy", "address": "1 Test Street", "amenities": "WiFi,Parking", "area": "1000",
         "area_in": "sq.ft", "carpet_area": "800", "carpet_area_unit": "sq.ft", "connect_to_name": "Tester", "connect_to_no": "9999000011",
         "country": "India", "state": "Maharashtra", "zip_code": "411001", "city_name": "Ctestville", "property_price": "5000000"}
    f.update(over)
    return f


def png(name):
    return lambda label: {name[0]: (name[1], PNG, "image/png")}


def remember_pid(label, status, data):
    pid = (data.get("data") or {}).get("_id") if isinstance(data, dict) else None
    if status == 201 and pid:
        H.setvar(label, "pid", pid, "<PID>")


def remember_amenity(label, status, data):
    if status == 201:
        a = Amenity.objects.filter(user_id=H.var(label, "uid")).first()
        if a:
            H.setvar(label, "amenity_id", str(a._id), "<AMENITY>")


before = model_counts()
real_uid = real_pid = real_city = None
try:
    setup_target("mono", "a", "9999000031")
    setup_target("svc", "b", "9999000032")
    real = next((p for p in Property.objects.filter(deleted_at__isnull=True)[:30] if not (p.property_name or "").startswith("ctest")), None)
    if real:
        real_uid, real_pid, real_city = str(real.user_id), str(real._id), real.city_name
    print(f"monolith={MONO}  service={SVC}  (temp owners/admins created; real property available: {bool(real)})\n")

    print("== read-only parity on REAL data (compared in memory, values never printed)")
    page = {"page": 1, "page_size": 5}
    for p in ("/api/recently_posted_properties",):
        H.case("recently posted", "GET", p, real=True)
    for p in ("/geo/list/", "/api/properties/", "/api/topproperty/", "/api/productsold/"):
        H.case("legacy admin router list", "GET", p, token_var="token", real=True)
    if real:
        J = lambda **k: (lambda label: {**k})    # noqa: E731
        H.case("get_property_list (by user)", "POST", "/cust_api/get_property_list", J(user_id=real_uid, **page), real=True)
        H.case("get_property_list (by property)", "POST", "/cust_api/get_property_list", J(property_id=real_pid, **page), real=True)
        H.case("get_property_details", "POST", "/cust_api/get_property_details", J(property_id=real_pid, user_id=real_uid), real=True)
        H.case("get-listing-properties Buy", "POST", "/cust_api/get-listing-properties", J(user_id=real_uid, property_category_type="Buy", **page), real=True)
        H.case("get-listing-properties-admin Rent", "POST", "/cust_api/get-listing-properties-admin", J(property_category_type="Rent", **page), real=True)
        H.case("get-properties-by-category-type", "POST", "/cust_api/get-properties-by-category-type", J(property_category_type="Buy", user_id=real_uid), real=True)
        H.case("get_recommended_properties", "POST", "/cust_api/get_recommended_properties", J(user_id=real_uid, city_name=real_city, **page), real=True)
        H.case("get_featured_property", "POST", "/cust_api/get_featured_property", J(user_id=real_uid, city_name=real_city, **page), real=True)
        H.case("my_properties_search", "POST", "/cust_api/my_properties_search", J(user_id=real_uid, search_keyword="a", **page), real=True)
        H.case("my_properties_filter", "POST", "/cust_api/my_properties_filter", J(user_id=real_uid, property_category_type="Buy"), real=True)
        H.case("my_properties_search_filter", "POST", "/cust_api/my_properties_search_filter", J(user_id=real_uid, search_keyword="", **page), real=True)
        H.case("my_properties_search_filter_admin", "POST", "/cust_api/my_properties_search_filter_admin", J(user_id=real_uid, search_keyword="", **page), real=True)
        H.case("agent_property_list", "POST", "/cust_api/agent_property_list", J(user_id=real_uid, **page), real=True)
        H.case("get_amenities", "POST", "/cust_api/get_amenities", J(user_id=real_uid), real=True)

    print("\n== validation and unknown-id behaviour (nothing is created or changed)")
    E = lambda **k: (lambda label: {**k})    # noqa: E731
    H.case("post_property: empty body", "POST", "/cust_api/post_property", E())
    H.case("post_property: no area unit (server-side rule)", "POST", "/cust_api/post_property", lambda l: {**prop_form(l), "area_in": ""}, files=png(("cover_image", "ctest_cover.png")))
    H.case("post_property: no cover image", "POST", "/cust_api/post_property", lambda l: prop_form(l), files=lambda l: {})
    H.case("edit_property: unknown property", "POST", "/cust_api/edit_property", E(property_id=FAKE, property_name="x"))
    H.case("get_property_details: missing id", "POST", "/cust_api/get_property_details", E())
    H.case("get_property_details: unknown id", "POST", "/cust_api/get_property_details", E(property_id=FAKE, user_id=FAKE))
    H.case("change_property_status: missing fields", "POST", "/cust_api/change_property_status", E())
    H.case("change_property_status: invalid status", "POST", "/cust_api/change_property_status", E(property_id=FAKE, user_id=FAKE, available_status="Nope"))
    H.case("change_property_status: unknown property", "POST", "/cust_api/change_property_status", E(property_id=FAKE, user_id=FAKE, available_status="Sold"))
    H.case("delete_listing_property: missing id", "DELETE", "/cust_api/delete_listing_property", E())
    H.case("delete_listing_property: unknown id", "DELETE", "/cust_api/delete_listing_property", E(property_id=FAKE))
    H.case("remove_property_amenity: unknown", "DELETE", "/cust_api/remove_property_amenity", E(property_amenity_id=FAKE))
    H.case("add_property_amenities: missing fields", "POST", "/cust_api/add_property_amenities", E(), files=lambda l: {})
    H.case("update_property_status (admin): missing id", "POST", "/api/update_property_status", E(), token_var="token")
    H.case("update_property_status (admin): unknown id", "POST", "/api/update_property_status", E(property_id=FAKE, admin_approval="Approved"), token_var="token")
    H.case("get_nearby_places: empty body", "POST", "/cust_api/get_nearby_places", E())

    print("\n== lifecycle of a TEMPORARY property (create -> read -> list -> edit -> status -> approve -> amenity -> delete)")
    H.case("post_property: valid (multipart + image)", "POST", "/cust_api/post_property", lambda l: prop_form(l, property_name="ctest property"),
           files=png(("cover_image", "ctest_cover.png")), after=remember_pid)
    H.case("get_property_details: temp property", "POST", "/cust_api/get_property_details", lambda l: {"property_id": H.var(l, "pid"), "user_id": H.var(l, "uid")})
    H.case("get_property_list: temp owner", "POST", "/cust_api/get_property_list", lambda l: {"user_id": H.var(l, "uid"), **page})
    H.case("get-listing-properties: temp owner", "POST", "/cust_api/get-listing-properties", lambda l: {"user_id": H.var(l, "uid"), "property_category_type": "Buy", **page})
    H.case("my_properties_search_filter: temp owner", "POST", "/cust_api/my_properties_search_filter", lambda l: {"user_id": H.var(l, "uid"), "search_keyword": "ctest", **page})
    H.case("get-properties-by-category-type: temp owner", "POST", "/cust_api/get-properties-by-category-type", lambda l: {"property_category_type": "Buy", "user_id": H.var(l, "uid")})
    H.case("edit_property: rename (JSON)", "POST", "/cust_api/edit_property", lambda l: {"property_id": H.var(l, "pid"), "property_name": "ctest property renamed"})
    H.case("edit_property: invalid unit rejected", "POST", "/cust_api/edit_property", lambda l: {"property_id": H.var(l, "pid"), "carpet_area_unit": "furlongs"})
    H.case("change_property_status: wrong owner", "POST", "/cust_api/change_property_status", lambda l: {"property_id": H.var(l, "pid"), "user_id": FAKE, "available_status": "Sold"})
    H.case("change_property_status: Sold", "POST", "/cust_api/change_property_status", lambda l: {"property_id": H.var(l, "pid"), "user_id": H.var(l, "uid"), "available_status": "Sold"})
    H.case("update_property_status (admin): Approved", "POST", "/api/update_property_status", lambda l: {"property_id": H.var(l, "pid"), "admin_approval": "Approved"}, token_var="token")
    H.case("get_property_details after approval", "POST", "/cust_api/get_property_details", lambda l: {"property_id": H.var(l, "pid"), "user_id": H.var(l, "uid")})
    H.case("add_property_amenities: valid (multipart icon)", "POST", "/cust_api/add_property_amenities", lambda l: {"user_id": H.var(l, "uid"), "amenity_name": "ctest amenity"},
           files=png(("amenity_icon", "ctest_icon.png")), after=remember_amenity)
    H.case("get_amenities: temp owner", "POST", "/cust_api/get_amenities", lambda l: {"user_id": H.var(l, "uid")})
    H.case("remove_property_amenity: temp amenity", "DELETE", "/cust_api/remove_property_amenity", lambda l: {"property_amenity_id": H.var(l, "amenity_id")})
    H.case("delete_listing_property: temp property", "DELETE", "/cust_api/delete_listing_property", lambda l: {"property_id": H.var(l, "pid")})
    H.case("get_property_details after delete", "POST", "/cust_api/get_property_details", lambda l: {"property_id": H.var(l, "pid"), "user_id": H.var(l, "uid")})
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    removed = {}
    media = str(settings.MEDIA_ROOT)
    for label in ("mono", "svc"):
        uid, pid, admin = H.var(label, "uid"), H.var(label, "pid"), H.var(label, "admin")
        try:
            if pid:
                from bson import ObjectId
                for p in Property.objects.filter(_id=ObjectId(pid)):
                    if p.cover_image:
                        created_files.append(p.cover_image.name)
                    removed["Property"] = removed.get("Property", 0) + 1
                for model in (PropertyImage, ViewProperty):
                    n = model.objects.filter(property_id=ObjectId(pid)).count()
                    model.objects.filter(property_id=ObjectId(pid)).delete()
                    removed[model.__name__] = removed.get(model.__name__, 0) + n
                Property.objects.filter(_id=ObjectId(pid)).delete()
            if uid:
                from bson import ObjectId
                for a in Amenity.objects.filter(user_id=uid):
                    created_files.append(a.amenity_icon.name); a.delete(); removed["Amenity"] = removed.get("Amenity", 0) + 1
                for model in (Counts, PlanPurchase, Activity, Favorite):
                    try:
                        n = model.objects.filter(user_id=ObjectId(uid)).count() + model.objects.filter(user_id=uid).count()
                        model.objects.filter(user_id=ObjectId(uid)).delete(); model.objects.filter(user_id=uid).delete()
                        removed[model.__name__] = removed.get(model.__name__, 0) + n
                    except Exception:   # noqa: BLE001
                        pass
                Cust.objects.filter(_id=ObjectId(uid)).delete()
            if admin:
                adm = DJ.objects.filter(username=admin).first()
                if adm:
                    LoginRecord.objects.filter(user=adm).delete(); adm.delete()
        except Exception:   # noqa: BLE001
            traceback.print_exc()
    files_removed = 0
    for rel in created_files:
        full = os.path.abspath(os.path.join(media, rel or ""))
        if rel and "ctest" in os.path.basename(rel) and full.startswith(os.path.abspath(media)) and os.path.isfile(full):
            os.remove(full); files_removed += 1
    # files created through the API (e.g. amenity icons whose rows were already removed by the test) are found by their test-only name
    for dp, _dn, fn in os.walk(media):
        for name in fn:
            if name.startswith("ctest_"):
                os.remove(os.path.join(dp, name)); files_removed += 1
    after = model_counts()
    diff = {k: (before[k], after.get(k)) for k in before if before[k] != after.get(k)}
    print(f"\ntemporary rows removed: {removed or 'none'} | test files removed from media: {files_removed}")
    print("row counts identical before/after for all %d models: %s%s" % (len(before), "YES" if not diff else "NO", "" if not diff else f"  {diff}"))
    ok = H.finish(extra_ok=[not diff], shapes_path=sys.argv[sys.argv.index("--shapes") + 1] if "--shapes" in sys.argv else None)
    sys.exit(0 if ok else 1)
