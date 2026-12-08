"""E-mail + password sign-in, password creation for mobile-only accounts, e-mail ownership verification and password recovery.

Design rules (see the authentication redesign task):
  * Reuses the existing `User` document (same _id, mobile, role, ownership). Passwords live in a NEW collection (`user_credentials`),
    so no existing user record is modified except an empty `email` being filled in by the owner after a mobile-OTP proof.
  * Passwords are hashed with Django's make_password (PBKDF2). Hashes, e-mail codes and reset tokens are never returned or logged.
  * Unauthenticated endpoints never reveal whether an e-mail / account exists (generic answers, constant-ish timing).
  * Failed logins, reset requests and code guesses are rate limited through the shared `auth_throttle` collection.
  * Mobile OTP login is untouched; this module adds to it, it does not replace it.
"""
import hashlib
import hmac
import logging
import os
import re
import secrets
import threading
from datetime import timedelta
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import EmailMultiAlternatives, get_connection
from django.core.validators import validate_email
from django.utils import timezone
from rest_framework import status as http
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import auth_settings as asx
from . import email_service as es
from . import identity
from . import sms_otp
from .models import AuthAuditLog, AuthChallenge, AuthThrottle, User, UserCredential
from .serializers import UserSerializer

logger = logging.getLogger(__name__)

# ---- policy -------------------------------------------------------------------------------------------------------------
LOGIN_MAX_FAILS = 5                 # per e-mail within the window -> locked
LOGIN_IP_MAX_FAILS = 40             # per IP within the window (shared NAT friendly)
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_LOCK = timedelta(minutes=15)
SEND_IP_MAX_PER_HOUR = 20
DUPLICATE_PROBES_PER_HOUR = 30      # sign-ups refused as duplicates, per IP: the answer cannot be used to harvest accounts
PASSWORD_MAX_LEN = 128

GENERIC_INVALID = 'Invalid email or password.'
GENERIC_RESET = 'If an account exists for this email, password reset instructions have been sent.'
TOO_MANY = 'Too many attempts. Please try again after some time.'


# ---- small helpers ------------------------------------------------------------------------------------------------------
def _pol():
    es.ensure_indexes()
    return asx.policy()


def _code_ttl():
    return timedelta(seconds=int(_pol()['email_otp_expiry_seconds']))


def _reset_ttl():
    return timedelta(seconds=int(_pol()['password_reset_expiry_seconds']))


def _cooldown():
    return timedelta(seconds=max(int(_pol()['otp_resend_cooldown']), int(_pol()['password_reset_cooldown'])))


def _code_len():
    return int(_pol()['email_otp_length'])


def _disabled(flag, message='This option is currently unavailable.'):
    """Backend enforcement of the Admin switches (hiding a button in the UI is not enough). None = allowed."""
    if not _pol().get(flag):
        return Response({'status': 0, 'message': message, 'code': 'feature_disabled'}, status=http.HTTP_403_FORBIDDEN)
    return None


def _event(user_id, event, method, result='ok', reason=''):
    try:
        AuthAuditLog.objects.create(user_id=str(user_id or ''), event_type=event, authentication_method=method, result=result, reason=str(reason)[:120])
    except Exception as e:     # noqa: BLE001 - auditing must not break login
        logger.error('auth audit write failed: %s', e.__class__.__name__)


def _lang(request):
    v = str(request.data.get('language') or request.META.get('HTTP_X_APNAGHAR_LANG') or 'en')[:2].lower()
    return v if v in es.LANGS else 'en'


def _reply(ok, message, code='', http_status=None, **extra):
    body = {'status': 1 if ok else 0, 'message': message}
    if code:
        body['code'] = code
    body.update(extra)
    return Response(body, status=http_status or (http.HTTP_200_OK if ok else http.HTTP_400_BAD_REQUEST))


def _norm_email(value):
    return str(value or '').strip().lower()


def _mask_email(value):
    name, _, domain = str(value).partition('@')
    return f"{name[:1]}{'*' * max(len(name) - 1, 2)}@{domain}"


def _valid_email(value):
    try:
        validate_email(value)
        return len(value) <= 254
    except DjangoValidationError:
        return False


