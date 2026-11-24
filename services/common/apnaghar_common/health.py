"""Health endpoints. /health/live = the process answers. /health/ready = the process answers AND MongoDB is reachable.
Docker health checks and the gateway use /health/ready, so a service that lost its database stops receiving traffic and recovers by itself."""
import logging
import os
import threading

from django.conf import settings
from django.http import JsonResponse

log = logging.getLogger("apnaghar.health")
_lock = threading.Lock()
_client = None


def _service():
    return os.environ.get("SERVICE_NAME", "-")


def _mongo():
    global _client
    with _lock:
        if _client is None:
            import pymongo
            host = settings.DATABASES["default"]["CLIENT"]["host"]      # may contain credentials: never logged
            _client = pymongo.MongoClient(host, serverSelectionTimeoutMS=1500, connectTimeoutMS=1500, socketTimeoutMS=2000)
        return _client


def ping_database():
    _mongo().admin.command("ping")


def live(request):
    return JsonResponse({"status": "live", "service": _service()})


def ready(request):
    try:
        ping_database()
    except Exception as exc:   # noqa: BLE001
        log.warning("not ready: database check failed (%s)", type(exc).__name__)
        return JsonResponse({"status": "unavailable", "service": _service(), "reason": "database"}, status=503)
    return JsonResponse({"status": "ready", "service": _service()})
