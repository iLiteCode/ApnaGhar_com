"""Admin sign-in bookkeeping: brute-force lock-out, last login, and the audit trail. Used by the existing /api/login/ and password views.

Customer authentication is not touched."""
import logging
from datetime import timedelta

from django.utils import timezone

from . import rbac

log = logging.getLogger('apnaghar.admin_auth')
MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)


def _key(request, username):
    return f'{str(username).strip().lower()[:150]}|{rbac.client_ip(request)}'


def locked_for(request, username):
    """True while this username + address has had too many failures. A storage fault never blocks the sign-in."""
    try:
        row = rbac.db().admin_login_throttle.find_one({'_id': _key(request, username)})
        if not row:
            return False
        since = row['first_at'].replace(tzinfo=row['first_at'].tzinfo or rbac.now().tzinfo)
        if rbac.now() - since > WINDOW:
            rbac.db().admin_login_throttle.delete_one({'_id': row['_id']})
            return False
        return row.get('failures', 0) >= MAX_FAILURES
    except Exception as e:     # noqa: BLE001
        log.error('login throttle unavailable: %s', type(e).__name__)
        return False


def failed(request, username):
    try:
        rbac.db().admin_login_throttle.update_one({'_id': _key(request, username)}, {
            '$inc': {'failures': 1}, '$setOnInsert': {'first_at': rbac.now(), 'username': str(username).strip().lower()[:150]}}, upsert=True)
    except Exception as e:     # noqa: BLE001
        log.error('login throttle write failed: %s', type(e).__name__)
    rbac.audit(request, 'login_failed', module='auth', ok=False, detail=f'username={str(username)[:60]}')


def signed_in(request, user):
    try:
        user.last_login = timezone.now()
        user.save(update_fields=['last_login'])
        rbac.db().admin_login_throttle.delete_one({'_id': _key(request, user.username)})
    except Exception as e:     # noqa: BLE001
        log.error('login bookkeeping failed: %s', type(e).__name__)
    rbac.audit(request, 'login', module='auth', target=user.pk, actor=user)


def password_changed(request, user):
    """Ends every session (the console asks the person to sign in again) and clears the temporary-password flag."""
    from rest_framework.authtoken.models import Token
    Token.objects.filter(user=user).delete()
    if not user.is_superuser:
        rbac.db().staff_profiles.update_one({'_id': user.pk}, {'$set': {'must_change_password': False, 'password_changed_at': rbac.now()}})
    rbac.audit(request, 'password_change', module='auth', target=user.pk, actor=user)
