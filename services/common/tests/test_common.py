"""Unit tests for apnaghar_common (no MongoDB, no network). Run:  PYTHONPATH=services/common python -m unittest discover -s services/common/tests -v"""
import io
import json
import logging
import os
import unittest
from unittest import mock

import django
from django.conf import settings

if not settings.configured:
    settings.configure(DEBUG=False, SECRET_KEY="x" * 40, ALLOWED_HOSTS=["*"], ROOT_URLCONF=__name__, USE_TZ=True,
                       DATABASES={"default": {"ENGINE": "django.db.backends.dummy", "CLIENT": {"host": "mongodb://127.0.0.1:1/"}}},
                       JWT_MODE="log-only", JWT_ISSUE_RULES={"/login": f"{__name__}.rule_login"})
    django.setup()

from django.http import HttpResponse, JsonResponse                      # noqa: E402
from django.test import RequestFactory                                  # noqa: E402

from apnaghar_common import health, jwt_tokens                          # noqa: E402
from apnaghar_common.jsonlog import JsonFormatter, RequestIdFilter, set_request_id  # noqa: E402
from apnaghar_common.middleware import JwtLogOnlyMiddleware, RequestIDMiddleware   # noqa: E402
from apnaghar_common.resilience import CircuitBreaker, ServiceUnavailable, call_service  # noqa: E402

urlpatterns = []
STRONG = "k" * 48
BODY = {"status": 1, "user": {"_id": "u-1"}}


def rule_login(request, body):
    return (body["user"]["_id"], "customer") if body.get("status") == 1 else None


class JsonLogTests(unittest.TestCase):
    def test_json_with_request_id_and_no_extra_fields(self):
        set_request_id("rid-123")
        rec = logging.LogRecord("n", logging.INFO, __file__, 1, "hello %s", ("world",), None)
        RequestIdFilter().filter(rec)
        doc = json.loads(JsonFormatter().format(rec))
        self.assertEqual((doc["msg"], doc["request_id"], doc["level"]), ("hello world", "rid-123", "INFO"))
        self.assertEqual(set(doc), {"ts", "level", "service", "logger", "msg", "request_id"})
        set_request_id("-")


class JwtTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {"JWT_SIGNING_KEY": STRONG}); self.env.start()

    def tearDown(self):
        self.env.stop()

    def test_disabled_without_or_with_weak_key(self):
        with mock.patch.dict(os.environ, {"JWT_SIGNING_KEY": ""}):
            self.assertFalse(jwt_tokens.enabled()); self.assertIsNone(jwt_tokens.issue("u", "customer")); self.assertEqual(jwt_tokens.verify("x"), (False, "disabled"))
        with mock.patch.dict(os.environ, {"JWT_SIGNING_KEY": "short"}):
            self.assertFalse(jwt_tokens.enabled())

    def test_roundtrip(self):
        ok, claims = jwt_tokens.verify(jwt_tokens.issue("u-1", "customer"))
        self.assertTrue(ok); self.assertEqual((claims["sub"], claims["role"], claims["iss"]), ("u-1", "customer", jwt_tokens.ISSUER))

    def test_expired_tampered_wrong_key_and_wrong_issuer_are_rejected(self):
        self.assertEqual(jwt_tokens.verify(jwt_tokens.issue("u", "c", ttl=-10)), (False, "expired"))
        good = jwt_tokens.issue("u", "customer")
        self.assertEqual(jwt_tokens.verify(good[:-3] + ("AAA" if not good.endswith("AAA") else "BBB")), (False, "invalid"))
        with mock.patch.dict(os.environ, {"JWT_SIGNING_KEY": "z" * 48}):
            self.assertEqual(jwt_tokens.verify(good), (False, "invalid"))
        import jwt as pyjwt
        evil = pyjwt.encode({"iss": "someone-else", "sub": "u", "exp": 9999999999}, STRONG, algorithm="HS256")
        self.assertEqual(jwt_tokens.verify(evil), (False, "invalid"))
        none_alg = pyjwt.encode({"iss": jwt_tokens.ISSUER, "sub": "u", "exp": 9999999999}, None, algorithm="none")
        self.assertEqual(jwt_tokens.verify(none_alg), (False, "invalid"))     # alg=none attack


