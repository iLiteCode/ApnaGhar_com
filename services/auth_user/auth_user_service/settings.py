"""auth-user service settings = the existing Docker settings (which import the project's Admin.settings untouched) plus:
its own URL configuration, request-id + JWT(log-only) middleware, and structured JSON logging."""
from docker_settings import *  # noqa: F401,F403
from docker_settings import MIDDLEWARE as _BASE_MIDDLEWARE

from apnaghar_common.jsonlog import logging_config

ROOT_URLCONF = "auth_user_service.urls"

# request id first so every later log line (including CORS/auth) carries the correlation id
MIDDLEWARE = ["apnaghar_common.middleware.RequestIDMiddleware", "apnaghar_common.middleware.JwtLogOnlyMiddleware", "apnaghar_common.middleware.EventEmitterMiddleware"] + list(_BASE_MIDDLEWARE)

LOGGING = logging_config()

# Log-only JWT: issued as the X-ApnaGhar-JWT response header on these login paths; the JSON body is never altered.
JWT_ISSUE_RULES = {
    "/cust_api/user_login": "auth_user_service.jwt_rules.customer_login",
    "/api/login": "auth_user_service.jwt_rules.admin_login",
}
JWT_MODE = "log-only"

# Phase 13: this service publishes events (through the outbox; see apnaghar_common/events.py). Inert until EVENTS_ENABLED=true in the environment.
EVENT_RULE_SET = "auth-user"
