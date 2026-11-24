"""Structured (JSON) logging with a correlation id that follows a request across services.
Never log secrets: callers pass messages, this module never adds request bodies, headers or query strings."""
import json
import logging
import os
import threading
from datetime import datetime, timezone

_ctx = threading.local()


def set_request_id(value):
    _ctx.request_id = value


def get_request_id():
    return getattr(_ctx, "request_id", "-")


class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = get_request_id()
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record):
        doc = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "service": os.environ.get("SERVICE_NAME", "-"),
            "logger": record.name,
            "msg": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
        }
        if record.exc_info:
            doc["exc"] = self.formatException(record.exc_info)
        return json.dumps(doc, default=str, ensure_ascii=False)


def logging_config(level=None, json_format=None):
    """Django LOGGING dict. LOG_FORMAT=json (default for services) or text."""
    level = (level or os.environ.get("LOG_LEVEL") or "INFO").upper()
    json_format = (os.environ.get("LOG_FORMAT", "json") == "json") if json_format is None else json_format
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"request_id": {"()": "apnaghar_common.jsonlog.RequestIdFilter"}},
        "formatters": {
            "json": {"()": "apnaghar_common.jsonlog.JsonFormatter"},
            "text": {"format": "%(asctime)s %(levelname)s [%(request_id)s] %(name)s: %(message)s"},
        },
        "handlers": {"console": {"class": "logging.StreamHandler", "filters": ["request_id"], "formatter": "json" if json_format else "text"}},
        "root": {"handlers": ["console"], "level": level},
        "loggers": {"django.server": {"level": "WARNING"}},
    }