class MiddlewareTests(unittest.TestCase):
    def setUp(self):
        self.rf = RequestFactory()
        self.env = mock.patch.dict(os.environ, {"JWT_SIGNING_KEY": STRONG}); self.env.start()

    def tearDown(self):
        self.env.stop()

    def _stack(self, view):
        return RequestIDMiddleware(JwtLogOnlyMiddleware(view))

    def test_request_id_generated_echoed_and_sanitised(self):
        resp = self._stack(lambda r: HttpResponse("ok"))(self.rf.get("/x"))
        self.assertRegex(resp["X-Request-ID"], r"^[0-9a-f]{32}$")
        resp = self._stack(lambda r: HttpResponse("ok"))(self.rf.get("/x", HTTP_X_REQUEST_ID="abc-123"))
        self.assertEqual(resp["X-Request-ID"], "abc-123")
        resp = self._stack(lambda r: HttpResponse("ok"))(self.rf.get("/x", HTTP_X_REQUEST_ID="a b\r\nX-Evil: 1;<script>"))
        self.assertEqual(resp["X-Request-ID"], "abX-Evil1script")           # header-injection characters removed

    def test_access_log_has_path_but_never_the_query_string(self):
        with self.assertLogs("apnaghar.access", "INFO") as cm:
            self._stack(lambda r: HttpResponse("ok"))(self.rf.get("/search", {"token": "SECRET-VALUE"}))
        self.assertIn("/search", cm.output[0]); self.assertNotIn("SECRET-VALUE", cm.output[0])

    def test_invalid_jwt_is_logged_but_request_is_not_rejected(self):
        with self.assertLogs("apnaghar.jwt", "WARNING") as cm:
            resp = self._stack(lambda r: HttpResponse("ok"))(self.rf.get("/x", HTTP_AUTHORIZATION="Bearer not.a.token"))
        self.assertEqual(resp.status_code, 200); self.assertTrue(any("not accepted" in l for l in cm.output))
        self.assertFalse(any("not.a.token" in l for l in cm.output))        # the token itself is never logged

    def test_valid_jwt_is_accepted_and_logged(self):
        seen = {}
        def view(r):
            seen["claims"] = getattr(r, "jwt_claims", None); return HttpResponse("ok")
        with self.assertLogs("apnaghar.jwt", "INFO") as cm:
            self._stack(view)(self.rf.get("/x", HTTP_AUTHORIZATION="Bearer " + jwt_tokens.issue("u-9", "customer")))
        self.assertEqual(seen["claims"]["sub"], "u-9"); self.assertTrue(any("jwt ok" in l for l in cm.output))

    def test_login_issues_jwt_in_a_header_and_leaves_the_body_untouched(self):
        raw = json.dumps(BODY).encode()
        resp = self._stack(lambda r: HttpResponse(raw, content_type="application/json"))(self.rf.post("/login"))
        self.assertEqual(resp.content, raw)                                   # body byte-for-byte unchanged
        ok, claims = jwt_tokens.verify(resp["X-ApnaGhar-JWT"])
        self.assertTrue(ok); self.assertEqual((claims["sub"], claims["role"]), ("u-1", "customer"))

    def test_no_jwt_issued_on_failed_login_or_when_disabled(self):
        resp = self._stack(lambda r: JsonResponse({"status": 0}, status=401))(self.rf.post("/login"))
        self.assertNotIn("X-ApnaGhar-JWT", resp)
        with mock.patch.dict(os.environ, {"JWT_SIGNING_KEY": ""}):
            resp = self._stack(lambda r: JsonResponse(BODY))(self.rf.post("/login"))
        self.assertNotIn("X-ApnaGhar-JWT", resp)

    def test_rule_errors_never_break_a_login(self):
        resp = self._stack(lambda r: HttpResponse(b"<html>not json</html>"))(self.rf.post("/login"))
        self.assertEqual(resp.status_code, 200); self.assertEqual(resp.content, b"<html>not json</html>")


