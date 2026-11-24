"""Service-to-service HTTP calls that cannot hang or cascade: hard timeouts, bounded retries, a circuit breaker, request-id propagation.
Used from Phase 6 (e.g. property -> billing quota check); included now so every service shares one tested implementation."""
import logging
import os
import threading
import time

import requests

from .jsonlog import get_request_id

log = logging.getLogger("apnaghar.resilience")


class ServiceUnavailable(Exception):
    """The upstream could not be used (breaker open, timeout, connection error, 5xx after retries). Callers decide the fallback."""


class CircuitBreaker:
    """closed -> (N consecutive failures) -> open -> (after reset_seconds) -> half-open (one probe) -> closed | open."""

    def __init__(self, name, failure_threshold=None, reset_seconds=None, clock=time.monotonic):
        self.name = name
        self.failure_threshold = failure_threshold or int(os.environ.get("CIRCUIT_FAILURE_THRESHOLD", "5"))
        self.reset_seconds = reset_seconds or float(os.environ.get("CIRCUIT_RESET_SECONDS", "20"))
        self._clock, self._lock = clock, threading.Lock()
        self._failures, self._opened_at, self._probing = 0, None, False

    @property
    def state(self):
        with self._lock:
            if self._opened_at is None:
                return "closed"
            return "half-open" if self._clock() - self._opened_at >= self.reset_seconds else "open"

    def allow(self):
        with self._lock:
            if self._opened_at is None:
                return True
            if self._clock() - self._opened_at >= self.reset_seconds and not self._probing:
                self._probing = True            # exactly one probe request is let through
                return True
            return False

    def success(self):
        with self._lock:
            if self._opened_at is not None:
                log.info("circuit %s closed again", self.name)
            self._failures, self._opened_at, self._probing = 0, None, False

    def failure(self):
        with self._lock:
            self._probing = False
            self._failures += 1
            if self._failures >= self.failure_threshold or self._opened_at is not None:
                if self._opened_at is None:
                    log.warning("circuit %s OPEN after %d consecutive failures", self.name, self._failures)
                self._opened_at = self._clock()


def call_service(method, url, *, breaker, json=None, params=None, timeout=None, retries=None, session=None, sleep=time.sleep):
    """Returns a requests.Response (any status < 500). Raises ServiceUnavailable otherwise. 4xx are NOT failures of the upstream."""
    timeout = timeout or float(os.environ.get("UPSTREAM_TIMEOUT_SECONDS", "2"))
    retries = int(os.environ.get("UPSTREAM_RETRIES", "1")) if retries is None else retries
    headers = {"X-Request-ID": get_request_id()}
    token = os.environ.get("SERVICE_TOKEN", "")
    if token:
        headers["X-Service-Token"] = token
    if not breaker.allow():
        raise ServiceUnavailable(f"{breaker.name}: circuit open")
    http = session or requests
    last = None
    for attempt in range(retries + 1):
        try:
            response = http.request(method, url, json=json, params=params, headers=headers, timeout=(timeout, timeout))
            if response.status_code < 500:
                breaker.success()
                return response
            last = f"HTTP {response.status_code}"
        except (requests.ConnectionError, requests.Timeout) as exc:
            last = type(exc).__name__
        if attempt < retries:
            sleep(0.1 * (2 ** attempt))
    breaker.failure()
    raise ServiceUnavailable(f"{breaker.name}: {last}")
