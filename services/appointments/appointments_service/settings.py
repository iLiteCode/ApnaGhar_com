"""appointments service settings = the existing Docker settings (which import the project's Admin.settings untouched) plus:
its own URL configuration, request-id + JWT(log-only) middleware, and structured JSON logging."""
from docker_settings import *  # noqa: F401,F403
from docker_settings import MIDDLEWARE as _BASE_MIDDLEWARE

from apnaghar_common.jsonlog import logging_config

ROOT_URLCONF = "appointments_service.urls"

MIDDLEWARE = ["apnaghar_common.middleware.RequestIDMiddleware", "apnaghar_common.middleware.JwtLogOnlyMiddleware", "apnaghar_common.middleware.EventEmitterMiddleware"] + list(_BASE_MIDDLEWARE)

LOGGING = logging_config()

JWT_ISSUE_RULES = {}          # this service never issues tokens; it only validates/logs a presented one (log-only)
JWT_MODE = "log-only"

# Phase 13: this service publishes events (through the outbox; see apnaghar_common/events.py). Inert until EVENTS_ENABLED=true in the environment.
EVENT_RULE_SET = "appointments"