class CircuitBreakerTests(unittest.TestCase):
    def test_opens_after_threshold_then_half_open_single_probe_then_closes(self):
        t = [0.0]; cb = CircuitBreaker("x", failure_threshold=3, reset_seconds=10, clock=lambda: t[0])
        for _ in range(3): cb.failure()
        self.assertEqual(cb.state, "open"); self.assertFalse(cb.allow())
        t[0] = 11.0
        self.assertEqual(cb.state, "half-open"); self.assertTrue(cb.allow()); self.assertFalse(cb.allow())   # only one probe
        cb.success(); self.assertEqual(cb.state, "closed"); self.assertTrue(cb.allow())

    def test_failed_probe_reopens(self):
        t = [0.0]; cb = CircuitBreaker("x", failure_threshold=1, reset_seconds=5, clock=lambda: t[0])
        cb.failure(); t[0] = 6.0; self.assertTrue(cb.allow()); cb.failure()
        self.assertEqual(cb.state, "open"); self.assertFalse(cb.allow())


class CallServiceTests(unittest.TestCase):
    def _resp(self, code):
        r = mock.Mock(); r.status_code = code; return r

    def test_ok_and_4xx_are_not_upstream_failures(self):
        cb = CircuitBreaker("b", failure_threshold=2); s = mock.Mock(); s.request.return_value = self._resp(404)
        self.assertEqual(call_service("GET", "http://b/x", breaker=cb, session=s).status_code, 404); self.assertEqual(cb.state, "closed")

    def test_5xx_retried_then_unavailable_and_counted(self):
        cb = CircuitBreaker("b", failure_threshold=2); s = mock.Mock(); s.request.return_value = self._resp(503)
        with self.assertRaises(ServiceUnavailable): call_service("GET", "http://b/x", breaker=cb, session=s, retries=2, sleep=lambda *_: None)
        self.assertEqual(s.request.call_count, 3)                              # 1 try + 2 bounded retries

    def test_open_breaker_fails_fast_without_calling_the_network(self):
        cb = CircuitBreaker("b", failure_threshold=1); cb.failure(); s = mock.Mock()
        with self.assertRaises(ServiceUnavailable): call_service("GET", "http://b/x", breaker=cb, session=s)
        s.request.assert_not_called()

    def test_timeouts_and_connection_errors_become_unavailable_and_propagate_request_id(self):
        import requests
        cb = CircuitBreaker("b", failure_threshold=5); s = mock.Mock(); s.request.side_effect = requests.Timeout()
        set_request_id("rid-9")
        with self.assertRaises(ServiceUnavailable): call_service("POST", "http://b/x", breaker=cb, session=s, retries=0)
        self.assertEqual(s.request.call_args.kwargs["headers"]["X-Request-ID"], "rid-9")
        self.assertEqual(s.request.call_args.kwargs["timeout"], (2.0, 2.0)); set_request_id("-")


class HealthTests(unittest.TestCase):
    def test_ready_ok_and_503_without_leaking_details(self):
        with mock.patch.object(health, "ping_database", return_value=None):
            self.assertEqual(health.ready(RequestFactory().get("/health/ready")).status_code, 200)
        with mock.patch.object(health, "ping_database", side_effect=RuntimeError("mongodb://user:pw@host down")):
            resp = health.ready(RequestFactory().get("/health/ready"))
        self.assertEqual(resp.status_code, 503); self.assertNotIn(b"pw", resp.content); self.assertNotIn(b"mongodb", resp.content)

    def test_live_is_always_200(self):
        self.assertEqual(health.live(RequestFactory().get("/health/live")).status_code, 200)


if __name__ == "__main__":
    unittest.main()
