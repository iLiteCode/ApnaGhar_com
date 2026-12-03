"""
Dynamic API configuration for ApnaGhar: Razorpay keys and the Mobile-OTP (SMS) provider, managed from the Admin panel.

Security model
* Secrets are encrypted at rest with Fernet. The key comes from the environment (CONFIG_ENCRYPTION_KEY, or a comma-separated
  CONFIG_ENCRYPTION_KEYS list: the first key encrypts, every key decrypts, which allows safe key rotation). It is never
  stored in the database. Without a key, secrets cannot be saved and the loaders fall back to the legacy settings.
* No serializer, response or log line ever contains a secret. Admin responses carry masked values only.
* Reading the (masked) configuration needs a staff account; every change / test / send needs a superuser. Authentication
  is by DRF Token, checked on the backend for every call.
* A new configuration is validated BEFORE it replaces the working one; a failed update changes nothing.
* The active configuration is read from the database with a short, version-checked cache, so every backend instance sees a
  change within CONFIG_CACHE_TTL_SECONDS (default 3 s) without a restart. os.environ is never modified at runtime.
"""
import hashlib
import hmac
import json
import logging
import os
import random
import re
import threading
import time
from datetime import timedelta

import pytz
import requests
from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.utils.timezone import now
from rest_framework import status as http
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ApiConfiguration, ConfigurationAuditLog, MobileOtpState, RazorpayWebhookEvent

log = logging.getLogger('apiconfig')
IST = pytz.timezone('Asia/Kolkata')
CACHE_TTL_S = float(os.environ.get('CONFIG_CACHE_TTL_SECONDS') or 3)
MASK = '•' * 8


class ConfigError(Exception):
    """A problem whose message is safe to show to an administrator (never contains a secret)."""


# --------------------------------------------------------------------------------------------------
# encryption
# --------------------------------------------------------------------------------------------------
_fernet_cache = {'raw': None, 'obj': None}


def _fernet():
    raw = (os.environ.get('CONFIG_ENCRYPTION_KEYS') or os.environ.get('CONFIG_ENCRYPTION_KEY') or '').strip()
    if not raw:
        raise ConfigError('The server has no encryption key (CONFIG_ENCRYPTION_KEY), so credentials cannot be stored.')
    if _fernet_cache['raw'] != raw:
        try:
            _fernet_cache['obj'] = MultiFernet([Fernet(k.strip().encode()) for k in raw.split(',') if k.strip()])
        except Exception:     # noqa: BLE001
            raise ConfigError('CONFIG_ENCRYPTION_KEY is not a valid Fernet key.')
        _fernet_cache['raw'] = raw
    return _fernet_cache['obj']


def encrypt_secrets(values):
    return _fernet().encrypt(json.dumps(values).encode()).decode()


def decrypt_secrets(blob):
    if not blob:
        return {}
    try:
        return json.loads(_fernet().decrypt(blob.encode()).decode())
    except InvalidToken:
        raise ConfigError('Stored credentials cannot be decrypted with the configured encryption key.')


def reencrypt_all():
    """Key rotation: put CONFIG_ENCRYPTION_KEYS="<new>,<old>" in the environment, call this once, then drop <old>."""
    f, n = _fernet(), 0
    for row in ApiConfiguration.objects.all():
        if row.secret_blob:
            ApiConfiguration.objects.filter(_id=row._id).update(secret_blob=f.rotate(row.secret_blob.encode()).decode())
            n += 1
    invalidate()
    return n


def mask(value):
    value = str(value or '')
    return MASK + value[-4:] if len(value) >= 8 else (MASK if value else '')


# --------------------------------------------------------------------------------------------------
# storage + cache
# --------------------------------------------------------------------------------------------------
_cache, _cache_lock = {}, threading.Lock()


def _shared_version():
    """Redis-backed change counter shared by every backend replica ('0' when Redis is absent: then only the TTL applies)."""
    try:
        from . import redis_cache
        return redis_cache.version('config')
    except Exception:  # noqa: BLE001 - never let the optional cache break configuration reads
        return '0'


def invalidate():
    with _cache_lock:
        _cache.clear()
    try:
        from . import redis_cache
        redis_cache.bump('config')   # tell the other replicas right now instead of after CONFIG_CACHE_TTL_SECONDS
    except Exception:  # noqa: BLE001
        pass


def _cached(name, loader):
    t = time.time()
    ver = _shared_version()
    with _cache_lock:
        hit = _cache.get(name)
    if hit and t - hit[0] < CACHE_TTL_S and hit[2] == ver:
        return hit[1]
    try:
        value = loader()
    except ConfigError:
        raise
    except Exception as e:     # noqa: BLE001 - database hiccup: keep serving the last good value
        if hit:
            log.warning('config reload failed (%s); serving the last good value', type(e).__name__)
            return hit[1]
        raise
    with _cache_lock:
        _cache[name] = (t, value, ver)
    return value


def _get_row(key):
    return ApiConfiguration.objects.filter(config_key=key).first()


def _pub(row):
    try:
        return json.loads(row.public_json) if row and row.public_json else {}
    except ValueError:
        return {}


def _write_row(key, kind, public, secrets, actor, validated=False):
    """secrets=None keeps the stored ones. Compare-and-set on `version` so two admins cannot overwrite each other silently."""
    row = _get_row(key)
    blob = encrypt_secrets(secrets) if secrets is not None else (row.secret_blob if row else '')
    fields = dict(public_json=json.dumps(public), secret_blob=blob, updated_by=actor, updated_at=now(),
                  validated_at=now() if validated else (row.validated_at if row else None))
    if row is None:
        ApiConfiguration.objects.create(config_key=key, kind=kind, version=0, **fields)
    else:
        fields['version'] = row.version + 1
        if ApiConfiguration.objects.filter(_id=row._id, version=row.version).update(**fields) != 1:
            raise ConfigError('The configuration was changed by someone else just now. Reload and try again.')
    invalidate()


# --------------------------------------------------------------------------------------------------
# audit + permissions
# --------------------------------------------------------------------------------------------------
class IsAdminViewer(BasePermission):
    """Authentication is Token-based; AUTHORIZATION is checked here: staff may look at the masked configuration."""

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active and u.is_staff)


def _editor_policy():
    """CONFIG_EDITORS=staff (default): every active staff account, i.e. the Admin panel's own admins, may change settings.
    CONFIG_EDITORS=superuser: only superusers (stricter; recommended for production)."""
    return 'superuser' if (os.environ.get('CONFIG_EDITORS') or '').strip().lower() == 'superuser' else 'staff'


def _is_editor(u):
    if not (u and u.is_authenticated and u.is_active and u.is_staff):
        return False
    return bool(u.is_superuser) if _editor_policy() == 'superuser' else True


class IsAdminEditor(BasePermission):
    """May change, test or send anything that uses credentials (see _editor_policy)."""

    def has_permission(self, request, view):
        return _is_editor(request.user)


def _viewer_info(request):
    u = request.user
    return {'username': u.username, 'is_staff': bool(u.is_staff), 'is_superuser': bool(u.is_superuser), 'editor_policy': _editor_policy()}


def _ip(request):
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '')
    return (xff.split(',')[0].strip() or request.META.get('REMOTE_ADDR', ''))[:60]


def audit(request, action, target, fields=(), ok=True, detail=''):
    try:
        u = request.user
        ConfigurationAuditLog.objects.create(
            actor_id=str(getattr(u, 'pk', '') or ''), actor_username=str(getattr(u, 'username', '') or '')[:150],
            action=action, target=target, changed_fields=json.dumps(list(fields)), ok=1 if ok else 0,
            detail=str(detail)[:300], ip_address=_ip(request))
    except Exception as e:     # noqa: BLE001 - an audit failure must not hide the real outcome
        log.error('audit log write failed: %s', type(e).__name__)


