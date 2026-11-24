"""Frontend <-> gateway integration check (Phase 15). No browser needed.
1. Extracts every backend path the two React apps can call (`/cust_api/...`, `/api/...`) from their source, ignoring commented-out code.
2. Compares them with the backend route table (docs/api_service_map.csv + the DRF routers): reports paths the apps call that the backend does not define.
3. Sends a CORS PREFLIGHT (OPTIONS with the app's real origin) for every used path through the real gateway and requires a successful answer with the
   matching Access-Control-Allow-Origin header - exactly what a browser does before a JSON POST. Nothing is stored (OPTIONS never reaches a view's logic).
Run on the host:  python tests/gateway/frontend_paths_check.py"""
import csv
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
APPS = {"customer": (os.path.join(ROOT, "ApnaGhar-Customer", "src"), "http://localhost:4000"), "admin": (os.path.join(ROOT, "admin", "src"), "http://localhost:3000")}
PATH_RE = re.compile(r"(?<![A-Za-z0-9_])(/(?:cust_api|api)/[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-]+)*/?)")


def strip_comments(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return "\n".join(l for l in src.splitlines() if not l.strip().startswith("//"))


used = {}
for app, (base, origin) in APPS.items():
    for dp, _dn, fn in os.walk(base):
        for f in fn:
            if f.endswith((".js", ".jsx")):
                text = strip_comments(open(os.path.join(dp, f), encoding="utf-8", errors="replace").read())
                for m in PATH_RE.findall(text):
                    used.setdefault(m.rstrip("/") or m, set()).add(app)

known = set()
for r in csv.DictReader(open(os.path.join(ROOT, "docs", "api_service_map.csv"), encoding="utf-8")):
    known.add(r["url"].split(" ")[0].rstrip("/"))
routers = ("/api/notifications", "/api/Inquiry", "/api/feedback", "/api/voice", "/api/properties", "/api/list", "/Customer")
unknown = sorted(p for p in used if p not in known and not any(p.startswith(r) for r in routers))
print(f"paths the two apps can call: {len(used)} (customer {sum('customer' in v for v in used.values())}, admin {sum('admin' in v for v in used.values())})")
print(f"paths NOT defined by the backend route table: {len(unknown)}")
for p in unknown[:40]:
    print("   ", p, sorted(used[p]))

RUNNER = r'''
import json, requests, sys
out = []
for path, origin in json.loads(sys.argv[1]):
    try:
        r = requests.options("http://nginx:8000" + path, headers={"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,authorization", "Host": "localhost:8000"}, timeout=30)
        out.append((path, origin, r.status_code, r.headers.get("Access-Control-Allow-Origin", ""), r.headers.get("Access-Control-Allow-Headers", "")))
    except Exception as e:
        out.append((path, origin, 0, type(e).__name__, ""))
print(json.dumps(out))
'''
jobs = [(p + ("/" if False else ""), APPS[a][1]) for p, apps in sorted(used.items()) for a in apps if p in known or any(p.startswith(r) for r in routers)]
res = subprocess.run(["docker", "exec", "apnaghar-backend-1", "python", "-c", RUNNER, json.dumps(jobs)], capture_output=True, text=True, encoding="utf-8", errors="replace", env={**os.environ, "MSYS_NO_PATHCONV": "1"})
rows = json.loads(res.stdout.strip().splitlines()[-1])
bad = [r for r in rows if not (r[2] in (200, 204) and r[3] in (r[1], "*"))]
print(f"\nCORS preflight through the gateway: {len(rows)} (path, origin) pairs, {len(rows) - len(bad)} OK, {len(bad)} NOT OK")
for r in bad[:40]:
    print("   ", r[0], "origin", r[1], "->", "HTTP", r[2], "ACAO=", repr(r[3]))
ok = not bad
print("\nRESULT:", "every path the apps call answers a browser preflight" if ok else "some preflights fail")
sys.exit(0 if ok else 1)
