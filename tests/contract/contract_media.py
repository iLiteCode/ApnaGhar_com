"""Contract test for the media service (Phase 11): 6 routes (add/get/remove property images, add/get/remove project images), monolith vs service,
lock-step (see harness.py). Each target gets its own TEMPORARY builder, property and project (prefix 'ctest', city 'Ctestville'); real data is only read.
Uploaded test files are named ctest_* and swept from the media folder; every model's row count must equal its pre-run count.

    docker cp tests/contract/harness.py tests/contract/contract_media.py apnaghar-backend-1:/app/
    docker exec apnaghar-backend-1 python /app/contract_media.py [--shapes /tmp/media.shapes.json]
"""
import os
import sys
import traceback

sys.path.insert(0, "/app")
from harness import PNG, Harness, cleanup_new_rows, model_counts, snapshot_ids  # noqa: E402

import requests  # noqa: E402
from bson import ObjectId  # noqa: E402
from django.conf import settings  # noqa: E402

from RealEstateApp_Api import models as M  # noqa: E402

MONO = os.environ.get("MONO", "http://backend:8000")
SVC = os.environ.get("SVC", "http://media:8000")
FAKE = "000000000000000000000000"
H = Harness(MONO, SVC, volatile={"id", "_id", "created_at"},
            regexes=[(r"(ctest_[a-z0-9]+)_[A-Za-z0-9]{7}(\.png)", lambda m: m.group(1) + m.group(2))])
TRACKED = [M.PropertyImage, M.ProjectImage, M.Property, M.Project, M.Activity, M.Counts, M.Notifications]


def setup_target(label, tag, mobile):
    M.User.objects.filter(mobile_number=mobile).delete()
    u = M.User.objects.create(full_name=f"ctest media {tag}", country_code="+91", mobile_number=mobile, otp="4321", status="Verified", user_type="Builder", city="Ctestville")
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


def one(prefix):
    return lambda l: {"ctest_%s.png" % prefix: None}


def img(field, name="ctest_img.png"):
    return lambda l: [(field, (name, PNG, "image/png"))]


def got_pimg(label, status, data):
    row = M.PropertyImage.objects.filter(property_id=ObjectId(H.var(label, "pid"))).order_by("-_id").first()
    if row:
        H.setvar(label, "pimg", str(row._id), "<PIMG>")


def got_jimg(label, status, data):
    row = M.ProjectImage.objects.filter(project_id=ObjectId(H.var(label, "jid"))).order_by("-_id").first()
    if row:
        H.setvar(label, "jimg", str(row._id), "<JIMG>")