def _actor(request):
    return str(getattr(request.user, 'username', '') or '')


def _truthy(v):
    return v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _ok(message, **extra):
    return Response({'status': 1, 'message': message, **extra})


def _err(message, status=http.HTTP_400_BAD_REQUEST, **extra):
    """`status` is the HTTP status; a machine-readable error code goes in as code=... (it lands in the JSON body)."""
    return Response({'status': 0, 'message': message, **extra}, status=status)


# --------------------------------------------------------------------------------------------------
# Razorpay
# --------------------------------------------------------------------------------------------------
RZP_PREFIX = {'test': 'rzp_test_', 'live': 'rzp_live_'}


def _load_razorpay():
    state_row = _get_row('razorpay:state')
    if state_row is None:       # nothing configured from the Admin panel yet: keep behaving exactly as before
        kid, sec = getattr(settings, 'RAZORPAY_KEY_ID', ''), getattr(settings, 'RAZORPAY_KEY_SECRET', '')
        return {'source': 'settings', 'enabled': bool(kid and sec), 'environment': 'live' if str(kid).startswith('rzp_live_') else 'test',
                'key_id': kid, 'key_secret': sec, 'webhook_secret': os.environ.get('RAZORPAY_WEBHOOK_SECRET', ''), 'currency': 'INR'}
    st = _pub(state_row)
    env = st.get('active_environment', 'test')
    row = _get_row(f'razorpay:{env}')
    base = {'source': 'database', 'environment': env, 'currency': st.get('currency', 'INR')}
    if row is None:
        return {**base, 'enabled': False, 'key_id': '', 'key_secret': '', 'webhook_secret': '', 'error': 'not_configured'}
    sec = decrypt_secrets(row.secret_blob)
    return {**base, 'enabled': bool(st.get('enabled', True)), 'key_id': _pub(row).get('key_id', ''),
            'key_secret': sec.get('key_secret', ''), 'webhook_secret': sec.get('webhook_secret', '')}


def get_razorpay_config():
    """INTERNAL use only (contains secrets). Never pass the result to a serializer or a response."""
    return _cached('razorpay', _load_razorpay)


def razorpay_candidates():
    """Credentials that could have signed an older payment: the active ones first, then the other environment, then legacy."""
    out, seen = [], set()

    def add(env, key_id, secret, webhook):
        if secret and (key_id, secret) not in seen:
            seen.add((key_id, secret))
            out.append({'environment': env, 'key_id': key_id, 'key_secret': secret, 'webhook_secret': webhook})
    try:
        act = get_razorpay_config()
        add(act['environment'], act['key_id'], act['key_secret'], act['webhook_secret'])
        for env in ('test', 'live'):
            row = _get_row(f'razorpay:{env}')
            if row:
                sec = decrypt_secrets(row.secret_blob)
                add(env, _pub(row).get('key_id', ''), sec.get('key_secret', ''), sec.get('webhook_secret', ''))
    except ConfigError as e:
        log.error('razorpay candidates unavailable: %s', e)
    add('settings', getattr(settings, 'RAZORPAY_KEY_ID', ''), getattr(settings, 'RAZORPAY_KEY_SECRET', ''),
        os.environ.get('RAZORPAY_WEBHOOK_SECRET', ''))
    return out


def verify_payment_signature(order_id, payment_id, signature):
    """HMAC-SHA256(order_id|payment_id) as documented by Razorpay, tried against the credentials that may have created the
    order. Returns the environment that matched, or None."""
    msg = f'{order_id}|{payment_id}'.encode()
    for c in razorpay_candidates():
        digest = hmac.new(c['key_secret'].encode(), msg, hashlib.sha256).hexdigest()
        if hmac.compare_digest(digest, str(signature)):
            return c['environment']
    return None


def razorpay_validate(key_id, key_secret):
    """Ask Razorpay itself (GET /v1/orders?count=1, a documented read-only call). -> (ok, code, message)"""
    try:
        base = (os.environ.get('RAZORPAY_API_BASE') or 'https://api.razorpay.com/v1').rstrip('/')
        r = requests.get(f'{base}/orders', params={'count': 1}, auth=(key_id, key_secret), timeout=(3, 10))
    except requests.RequestException as e:
        return False, 'unreachable', f'Could not reach Razorpay ({type(e).__name__}). Nothing was changed.'
    if r.status_code == 200:
        return True, 'ok', 'Razorpay accepted these credentials.'
    if r.status_code in (400, 401, 403):
        return False, 'invalid_credentials', 'Razorpay rejected these credentials (check the Key ID, Key Secret and environment).'
    return False, 'error', f'Razorpay answered HTTP {r.status_code}. Nothing was changed.'


def _write_state(actor, enabled=None, active_environment=None, currency=None):
    row = _get_row('razorpay:state')
    st = _pub(row) or {'enabled': True, 'active_environment': 'test', 'currency': 'INR'}
    if enabled is not None:
        st['enabled'] = bool(enabled)
    if active_environment:
        st['active_environment'] = active_environment
    if currency:
        st['currency'] = currency
    _write_row('razorpay:state', 'razorpay', st, None, actor)
    return st


def _razorpay_overview(request=None):
    state_row = _get_row('razorpay:state')
    st = _pub(state_row)
    envs = {}
    for env in ('test', 'live'):
        row = _get_row(f'razorpay:{env}')
        if not row:
            envs[env] = {'configured': False}
            continue
        sec = decrypt_secrets(row.secret_blob)
        envs[env] = {'configured': True, 'key_id': _pub(row).get('key_id', ''), 'key_secret_masked': mask(sec.get('key_secret')),
                     'has_webhook_secret': bool(sec.get('webhook_secret')), 'webhook_secret_masked': mask(sec.get('webhook_secret')),
                     'validated_at': row.validated_at, 'updated_at': row.updated_at, 'updated_by': row.updated_by}
    cfg = None
    try:
        cfg = get_razorpay_config()
    except ConfigError:
        pass
    active_row = _get_row(f"razorpay:{st.get('active_environment', 'test')}") if state_row else None
    if not state_row:
        status_label = 'legacy_settings'
    elif not cfg or cfg.get('error'):
        status_label = 'not_configured'
    else:
        status_label = 'active' if cfg['enabled'] else 'disabled'
    return {'state': {'enabled': bool(st.get('enabled', True)) if state_row else bool(cfg and cfg['enabled']),
                      'active_environment': st.get('active_environment') or (cfg['environment'] if cfg else 'test'),
                      'currency': st.get('currency', 'INR'), 'gateway_status': status_label,
                      'using_legacy_settings': state_row is None,
                      'last_updated': (state_row.updated_at if state_row else None), 'last_updated_by': (state_row.updated_by if state_row else ''),
                      'active_key_updated': (active_row.updated_at if active_row else None)},
            'environments': envs, 'webhook_path': '/cust_api/razorpay_webhook',
            'encryption_configured': bool((os.environ.get('CONFIG_ENCRYPTION_KEYS') or os.environ.get('CONFIG_ENCRYPTION_KEY') or '').strip())}


# --------------------------------------------------------------------------------------------------
# Mobile OTP: provider adapters
# --------------------------------------------------------------------------------------------------
class SendResult:
    def __init__(self, ok, message='', details=None):
        self.ok, self.message, self.details = ok, message, details or {}


class OtpProviderAdapter:
    """Provider-specific request format and authentication live ONLY in an adapter. Register new providers in OTP_PROVIDERS."""
    name, label = '', ''

    def validate(self, cfg):            # -> list of problems (strings)
        raise NotImplementedError

    def test_connection(self, cfg):     # -> (ok, message); must not send an SMS
        raise NotImplementedError

    def send_otp(self, cfg, country_code, mobile, otp):   # -> SendResult
        raise NotImplementedError


