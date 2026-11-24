"""Django middleware shared by every service.
* RequestIDMiddleware  - correlation id (X-Request-ID in/out) + one structured access-log line per request (path only, never the query string).
* JwtLogOnlyMiddleware - Phase 5: validates and LOGS a presented Bearer JWT and may ISSUE one on configured login paths (as a response
                         header, so the JSON body that existing frontends parse is byte-for-byte unchanged). It never rejects a request."""
import json
import logging
import re
import time
import uuid

from django.conf import settings
from django.utils.module_loading import import_string

from . import jwt_tokens
from .jsonlog import set_request_id

access_log = logging.getLogger("apnaghar.access")
jwt_log = logging.getLogger("apnaghar.jwt")
_SAFE_ID = re.compile(r"[^A-Za-z0-9_\-]")


def _clean_request_id(value):
    value = _SAFE_ID.sub("", value or "")[:64]
    return value or uuid.uuid4().hex


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        rid = _clean_request_id(request.META.get("HTTP_X_REQUEST_ID"))
        request.request_id = rid
        set_request_id(rid)
        started = time.monotonic()
        status = 500
        try:
            response = self.get_response(request)
            status = response.status_code
            response["X-Request-ID"] = rid
            return response
        finally:
            if not request.path.startswith("/health/"):      # health probes would drown the log
                access_log.info("%s %s -> %s in %dms", request.method, request.path, status, (time.monotonic() - started) * 1000)
            set_request_id("-")


class JwtLogOnlyMiddleware:
    """settings.JWT_ISSUE_RULES = {"/path": "dotted.path.to.func"}; func(request, body_json) -> (subject, role) | None."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.rules = {p: import_string(f) for p, f in getattr(settings, "JWT_ISSUE_RULES", {}).items()}
        mode = (getattr(settings, "JWT_MODE", "log-only") or "log-only").strip().lower()
        if mode != "log-only":
            jwt_log.warning("JWT_MODE=%s requested, but this release only supports log-only; nothing will be rejected", mode)
        if not jwt_tokens.enabled():
            jwt_log.info("JWT disabled (JWT_SIGNING_KEY not set or shorter than %d characters)", jwt_tokens.MIN_KEY_CHARS)

    def __call__(self, request):
        auth = request.META.get("HTTP_AUTHORIZATION", "")
        if jwt_tokens.enabled() and auth.lower().startswith("bearer "):
            ok, result = jwt_tokens.verify(auth[7:].strip())
            if ok:
                request.jwt_claims = result
                jwt_log.info("jwt ok role=%s sub=%s", result.get("role"), result.get("sub"))
            else:
                jwt_log.warning("jwt not accepted (%s); request continues because mode is log-only", result)
        response = self.get_response(request)
        rule = self.rules.get(request.path.rstrip("/") or "/")
        if rule and jwt_tokens.enabled() and response.status_code == 200:
            try:
                subject_role = rule(request, json.loads(response.content.decode("utf-8")))
                if subject_role:
                    token = jwt_tokens.issue(*subject_role)
                    if token:
                        response["X-ApnaGhar-JWT"] = token
                        jwt_log.info("jwt issued role=%s sub=%s", subject_role[1], subject_role[0])
            except Exception as exc:   # noqa: BLE001 - issuing must never break a login
                jwt_log.warning("jwt issue skipped: %s", type(exc).__name__)
        return response


class EventEmitterMiddleware:
    """Phase 13. After a view answered, turn selected successful responses into outbox events (see event_rules.py / events.py).
    * does nothing unless EVENTS_ENABLED is true, so adding it to a service changes no behaviour until the flag is switched on;
    * only looks at the response (and, for rules flagged `needs_request`, the small JSON request body that is read BEFORE the view runs);
    * can never change the response or raise: any problem is logged and the request continues."""

    MAX_BODY = 64 * 1024

    def __init__(self, get_response):
        from . import event_rules, events
        self.get_response = get_response
        self.events = events
        self.producer = getattr(settings, "SERVICE_NAME", None) or __import__("os").environ.get("SERVICE_NAME", "service")
        sets = getattr(settings, "EVENT_RULE_SET", "") or ""
        rules = event_rules.RULE_SETS.get(sets, [])
        self.rules = {(m, p): r for r in rules for m, p in [(r[0], r[1])]}

    def __call__(self, request):
        rule = self.rules.get((request.method, request.path.rstrip("/") or "/")) if self.events.enabled() else None
        req_json = None
        if rule and rule[6] and "json" in (request.META.get("CONTENT_TYPE") or "") and 0 < int(request.META.get("CONTENT_LENGTH") or 0) <= self.MAX_BODY:
            try:
                req_json = json.loads(request.body.decode("utf-8"))      # cached by Django, so the view still reads it normally
            except Exception:   # noqa: BLE001
                req_json = None
        response = self.get_response(request)
        if rule and response.status_code == rule[2]:
            try:
                built = rule[5](req_json, json.loads(response.content.decode("utf-8")))
                if built:
                    key, payload = built
                    event = self.events.make_event(rule[3], rule[4], payload, key, self.producer, getattr(request, "request_id", ""))
                    self.events.write_outbox(event)
            except Exception as exc:   # noqa: BLE001 - emitting must never break the request
                logging.getLogger("apnaghar.events").warning("event skipped: %s", type(exc).__name__)
        return response
