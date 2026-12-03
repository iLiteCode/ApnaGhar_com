"""Small helpers shared by the General Settings, Feedback and Notification modules."""
import logging
import re
from datetime import datetime, timezone as dt_tz

import pytz
from bson import ObjectId
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import config_manager as cm
from .account_guard import is_blocked_now
from .config_manager import ConfigError, _Viewer, _err, _get_row, _ok, _pub
from .models import User
from .subscriptions import Refused

log = logging.getLogger('apnaghar.admin_modules')
IST = pytz.timezone('Asia/Kolkata')
EMAIL_RE = re.compile(r'^[^\s@<>"]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}$')

__all__ = ['Refused', 'ok', 'IST', 'db', 'now', 'aware', 'iso', 'oid', 'text', 'truthy', 'intval', 'media', 'ist_day', 'when_ist', 'admins', 'admin_name', 'customer', 'audit',
           'read_settings', 'AdminView', 'PublicView', 'paginate', 'EMAIL_RE']


def db():
    connection.ensure_connection()
    return connection.connection


def now():
    return datetime.now(dt_tz.utc)


def aware(v):
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=dt_tz.utc)
    return None


def iso(v):
    a = aware(v)
    return a.isoformat() if a else None


def oid(v):
    v = str(v or '').strip()
    return ObjectId(v) if ObjectId.is_valid(v) else None


def text(v, limit):
    return str(v or '').strip()[:limit]


def truthy(v):
    return v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def intval(v, default=0):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def media(name):
    n = str(name or '').strip()
    if not n:
        return ''
    return n if n.startswith(('http://', 'https://', '/', 'data:')) else '/media/' + n


def ist_day(v):
    a = aware(v)
    return a.astimezone(IST).strftime('%Y-%m-%d') if a else ''


def when_ist(value, field, errors):
    """'YYYY-MM-DDTHH:MM' typed in India time -> aware UTC datetime (None when blank)."""
    value = text(value, 16)
    if not value:
        return None
    try:
        return IST.localize(datetime.strptime(value, '%Y-%m-%dT%H:%M')).astimezone(dt_tz.utc)
    except ValueError:
        errors[field] = 'Enter a valid date and time.'
        return None


def admins():
    from django.contrib.auth import get_user_model
    out = {}
    for u in get_user_model().objects.all():          # boolean filters on auth_user are not supported by the Mongo driver
        if u.is_staff:
            name = ' '.join(x for x in (u.first_name, u.last_name) if x).strip() or u.username
            out[str(u.pk)] = {'id': str(u.pk), 'name': name, 'email': u.email or '', 'is_superuser': bool(u.is_superuser), 'is_active': bool(u.is_active)}
    return out


def admin_name(request):
    return str(request.user.username)


def customer(user_id):
    """A usable (existing, not deleted, not blocked) customer account or None."""
    o = oid(user_id)
    u = User.objects.filter(_id=o, deleted_at__isnull=True).first() if o else None
    return None if u is None or is_blocked_now(u) else u


def audit(request, action, target, fields=(), detail='', ok_=True):
    cm.audit(request, action, str(target)[:100], fields=list(fields), ok=ok_, detail=text(detail, 290))


def read_settings(key, defaults):
    try:
        row = _get_row(key)
    except Exception:     # noqa: BLE001
        row = None
    return {**defaults, **{k: v for k, v in _pub(row).items() if k in defaults}}


def ok(message, **extra):
    return _ok(message, **extra)


def paginate(rows, d, default=10):
    size = intval(d.get('page_size'), default)
    size = size if size in (10, 12, 25, 50, 100, 1000) else default
    pages = max(1, -(-len(rows) // size))
    page = min(max(1, intval(d.get('page'), 1)), pages)
    return rows[(page - 1) * size: page * size], {'total': len(rows), 'page': page, 'pages': pages, 'page_size': size}


class AdminView(_Viewer):
    """Any active staff token may call; `superuser_only` / `check()` narrow it. Authorisation is decided only here."""
    superuser_only = False

    def check(self, request):
        return None

    def post(self, request):
        try:
            if self.superuser_only and not request.user.is_superuser:
                raise Refused('Only a Super Admin can do this.', 403, 'forbidden')
            self.check(request)
            return self.run(request, request.data)
        except Refused as e:
            return _err(e.message, e.status, code=e.code, **({'errors': e.errors} if e.errors else {}))
        except ConfigError as e:
            return _err(str(e), 409, code='config')
        except Exception:     # noqa: BLE001
            log.exception('admin module request failed')
            return _err('The request could not be completed. Please try again.', 500, code='server_error')

    def run(self, request, d):
        raise NotImplementedError


class PublicView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        return self._safe(request, request.data)

    def _safe(self, request, d):
        try:
            return self.run(request, d)
        except Refused as e:
            return Response({'status': 0, 'msg': e.message, 'code': e.code, **({'errors': e.errors} if e.errors else {})}, status=e.status)
        except Exception:     # noqa: BLE001
            log.exception('public request failed')
            return Response({'status': 0, 'msg': 'The request could not be completed.'}, status=500)

    def run(self, request, d):
        raise NotImplementedError