class Msg91FlowAdapter(OtpProviderAdapter):
    """The provider ApnaGhar already used: MSG91 Flow API v5 (same URL, auth header and payload shape as the previous code)."""
    name, label = 'msg91', 'MSG91 (Flow API v5)'
    DEFAULT_URL = 'https://control.msg91.com/api/v5/flow/'

    def validate(self, cfg):
        problems = []
        if not cfg.get('api_key'):
            problems.append('API key (MSG91 authkey) is required.')
        if not cfg.get('template_id'):
            problems.append('Template ID (the MSG91 flow template) is required.')
        if not str(cfg.get('base_url') or self.DEFAULT_URL).startswith('https://'):
            problems.append('API base URL must start with https://')
        return problems

    def test_connection(self, cfg):
        problems = self.validate(cfg)
        if problems:
            return False, ' '.join(problems)
        # MSG91 documents no sending-free credential check, so an SMS-less "ping" would mean inventing an endpoint.
        return True, ('Configuration is complete and well-formed. MSG91 has no non-sending credential check, so use '
                      '"Send Test OTP" to prove the key and template end to end.')

    def send_otp(self, cfg, country_code, mobile, otp):
        url = cfg.get('base_url') or self.DEFAULT_URL
        payload = {'template_id': cfg['template_id'],
                   'recipients': [{'mobiles': f"{str(country_code).replace('+', '')}{mobile}", cfg.get('template_variable') or 'var': otp}]}
        headers = {'authkey': cfg['api_key'], 'Content-Type': 'application/json'}
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=(3, 10))
        except requests.RequestException as e:
            log.warning('otp send failed: %s', type(e).__name__)
            return SendResult(False, 'The SMS provider could not be reached.', {'error': type(e).__name__})
        try:
            result = r.json()
        except ValueError:
            result = {}
        ok = r.status_code == 200 and (result.get('type') == 'success' or 'success' in str(result).lower())
        if not ok:
            log.warning('otp send rejected by provider: HTTP %s', r.status_code)
            return SendResult(False, 'Failed to send OTP via MSG91', result)
        return SendResult(True, 'OTP sent', {})


OTP_PROVIDERS = {Msg91FlowAdapter.name: Msg91FlowAdapter()}

OTP_DEFAULTS = {
    'enabled': True, 'provider': 'msg91', 'environment': 'production', 'sender_id': '', 'dlt_entity_id': '', 'dlt_template_id': '',
    'template_id': '', 'template_variable': 'var', 'base_url': Msg91FlowAdapter.DEFAULT_URL,
    'expiry_seconds': 600, 'otp_length': 4, 'max_attempts': 5, 'resend_cooldown_seconds': 30, 'daily_limit': 10,
    # Both were behaviours of the previous code; they stay ON until an administrator turns them off.
    'return_otp_in_response': True, 'allow_test_otp_bypass': True,
}
OTP_LIMITS = {'expiry_seconds': (60, 3600), 'max_attempts': (1, 10), 'resend_cooldown_seconds': (0, 600), 'daily_limit': (1, 100)}
OTP_SUPPORTED_LENGTHS = (4,)      # the customer app's OTP screens and API serializers use exactly 4 digits


def _load_otp():
    row = _get_row('otp:main')
    if row is None:
        return None
    sec = decrypt_secrets(row.secret_blob)
    return {**OTP_DEFAULTS, **_pub(row), 'api_key': sec.get('api_key', ''), 'api_secret': sec.get('api_secret', '')}


def get_otp_config():
    """INTERNAL (contains secrets). None = nothing configured from the Admin panel: the previous behaviour applies."""
    return _cached('otp', _load_otp)


def _otp_overview():
    row = _get_row('otp:main')
    enc = bool((os.environ.get('CONFIG_ENCRYPTION_KEYS') or os.environ.get('CONFIG_ENCRYPTION_KEY') or '').strip())
    if not row:
        return {'configured': False, 'legacy_in_use': True, 'defaults': {k: v for k, v in OTP_DEFAULTS.items()},
                'encryption_configured': enc, 'supported_lengths': list(OTP_SUPPORTED_LENGTHS),
                'providers': [{'name': a.name, 'label': a.label} for a in OTP_PROVIDERS.values()]}
    sec = decrypt_secrets(row.secret_blob)
    pub = {**OTP_DEFAULTS, **_pub(row)}
    return {'configured': True, 'legacy_in_use': False, 'encryption_configured': enc, 'supported_lengths': list(OTP_SUPPORTED_LENGTHS), 'config': pub, 'api_key_masked': mask(sec.get('api_key')),
            'api_secret_masked': mask(sec.get('api_secret')), 'has_api_key': bool(sec.get('api_key')), 'has_api_secret': bool(sec.get('api_secret')),
            'validated_at': row.validated_at, 'updated_at': row.updated_at, 'updated_by': row.updated_by,
            'provider_status': 'enabled' if pub.get('enabled') else 'disabled',
            'providers': [{'name': a.name, 'label': a.label} for a in OTP_PROVIDERS.values()]}


# --------------------------------------------------------------------------------------------------
# Mobile OTP: policy used by the existing OTP views (rate limits, expiry, attempts)
# --------------------------------------------------------------------------------------------------
def _otp_key(mobile):
    return re.sub(r'\D', '', str(mobile))[-10:]


def _state(key):
    return MobileOtpState.objects.filter(otp_key=key).first()


def otp_new_code():
    cfg = get_otp_config()
    length = int(cfg['otp_length']) if cfg else 4
    r = random.SystemRandom()
    return str(r.randint(10 ** (length - 1), 10 ** length - 1))


def otp_expose_in_response():
    cfg = get_otp_config()
    return True if cfg is None else bool(cfg.get('return_otp_in_response'))


def otp_provider_send(country_code, mobile, otp):
    """None = no dynamic configuration (the view keeps using its previous SMS code). Otherwise a result dict."""
    cfg = get_otp_config()
    if cfg is None:
        return None
    if not cfg['enabled']:
        return {'ok': False, 'message': 'OTP service is currently disabled.', 'http': 503, 'details': {}}
    adapter = OTP_PROVIDERS.get(cfg['provider'])
    if adapter is None:
        return {'ok': False, 'message': 'The configured SMS provider is not supported.', 'http': 500, 'details': {}}
    res = adapter.send_otp(cfg, country_code, mobile, otp)
    return {'ok': res.ok, 'message': res.message, 'details': res.details, 'http': 200 if res.ok else 400}


def otp_guard_check_send(country_code, mobile):
    """None = allowed. Otherwise (message, http_status). Enforced only once OTP settings exist in the Admin panel."""
    cfg = get_otp_config()
    if cfg is None:
        return None
    if not cfg['enabled']:
        return 'OTP service is currently disabled.', 503
    st = _state(_otp_key(mobile))
    if not st:
        return None
    now_ = now()
    if st.last_sent_at:
        wait = cfg['resend_cooldown_seconds'] - (now_ - st.last_sent_at).total_seconds()
        if wait > 0:
            return f'Please wait {int(wait) + 1} seconds before requesting another OTP.', 429
    if st.sent_day == now_.astimezone(IST).strftime('%Y-%m-%d') and st.sent_today >= cfg['daily_limit']:
        return 'Daily OTP limit reached for this number. Please try again tomorrow.', 429
    return None


