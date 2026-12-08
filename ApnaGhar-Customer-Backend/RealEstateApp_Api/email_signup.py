"""Email Sign Up with MANDATORY e-mail OTP verification.

Flow: start (validate + store a pending signup holding a password HASH, e-mail an OTP) -> verify (OTP checked on the server; only then
is the User created with email_verified / email_verified_at) . Resend and "edit e-mail" (= start again) are supported.
Nothing here touches Mobile Sign Up or Mobile OTP Login. The OTP is generated, hashed (keyed digest), delivered, limited and expired by
the same code paths as the other e-mail OTPs (auth_password / email_service) and is never returned by any response.
"""
import logging
import re
import secrets
import traceback
from datetime import timedelta

from bson import ObjectId
from django.contrib.auth.hashers import make_password
from django.utils import timezone
from rest_framework import status as http
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from . import email_service as es
from . import customer_session, identity, legal_center, redis_cache
from .admin_common import db
from .auth_password import (
    LOGIN_IP_MAX_FAILS, LOGIN_MAX_FAILS, TOO_MANY, _Public, _can_send, _code_len, _code_ttl, _consume, _count_send, _cooldown, _disabled,
    _event, _hit, _ip, _is_locked, _issue_code, _key, _lang, _norm_email, _notify_async, _password_errors, _pol, _reply, _reset_key, _valid_email,
    duplicate_signup_reply,
)
from .models import AuthChallenge, Counts, PendingSignup, Property, Settings, User, UserCredential
from .serializers import UserSerializer

log = logging.getLogger('apnaghar.email_signup')
PENDING_TTL = timedelta(minutes=30)
ROLES = {'Owner': 'Owner', 'Builder/Developer': 'Builder', 'Builder': 'Builder'}      # stored values of the existing users collection
ALLOWED_CC = {'+91', '+1', '+44', '+61', '+81', '+49', '+971', '+7', '+27'}
NAME_RE = re.compile(r'[\wऀ-ॿ]', re.UNICODE)


def _typed_mobile(data):
    """-> (national number, country code) for any accepted way of writing it; invalid input is returned as typed so it is refused."""
    return identity.tidy_mobile(str(data.get('mobile_number') or '').strip(), str(data.get('country_code') or '+91').strip())


def _session(email, challenge_id):
    """The pending sign-up for this address AND this challenge id (an OTP cannot be replayed against another session)."""
    cid = str(challenge_id or '').strip()
    if not cid or not _valid_email(email):
        return None
    return PendingSignup.objects.filter(email=email, challenge_id=cid).first()


def _timing(extra=None):
    d = {'otp_length': _code_len(), 'expires_in': int(_code_ttl().total_seconds()), 'resend_after': int(_cooldown().total_seconds())}
    d.update(extra or {})
    return d


