"""Proof that a request comes from a customer who actually signed in.

The website historically sends only `user_id`, which anyone can type. Every endpoint that reads or changes a customer's own data
therefore requires a signed session token (ownership.py) that is issued ONLY in the answer of a successful sign-in / sign-up verification, added as the extra JSON field `session_token`
(everything else in those answers is unchanged). The token is signed with DJANGO_SECRET_KEY, expires, and carries no personal data."""
import json
import logging
from datetime import timezone as dt_tz

from bson import ObjectId
from django.core import signing

log = logging.getLogger('apnaghar.customer_session')
SALT = 'apnaghar.customer-session'
MAX_AGE = 30 * 24 * 3600
LOGIN_PATHS = ('/cust_api/user_login', '/cust_api/verify-otp', '/cust_api/auth/email-login', '/cust_api/auth/email-verify', '/cust_api/auth/email-signup/verify')
LOGIN_REQUIRED = 'For your security, please log out and log in again to continue.'


def issue(user_id):
    return signing.dumps({'u': str(user_id)}, salt=SALT, compress=False)


def _issued_at(token):
    """Epoch seconds at which a (already verified) token was signed."""
    from django.utils import baseconv
    return baseconv.base62.decode(token.rsplit(':', 2)[1])


def signed_user(token):
    """-> (customer, '') for a usable token; (None, 'invalid' | 'deleted' | 'blocked') otherwise."""
    token = str(token or '')
    try:
        uid = signing.loads(token, salt=SALT, max_age=MAX_AGE)['u']
    except (signing.BadSignature, KeyError, TypeError):
        return None, 'invalid'
    if not ObjectId.is_valid(str(uid)):
        return None, 'invalid'
    from .account_guard import is_blocked_now
    from .models import User
    user = User.objects.filter(_id=ObjectId(str(uid))).first()
    if user is None or user.deleted_at is not None:
        return None, 'deleted'
    if is_blocked_now(user):
        return None, 'blocked'
    revoked = getattr(user, 'sessions_revoked_at', None)      # set by Admin > User Management when sessions must end
    if revoked is not None:
        if revoked.tzinfo is None:
            revoked = revoked.replace(tzinfo=dt_tz.utc)
        if _issued_at(token) < int(revoked.timestamp()):
            return None, 'invalid'
    return user, ''


def user_for(token):
    """The signed-in, still usable customer for this token, or None."""
    return signed_user(token)[0]


def viewer_id(request):
    """The customer id an X-Customer-Session header is signed for ('' when absent or invalid). Signature and age only, no database
    read: used to keep a customer's OWN numbers in answers (contact_access.PhoneRedactionMiddleware), never to grant anything."""
    try:
        uid = str(signing.loads(str(request.META.get('HTTP_X_CUSTOMER_SESSION') or ''), salt=SALT, max_age=MAX_AGE)['u'])
    except (signing.BadSignature, KeyError, TypeError):
        return ''
    return uid if ObjectId.is_valid(uid) else ''


def current_customer(request):
    token = request.META.get('HTTP_X_CUSTOMER_SESSION') or ''
    if not token:
        try:
            token = request.data.get('session_token') or ''
        except Exception:     # noqa: BLE001
            token = ''
    return user_for(token)


class SessionIssueMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.method == 'POST' and request.path.rstrip('/') in LOGIN_PATHS and response.status_code in (200, 201):
            try:
                body = json.loads(response.content.decode('utf-8'))
                if str(body.get('status')) in ('1', 'True', 'success'):
                    user = next((v for v in (body.get('user'), body.get('data')) if isinstance(v, dict) and ObjectId.is_valid(str(v.get('_id') or ''))), None)
                    if user:
                        body['session_token'] = issue(user['_id'])
                        response.content = json.dumps(body, ensure_ascii=False).encode('utf-8')
                        if response.has_header('Content-Length'):
                            response['Content-Length'] = str(len(response.content))
            except (ValueError, UnicodeDecodeError, AttributeError) as e:
                log.warning('session token not issued: %s', type(e).__name__)
        return response