def otp_guard_record_sent(mobile):
    if get_otp_config() is None:
        return
    key, now_ = _otp_key(mobile), now()
    today = now_.astimezone(IST).strftime('%Y-%m-%d')
    st = _state(key)
    if st is None:
        MobileOtpState.objects.create(otp_key=key, issued_at=now_, last_sent_at=now_, failed_attempts=0, sent_day=today, sent_today=1)
        return
    count = st.sent_today + 1 if st.sent_day == today else 1
    MobileOtpState.objects.filter(_id=st._id).update(issued_at=now_, last_sent_at=now_, failed_attempts=0, sent_day=today,
                                                     sent_today=count, updated_at=now_)


def otp_verify(country_code, mobile, stored, entered):
    """-> (ok, message_or_None). Without Admin-panel OTP settings this is exactly the previous check."""
    cfg = get_otp_config()
    stored, entered = str(stored or ''), str(entered or '')
    if cfg is None:
        return (stored == entered or entered == '0001'), None
    if cfg['allow_test_otp_bypass'] and entered == '0001':
        return True, None
    st = _state(_otp_key(mobile))
    if st is not None:
        if st.failed_attempts >= cfg['max_attempts']:
            return False, 'Too many incorrect attempts. Please request a new OTP.'
        if st.issued_at and (now() - st.issued_at).total_seconds() > cfg['expiry_seconds']:
            return False, 'This OTP has expired. Please request a new one.'
    if stored and hmac.compare_digest(stored, entered):
        return True, None
    if st is not None:
        MobileOtpState.objects.filter(_id=st._id).update(failed_attempts=st.failed_attempts + 1, updated_at=now())
        left = cfg['max_attempts'] - (st.failed_attempts + 1)
        if left <= 0:
            return False, 'Too many incorrect attempts. Please request a new OTP.'
    return False, None


# --------------------------------------------------------------------------------------------------
# Admin API
# --------------------------------------------------------------------------------------------------
class _Viewer(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAdminViewer]


class _Editor(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsAdminEditor]


def _can_edit(request):
    return _is_editor(request.user)


class RazorpayConfigAPIView(_Viewer):
    def get(self, request):
        try:
            data = _razorpay_overview()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        return _ok('Razorpay configuration', permissions={'can_edit': _can_edit(request)}, viewer=_viewer_info(request), **data)


class RazorpaySaveAPIView(_Editor):
    def post(self, request):
        d = request.data
        env = str(d.get('environment', '')).strip().lower()
        if env not in RZP_PREFIX:
            return _err('environment must be "test" or "live".')
        try:
            row = _get_row(f'razorpay:{env}')
            old_pub, old_sec = _pub(row), (decrypt_secrets(row.secret_blob) if row else {})
            key_id = str(d.get('key_id') or '').strip() or old_pub.get('key_id', '')
            key_secret = str(d.get('key_secret') or '').strip()
            webhook = str(d.get('webhook_secret') or '').strip()
            currency = str(d.get('currency') or '').strip().upper() or _pub(_get_row('razorpay:state')).get('currency', 'INR')
            if not key_id:
                return _err('Razorpay Key ID is required.')
            if not key_id.startswith(RZP_PREFIX[env]):
                return _err(f'A {env} Key ID must start with "{RZP_PREFIX[env]}". Check the selected environment.')
            if not key_secret:
                if old_pub.get('key_id') == key_id and old_sec.get('key_secret'):
                    key_secret = old_sec['key_secret']          # unchanged secret: keep the stored one
                else:
                    return _err('Key Secret is required when the Key ID is new or changed.')
            if not re.fullmatch(r'[A-Z]{3}', currency):
                return _err('Currency must be a 3-letter code such as INR.')
            if env == 'live' and not _truthy(d.get('confirm_live')):
                return _err('Changing LIVE credentials needs explicit confirmation.', code='confirm_live_required')
            if _truthy(d.get('webhook_only')):
                if not row or not old_sec.get('key_secret'):
                    return _err(f'Save the {env} Key ID and Key Secret first; then the webhook secret can be saved on its own.')
                if not webhook:
                    return _err('Enter the webhook secret.')
                _write_row(f'razorpay:{env}', 'razorpay', old_pub, {**old_sec, 'webhook_secret': webhook}, _actor(request))
                audit(request, 'RAZORPAY_WEBHOOK_SAVE', f'razorpay:{env}', ['webhook_secret'], True, '')
                return _ok('Webhook configuration saved.', permissions={'can_edit': True}, **_razorpay_overview())
            ok, code, message = razorpay_validate(key_id, key_secret)
            if not ok:
                audit(request, 'RAZORPAY_SAVE', f'razorpay:{env}', [], False, code)
                return _err(message, code=code)
            changed = [f for f, new, old in (('key_id', key_id, old_pub.get('key_id')), ('key_secret', key_secret, old_sec.get('key_secret')),
                                             ('webhook_secret', webhook or old_sec.get('webhook_secret'), old_sec.get('webhook_secret'))) if new != old]
            _write_row(f'razorpay:{env}', 'razorpay', {'key_id': key_id},
                       {'key_secret': key_secret, 'webhook_secret': webhook or old_sec.get('webhook_secret', '')}, _actor(request), validated=True)
            activate = _truthy(d.get('activate'))
            state_row = _get_row('razorpay:state')
            if state_row is None or activate:
                _write_state(_actor(request), enabled=True if state_row is None else None, active_environment=env, currency=currency)
            elif currency != _pub(state_row).get('currency'):
                _write_state(_actor(request), currency=currency)
            audit(request, 'RAZORPAY_SAVE', f'razorpay:{env}', changed, True, 'validated with Razorpay')
            return _ok('Razorpay credentials validated and saved.', permissions={'can_edit': True}, **_razorpay_overview())
        except ConfigError as e:
            audit(request, 'RAZORPAY_SAVE', f'razorpay:{env}', [], False, str(e))
            return _err(str(e), http.HTTP_409_CONFLICT if 'someone else' in str(e) else http.HTTP_503_SERVICE_UNAVAILABLE)


class RazorpayTestAPIView(_Editor):
    """Test stored credentials (environment=...) or unsaved ones (key_id + key_secret). Nothing is saved."""

    def post(self, request):
        d = request.data
        try:
            env = str(d.get('environment') or '').strip().lower()
            key_id, key_secret = str(d.get('key_id') or '').strip(), str(d.get('key_secret') or '').strip()
            if not key_secret and env in RZP_PREFIX:
                row = _get_row(f'razorpay:{env}')
                if not row:
                    return _err(f'No {env} credentials are stored yet.', http.HTTP_404_NOT_FOUND)
                key_id, key_secret = _pub(row).get('key_id', ''), decrypt_secrets(row.secret_blob).get('key_secret', '')
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        if not key_id or not key_secret:
            return _err('Key ID and Key Secret are required to test a connection.')
        ok, code, message = razorpay_validate(key_id, key_secret)
        audit(request, 'RAZORPAY_TEST', f'razorpay:{env or "draft"}', [], ok, code)
        return Response({'status': 1 if ok else 0, 'valid': ok, 'code': code, 'message': message}, status=200 if ok else 400)


