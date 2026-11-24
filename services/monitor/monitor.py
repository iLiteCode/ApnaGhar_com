"""ApnaGhar monitor (Phase 16): one tiny process that watches the whole stack and publishes the result.

    GET /status    JSON: every component (per replica), MongoDB, Redis, Kafka (broker, consumer lag), event backlog (outbox), dead letters, and the ALERTS currently firing
    GET /metrics   the same facts in Prometheus text format (scrape it with Prometheus, or just read it)
    GET /health    this monitor's own liveness (always 200 while the process runs)

A background thread refreshes everything every INTERVAL seconds with short timeouts and stores the result; the HTTP handlers only serve the stored copy, so a
slow or dead component can never make the monitor slow, and scraping it costs nothing. The monitor only READS: it never restarts, changes or writes anything
(the single exception is none: it opens no write connection to MongoDB).

Environment: MONGO_URI, MONGO_DB, REDIS_URL, KAFKA_BOOTSTRAP_SERVERS, MONITOR_INTERVAL (10), PORT (9100), plus the ALERT_* thresholds below.
"""
import json
import logging
import os
import socket
import threading
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymongo

log = logging.getLogger("monitor")
INTERVAL = float(os.environ.get("MONITOR_INTERVAL", "10"))
PORT = int(os.environ.get("PORT", "9100"))
# thresholds that make an alert fire
ALERT_OUTBOX_AGE_SECONDS = float(os.environ.get("ALERT_OUTBOX_AGE_SECONDS", "120"))
ALERT_CONSUMER_LAG = int(os.environ.get("ALERT_CONSUMER_LAG", "100"))
ALERT_MONGO_MS = float(os.environ.get("ALERT_MONGO_MS", "500"))
ALERT_DEAD_LETTERS_1H = int(os.environ.get("ALERT_DEAD_LETTERS_1H", "1"))

# (name, tier, URL path). Every replica of a name is checked separately (the name resolves to all of them).
SERVICES = [("auth-user", "critical", "/health/ready"), ("property", "critical", "/health/ready"), ("search", "standard", "/health/ready"), ("project", "standard", "/health/ready"),
            ("offers", "standard", "/health/ready"), ("appointments", "optional", "/health/ready"), ("billing", "standard", "/health/ready"),
            ("notification", "optional", "/health/ready"), ("media", "optional", "/health/ready"), ("admin-ops", "optional", "/health/ready"),
            ("analytics", "optional", "/health/ready"), ("leads", "optional", "/health/ready")]
OTHER = [("backend", "critical", 8000, "/api/login/", (200, 400, 401, 403, 405)), ("customer-frontend", "standard", 80, "/", (200,)),
         ("admin-frontend", "standard", 80, "/admin/", (200,))]
GROUPS = {"analytics-consumer": ["user-events", "property-events", "offer-events", "appointment-events", "payment-events", "subscription-events"],
          "notification-consumer": ["appointment-events"]}

state = {"updated": None, "status": {"started": datetime.now(timezone.utc).isoformat(), "components": [], "alerts": [], "note": "first refresh pending"}}
lock = threading.Lock()


def http_check(host, port, path, ok_codes=(200,), timeout=2.0):
    t = time.time()
    try:
        req = urllib.request.Request(f"http://{host}:{port}{path}", method="GET")
        try:
            code = urllib.request.urlopen(req, timeout=timeout).status
        except urllib.error.HTTPError as e:      # an HTTP answer at all proves the process is up
            code = e.code
        return {"up": code in ok_codes, "code": code, "ms": round((time.time() - t) * 1000)}
    except Exception as exc:   # noqa: BLE001
        return {"up": False, "code": 0, "ms": round((time.time() - t) * 1000), "error": type(exc).__name__}


def resolve(name):
    try:
        return sorted({a[4][0] for a in socket.getaddrinfo(name, None, socket.AF_INET)})
    except OSError:
        return []


def check_components():
    out = []
    for name, tier, path in SERVICES:
        ips = resolve(name)
        if not ips:
            out.append({"component": name, "tier": tier, "replica": "-", "up": False, "error": "not running (name does not resolve)"})
        for ip in ips:
            out.append({"component": name, "tier": tier, "replica": ip, **http_check(ip, 8000, path)})
    for name, tier, port, path, ok in OTHER:
        ips = resolve(name)
        if not ips:
            out.append({"component": name, "tier": tier, "replica": "-", "up": False, "error": "not running (name does not resolve)"})
        for ip in ips:
            out.append({"component": name, "tier": tier, "replica": ip, **http_check(ip, port, path, ok)})
    r = http_check("nginx", 8081, "/status")
    out.append({"component": "gateway", "tier": "critical", "replica": "nginx", **r})
    return out