def _send_otp(email, pend, code, lang):
    es.send_template_async(email, 'email_verification_otp',
                           {'user_name': pend.full_name or 'there', 'otp': code, 'expiry_minutes': str(max(1, int(_code_ttl().total_seconds() // 60)))},
                           lang, email_type='signup_email', user_id='')


class _SafeErrors(_Public):
    """Unexpected exceptions -> structured JSON (no internals, no request data); the log keeps the class and the failing location only."""

    def handle_exception(self, exc):
        resp = super().handle_exception(exc) if isinstance(exc, APIException) else None
        if resp is not None:
            return resp
        tb = traceback.extract_tb(exc.__traceback__)[-1:] 
        where = ', '.join(f'{f.filename.rsplit("/", 1)[-1]}:{f.lineno} in {f.name}' for f in tb)
        log.error('email sign up failed: %s at %s', type(exc).__name__, where)
        return _reply(False, 'Something went wrong on our side. Please try again in a moment.', 'server_error', http.HTTP_500_INTERNAL_SERVER_ERROR)


class EmailSignupStartAPIView(_SafeErrors):
    def post(self, request):
        off = _disabled('email_otp_enabled', 'Email sign up is currently unavailable.')
        if off:
            return off
        d = request.data
        lang = _lang(request)
        email = _norm_email(d.get('email'))
        name = re.sub(r'\s+', ' ', str(d.get('full_name') or '')).strip()
        role = ROLES.get(str(d.get('user_type') or 'Owner').strip())
        company = re.sub(r'\s+', ' ', str(d.get('company_name') or '')).strip()
        city = str(d.get('city') or '').strip()
        password = d.get('password')
        mobile, cc = _typed_mobile(d)
        channel= str(d.get('channel') or '').strip().lower()

        if not _valid_email(email):
            return _reply(False, 'Enter a valid email address.', 'invalid_email')
        if len(name) < 2 or len(name) > 100 or not NAME_RE.search(name):
            return _reply(False, 'Enter a valid name', 'invalid_name')
        if role is None:
            return _reply(False, 'Unknown account type.', 'invalid_role')
        if role == 'Builder' and not company:
            return _reply(False, 'Company name is required', 'company_required')
        if role != 'Builder':
            company = ''                                    # never store company info for a non-builder
        if not city or len(city) > 500:
            return _reply(False, 'City is required', 'invalid_city')
        if channel and channel != 'email':
            return _reply(False, 'This sign up must be verified through the channel it was started with.', 'wrong_channel')
        if not mobile:
            return _reply(False, 'Mobile number is required', 'mobile_required')          # mandatory (collected, NOT verified by e-mail sign up)
        if not re.fullmatch(r'\d{10}', mobile) or cc not in ALLOWED_CC or (cc == '+91' and not re.fullmatch(r'[6-9]\d{9}', mobile)):
            return _reply(False, 'Enter a valid 10-digit mobile number', 'invalid_mobile')
        errors = _password_errors(password, type('P', (), {'email': email, 'full_name': name, 'username': name})())
        if errors:
            return _reply(False, errors[0], 'weak_password', errors=errors)
        legal_snapshot, refused = legal_center.check_signup(d.get('legal_acceptance'))
        if refused:
            return _reply(False, refused[1], refused[0])
        if not es.email_available():
            return _reply(False, 'Email service is not available right now. Please try again later or sign up with your mobile number.',
                          'email_unavailable', http.HTTP_503_SERVICE_UNAVAILABLE)
        # neither the number nor the address may belong to an existing account (any role, verified or not): no code is e-mailed
        if identity.taken(mobile, cc, email):
            return duplicate_signup_reply(_ip(request))

        ip = _ip(request)
        ok, wait = _can_send(email, ip)
        if not ok:
            msg = f'Please wait {wait} seconds before requesting another code.' if wait <= 600 else TOO_MANY
            return _reply(False, msg, 'resend_wait' if wait <= 600 else 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS, retry_in=wait)
        _count_send(email, ip)

        # a new start replaces the old one: same address, or the session the user is editing away from (Edit Email Address)
        prev = str(d.get('previous_challenge_id') or '').strip()
        if prev:
            PendingSignup.objects.filter(challenge_id=prev).delete()
            AuthChallenge.objects.filter(user_id=prev, used_at__isnull=True).update(used_at=timezone.now())
        PendingSignup.objects.filter(email=email).delete()
        challenge_id = secrets.token_urlsafe(24)
        pend = PendingSignup.objects.create(challenge_id=challenge_id, registration_method='email',
            email=email, full_name=name, company_name=company, city=city, user_type=role, unverified_mobile=mobile,
            unverified_country_code=cc if mobile else '', password_hash=make_password(password), language=lang,
            expires_at=timezone.now() + PENDING_TTL)
        if legal_snapshot:          # what was ticked, kept with the pending sign-up until the account exists
            db().pending_signups.update_one({'challenge_id': challenge_id}, {'$set': {'legal_acceptance': legal_snapshot}})
        _send_otp(email, pend, _issue_code('signup_email', email, challenge_id), lang)
        _event('', 'signup_started', 'email_otp')
        return _reply(True, 'A verification code has been sent to your email address.', 'otp_sent', channel='email', challenge_id=challenge_id, **_timing())


class EmailSignupResendAPIView(_SafeErrors):
    def post(self, request):
        if str(request.data.get('channel') or 'email').strip().lower() != 'email':
            return _reply(False, 'This sign up must be verified through the channel it was started with.', 'wrong_channel')
        off = _disabled('email_otp_enabled', 'Email sign up is currently unavailable.')
        if off:
            return off
        email = _norm_email(request.data.get('email'))
        lang = _lang(request)
        pend = _session(email, request.data.get('challenge_id'))
        if pend is None or pend.expires_at <= timezone.now():
            return _reply(False, 'Your sign up session has expired. Please start again.', 'signup_expired', http.HTTP_410_GONE)
        ip = _ip(request)
        ok, wait = _can_send(email, ip)
        if not ok:
            msg = f'Please wait {wait} seconds before requesting another code.' if wait <= 600 else TOO_MANY
            return _reply(False, msg, 'resend_wait' if wait <= 600 else 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS, retry_in=wait)
        if not es.email_available():
            return _reply(False, 'Email service is not available right now.', 'email_unavailable', http.HTTP_503_SERVICE_UNAVAILABLE)
        _count_send(email, ip)
        _send_otp(email, pend, _issue_code('signup_email', email, pend.challenge_id), lang)    # invalidates the previous code
        return _reply(True, 'A new verification code has been sent.', 'otp_sent', channel='email', **_timing())


class EmailSignupVerifyAPIView(_SafeErrors):
    def post(self, request):
        if str(request.data.get('channel') or 'email').strip().lower() != 'email':
            return _reply(False, 'This sign up must be verified through the channel it was started with.', 'wrong_channel')
        off = _disabled('email_otp_enabled', 'Email sign up is currently unavailable.')
        if off:
            return off
        email = _norm_email(request.data.get('email'))
        code = str(request.data.get('code') or '').strip()
        lang = _lang(request)
        k_email, k_ip = _key('signupv:e', email), _key('signupv:ip', _ip(request))
        if _is_locked(k_email) or _is_locked(k_ip):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)

        pend = _session(email, request.data.get('challenge_id'))
        if pend is None or pend.expires_at <= timezone.now():
            return _reply(False, 'Your sign up session has expired. Please start again.', 'signup_expired', http.HTTP_410_GONE)
        ch = _consume('signup_email', email, code) if re.fullmatch(r'\d{%d}' % _code_len(), code) else None
        if ch is not None and ch.user_id != pend.challenge_id:        # OTP must belong to THIS sign-up session
            ch = None
        if ch is None:
            _hit(k_ip, LOGIN_IP_MAX_FAILS)
            if _hit(k_email, LOGIN_MAX_FAILS):
                return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
            return _reply(False, 'The code is incorrect or has expired.', 'invalid_code', http.HTTP_400_BAD_REQUEST)

        # OTP proven. Re-check both identities (someone may have registered them meanwhile), then create the account ONCE.
        found = identity.taken(pend.unverified_mobile, pend.unverified_country_code, email)
        if found:
            PendingSignup.objects.filter(email=email).delete()
            raise identity.IdentityTaken(found[0] if len(found) == 1 else 'account')
        legal_snapshot = (db().pending_signups.find_one({'challenge_id': pend.challenge_id}) or {}).get('legal_acceptance') or []
        now = timezone.now()
        user = User.objects.create(
            full_name=pend.full_name, email=email, company_name=pend.company_name or None, city=pend.city, user_type=pend.user_type,
            country_code=pend.unverified_country_code or '+91', mobile_number='', status='Verified', otp=None,
            registration_method='email', email_verified=1, email_verified_at=now, mobile_verified=0,
            unverified_mobile=pend.unverified_mobile or None, unverified_country_code=pend.unverified_country_code or None)
        legal_center.record_acceptances(user._id, legal_snapshot, 'email_signup')
        UserCredential.objects.create(user_id=str(user._id), password_hash=pend.password_hash, email_verified=1, verified_email=email,
                                      password_changed_at=now, last_login_at=now)
        settings = Settings.objects.first()
        if settings and not Counts.objects.filter(user_id=str(user._id)).exists():
            Counts.objects.create(user_id=str(user._id), free_view_count=int(settings.free_view_count or 0), free_post_count=int(settings.free_post_count or 0),
                                  free_project_view_count=int(settings.free_project_view_count or 0),
                                  free_project_post_count=int(settings.free_project_post_count or 0))
        PendingSignup.objects.filter(email=email).delete()
        AuthChallenge.objects.filter(email=email, used_at__isnull=True).update(used_at=now)
        _reset_key(k_email)
        _event(user._id, 'signup_completed', 'email_otp')
        if _pol().get('welcome_email_enabled'):
            es.send_template_async(email, 'welcome', {'user_name': user.full_name or 'there'}, lang, email_type='welcome', user_id=user._id)
        return Response({'status': 1, 'message': 'Registration successful', 'user': UserSerializer(user).data})


class ContactMobileAPIView(_SafeErrors):
    """Complete Your Profile: saves the mandatory contact number of an account that has none. It is contact information only:
    mobile_number (the verified login identity), mobile_verified and every OTP are untouched, and no SMS is sent."""

    def post(self, request):
        d = request.data
        uid = str(d.get('user_id') or '').strip()
        mobile, cc = _typed_mobile(d)
        try:
            user = User.objects.filter(_id=ObjectId(uid), deleted_at__isnull=True).first() if uid else None
        except Exception:     # noqa: BLE001 - malformed id
            user = None
        if user is None:
            return _reply(False, 'Account not found.', 'user_not_found', http.HTTP_404_NOT_FOUND)
        if not mobile:
            return _reply(False, 'Mobile number is required', 'mobile_required')
        if not re.fullmatch(r'\d{10}', mobile) or cc not in ALLOWED_CC or (cc == '+91' and not re.fullmatch(r'[6-9]\d{9}', mobile)):
            return _reply(False, 'Enter a valid 10-digit mobile number', 'invalid_mobile')
        if not UserSerializer(user).data['needs_mobile']:       # never overwrite a saved contact number through this endpoint
            return _reply(True, 'Your mobile number is already saved.', 'already_saved', user=UserSerializer(user).data)
        if identity.taken(mobile, cc, exclude=user._id):
            return duplicate_signup_reply(_ip(request), 'mobile')
        changes = {'unverified_mobile': mobile, 'unverified_country_code': cc}
        keys = identity.keys_for(user._id, changes)
        with identity.guard():
            User.objects.filter(_id=user._id).update(**changes, **keys, mobile_verified=user.mobile_verified or 0, updated_at=timezone.now())
        user.refresh_from_db()
        return _reply(True, 'Mobile number saved.', 'saved', user=UserSerializer(user).data)


# ---------------------------------------------------------------------------------------------------------- change e-mail address
def _signed_in(request):
    """The account that is changing its own e-mail: needs the signed token issued at sign-in, a typed user id is not enough."""
    user = customer_session.current_customer(request)
    uid = str(request.data.get('user_id') or '')
    return user if user and (not uid or uid == str(user._id)) else None


def _login_required():
    return _reply(False, customer_session.LOGIN_REQUIRED, 'login_required', http.HTTP_401_UNAUTHORIZED)


class ChangeEmailStartAPIView(_SafeErrors):
    def post(self, request):
        user = _signed_in(request)
        if user is None:
            return _login_required()
        email = _norm_email(request.data.get('email'))
        if not _valid_email(email):
            return _reply(False, 'Enter a valid email address.', 'invalid_email')
        if email == identity.clean_email(user.email):
            return _reply(False, 'This is already your email address.', 'unchanged')
        if identity.taken(email=email, exclude=user._id):
            return duplicate_signup_reply(_ip(request), 'email')
        if not es.email_available():
            return _reply(False, 'Email service is not available right now. Please try again later.', 'email_unavailable', http.HTTP_503_SERVICE_UNAVAILABLE)
        ok, wait = _can_send(email, _ip(request))
        if not ok:
            msg = f'Please wait {wait} seconds before requesting another code.' if wait <= 600 else TOO_MANY
            return _reply(False, msg, 'resend_wait' if wait <= 600 else 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS, retry_in=wait)
        _count_send(email, _ip(request))
        es.send_template_async(email, 'email_verification_otp',
                               {'user_name': user.full_name or 'there', 'otp': _issue_code('change_email', email, user._id),
                                'expiry_minutes': str(max(1, int(_code_ttl().total_seconds() // 60)))},
                               _lang(request), email_type='change_email', user_id=str(user._id))
        return _reply(True, 'A verification code has been sent to your new email address.', 'otp_sent', **_timing())


class ChangeEmailConfirmAPIView(_SafeErrors):
    def post(self, request):
        user = _signed_in(request)
        if user is None:
            return _login_required()
        email = _norm_email(request.data.get('email'))
        code = str(request.data.get('code') or '').strip()
        key = _key('chmail:u', str(user._id))
        if _is_locked(key):
            return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
        ch = _consume('change_email', email, code) if _valid_email(email) and re.fullmatch(r'\d{%d}' % _code_len(), code) else None
        if ch is None or ch.user_id != str(user._id):
            if _hit(key, LOGIN_MAX_FAILS):
                return _reply(False, TOO_MANY, 'too_many_attempts', http.HTTP_429_TOO_MANY_REQUESTS)
            return _reply(False, 'The code is incorrect or has expired.', 'invalid_code')
        identity.assert_free(email=email, exclude=user._id)
        _notify_async('security_notification', user, _lang(request))           # tells the OLD address
        user.email, user.email_verified, user.email_verified_at = email, 1, timezone.now()
        user.save()
        UserCredential.objects.filter(user_id=str(user._id)).update(email_verified=1, verified_email=email)
        Property.objects.filter(user_id=str(user._id), deleted_at__isnull=True).update(connect_to_email=email)
        redis_cache.bump('catalog')
        _reset_key(key)
        _event(user._id, 'email_changed', 'email_otp')
        return _reply(True, 'Your email address has been updated.', 'email_changed', user=UserSerializer(user).data)