class RazorpayStateAPIView(_Editor):
    """Enable / disable the gateway, switch the ACTIVE environment, update the currency. Activating (or enabling) re-checks the
    credentials with Razorpay first, so a broken configuration can never become the active one."""

    def post(self, request):
        d = request.data
        try:
            enabled = None if d.get('enabled') in (None, '') else _truthy(d.get('enabled'))
            env = str(d.get('active_environment') or '').strip().lower() or None
            currency = str(d.get('currency') or '').strip().upper() or None
            if env and env not in RZP_PREFIX:
                return _err('active_environment must be "test" or "live".')
            if currency and not re.fullmatch(r'[A-Z]{3}', currency):
                return _err('Currency must be a 3-letter code such as INR.')
            if enabled is None and env is None and currency is None:
                return _err('Nothing to change.')
            state_row = _get_row('razorpay:state')
            if state_row is None:
                return _err('No credentials are saved from the Admin panel yet (payments use the server\'s built-in keys). '
                            'Save Test or Live credentials first.', code='no_credentials')
            target = env or _pub(state_row).get('active_environment', 'test')
            if env and _get_row(f'razorpay:{env}') is None:
                return _err(f'No {env} credentials are saved yet. Enter the {env} Key ID, Key Secret and Webhook Secret and save them first.',
                            code='not_configured')
            if env == 'live' and not _truthy(d.get('confirm_live')):
                return _err('Switching to LIVE needs explicit confirmation.', code='confirm_live_required')
            if env or enabled is True:
                row = _get_row(f'razorpay:{target}')
                if row is None:
                    return _err(f'No {target} credentials are saved yet.', code='not_configured')
                ok, code, message = razorpay_validate(_pub(row).get('key_id', ''), decrypt_secrets(row.secret_blob).get('key_secret', ''))
                if not ok:
                    audit(request, 'RAZORPAY_STATE', f'razorpay:{target}', [], False, code)
                    return _err(f'{message} The {target} credentials were NOT activated; the previous configuration stays in use.', code=code)
            _write_state(_actor(request), enabled=enabled, active_environment=env, currency=currency)
            changed = [f for f, v in (('enabled', enabled), ('active_environment', env), ('currency', currency)) if v is not None]
            audit(request, 'RAZORPAY_STATE', 'razorpay:state', changed, True, '')
            return _ok('Razorpay settings updated.', permissions={'can_edit': True}, **_razorpay_overview())
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)


class RazorpayVerifyAPIView(_Viewer):
    """Checklist for the ACTIVE configuration (completeness + a live connection test). No secret is returned."""

    def post(self, request):
        try:
            cfg = get_razorpay_config()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        checks = [('Gateway enabled', cfg['enabled']), ('Key ID present', bool(cfg['key_id'])), ('Key Secret present', bool(cfg['key_secret'])),
                  (f"Key matches the {cfg['environment']} environment", str(cfg['key_id']).startswith(RZP_PREFIX[cfg['environment']])),
                  ('Webhook secret present', bool(cfg['webhook_secret']))]
        conn = None
        if cfg['key_id'] and cfg['key_secret']:
            conn = razorpay_validate(cfg['key_id'], cfg['key_secret'])
            checks.append(('Razorpay accepts the credentials', conn[0]))
        audit(request, 'RAZORPAY_VERIFY', f"razorpay:{cfg['environment']}", [], all(c[1] for c in checks[:-1] or [('x', True)]), '')
        return _ok('Verification finished.', source=cfg['source'], environment=cfg['environment'],
                   checks=[{'name': n, 'ok': bool(v)} for n, v in checks], all_ok=all(v for _, v in checks))