before_counts, before_ids = model_counts(), snapshot_ids(TRACKED)
try:
    setup_target("mono", "a", "9999000111"); setup_target("svc", "b", "9999000112")
    J = lambda **k: (lambda label: {**k})    # noqa: E731
    real_p = next((str(p._id) for p in M.Property.objects.filter(deleted_at__isnull=True)[:30] if not (p.property_name or "").startswith("ctest")), FAKE)
    real_j = next((str(p._id) for p in M.Project.objects.all()[:30] if not (p.project_name or "").startswith("ctest")), FAKE)
    print(f"monolith={MONO}  service={SVC}  (temp builder, property and project per target)\n")

    print("== read-only parity on REAL data (values never printed)")
    H.case("get_property_images: real property", "POST", "/cust_api/get_property_images", J(property_id=real_p), real=True, unordered=True)
    H.case("get_project_images: real project (see finding: reads key ' ')", "POST", "/cust_api/get_project_images", J(project_id=real_j), real=True)

    print("\n== validation and refusals (nothing is stored)")
    H.case("add_property_images: no body", "POST", "/cust_api/add_property_images", lambda l: {}, files=lambda l: {})
    H.case("add_property_images: id but no file", "POST", "/cust_api/add_property_images", lambda l: {"property_id": H.var(l, "pid")}, files=lambda l: {})
    H.case("add_property_images: unknown property", "POST", "/cust_api/add_property_images", J(property_id=FAKE), files=lambda l: {"property_image": ("ctest_x.png", PNG, "image/png")})
    H.case("add_property_images: bad id", "POST", "/cust_api/add_property_images", J(property_id="zzz"), files=lambda l: {"property_image": ("ctest_x.png", PNG, "image/png")})
    H.case("add_property_images: not an image", "POST", "/cust_api/add_property_images", lambda l: {"property_id": H.var(l, "pid")}, files=lambda l: {"property_image": ("ctest_x.png", b"this is not an image", "image/png")})
    H.case("add_property_images: 6 files (max 5)", "POST", "/cust_api/add_property_images", lambda l: {"property_id": H.var(l, "pid")},
           files=lambda l: [("property_image", (f"ctest_m{i}.png", PNG, "image/png")) for i in range(6)])
    H.case("add_project_images: no body", "POST", "/cust_api/add_project_images", lambda l: {}, files=lambda l: {})
    H.case("add_project_images: unknown project", "POST", "/cust_api/add_project_images", J(project_id=FAKE), files=lambda l: {"project_image": ("ctest_x.png", PNG, "image/png")})
    H.case("add_project_images: not an image", "POST", "/cust_api/add_project_images", lambda l: {"project_id": H.var(l, "jid")}, files=lambda l: {"project_image": ("ctest_x.png", b"nope", "image/png")})
    H.case("add_project_images: 6 files (max 5)", "POST", "/cust_api/add_project_images", lambda l: {"project_id": H.var(l, "jid")},
           files=lambda l: [("project_image", (f"ctest_m{i}.png", PNG, "image/png")) for i in range(6)])
    H.case("get_property_images: no id", "POST", "/cust_api/get_property_images", J())
    H.case("get_property_images: unknown property", "POST", "/cust_api/get_property_images", J(property_id=FAKE))
    H.case("remove_property_image: no id", "DELETE", "/cust_api/remove_property_image", J())
    H.case("remove_property_image: unknown", "DELETE", "/cust_api/remove_property_image", J(property_image_id=FAKE))
    H.case("remove_project_image: no id", "DELETE", "/cust_api/remove_project_image", J())
    H.case("remove_project_image: unknown", "DELETE", "/cust_api/remove_project_image", J(project_image_id=FAKE))
    H.case("get_project_images: no id", "POST", "/cust_api/get_project_images", J())

    print("\n== property images: upload (2 files) -> list -> remove -> list")
    H.case("add_property_images: 2 files", "POST", "/cust_api/add_property_images", lambda l: {"property_id": H.var(l, "pid")},
           files=lambda l: [("property_image", ("ctest_p1.png", PNG, "image/png")), ("property_image", ("ctest_p2.png", PNG, "image/png"))], after=got_pimg)
    H.case("get_property_images: lists the uploads", "POST", "/cust_api/get_property_images", lambda l: {"property_id": H.var(l, "pid")}, unordered=True)
    H.case("remove_property_image", "DELETE", "/cust_api/remove_property_image", lambda l: {"property_image_id": H.var(l, "pimg")})
    H.case("remove_property_image: again", "DELETE", "/cust_api/remove_property_image", lambda l: {"property_image_id": H.var(l, "pimg")})
    H.case("get_property_images: one left", "POST", "/cust_api/get_property_images", lambda l: {"property_id": H.var(l, "pid")}, unordered=True)

    print("\n== project images: upload (2 files) -> list -> remove")
    H.case("add_project_images: 2 files", "POST", "/cust_api/add_project_images", lambda l: {"project_id": H.var(l, "jid")},
           files=lambda l: [("project_image", ("ctest_j1.png", PNG, "image/png")), ("project_image", ("ctest_j2.png", PNG, "image/png"))], after=got_jimg)
    H.case("get_project_images: temp project (reads key ' ' -> never matches)", "POST", "/cust_api/get_project_images", lambda l: {"project_id": H.var(l, "jid")})
    H.case("remove_project_image", "DELETE", "/cust_api/remove_project_image", lambda l: {"project_image_id": H.var(l, "jimg")})
    H.case("remove_project_image: again", "DELETE", "/cust_api/remove_project_image", lambda l: {"project_image_id": H.var(l, "jimg")})

    # the files themselves: the service must have written them to the SAME shared folder that nginx serves
    rows = [r for l in ("mono", "svc") for r in M.PropertyImage.objects.filter(property_id=ObjectId(H.var(l, "pid")))]
    present = all(os.path.exists(os.path.join(str(settings.MEDIA_ROOT), str(r.image))) for r in rows)
    H.results.append(bool(rows) and present)
    print(("PASS" if rows and present else "FAIL") + f"  uploaded files exist on the shared media volume for both targets ({len(rows)} rows)")
except Exception:   # noqa: BLE001
    traceback.print_exc()
    H.results.append(False)
finally:
    ids = [H.var(l, k) for l in ("mono", "svc") for k in ("uid", "pid", "jid", "pimg", "jimg")]
    deleted, skipped = cleanup_new_rows(TRACKED, before_ids, ids)
    for label in ("mono", "svc"):
        v = H.var(label, "uid")
        if v:
            M.User.objects.filter(_id=ObjectId(v)).delete()
    swept = 0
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
