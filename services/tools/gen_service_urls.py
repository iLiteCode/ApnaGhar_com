"""Generate a service's urls.py from the monolith's REAL urls.py files (AST based; nothing is transcribed by hand).

    python services/tools/gen_service_urls.py <service> [--out services/<dir>/<package>/urls.py]

Which routes belong to <service> comes from docs/api_service_map.csv (column proposed_service). For each route the FIRST declaration in the
monolith's urls.py is used (Django ignores later duplicates), with its exact path string, view class and `name=`. Imports are taken from the
same urls.py, so the service imports each view from the module the monolith imports it from. DRF routers are not generated (they are listed
in the CSV as '(router)' rows and written by hand in the service because they need their basename/prefix)."""
import argparse
import ast
import csv
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND = os.path.join(ROOT, "ApnaGhar-Customer-Backend")
APPS = {"Api": "Api", "RealEstateApp_Api": "RealEstateApp_Api"}


def parse_urls(app):
    src = open(os.path.join(BACKEND, app, "urls.py"), encoding="utf-8", errors="ignore").read()
    tree = ast.parse(src)
    imports = {}                                   # name -> module
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            full = f"{app}.{mod}" if node.level >= 1 else mod
            for a in node.names:
                imports[a.asname or a.name] = full
    paths = {}                                     # route -> (view, name, lineno), FIRST declaration only
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "path" and len(node.args) >= 2:
            route, view = node.args[0], node.args[1]
            if not (isinstance(route, ast.Constant) and isinstance(route.value, str)):
                continue
            if isinstance(view, ast.Call) and isinstance(view.func, ast.Attribute) and view.func.attr == "as_view" and isinstance(view.func.value, ast.Name):
                name = next((k.value.value for k in node.keywords if k.arg == "name" and isinstance(k.value, ast.Constant)), None)
                key = route.value
                if key not in paths or node.lineno < paths[key][2]:
                    paths[key] = (view.func.value.id, name, node.lineno)
    return imports, paths


def class_homes(app):
    """class name -> dotted module, for views that urls.py gets through a wildcard `from .views import *`."""
    homes = {}
    d = os.path.join(BACKEND, app)
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".py") and fn not in ("urls.py", "models.py", "serializers.py", "admin.py", "apps.py", "tests.py"):
            try:
                tree = ast.parse(open(os.path.join(d, fn), encoding="utf-8", errors="ignore").read())
            except SyntaxError:
                continue
            for node in tree.body:
                if isinstance(node, ast.ClassDef):
                    homes.setdefault(node.name, f"{app}.{fn[:-3]}")
    return homes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("service")
    ap.add_argument("--out")
    ap.add_argument("--nginx", action="store_true", help="print the nginx location regex for this service instead of urls.py")
    a = ap.parse_args()
    rows = [r for r in csv.DictReader(open(os.path.join(ROOT, "docs", "api_service_map.csv"), encoding="utf-8")) if r["proposed_service"] == a.service]
    parsed = {app: parse_urls(app) for app in APPS}
    homes = {app: class_homes(app) for app in APPS}
    cust, admin, missing, seen = [], [], [], set()
    for r in rows:
        if r["keyword_domain"] == "(router)" or r["note"].startswith("DEAD"):
            continue
        app = "Api" if r["django_app"].startswith("Api") else "RealEstateApp_Api"
        route = r["url"].split("/cust_api/", 1)[1] if app == "RealEstateApp_Api" else r["url"].lstrip("/")
        imports, paths = parsed[app]
        if route not in paths:
            missing.append((r["url"], r["view"])); continue
        view, name, line = paths[route]
        if view != r["view"]:
            missing.append((r["url"], f"{r['view']} != {view}")); continue
        if (app, route) in seen:
            continue
        seen.add((app, route))
        (admin if app == "Api" else cust).append((route, view, name, line, imports.get(view) or homes[app][view]))
    if missing:
        print("UNRESOLVED:", missing, file=sys.stderr); sys.exit(2)

    if a.nginx:
        admin_names = "|".join(r for r, *_ in admin)
        cust_names = "|".join(r for r, *_ in cust)
        parts = []
        if admin_names:
            parts.append(f"api/({admin_names.replace('api/', '')})")
        if cust_names:
            parts.append(f"cust_api/({cust_names})")
        print("^/(" + "|".join(parts) + ")$")
        return

    by_mod = {}
    for lst in (admin, cust):
        for route, view, name, line, mod in lst:
            by_mod.setdefault(mod, set()).add(view)
    out = [f'"""{a.service} routes, GENERATED from the monolith\'s urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).',
           'No view code is copied: every view is imported from the module the monolith imports it from."""',
           "from django.urls import include, path", "", "from apnaghar_common import health", ""]
    for mod in sorted(by_mod):
        names = ", ".join(sorted(by_mod[mod]))
        out.append(f"from {mod} import (\n    " + ",\n    ".join(sorted(by_mod[mod])) + ",\n)" if len(names) > 70 else f"from {mod} import {names}")
    out += ["", "cust_api_patterns = ["]
    for route, view, name, line, mod in cust:
        out.append(f"    path('{route}', {view}.as_view(), name={name!r}),   # RealEstateApp_Api/urls.py:{line}")
    out += ["]", "", "urlpatterns = [", "    path('health/live', health.live),", "    path('health/ready', health.ready),", ""]
    for route, view, name, line, mod in admin:
        out.append(f"    path('{route}', {view}.as_view(), name={name!r}),   # Api/urls.py:{line}")
    out += ["", "    path('cust_api/', include(cust_api_patterns)),", "]", ""]
    text = "\n".join(out)
    if a.out:
        open(a.out, "w", encoding="utf-8", newline="").write(text)
        print(f"{a.service}: wrote {len(cust)} customer + {len(admin)} admin routes -> {a.out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