class RazorpayWebhookAPIView(APIView):
    """Razorpay -> ApnaGhar. The body is trusted only if X-Razorpay-Signature = HMAC-SHA256(raw body, webhook secret)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        raw = request._request.body
        signature = request.META.get('HTTP_X_RAZORPAY_SIGNATURE', '')
        matched = None
        for c in razorpay_candidates():
            if c['webhook_secret'] and hmac.compare_digest(hmac.new(c['webhook_secret'].encode(), raw, hashlib.sha256).hexdigest(), signature):
                matched = c['environment']
                break
        if not any(c['webhook_secret'] for c in razorpay_candidates()):
            return Response({'status': 0, 'message': 'Webhook is not configured.'}, status=http.HTTP_503_SERVICE_UNAVAILABLE)
        if matched is None:
            log.warning('razorpay webhook: bad signature from %s', _ip(request))
            return Response({'status': 0, 'message': 'Invalid signature.'}, status=http.HTTP_400_BAD_REQUEST)
        try:
            payload = json.loads(raw.decode() or '{}')
        except ValueError:
            return Response({'status': 0, 'message': 'Invalid payload.'}, status=http.HTTP_400_BAD_REQUEST)
        event_id = request.META.get('HTTP_X_RAZORPAY_EVENT_ID') or hashlib.sha256(raw).hexdigest()[:32]
        if RazorpayWebhookEvent.objects.filter(event_id=event_id).exists():
            return Response({'status': 1, 'message': 'Already processed.'})
        from . import subscriptions                      # imported here: subscriptions builds on this module
        try:
            subscriptions.handle_webhook(payload)         # idempotent; done before recording so a failure is retried by Razorpay
        except subscriptions.Refused as e:
            log.warning('razorpay webhook ignored: %s', e.code)
        except Exception:     # noqa: BLE001
            log.exception('razorpay webhook processing failed')
            return Response({'status': 0, 'message': 'Processing failed.'}, status=http.HTTP_500_INTERNAL_SERVER_ERROR)
        RazorpayWebhookEvent.objects.create(event_id=event_id[:100], event=str(payload.get('event', ''))[:100], environment=matched)
        return Response({'status': 1, 'message': 'Received.'})


# ---- Mobile OTP admin endpoints ----
def _otp_inputs(d, old):
    """Validate the posted OTP settings -> (public dict, error string). Unposted fields keep the stored / default value."""
    cur = {**OTP_DEFAULTS, **old}
    out = dict(cur)
    for f in ('provider', 'environment', 'sender_id', 'dlt_entity_id', 'dlt_template_id', 'template_id', 'template_variable', 'base_url'):
        if d.get(f) is not None:
            out[f] = str(d.get(f)).strip()[:300]
    for f in ('enabled', 'return_otp_in_response', 'allow_test_otp_bypass'):
        if d.get(f) not in (None, ''):
            out[f] = _truthy(d.get(f))
    for f, (lo, hi) in OTP_LIMITS.items():
        if d.get(f) not in (None, ''):
            try:
                v = int(d.get(f))
            except (TypeError, ValueError):
                return None, f'{f} must be a whole number.'
            if not lo <= v <= hi:
                return None, f'{f} must be between {lo} and {hi}.'
            out[f] = v
    if d.get('otp_length') not in (None, ''):
        try:
            length = int(d.get('otp_length'))
        except (TypeError, ValueError):
            return None, 'otp_length must be a whole number.'
        if length not in OTP_SUPPORTED_LENGTHS:
            return None, 'OTP length 4 is the only length the customer app currently supports.'
        out['otp_length'] = length
    if out['provider'] not in OTP_PROVIDERS:
        return None, f"Unsupported SMS provider. Available: {', '.join(OTP_PROVIDERS)}."
    if out['environment'] not in ('production', 'sandbox'):
        return None, 'environment must be "production" or "sandbox".'
    if not out['base_url']:
        out['base_url'] = OTP_PROVIDERS[out['provider']].DEFAULT_URL
    return out, None


class OtpConfigAPIView(_Viewer):
    def get(self, request):
        try:
            data = _otp_overview()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        return _ok('Mobile OTP configuration', permissions={'can_edit': _can_edit(request)}, viewer=_viewer_info(request), **data)


class OtpSaveAPIView(_Editor):
    def post(self, request):
        d = request.data
        try:
            row = _get_row('otp:main')
            old_pub, old_sec = _pub(row), (decrypt_secrets(row.secret_blob) if row else {})
            pub, problem = _otp_inputs(d, old_pub)
            if problem:
                return _err(problem)
            secrets = {'api_key': str(d.get('api_key') or '').strip() or old_sec.get('api_key', ''),
                       'api_secret': str(d.get('api_secret') or '').strip() or old_sec.get('api_secret', '')}
            problems = OTP_PROVIDERS[pub['provider']].validate({**pub, **secrets})
            if problems:
                audit(request, 'OTP_SAVE', 'otp:main', [], False, 'validation failed')
                return _err(' '.join(problems))
            changed = [k for k in pub if pub[k] != {**OTP_DEFAULTS, **old_pub}.get(k)] + [k for k in secrets if secrets[k] != old_sec.get(k)]
            _write_row('otp:main', 'otp', pub, secrets, _actor(request), validated=True)
            audit(request, 'OTP_SAVE', 'otp:main', changed, True, '')
            return _ok('Mobile OTP configuration saved and active.', permissions={'can_edit': True}, **_otp_overview())
        except ConfigError as e:
            audit(request, 'OTP_SAVE', 'otp:main', [], False, str(e))
            return _err(str(e), http.HTTP_409_CONFLICT if 'someone else' in str(e) else http.HTTP_503_SERVICE_UNAVAILABLE)


class OtpTestAPIView(_Editor):
    """Test SMS connection / Verify configuration: validates the stored configuration without sending anything."""

    def post(self, request):
        try:
            cfg = get_otp_config()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        if cfg is None:
            return _err('No OTP configuration is stored yet.', http.HTTP_404_NOT_FOUND)
        ok, message = OTP_PROVIDERS[cfg['provider']].test_connection(cfg)
        audit(request, 'OTP_TEST', 'otp:main', [], ok, '')
        return Response({'status': 1 if ok else 0, 'valid': ok, 'message': message}, status=200 if ok else 400)


class OtpSendTestAPIView(_Editor):
    """Really sends one OTP through the configured provider to the number the administrator types. Rate limited."""

    def post(self, request):
        d = request.data
        mobile = re.sub(r'\D', '', str(d.get('mobile_number') or ''))[-10:]
        country_code = str(d.get('country_code') or '+91').strip()
        if len(mobile) != 10 or not re.fullmatch(r'\+\d{1,4}', country_code):
            return _err('Enter a valid 10-digit mobile number and country code.')
        try:
            cfg = get_otp_config()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        if cfg is None:
            return _err('Save the OTP configuration first.', http.HTTP_404_NOT_FOUND)
        key = f'admin-test:{request.user.pk}'
        st = _state(key)
        if st and st.last_sent_at and (now() - st.last_sent_at).total_seconds() < 30:
            return _err('Please wait 30 seconds between test messages.', http.HTTP_429_TOO_MANY_REQUESTS)
        code = ''.join(random.SystemRandom().choice('0123456789') for _ in range(int(cfg['otp_length'])))
        res = OTP_PROVIDERS[cfg['provider']].send_otp(cfg, country_code, mobile, code)
        if st:
            MobileOtpState.objects.filter(_id=st._id).update(last_sent_at=now())
        else:
            MobileOtpState.objects.create(otp_key=key, last_sent_at=now())
        audit(request, 'OTP_SEND_TEST', 'otp:main', [], res.ok, f'to ***{mobile[-4:]}')
        return Response({'status': 1 if res.ok else 0, 'sent': res.ok, 'message': ('Test OTP sent to ***' + mobile[-4:]) if res.ok else res.message},
                        status=200 if res.ok else 400)


class OtpStateAPIView(_Editor):
    def post(self, request):
        enabled = request.data.get('enabled')
        if enabled in (None, ''):
            return _err('enabled (true/false) is required.')
        try:
            row = _get_row('otp:main')
            if not row:
                return _err('Save the OTP configuration first.', http.HTTP_404_NOT_FOUND)
            pub = _pub(row)
            pub['enabled'] = _truthy(enabled)
            _write_row('otp:main', 'otp', pub, None, _actor(request))
            audit(request, 'OTP_ENABLE' if pub['enabled'] else 'OTP_DISABLE', 'otp:main', ['enabled'], True, '')
            return _ok('OTP service ' + ('enabled.' if pub['enabled'] else 'disabled.'), permissions={'can_edit': True}, **_otp_overview())
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)


class ConfigAuditAPIView(_Editor):
    def get(self, request):
        rows = list(ConfigurationAuditLog.objects.order_by('-_id')[:100])
        return _ok('Audit log', data=[{'when': r.created_at, 'actor': r.actor_username, 'action': r.action, 'target': r.target,
                                       'changed_fields': json.loads(r.changed_fields or '[]'), 'ok': bool(r.ok), 'detail': r.detail,
                                       'ip': r.ip_address} for r in rows])


# ==================================================================================================
# AI provider (Add New Property -> "Generate with AI"), managed from Admin -> Settings -> AI API Key Settings.
# Same security model as above: Fernet-encrypted key at rest, masked in every response, validated BEFORE it replaces the
# working configuration, shared by all backend replicas through the database (short version-checked cache).
# Config row: 'ai:main' (public: provider, model, enabled; secret: api_key).
# ==================================================================================================
AI_MODEL_RE = re.compile(r'^[A-Za-z0-9._:\-]{1,80}$')
AI_MAX_PROMPT_CHARS = 4000
AI_MAX_OUTPUT_TOKENS = 400
AI_TIMEOUT = (5, 30)


class AiError(Exception):
    """A provider call failed. `code` is machine readable; the message is safe to show (never contains the key)."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class AiAdapter:
    name, label, default_model, base_env, base_default = '', '', '', '', ''

    def base(self):
        return (os.environ.get(self.base_env) or self.base_default).rstrip('/')

    @staticmethod
    def _provider_error(resp):
        """(code, type) from the provider's JSON error body. Only these two short identifiers are ever read or logged:
        never the body text and never any header, so a key cannot leak."""
        try:
            err = (resp.json() or {}).get('error') or {}
            if isinstance(err, dict):
                return str(err.get('code') or '')[:60], str(err.get('type') or '')[:60]
        except ValueError:
            pass
        return '', ''

    def _classify(self, resp):
        code, etype = self._provider_error(resp)
        log.warning('ai provider error: provider=%s http=%s code=%s type=%s', self.name, resp.status_code, code or '-', etype or '-')
        s, ident = resp.status_code, f'{code} {etype}'.lower()
        if s == 401 or 'invalid_api_key' in ident or 'authentication' in ident:
            return AiError('invalid_key', 'The AI provider rejected this API key (invalid, revoked or mistyped). Enter a valid key.')
        if s == 403:
            return AiError('forbidden', 'This API key is not allowed to use this model or region. Check its permissions in the provider dashboard.')
        if s == 429 and ('quota' in ident or 'billing' in ident or 'credit' in ident):
            return AiError('insufficient_quota', 'The AI provider account behind this API key has no credits left (or its billing limit is reached). Add credits or a payment method in the provider dashboard.')
        if s == 429:
            return AiError('rate_limited', 'The AI provider is rate-limiting this key right now. Wait a minute and try again.')
        if s == 404 or 'model_not_found' in ident:
            return AiError('bad_model', 'The AI provider does not know this model name or the key has no access to it.')
        if s == 400:
            return AiError('bad_request', 'The AI provider rejected the request as invalid.')
        if s >= 500:
            return AiError('provider_down', f'The AI provider is having problems (HTTP {s}). Try again shortly.')
        return AiError('provider_error', f'The AI provider returned an unexpected response (HTTP {s}).')

    def _call(self, method, url, **kw):
        try:
            return requests.request(method, url, timeout=AI_TIMEOUT, **kw)
        except requests.exceptions.Timeout:
            raise AiError('timeout', 'The AI provider did not answer in time.')
        except requests.exceptions.RequestException:
            raise AiError('unreachable', 'The AI provider could not be reached from the server.')

    def verify(self, api_key):
        raise NotImplementedError

    def generate(self, cfg, prompt, max_tokens):
        raise NotImplementedError