def gateway_counters():
    try:
        text = urllib.request.urlopen("http://nginx:8081/status", timeout=2).read().decode()
        nums = text.split("\n")[2].split()
        return {"active_connections": int(text.split()[2]), "accepted": int(nums[0]), "handled": int(nums[1]), "requests": int(nums[2])}
    except Exception:   # noqa: BLE001
        return None


def redis_check():
    url = os.environ.get("REDIS_URL", "redis://redis:6379/0")
    host, port = url.split("//")[1].split("/")[0].split(":")[0], int((url.split("//")[1].split("/")[0].split(":") + ["6379"])[1])
    t = time.time()
    try:
        with socket.create_connection((host, port), timeout=2) as s:
            s.settimeout(2); s.sendall(b"PING\r\n")
            ok = s.recv(16).startswith(b"+PONG")
        return {"up": ok, "ms": round((time.time() - t) * 1000)}
    except Exception as exc:   # noqa: BLE001
        return {"up": False, "error": type(exc).__name__}


def mongo_check(db_client, dbname):
    t = time.time()
    try:
        db_client.admin.command("ping")
        ms = round((time.time() - t) * 1000)
        db = db_client[dbname]
        now = datetime.now(timezone.utc)
        ob = db["outbox_events"]
        oldest = ob.find_one({"status": {"$in": ["pending", "sending"]}}, sort=[("created_at", 1)])
        age = (now - oldest["created_at"].replace(tzinfo=timezone.utc)).total_seconds() if oldest else 0
        events = {"pending": ob.count_documents({"status": "pending"}), "sending": ob.count_documents({"status": "sending"}), "failed": ob.count_documents({"status": "failed"}),
                  "oldest_unsent_age_seconds": round(age, 1)}
        dead = db["dead_letter_events"].count_documents({"failed_at": {"$gte": datetime.fromtimestamp(time.time() - 3600, timezone.utc)}})
        return {"up": True, "ms": ms}, events, dead
    except Exception as exc:   # noqa: BLE001
        return {"up": False, "error": type(exc).__name__}, None, None


def kafka_check():
    try:
        from kafka import KafkaAdminClient, KafkaConsumer, TopicPartition
        bs = os.environ.get("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092").split(",")
        admin = KafkaAdminClient(bootstrap_servers=bs, request_timeout_ms=4000, api_version_auto_timeout_ms=3000, client_id="monitor")
        probe = KafkaConsumer(bootstrap_servers=bs, request_timeout_ms=4000, api_version_auto_timeout_ms=3000, client_id="monitor-probe", group_id=None)
        lag = {}
        for group, topics in GROUPS.items():
            committed = {(tp.topic, tp.partition): om.offset for tp, om in admin.list_consumer_group_offsets(group).items()}
            tps = [TopicPartition(t, p) for t in topics for p in (probe.partitions_for_topic(t) or [])]
            ends = probe.end_offsets(tps) if tps else {}
            lag[group] = sum(max(0, ends[tp] - committed.get((tp.topic, tp.partition), 0)) for tp in tps)
        probe.close(); admin.close()
        return {"up": True, "consumer_lag": lag}
    except Exception as exc:   # noqa: BLE001
        return {"up": False, "error": type(exc).__name__}


def evaluate(components, mongo, redis, kafka, events, dead):
    alerts = []

    def add(severity, name, detail):
        alerts.append({"severity": severity, "alert": name, "detail": detail})
    names = {}
    for c in components:
        names.setdefault(c["component"], []).append(c)
    for name, reps in names.items():
        up = [r for r in reps if r.get("up")]
        tier = reps[0]["tier"]
        if not up:
            add("critical" if tier == "critical" else "warning", "ComponentDown", f"{name}: no replica is healthy ({tier} tier)")
        elif len(up) < len(reps):
            add("warning", "ReplicaDown", f"{name}: {len(up)} of {len(reps)} replicas healthy")
    if not mongo.get("up"):
        add("critical", "MongoDown", "MongoDB does not answer")
    elif mongo["ms"] > ALERT_MONGO_MS:
        add("warning", "MongoSlow", f"ping took {mongo['ms']} ms")
    if not redis.get("up"):
        add("warning", "RedisDown", "Redis does not answer (caches fall back to MongoDB)")
    if not kafka.get("up"):
        add("warning", "KafkaDown", "Kafka does not answer; events wait in the MongoDB outbox")
    else:
        for g, n in kafka["consumer_lag"].items():
            if n > ALERT_CONSUMER_LAG:
                add("warning", "ConsumerLag", f"{g} is {n} messages behind")
    if events:
        if events["oldest_unsent_age_seconds"] > ALERT_OUTBOX_AGE_SECONDS:
            add("warning", "OutboxStuck", f"the oldest unpublished event is {events['oldest_unsent_age_seconds']:.0f} s old ({events['pending']} pending)")
        if events["failed"]:
            add("critical", "OutboxFailed", f"{events['failed']} events gave up publishing")
    if dead is not None and dead >= ALERT_DEAD_LETTERS_1H:
        add("warning", "DeadLetters", f"{dead} event(s) were dead-lettered in the last hour")
    return alerts