def _ip(request):
    # nginx sets X-Real-IP from the socket address; X-Forwarded-For can be client-supplied so it is not trusted
    return (request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR') or 'unknown')[:64]


def _digest(*parts):
    return hmac.new(settings.SECRET_KEY.encode(), '|'.join(parts).encode('utf-8'), hashlib.sha256).hexdigest()


def _key(prefix, value):
    return f'{prefix}:{hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]}'


_dummy = {}


def _dummy_hash():
    if 'h' not in _dummy:
        _dummy['h'] = make_password(secrets.token_hex(8))
    return _dummy['h']


class _ProbeUser:
    """Stand-in for a not-yet-created user: Django's similarity validator reads user._meta.get_field() to word its message."""

    class _meta:                                                            # noqa: N801
        @staticmethod
        def get_field(name):
            from django.core.exceptions import FieldDoesNotExist
            raise FieldDoesNotExist(name)

    def __init__(self, src):
        for a in ('email', 'full_name', 'username', 'first_name', 'last_name'):
            setattr(self, a, getattr(src, a, None))


def _password_errors(password, user=None):
    if not isinstance(password, str) or not password:
        return ['Password is required.']
    if len(password) > PASSWORD_MAX_LEN:
        return [f'Password must be at most {PASSWORD_MAX_LEN} characters.']
    minimum = int(_pol()['minimum_password_length'])
    if len(password) < minimum:
        return [f'This password is too short. It must contain at least {minimum} characters.']
    try:
        validate_password(password, user=_ProbeUser(user) if user is not None and not hasattr(user, '_meta') else user)
    except DjangoValidationError as e:
        return list(e.messages)
    return []


def _active_users_by_email(email):
    rows = list(User.objects.filter(email__iexact=email, deleted_at__isnull=True)[:3])
    return rows if len(rows) == 1 else []        # 0 = unknown, >1 = conflicting identifiers: never guess which account is meant


# ---- throttling ---------------------------------------------------------------------------------------------------------
def _throttle_state(key):
    now = timezone.now()
    row = AuthThrottle.objects.filter(key=key).first()
    if row and row.window_start and now - row.window_start > LOGIN_WINDOW * 4:   # stale row: start fresh
        row.delete()
        return None
    return row


def _is_locked(key):
    row = _throttle_state(key)
    return bool(row and row.locked_until and row.locked_until > timezone.now())


def _hit(key, limit, window=LOGIN_WINDOW, lock=LOGIN_LOCK):
    """Count one event; lock the key once `limit` events happened inside `window`. Returns True when now locked."""
    now = timezone.now()
    row = _throttle_state(key)
    if row is None:
        AuthThrottle.objects.create(key=key, count=1, window_start=now, locked_until=now + lock if limit <= 1 else None)
        return limit <= 1
    if now - row.window_start > window:
        AuthThrottle.objects.filter(_id=row._id).update(count=1, window_start=now, locked_until=now + lock if limit <= 1 else None)
        return limit <= 1
    count = row.count + 1
    locked_until = now + lock if count >= limit else row.locked_until
    AuthThrottle.objects.filter(_id=row._id).update(count=count, locked_until=locked_until)
    return count >= limit


def _reset_key(key):
    AuthThrottle.objects.filter(key=key).delete()


def _count_in_window(key, window):
    row = _throttle_state(key)
    if not row or timezone.now() - row.window_start > window:
        return 0
    return row.count


def duplicate_signup_reply(ip, kind='account'):
    """The caller proved nothing yet: by default the answer does not say whether the number or the e-mail matched."""
    key = _key('dup:ip', ip)
    hour = timedelta(hours=1)
    if _is_locked(key) or _hit(key, DUPLICATE_PROBES_PER_HOUR, window=hour, lock=hour):
        return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
    return Response(identity.body(kind), status=http.HTTP_409_CONFLICT)


# ---- e-mail (centralised service: Admin-managed provider, templates, delivery log) -----------------------------------------
def email_configured():
    return es.email_available()


def _deliver_code_async(purpose, to_email, code, user, lang='en'):
    key = 'forgot_password_otp' if purpose == 'reset_password' else 'email_verification_otp'
    es.send_template_async(to_email, key, {'user_name': (user.full_name or '').strip() or 'there', 'otp': code,
                                           'expiry_minutes': str(max(1, int(_code_ttl().total_seconds() // 60)))},
                           lang, email_type=purpose, user_id=user._id)


def _notify_async(key, user, lang='en'):
    """Welcome / password-changed / security notice. Respects the Admin switches; never blocks the request."""
    flag = {'welcome': 'welcome_email_enabled', 'password_changed': 'password_changed_notification_enabled',
            'security_notification': 'security_notification_enabled'}[key]
    if user.email and _pol().get(flag) and es.email_available():
        es.send_template_async(user.email.strip().lower(), key, {'user_name': (user.full_name or '').strip() or 'there'}, lang,
                               email_type=key, user_id=user._id)


# ---- challenges (e-mail OTP / reset token) --------------------------------------------------------------------------------
def _issue_code(purpose, email, user_id):
    """Create a fresh 6-digit code (older unused ones are invalidated). Returns the plaintext code for e-mailing only."""
    now = timezone.now()
    AuthChallenge.objects.filter(purpose=purpose, email=email, used_at__isnull=True).update(used_at=now)
    code = ''.join(secrets.choice('0123456789') for _ in range(_code_len()))
    AuthChallenge.objects.create(purpose=purpose, email=email, user_id=str(user_id), secret_hash=_digest(purpose, email, code),
                                 expires_at=now + _code_ttl())
    return code


def _consume(purpose, email, secret):
    """True when `secret` matches the latest open challenge (single use). Wrong guesses are counted and eventually burn it."""
    now = timezone.now()
    ch = AuthChallenge.objects.filter(purpose=purpose, email=email, used_at__isnull=True).order_by('-created_at').first()
    if ch is None or ch.expires_at <= now or ch.attempts >= int(_pol()['maximum_otp_attempts']):
        return None
    if hmac.compare_digest(ch.secret_hash, _digest(purpose, email, str(secret or ''))):
        AuthChallenge.objects.filter(_id=ch._id).update(used_at=now)
        return ch
    attempts = ch.attempts + 1
    AuthChallenge.objects.filter(_id=ch._id).update(attempts=attempts, used_at=now if attempts >= int(_pol()['maximum_otp_attempts']) else None)
    return None


def _can_send(email, ip):
    """Cooldown, per-address hourly cap, resend cap and per-IP cap, all kept in the throttle store (never by looking for an existing
    challenge) so an unknown address behaves exactly like a known one. Returns (allowed, retry_in_seconds)."""
    now = timezone.now()
    row = _throttle_state(_key('cool:e', email))
    if row and row.locked_until and row.locked_until > now:
        return False, int((row.locked_until - now).total_seconds()) + 1
    if _count_in_window(_key('send:e', email), timedelta(hours=1)) >= int(_pol()['hourly_otp_request_limit']):
        return False, 3600
    if _is_locked(_key('resend:e', email)):
        return False, 3600
    if _count_in_window(_key('send:ip', ip), timedelta(hours=1)) >= SEND_IP_MAX_PER_HOUR:
        return False, 3600
    return True, 0


def _count_send(email, ip):
    hourly = int(_pol()['hourly_otp_request_limit'])
    _hit(_key('send:e', email), hourly, window=timedelta(hours=1), lock=timedelta(hours=1))
    _hit(_key('send:ip', ip), SEND_IP_MAX_PER_HOUR, window=timedelta(hours=1), lock=timedelta(hours=1))
    _hit(_key('resend:e', email), int(_pol()['maximum_otp_resends']) + 1, window=_code_ttl(), lock=_code_ttl())   # resends within one code lifetime
    cd = _cooldown()
    if cd.total_seconds() > 0:
        _hit(_key('cool:e', email), 1, window=cd, lock=cd)


# ---- credentials --------------------------------------------------------------------------------------------------------
def _cred(user):
    return UserCredential.objects.filter(user_id=str(user._id)).first()


def _store_password(user, password, email_verified=None):
    now = timezone.now()
    h = make_password(password)
    cred = _cred(user)
    if cred is None:
        cred = UserCredential.objects.create(user_id=str(user._id), password_hash=h, password_changed_at=now,
                                             email_verified=1 if email_verified else 0,
                                             verified_email=_norm_email(user.email) if email_verified else '')
    else:
        fields = {'password_hash': h, 'password_changed_at': now}
        if email_verified:
            fields.update(email_verified=1, verified_email=_norm_email(user.email))
        UserCredential.objects.filter(_id=cred._id).update(**fields)
    return cred


def _login_payload(user):
    from .views import sync_plans_after_login          # imported lazily: views imports this module's URLs indirectly
    sync_plans_after_login(user, user, None)
    UserCredential.objects.filter(user_id=str(user._id)).update(last_login_at=timezone.now())
    return {'status': 1, 'message': 'Login successful', 'user': UserSerializer(user).data}


def _blocked(user):
    from .account_guard import is_blocked_now          # a timed block that has run out is lifted here, at the next login attempt
    return is_blocked_now(user)


# ---- API ----------------------------------------------------------------------------------------------------------------
class _Public(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]


class PasswordValidateAPIView(_Public):
    """Stateless: runs Django's configured password validators so Sign Up can show the real policy before an OTP is sent."""

    def post(self, request):
        pw = request.data.get('password')
        probe = SimpleNamespace(email=str(request.data.get('email') or ''), full_name=str(request.data.get('full_name') or ''),
                                username=str(request.data.get('full_name') or ''))
        errors = _password_errors(pw, probe)
        return _reply(not errors, errors[0] if errors else 'OK', 'weak_password' if errors else '', errors=errors)


class EmailLoginAPIView(_Public):
    def post(self, request):
        off = _disabled('email_password_login_enabled', 'Email login is currently unavailable.')
        if off:
            return off
        lang = _lang(request)
        email = _norm_email(request.data.get('email'))
        password = request.data.get('password')
        ip = _ip(request)
        if not _valid_email(email) or not isinstance(password, str) or not password or len(password) > PASSWORD_MAX_LEN:
            return _reply(False, GENERIC_INVALID, 'invalid_credentials', http.HTTP_401_UNAUTHORIZED)

        k_email, k_ip = _key('login:e', email), _key('login:ip', ip)
        if _is_locked(k_email) or _is_locked(k_ip):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)

        users = _active_users_by_email(email)
        user = users[0] if users else None
        cred = _cred(user) if user else None
        stored = cred.password_hash if cred and cred.password_hash else ''
        matches = check_password(password, stored or _dummy_hash()) and bool(stored)
        if not (user and matches and user.status in ('Verified', 'Block')):
            _hit(k_ip, LOGIN_IP_MAX_FAILS)
            _event(user._id if user else '', 'login_failed', 'email_password', 'fail', 'invalid_credentials')
            locked = _hit(k_email, LOGIN_MAX_FAILS)
            if locked:
                _event(user._id if user else '', 'account_locked', 'email_password', 'fail', 'too_many_attempts')
                if user:
                    _notify_async('security_notification', user, lang)
                return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
            return _reply(False, GENERIC_INVALID, 'invalid_credentials', http.HTTP_401_UNAUTHORIZED)

        # correct password from here on, so it is safe to be specific
        if _blocked(user):
            return _reply(False, 'Your account is blocked by the admin. Please contact the admin for assistance.', 'blocked', http.HTTP_403_FORBIDDEN)
        if not (cred.email_verified and cred.verified_email == email):
            ok, wait = _can_send(email, ip)
            sent = False
            if ok:
                _count_send(email, ip)
                _deliver_code_async('verify_email', email, _issue_code('verify_email', email, user._id), user, lang)
                sent = True
            return _reply(False, 'Please verify your email address to continue.', 'email_not_verified', http.HTTP_403_FORBIDDEN,
                          code_sent=sent, email_service=email_configured(), retry_in=wait)

        _reset_key(k_email)
        if str(request.data.get('whatsapp_consent')).lower() in ('true', '1') and not cred.whatsapp_consent:
            UserCredential.objects.filter(_id=cred._id).update(whatsapp_consent=1, whatsapp_consent_at=timezone.now())
        _event(user._id, 'login_success', 'email_password')
        return Response(_login_payload(user))


class EmailVerifyAPIView(_Public):
    """Completes the first e-mail login: proves the password again AND the e-mail code, then marks the address verified."""

    def post(self, request):
        off = _disabled('email_password_login_enabled', 'Email login is currently unavailable.')
        if off:
            return off
        email = _norm_email(request.data.get('email'))
        password = request.data.get('password')
        code = str(request.data.get('code') or '').strip()
        ip = _ip(request)
        k_email, k_ip = _key('verify:e', email), _key('verify:ip', ip)
        if _is_locked(k_email) or _is_locked(k_ip):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
        users = _active_users_by_email(email) if _valid_email(email) else []
        user = users[0] if users else None
        cred = _cred(user) if user else None
        stored = cred.password_hash if cred and cred.password_hash else ''
        pw_ok = isinstance(password, str) and bool(stored) and check_password(password, stored)
        ch = _consume('verify_email', email, code) if (user and pw_ok and re.fullmatch(r'\d{%d}' % _code_len(), code)) else None
        if not (user and pw_ok and ch and ch.user_id == str(user._id)) or _blocked(user):
            _hit(k_ip, LOGIN_IP_MAX_FAILS)
            if _hit(k_email, LOGIN_MAX_FAILS):
                return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
            return _reply(False, 'The code is incorrect or has expired.', 'invalid_code', http.HTTP_400_BAD_REQUEST)
        UserCredential.objects.filter(_id=cred._id).update(email_verified=1, verified_email=email)
        _reset_key(k_email)
        _event(user._id, 'email_verified', 'email_otp')
        _event(user._id, 'login_success', 'email_password')
        return Response(_login_payload(user))


class PasswordResetRequestAPIView(_Public):
    def post(self, request):
        off = _disabled('forgot_password_enabled', 'Password recovery is currently unavailable.')
        if off:
            return off
        lang = _lang(request)
        email = _norm_email(request.data.get('email'))
        ip = _ip(request)
        if not _valid_email(email):
            return _reply(False, 'Enter a valid email address.', 'invalid_email')
        ok, wait = _can_send(email, ip)
        if not ok:
            msg = f'Please wait {wait} seconds before requesting another code.' if wait <= 60 else TOO_MANY
            return _reply(False, msg, 'resend_wait' if wait <= 60 else 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS, retry_in=wait)
        _count_send(email, ip)                       # counted for unknown addresses too, so the cap cannot be used to probe accounts
        users = _active_users_by_email(email)
        if users and users[0].status == 'Verified':
            _deliver_code_async('reset_password', email, _issue_code('reset_password', email, users[0]._id), users[0], lang)
            _event(users[0]._id, 'reset_requested', 'email_otp')
        return _reply(True, GENERIC_RESET, 'reset_requested')


class PasswordResetVerifyAPIView(_Public):
    """Step 2: e-mailed code -> short-lived single-use reset token (the code itself cannot change the password)."""

    def post(self, request):
        off = _disabled('forgot_password_enabled', 'Password recovery is currently unavailable.')
        if off:
            return off
        email = _norm_email(request.data.get('email'))
        code = str(request.data.get('code') or '').strip()
        ip = _ip(request)
        k_email, k_ip = _key('reset:e', email), _key('reset:ip', ip)
        if _is_locked(k_email) or _is_locked(k_ip):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
        ch = _consume('reset_password', email, code) if (_valid_email(email) and re.fullmatch(r'\d{%d}' % _code_len(), code)) else None
        if ch is None:
            _hit(k_ip, LOGIN_IP_MAX_FAILS)
            if _hit(k_email, LOGIN_MAX_FAILS):
                return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
            return _reply(False, 'The code is incorrect or has expired.', 'invalid_code')
        token = secrets.token_urlsafe(32)
        now = timezone.now()
        AuthChallenge.objects.filter(purpose='reset_token', email=email, used_at__isnull=True).update(used_at=now)
        AuthChallenge.objects.create(purpose='reset_token', email=email, user_id=ch.user_id, secret_hash=_digest('reset_token', email, token),
                                     expires_at=now + _reset_ttl())
        _reset_key(k_email)
        return _reply(True, 'Code verified.', 'code_verified', reset_token=token)


class PasswordResetConfirmAPIView(_Public):
    def post(self, request):
        off = _disabled('password_reset_enabled', 'Password reset is currently unavailable.')
        if off:
            return off
        lang = _lang(request)
        email = _norm_email(request.data.get('email'))
        token = str(request.data.get('reset_token') or '')
        new_password = request.data.get('new_password')
        ip = _ip(request)
        k_ip = _key('resetc:ip', ip)
        if _is_locked(k_ip):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
        users = _active_users_by_email(email) if _valid_email(email) else []
        user = users[0] if users else None
        errors = _password_errors(new_password, user)
        if errors:                                    # checked first and WITHOUT consuming the token, so the user can retry
            return _reply(False, errors[0], 'weak_password', errors=errors)
        ch = _consume('reset_token', email, token) if (user and token) else None
        if ch is None or ch.user_id != str(user._id):
            _hit(k_ip, LOGIN_IP_MAX_FAILS)
            return _reply(False, 'This reset link has expired or was already used. Please request a new one.', 'invalid_token')
        _store_password(user, new_password, email_verified=True)    # the e-mailed code proved ownership of this address
        AuthChallenge.objects.filter(email=email, used_at__isnull=True).update(used_at=timezone.now())
        _reset_key(_key('login:e', email))
        _event(user._id, 'password_reset', 'email_otp')
        _notify_async('password_changed', user, lang)
        return _reply(True, 'Your password has been reset. Please log in with your new password.', 'password_reset')


class PasswordSetAPIView(_Public):
    """Create a password for an account that has none (registration, or an existing mobile-only user) after a fresh mobile OTP.
    Never overwrites an existing password - that needs the e-mail reset flow."""

    def post(self, request):
        off = _disabled('email_password_login_enabled', 'Creating a password is currently unavailable.')
        if off:
            return off
        lang = _lang(request)
        cc = str(request.data.get('country_code') or '').strip()
        mobile = str(request.data.get('mobile_number') or '').strip()
        if mobile and cc:
            mobile, cc = identity.tidy_mobile(mobile, cc)
        otp = str(request.data.get('otp') or '').strip()
        password = request.data.get('password')
        email = _norm_email(request.data.get('email'))
        k_m, k_ip = _key('setpw:m', f'{cc}{mobile}'), _key('setpw:ip', _ip(request))
        if _is_locked(k_m) or _is_locked(k_ip):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
        user = User.objects.filter(mobile_number=mobile, country_code=cc, deleted_at__isnull=True).first() if (mobile and cc) else None
        ok = False
        if user and user.status == 'Verified':
            ok, _why = sms_otp.verify(cc, mobile, otp, 'password_set')
        if not ok:
            _hit(k_ip, LOGIN_IP_MAX_FAILS)
            if _hit(k_m, LOGIN_MAX_FAILS):
                return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
            return _reply(False, 'The OTP is incorrect or has expired.', 'invalid_otp', http.HTTP_400_BAD_REQUEST)
        if _blocked(user):
            return _reply(False, 'Your account is blocked by the admin. Please contact the admin for assistance.', 'blocked', http.HTTP_403_FORBIDDEN)
        cred = _cred(user)
        if cred and cred.password_hash:
            return _reply(False, 'A password already exists for this account. Use Forgot Password to change it.', 'password_exists', http.HTTP_409_CONFLICT)

        if user.email and email and _norm_email(user.email) != email:
            return _reply(False, 'This account is registered with a different email address. Please use the email you registered with.',
                          'email_mismatch', http.HTTP_409_CONFLICT, email_hint=_mask_email(user.email))
        if not user.email:
            if not email or not _valid_email(email):
                return _reply(False, 'Enter a valid email address.', 'invalid_email')
            identity.assert_free(email=email, exclude=user._id)         # the mobile OTP was just verified: safe to be specific
            user.email = email
            user.save()
        errors = _password_errors(password, user)
        if errors:
            return _reply(False, errors[0], 'weak_password', errors=errors)
        _store_password(user, password, email_verified=False)       # e-mail still has to be verified before e-mail login works
        sms_otp.consume_proof(cc, mobile)
        _reset_key(k_m)
        _event(user._id, 'password_set', 'mobile_otp')
        _notify_async('welcome' if str(request.data.get('registration')).lower() in ('true', '1') else 'password_changed', user, lang)
        return _reply(True, 'Password created. You can now log in with your email and password.', 'password_set', email=user.email)


class WhatsappConsentAPIView(_Public):
    """Withdraw (or grant) the optional WhatsApp-updates consent. Requires e-mail + password, same limits as login.
    NOTE: no WhatsApp provider is configured in this deployment - consent is recorded only; nothing is sent."""

    def post(self, request):
        email = _norm_email(request.data.get('email'))
        password = request.data.get('password')
        k_email = _key('login:e', email)
        if _is_locked(k_email):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
        users = _active_users_by_email(email) if _valid_email(email) else []
        cred = _cred(users[0]) if users else None
        stored = cred.password_hash if cred and cred.password_hash else ''
        if not (stored and isinstance(password, str) and check_password(password, stored)):
            if _hit(k_email, LOGIN_MAX_FAILS):
                return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
            return _reply(False, GENERIC_INVALID, 'invalid_credentials', http.HTTP_401_UNAUTHORIZED)
        on = str(request.data.get('consent')).lower() in ('true', '1')
        UserCredential.objects.filter(_id=cred._id).update(whatsapp_consent=1 if on else 0, whatsapp_consent_at=timezone.now())
        return _reply(True, 'Preference saved.', 'consent_saved', consent=on)


class AuthConfigAPIView(_Public):
    """Safe customer-facing capability flags only. Backend enforcement stays in each endpoint; this just lets the UI show the right options."""

    def get(self, request):
        return Response({'status': 1, **asx.public_flags()})
