"""Gateway routing smoke test (Phase 14): sends ONE harmless request per gateway block through the real nginx and proves, from the nginx access log, WHICH
container answered it. Read-only routes or requests that are refused before anything is stored (empty body / unknown id). Run on the host:
    python tests/gateway/route_smoke.py
Exit code 0 only if every route was answered by the expected service container with a non-5xx status."""
import json
import re
import subprocess
import sys

ROUTES = [  # (method, path, json body, expected container prefix)
    ("POST", "/cust_api/user_login", {}, "auth-user"),
    ("POST", "/cust_api/get_property_list", {"page": 1, "page_size": 1}, "property"),
    ("POST", "/cust_api/filter_property", {"page": 1, "page_size": 1}, "search"),
    ("POST", "/cust_api/get_project_list", {"page": 1, "page_size": 1}, "project"),
    ("POST", "/cust_api/get_offer", {"page": 1, "page_size": 1}, "offers"),
    ("POST", "/cust_api/get_my_offer_appointments", {}, "appointments"),
    ("GET", "/cust_api/get_subscription_plans", None, "billing"),
    ("GET", "/api/get_notifications", None, "notification"),
    ("POST", "/cust_api/get_property_images", {"property_id": "000000000000000000000000"}, "media"),
    ("GET", "/cust_api/get_setting", None, "admin-ops"),
    ("GET", "/api/get_activities", None, "analytics"),
    ("GET", "/cust_api/get_nri_leads", None, "leads"),
    ("POST", "/cust_api/get_home_data", {}, "backend"),                 # the one aggregator that intentionally stays in the monolith
]

RUNNER = r'''
import json, requests, sys
out = []
for m, p, b in json.loads(sys.argv[1]):
    r = requests.request(m, "http://nginx:8000" + p, json=b, headers={"Host": "localhost:8000"}, timeout=90)
    out.append((p, r.status_code, r.headers.get("X-Request-ID", "")))
print(json.dumps(out))
'''


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True, encoding="utf-8", errors="replace").stdout


payload = json.dumps([(m, p, b) for m, p, b, _ in ROUTES])
raw = sh("docker", "exec", "apnaghar-backend-1", "python", "-c", RUNNER, payload).strip().splitlines()[-1]
answers = {p: (code, rid) for p, code, rid in json.loads(raw)}
ips = {}
for name in sh("docker", "ps", "--format", "{{.Names}}").split():
    for ip in sh("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}", name).split():
        ips[ip] = name.replace("apnaghar-", "").rsplit("-", 1)[0]
log = sh("docker", "logs", "--since", "10m", "apnaghar-nginx-1") + ""
log += subprocess.run(["docker", "logs", "--since", "10m", "apnaghar-nginx-1"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
ok_all = True
for m, p, _b, want in ROUTES:
    code, rid = answers[p]
    line = next((l for l in log.splitlines() if rid and f"rid={rid}" in l), "")
    if not line:    # the monolith does not echo X-Request-ID: take the newest log line for this path
        line = next((l for l in reversed(log.splitlines()) if f" {p} HTTP" in l and "up=" in l), "")
    up = re.search(r"up=([^ ]+)", line)
    served = [ips.get(x.strip().split(":")[0], x.strip()) for x in (up.group(1).split(",") if up else [])]
    final = served[-1] if served else "?"
    ok = final == want and code < 500
    ok_all &= ok
    print(f"{'PASS' if ok else 'FAIL'}  {m:4} {p:38} -> {final:13} (expected {want:12}) HTTP {code}")
print("\nALL ROUTES SERVED BY THE EXPECTED CONTAINER" if ok_all else "\nSOME ROUTES DID NOT GO WHERE EXPECTED")
sys.exit(0 if ok_all else 1)