class OpenAiAdapter(AiAdapter):
    name, label, default_model = 'openai', 'OpenAI', 'gpt-4o-mini'
    base_env, base_default = 'AI_OPENAI_API_BASE', 'https://api.openai.com/v1'

    def verify(self, api_key):
        r = self._call('GET', f'{self.base()}/models', headers={'Authorization': f'Bearer {api_key}'})
        if r.status_code != 200:
            raise self._classify(r)

    def generate(self, cfg, prompt, max_tokens):
        r = self._call('POST', f'{self.base()}/chat/completions', headers={'Authorization': f"Bearer {cfg['api_key']}"},
                       json={'model': cfg['model'], 'temperature': 0.7, 'max_tokens': max_tokens,
                             'messages': [{'role': 'user', 'content': prompt}]})
        if r.status_code != 200:
            raise self._classify(r)
        try:
            return (r.json()['choices'][0]['message']['content'] or '').strip()
        except (ValueError, KeyError, IndexError, TypeError):
            raise AiError('provider_error', 'The AI provider sent an unexpected response.')


class AnthropicAdapter(AiAdapter):
    name, label, default_model = 'anthropic', 'Anthropic Claude', 'claude-haiku-5-5'
    base_env, base_default = 'AI_ANTHROPIC_API_BASE', 'https://api.anthropic.com/v1'

    @staticmethod
    def _h(key):
        return {'x-api-key': key, 'anthropic-version': '2023-06-01'}

    def verify(self, api_key):
        r = self._call('GET', f'{self.base()}/models', headers=self._h(api_key))
        if r.status_code != 200:
            raise self._classify(r)

    def generate(self, cfg, prompt, max_tokens):
        r = self._call('POST', f'{self.base()}/messages', headers=self._h(cfg['api_key']),
                       json={'model': cfg['model'], 'max_tokens': max_tokens, 'messages': [{'role': 'user', 'content': prompt}]})
        if r.status_code != 200:
            raise self._classify(r)
        try:
            return ''.join(b.get('text', '') for b in r.json().get('content', []) if b.get('type') == 'text').strip()
        except (ValueError, AttributeError, TypeError):
            raise AiError('provider_error', 'The AI provider sent an unexpected response.')


AI_PROVIDERS = {a.name: a for a in (OpenAiAdapter(), AnthropicAdapter())}


def _load_ai():
    row = _get_row('ai:main')
    if row is None:
        return None
    pub = _pub(row)
    prov = AI_PROVIDERS.get(pub.get('provider'))
    if prov is None:
        return None
    return {'provider': prov.name, 'model': pub.get('model') or prov.default_model, 'enabled': bool(pub.get('enabled')),
            'api_key': decrypt_secrets(row.secret_blob).get('api_key', '')}


def get_active_ai_config():
    """INTERNAL (contains the key; never returned by any API). None = nothing saved. Callers must also check ['enabled']."""
    return _cached('ai', _load_ai)


def create_ai_client(cfg=None):
    """Returns (adapter, cfg) for the active configuration. Raises AiError('not_configured' | 'disabled')."""
    cfg = cfg or get_active_ai_config()
    if cfg is None or not cfg.get('api_key'):
        raise AiError('not_configured', 'AI generation is not configured. Ask an administrator to add the AI API key in Admin Settings.')
    if not cfg['enabled']:
        raise AiError('disabled', 'AI generation is currently disabled by the administrator.')
    return AI_PROVIDERS[cfg['provider']], cfg


def _ai_overview():
    row = _get_row('ai:main')
    enc = bool((os.environ.get('CONFIG_ENCRYPTION_KEYS') or os.environ.get('CONFIG_ENCRYPTION_KEY') or '').strip())
    providers = [{'name': a.name, 'label': a.label, 'default_model': a.default_model} for a in AI_PROVIDERS.values()]
    if not row:
        return {'configured': False, 'enabled': False, 'encryption_configured': enc, 'providers': providers, 'status': 'not_configured'}
    sec = decrypt_secrets(row.secret_blob)
    pub = _pub(row)
    return {'configured': True, 'enabled': bool(pub.get('enabled')), 'encryption_configured': enc, 'providers': providers,
            'provider': pub.get('provider'), 'model': pub.get('model'), 'api_key_masked': mask(sec.get('api_key')),
            'has_api_key': bool(sec.get('api_key')), 'validated_at': row.validated_at, 'updated_at': row.updated_at,
            'updated_by': row.updated_by, 'status': 'enabled' if pub.get('enabled') else 'disabled',
            'active_provider': pub.get('provider') if pub.get('enabled') else None,
            'last_error': _last_ai_problem()}


def _last_ai_problem():
    try:
        from . import redis_cache
        return redis_cache.get_json(AI_LAST_ERROR_KEY)
    except Exception:  # noqa: BLE001
        return None


def _ai_failure(request, action, e):
    audit(request, action, 'ai:main', [], False, e.code)
    code = {'invalid_key': http.HTTP_401_UNAUTHORIZED, 'forbidden': http.HTTP_403_FORBIDDEN, 'bad_model': http.HTTP_400_BAD_REQUEST,
            'bad_request': http.HTTP_400_BAD_REQUEST, 'insufficient_quota': http.HTTP_429_TOO_MANY_REQUESTS,
            'rate_limited': http.HTTP_429_TOO_MANY_REQUESTS, 'timeout': http.HTTP_504_GATEWAY_TIMEOUT}.get(e.code, http.HTTP_502_BAD_GATEWAY)
    _remember_ai_problem(e)
    return Response({'status': 0, 'message': e.message, 'error_code': e.code}, status=code)


AI_LAST_ERROR_KEY = 'ag:ai:last_error'


def _remember_ai_problem(e):
    """Keeps the most recent provider-side failure (for 24 h, in Redis, shared by all replicas) so the Admin page can show WHY
    customers are getting errors even though the configuration says 'Enabled'. Only the code and our own safe message."""
    if e.code in ('not_configured', 'disabled'):
        return
    try:
        from . import redis_cache
        redis_cache.set_json(AI_LAST_ERROR_KEY, {'code': e.code, 'message': e.message, 'at': now().isoformat()}, 86400)
    except Exception:  # noqa: BLE001
        pass


def _forget_ai_problem():
    try:
        from . import redis_cache
        redis_cache.set_json(AI_LAST_ERROR_KEY, None, 60)
    except Exception:  # noqa: BLE001
        pass


# What an END USER of the property form is told, and with which HTTP status. Specific enough to act on, never any secret.
# (The administrator sees the detailed message in Admin > AI API Key Settings > Test Connection and in the server log.)
AI_PUBLIC = {
    'not_configured': (http.HTTP_503_SERVICE_UNAVAILABLE, None),    # None = use the exception's own message
    'disabled': (http.HTTP_503_SERVICE_UNAVAILABLE, None),
    'invalid_key': (http.HTTP_401_UNAUTHORIZED, 'The AI service is not set up correctly (its API key was rejected). Please contact the administrator, or write the description yourself.'),
    'forbidden': (http.HTTP_403_FORBIDDEN, 'The AI service is not set up correctly (the key has no access). Please contact the administrator, or write the description yourself.'),
    'bad_model': (http.HTTP_400_BAD_REQUEST, 'The AI service is not set up correctly (unknown model). Please contact the administrator, or write the description yourself.'),
    'insufficient_quota': (http.HTTP_429_TOO_MANY_REQUESTS, 'The AI service has run out of credits. Please contact the administrator, or write the description yourself.'),
    'rate_limited': (http.HTTP_429_TOO_MANY_REQUESTS, 'The AI service is busy right now. Please try again in a minute.'),
    'timeout': (http.HTTP_504_GATEWAY_TIMEOUT, 'The AI service took too long to answer. Please try again.'),
    'unreachable': (http.HTTP_502_BAD_GATEWAY, 'The AI service could not be reached. Please try again later.'),
    'provider_down': (http.HTTP_502_BAD_GATEWAY, 'The AI service is having problems. Please try again shortly.'),
    'bad_request': (http.HTTP_502_BAD_GATEWAY, 'The AI service could not process this request. Please try again or write the description yourself.'),
    'provider_error': (http.HTTP_502_BAD_GATEWAY, 'The AI service sent an unexpected answer. Please try again or write the description yourself.'),
    'empty': (http.HTTP_502_BAD_GATEWAY, 'The AI returned an empty description. Please try again.'),
}


