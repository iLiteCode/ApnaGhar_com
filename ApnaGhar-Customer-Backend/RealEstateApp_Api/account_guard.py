"""Server-side enforcement of Admin "Block" / "Delete" on the customer APIs.

The customer site has no server session: every call names the account in `user_id` (JSON body or query string). This middleware is part of
the shared base MIDDLEWARE, so every Django service that serves customer routes rejects calls made for a blocked or soft-deleted account
(HTTP 403, code account_blocked / account_unavailable) no matter what the browser remembers: that is how existing sessions are revoked.
Temporary blocks expire lazily (here, at login, and when the admin list is read). Admin routes, login flows and `restore_user` are exempt
(restore_user is refused for admin-deleted accounts by the view itself)."""
import json
import logging

from bson import ObjectId
from django.http import JsonResponse
from django.utils import timezone

log = logging.getLogger('apnaghar.account_guard')

EXEMPT_PREFIXES = ('/cust_api/auth/', '/cust_api/admin_users/', '/cust_api/admin_config/')
EXEMPT_PATHS = ('/cust_api/restore_user',)
BLOCKED_STATUSES = ('Block', 'Blocked')
BLOCKED_MESSAGE = 'Your account has been blocked by the administrator. Please contact support for assistance.'
UNAVAILABLE_MESSAGE = 'This account is no longer available. Please contact support.'


def _audit_system(user_id, action, prev, new, reason):
    try:
        from .models import UserAdminAudit
        UserAdminAudit.objects.create(actor_id='system', actor_username='system', target_user_id=str(user_id), action=action,
                                      previous_json=json.dumps(prev, default=str), updated_json=json.dumps(new, default=str),
                                      reason=reason[:500], ok=1, detail='', ip_address='')
    except Exception as e:     # noqa: BLE001 - never break a request over the audit write
        log.error('system audit write failed: %s', type(e).__name__)


def auto_unblock(user):
    """A temporary block has run out: restore the status held before the block and keep the history."""
    from .models import User
    prev = getattr(user, 'status_before_block', None) or 'Verified'
    now = timezone.now()
    n = User.objects.filter(_id=user._id, status__in=BLOCKED_STATUSES).update(status=prev, is_blocked=0, unblocked_at=now, unblocked_by='system:expiry')
    if n:
        _audit_system(user._id, 'unblock', {'status': 'Block'}, {'status': prev}, 'Block period expired')
    user.status = prev
    user.is_blocked = 0
    return n


def is_blocked_now(user):
    if (getattr(user, 'status', '') or '') not in BLOCKED_STATUSES:
        return False
    until = getattr(user, 'blocked_until', None)
    if until and until <= timezone.now():
        auto_unblock(user)
        return False
    return True


def expire_due_blocks():
    from .models import User
    for u in User.objects.filter(status__in=BLOCKED_STATUSES, blocked_until__lte=timezone.now()):
        auto_unblock(u)


def _user_id_of(request):
    uid = request.GET.get('user_id')
    if not uid and request.method in ('POST', 'PUT', 'PATCH') and 'json' in (request.content_type or ''):
        try:
            body = json.loads(request.body or b'{}')
            if isinstance(body, dict):
                uid = body.get('user_id')
        except (ValueError, UnicodeDecodeError):
            uid = None
    uid = str(uid or '').strip()
    return uid if ObjectId.is_valid(uid) else ''


class AccountGuardMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        denied = self._check(request)
        return denied if denied is not None else self.get_response(request)

    def _check(self, request):
        path = request.path
        if not path.startswith('/cust_api/') or path.startswith(EXEMPT_PREFIXES) or path.rstrip('/') in EXEMPT_PATHS:
            return None
        try:
            uid = _user_id_of(request)
            if not uid:
                return None
            from .models import User
            u = User.objects.filter(_id=ObjectId(uid)).only('status', 'deleted_at', 'blocked_until', 'status_before_block').first()
            if u is None:
                return None
            if u.deleted_at is not None:
                return JsonResponse({'status': 0, 'code': 'account_unavailable', 'message': UNAVAILABLE_MESSAGE}, status=403)
            if is_blocked_now(u):
                extra = {'blocked_until': u.blocked_until.isoformat()} if u.blocked_until else {}
                return JsonResponse({'status': 0, 'code': 'account_blocked', 'message': BLOCKED_MESSAGE, **extra}, status=403)
        except Exception as e:     # noqa: BLE001 - a guard fault must not take the whole API down
            log.error('account guard check failed: %s', type(e).__name__)
        return None
