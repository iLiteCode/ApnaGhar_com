"""Container health check for the relay and the consumers: healthy while the main loop refreshed its heartbeat file in the last MAX_AGE seconds.
Deliberately independent of Kafka: a Kafka outage must not get the relay restarted (it is expected to wait and retry)."""
import os
import sys
import time

path = os.environ.get("HEALTH_FILE", "/tmp/relay.alive")
max_age = float(os.environ.get("HEALTH_MAX_AGE", "60"))
try:
    ok = time.time() - float(open(path).read().strip()) < max_age
except (OSError, ValueError):
    ok = False
sys.exit(0 if ok else 1)