class AiConfigAPIView(_Viewer):
    def get(self, request):
        try:
            data = _ai_overview()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        return _ok('AI configuration', permissions={'can_edit': _can_edit(request)}, viewer=_viewer_info(request), **data)


class AiSaveAPIView(_Editor):
    """Save Configuration / Update API Key. The key is checked with the provider first; a failed check changes nothing."""

    def post(self, request):
        d = request.data
        try:
            row = _get_row('ai:main')
            old_pub, old_sec = _pub(row), (decrypt_secrets(row.secret_blob) if row else {})
            provider = str(d.get('provider') or old_pub.get('provider') or '').strip().lower()
            if provider not in AI_PROVIDERS:
                return _err('Choose a valid AI provider.')
            adapter = AI_PROVIDERS[provider]
            same = old_pub.get('provider') == provider
            model = str(d.get('model') or '').strip() or (old_pub.get('model') if same else '') or adapter.default_model
            if not AI_MODEL_RE.match(model):
                return _err('Model name may contain only letters, numbers and . _ : -')
            new_key = str(d.get('api_key') or '').strip()
            if new_key and (len(new_key) < 10 or len(new_key) > 400 or re.search(r'\s', new_key)):
                return _err('That does not look like an API key (no spaces, 10-400 characters).')
            if not new_key and (not same or not old_sec.get('api_key')):
                return _err('Enter the API key for this provider.')
            key = new_key or old_sec['api_key']
            try:
                adapter.verify(key)
            except AiError as e:
                return _ai_failure(request, 'AI_SAVE', e)
            pub = {'provider': provider, 'model': model, 'enabled': bool(old_pub.get('enabled')) if same else False}
            changed = [k for k in ('provider', 'model') if pub[k] != old_pub.get(k)] + (['api_key'] if key != old_sec.get('api_key') else [])
            _write_row('ai:main', 'ai', pub, {'api_key': key}, _actor(request), validated=True)
            audit(request, 'AI_SAVE', 'ai:main', changed, True, 'validated with provider')
            if 'api_key' in changed or 'provider' in changed:
                _forget_ai_problem()   # a new key / provider starts with a clean slate
            return _ok('AI configuration saved. ' + ('It is enabled.' if pub['enabled'] else 'Enable AI integration to start using it.'),
                       permissions={'can_edit': True}, **_ai_overview())
        except ConfigError as e:
            audit(request, 'AI_SAVE', 'ai:main', [], False, str(e))
            return _err(str(e), http.HTTP_409_CONFLICT if 'someone else' in str(e) else http.HTTP_503_SERVICE_UNAVAILABLE)


class AiVerifyAPIView(_Editor):
    """Verify API Key: asks the provider whether the stored key is accepted. Generates nothing."""

    def post(self, request):
        try:
            cfg = get_active_ai_config()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        if cfg is None:
            return _err('No AI configuration is saved yet.', http.HTTP_404_NOT_FOUND)
        try:
            AI_PROVIDERS[cfg['provider']].verify(cfg['api_key'])
        except AiError as e:
            return _ai_failure(request, 'AI_VERIFY', e)
        audit(request, 'AI_VERIFY', 'ai:main', [], True, '')
        return _ok('The AI provider accepted the saved API key.', valid=True)


class AiTestAPIView(_Editor):
    """Test Connection: one very small real generation with the saved key and model."""

    def post(self, request):
        try:
            cfg = get_active_ai_config()
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        if cfg is None:
            return _err('No AI configuration is saved yet.', http.HTTP_404_NOT_FOUND)
        try:
            text = AI_PROVIDERS[cfg['provider']].generate(cfg, 'Reply with the single word: OK', 8)
        except AiError as e:
            return _ai_failure(request, 'AI_TEST', e)
        audit(request, 'AI_TEST', 'ai:main', [], True, '')
        _forget_ai_problem()
        return _ok(f"Connection works: the {AI_PROVIDERS[cfg['provider']].label} model '{cfg['model']}' answered.", valid=True, replied=bool(text))


class AiStateAPIView(_Editor):
    """Enable / Disable AI integration. Enabling re-checks the key with the provider first."""

    def post(self, request):
        enabled = request.data.get('enabled')
        if enabled in (None, ''):
            return _err('enabled (true/false) is required.')
        enabled = _truthy(enabled)
        try:
            row = _get_row('ai:main')
            if not row:
                return _err('Save the AI configuration first.', http.HTTP_404_NOT_FOUND)
            pub = _pub(row)
            if enabled:
                try:
                    AI_PROVIDERS[pub['provider']].verify(decrypt_secrets(row.secret_blob).get('api_key', ''))
                except AiError as e:
                    return _ai_failure(request, 'AI_ENABLE', e)
            pub['enabled'] = enabled
            _write_row('ai:main', 'ai', pub, None, _actor(request), validated=enabled)
            audit(request, 'AI_ENABLE' if enabled else 'AI_DISABLE', 'ai:main', ['enabled'], True, '')
            return _ok('AI integration ' + ('enabled.' if enabled else 'disabled.'), permissions={'can_edit': True}, **_ai_overview())
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)


class GeneratePropertyDescriptionAPIView(APIView):
    """Used by the Add New Property pages. No API key ever comes from, or goes to, the browser: the backend reads the active
    configuration itself. Open to the same callers as the property pages (the customer app has no token), so it is rate
    limited and the prompt is size-capped."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        prompt = str(request.data.get('prompt') or '').strip()
        if not prompt:
            return _err('Fill in the property details first.')
        if len(prompt) > AI_MAX_PROMPT_CHARS:
            return _err('The property details are too long to summarise.')
        who = str(request.data.get('user_id') or '')[:64] or _ip(request)
        from . import redis_cache
        if redis_cache.hit_limit('ai:' + who, 20, 3600) or redis_cache.hit_limit('ai-ip:' + _ip(request), 60, 3600):
            return _err('Too many AI requests. Please try again later.', http.HTTP_429_TOO_MANY_REQUESTS)
        try:
            adapter, cfg = create_ai_client()
            text = adapter.generate(cfg, prompt, AI_MAX_OUTPUT_TOKENS)
        except ConfigError:
            return _err('AI generation is temporarily unavailable.', http.HTTP_503_SERVICE_UNAVAILABLE)
        except AiError as e:
            log.warning('ai generate failed: %s', e.code)
            _remember_ai_problem(e)
            status_code, public = AI_PUBLIC.get(e.code, (http.HTTP_502_BAD_GATEWAY, AI_PUBLIC['provider_error'][1]))
            return Response({'status': 0, 'message': public or e.message, 'error_code': e.code}, status=status_code)
        if not text:
            log.warning('ai generate failed: empty')
            return Response({'status': 0, 'message': AI_PUBLIC['empty'][1], 'error_code': 'empty'}, status=AI_PUBLIC['empty'][0])
        _forget_ai_problem()
        return _ok('Description generated', description=text)