def refresh(client, dbname):
    comps = check_components()
    mongo, events, dead = mongo_check(client, dbname)
    redis, kafka = redis_check(), kafka_check()
    alerts = evaluate(comps, mongo, redis, kafka, events, dead)
    with lock:
        state["updated"] = time.time()
        state["status"] = {"updated": datetime.now(timezone.utc).isoformat(), "overall": "critical" if any(a["severity"] == "critical" for a in alerts) else ("degraded" if alerts else "ok"),
                           "alerts": alerts, "components": comps, "mongodb": mongo, "redis": redis, "kafka": kafka, "events": events, "dead_letters_last_hour": dead,
                           "gateway": gateway_counters()}


def metrics_text():
    with lock:
        s = dict(state["status"])
    if "components" not in s or not s["components"]:
        return "# monitor has not completed its first refresh yet\n"
    L = ["# HELP apnaghar_component_up 1 when the replica answered its health check", "# TYPE apnaghar_component_up gauge"]
    for c in s["components"]:
        L.append(f'apnaghar_component_up{{component="{c["component"]}",tier="{c["tier"]}",replica="{c["replica"]}"}} {1 if c.get("up") else 0}')
    L += ["# TYPE apnaghar_component_response_ms gauge"] + [f'apnaghar_component_response_ms{{component="{c["component"]}",replica="{c["replica"]}"}} {c["ms"]}' for c in s["components"] if "ms" in c]
    L += ["# TYPE apnaghar_mongodb_up gauge", f'apnaghar_mongodb_up {1 if s["mongodb"].get("up") else 0}']
    if s["mongodb"].get("ms") is not None:
        L += ["# TYPE apnaghar_mongodb_ping_ms gauge", f'apnaghar_mongodb_ping_ms {s["mongodb"]["ms"]}']
    L += ["# TYPE apnaghar_redis_up gauge", f'apnaghar_redis_up {1 if s["redis"].get("up") else 0}', "# TYPE apnaghar_kafka_up gauge", f'apnaghar_kafka_up {1 if s["kafka"].get("up") else 0}']
    for g, n in (s["kafka"].get("consumer_lag") or {}).items():
        L.append(f'apnaghar_kafka_consumer_lag{{group="{g}"}} {n}')
    if s.get("events"):
        L += ["# TYPE apnaghar_outbox_events gauge"] + [f'apnaghar_outbox_events{{status="{k}"}} {s["events"][k]}' for k in ("pending", "sending", "failed")]
        L += ["# TYPE apnaghar_outbox_oldest_unsent_age_seconds gauge", f'apnaghar_outbox_oldest_unsent_age_seconds {s["events"]["oldest_unsent_age_seconds"]}']
    if s.get("dead_letters_last_hour") is not None:
        L += ["# TYPE apnaghar_dead_letters_last_hour gauge", f'apnaghar_dead_letters_last_hour {s["dead_letters_last_hour"]}']
    if s.get("gateway"):
        L += ["# TYPE apnaghar_gateway_requests_total counter", f'apnaghar_gateway_requests_total {s["gateway"]["requests"]}', "# TYPE apnaghar_gateway_active_connections gauge",
              f'apnaghar_gateway_active_connections {s["gateway"]["active_connections"]}']
    L += ["# TYPE apnaghar_alerts_firing gauge"] + [f'apnaghar_alerts_firing{{alert="{a["alert"]}",severity="{a["severity"]}"}} 1' for a in s["alerts"]]
    L.append(f'apnaghar_monitor_last_refresh_timestamp_seconds {state["updated"] or 0}')
    return "\n".join(L) + "\n"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        data = body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_GET(self):
        if self.path.startswith("/status"):
            with lock:
                body = json.dumps(state["status"], default=str, indent=1)
            self._send(200, body, "application/json")
        elif self.path.startswith("/metrics"):
            self._send(200, metrics_text(), "text/plain; version=0.0.4")
        elif self.path.startswith("/health"):
            self._send(200, '{"status":"ok","component":"monitor"}', "application/json")
        else:
            self._send(404, '{"error":"not found"}', "application/json")


def loop():
    client = pymongo.MongoClient(os.environ.get("MONGO_URI") or "mongodb://host.docker.internal:27017/", serverSelectionTimeoutMS=2000, connectTimeoutMS=2000, socketTimeoutMS=3000, appname="monitor")
    dbname = os.environ.get("MONGO_DB") or "ApnaGhar"
    while True:
        try:
            refresh(client, dbname)
        except Exception as exc:   # noqa: BLE001 - the monitor itself must never die of a bad probe
            log.warning("refresh failed: %s", type(exc).__name__)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    logging.basicConfig(level="INFO", format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
    threading.Thread(target=loop, daemon=True).start()
    log.info("monitor listening on :%d (refresh every %.0fs)", PORT, INTERVAL)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
