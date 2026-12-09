"""Google Places (New) configuration for Nearby Connectivity, and its Super Admin screen.

The key is stored with the other third-party credentials (ApiConfiguration, Fernet-encrypted, never returned to a browser).
GOOGLE_PLACES_API_KEY in the environment is used when no key has been saved in the Admin panel. Access to admin_config/*
is limited to the Super Admin by the RBAC table (rbac.py)."""
import logging
import os
import re
import threading
import time

import requests
from django.utils.timezone import now

from . import config_manager as cm
from . import rbac

log = logging.getLogger('nearby')

ROW = 'places:main'
SEARCH_NEARBY_URL = os.environ.get('GOOGLE_PLACES_BASE_URL', '').strip() or 'https://places.googleapis.com/v1'
DEFAULTS = {'enabled': True, 'timeout_seconds': 6, 'max_results': 20}
KEY_RE = re.compile(r'^AIza[0-9A-Za-z_\-]{35}$')

# What went wrong, in words an administrator can act on. `permanent` problems are not retried.
PROBLEMS = {
    'invalid_key': (True, 'Google rejected the API key as invalid.'),
    'api_not_enabled': (True, 'Places API (New) is not enabled for this Google Cloud project.'),
    'billing': (True, 'Billing is not enabled or has a problem on the Google Cloud project.'),
    'key_restricted': (True, "The key's restrictions do not allow this server to call Places API (New)."),
    'bad_request': (True, 'Google rejected the search request (for example an unsupported place type).'),
    'quota': (False, 'The Google Places quota or rate limit has been reached.'),
    'timeout': (False, 'Google Places did not answer in time.'),
    'network': (False, 'Google Places could not be reached.'),
    'provider_error': (False, 'Google Places returned a server error.'),
}


def classify(status_code, body):
    """Google error response -> one of PROBLEMS. `body` is the decoded JSON (or anything)."""
    error = body.get('error') if isinstance(body, dict) else None
    error = error if isinstance(error, dict) else {}
    reasons = ' '.join(str(d.get('reason', '')) for d in error.get('details') or [] if isinstance(d, dict))
    text = f"{reasons} {error.get('status', '')} {error.get('message', '')}".lower()
    if status_code == 429 or 'resource_exhausted' in text or 'rate_limit' in text:
        return 'quota'
    if status_code >= 500:
        return 'provider_error'
    if 'api_key_invalid' in text or 'api key not valid' in text or 'api key expired' in text:
        return 'invalid_key'
    if 'billing' in text:
        return 'billing'
    if 'service_disabled' in text or 'has not been used' in text or 'is disabled' in text:
        return 'api_not_enabled'
    if status_code in (401, 403):
        return 'key_restricted'
    return 'bad_request'


_cache = {'at': 0.0, 'value': None}
_lock = threading.Lock()


def get_config():
    """-> {key, enabled, timeout_seconds, max_results, source: admin|environment|none, version}. Re-read every 20 s."""
    with _lock:
        if _cache['value'] is not None and time.monotonic() - _cache['at'] < 20:
            return _cache['value']
    value = {'key': '', 'source': 'none', 'version': 'env', **DEFAULTS}
    try:
        row = cm._get_row(ROW)
        if row:
            value.update({k: v for k, v in cm._pub(row).items() if k in DEFAULTS})
            value['version'] = str(row.version)
            secret = cm.decrypt_secrets(row.secret_blob).get('api_key', '') if row.secret_blob else ''
            if secret:
                value.update(key=secret, source='admin')
    except Exception as e:     # noqa: BLE001 - nearby places must keep working without the saved configuration
        log.warning('places configuration unreadable: %s', type(e).__name__)
    if not value['key']:
        env = os.environ.get('GOOGLE_PLACES_API_KEY', '').strip()
        if env:
            value.update(key=env, source='environment')
    with _lock:
        _cache.update(at=time.monotonic(), value=value)
    return value


def forget():
    with _lock:
        _cache.update(at=0.0, value=None)


# ------------------------------------------------------------------------------------------------ provider health
_noted = {}


def note(provider, problem=None):
    """Remember the last success / failure per provider (for the Admin screen). Written at most once a minute per outcome."""
    mark = (provider, problem or 'ok')
    if time.monotonic() - _noted.get(mark, -1e9) < 60:
        return
    _noted[mark] = time.monotonic()
    fields = {'last_error_at': now(), 'last_error': problem} if problem else {'last_ok_at': now()}
    try:
        rbac.db().nearby_provider_status.update_one({'_id': provider}, {'$set': fields}, upsert=True)
    except Exception as e:     # noqa: BLE001
        log.warning('provider status not stored: %s', type(e).__name__)


def status():
    try:
        rows = {r.pop('_id'): r for r in rbac.db().nearby_provider_status.find()}
    except Exception:     # noqa: BLE001
        return {}
    for name, r in rows.items():
        for k in ('last_ok_at', 'last_error_at'):
            if r.get(k):
                r[k] = r[k].isoformat() + 'Z'
        if r.get('last_error'):
            r['last_error_message'] = ('The public OpenStreetMap servers did not answer.' if name == 'osm'
                                       else PROBLEMS.get(r['last_error'], (False, r['last_error']))[1])
    return rows


# ------------------------------------------------------------------------------------------------ Super Admin API
def probe(key, timeout_seconds):
    """One very small real search with this key. -> None when it works, else a PROBLEMS code."""
    try:
        r = requests.post(f'{SEARCH_NEARBY_URL}/places:searchNearby', timeout=(3, timeout_seconds),
                          headers={'X-Goog-Api-Key': key, 'X-Goog-FieldMask': 'places.id'},
                          json={'includedTypes': ['hospital'], 'maxResultCount': 1,
                                'locationRestriction': {'circle': {'center': {'latitude': 28.6139, 'longitude': 77.2090}, 'radius': 2000.0}}})
    except requests.Timeout:
        return 'timeout'
    except requests.RequestException:
        return 'network'
    if r.status_code == 200:
        return None
    try:
        body = r.json()
    except ValueError:
        body = {}
    return classify(r.status_code, body)


def _overview():
    row = cm._get_row(ROW)
    cfg = get_config()
    saved = cfg['source'] == 'admin'
    return {'has_api_key': bool(cfg['key']), 'api_key_masked': cm.mask(cfg['key']) if cfg['key'] else '', 'key_source': cfg['source'],
            'enabled': bool(cfg['enabled']), 'timeout_seconds': cfg['timeout_seconds'], 'max_results': cfg['max_results'],
            'saved_in_admin': saved, 'updated_at': row.updated_at.isoformat() if row else None, 'updated_by': row.updated_by if row else '',
            'validated_at': row.validated_at.isoformat() if row and row.validated_at else None,
            'encryption_configured': bool(cm.encryption_key_present()), 'status': status()}


class PlacesConfigAPIView(cm._Viewer):
    def get(self, request):
        forget()
        return cm._ok('Google Places configuration', permissions={'can_edit': cm._can_edit(request)}, **_overview())


class PlacesSaveAPIView(cm._Editor):
    """Saves settings; a new key is tried with Google first and a failed check changes nothing."""

    def post(self, request):
        d = request.data
        try:
            row = cm._get_row(ROW)
            old = {**DEFAULTS, **cm._pub(row)}
            try:
                timeout = int(d.get('timeout_seconds', old['timeout_seconds']))
                limit = int(d.get('max_results', old['max_results']))
            except (TypeError, ValueError):
                return cm._err('Timeout and maximum results must be whole numbers.')
            if not 2 <= timeout <= 15:
                return cm._err('Request timeout must be between 2 and 15 seconds.')
            if not 5 <= limit <= 20:
                return cm._err('Maximum results must be between 5 and 20 (the limit of Google Places).')
            enabled = cm._truthy(d.get('enabled', old['enabled']))
            new_key = str(d.get('api_key') or '').strip()
            if new_key:
                if not KEY_RE.match(new_key):
                    return cm._err(f'That is not a complete Google API key: it must be 39 characters starting with "AIza" (this one has {len(new_key)}).')
                problem = probe(new_key, timeout)
                if problem:
                    cm.audit(request, 'PLACES_SAVE', ROW, ['api_key'], False, problem)
                    return cm._err(PROBLEMS[problem][1], code=problem)
            cm._write_row(ROW, 'places', {'enabled': enabled, 'timeout_seconds': timeout, 'max_results': limit},
                          {'api_key': new_key} if new_key else None, cm._actor(request), validated=bool(new_key))
            cm.audit(request, 'PLACES_SAVE', ROW, ['api_key'] if new_key else ['settings'], True, '')
        except cm.ConfigError as e:
            return cm._err(str(e), 503)
        forget()
        if new_key:
            note('google')
        return cm._ok('Google Places configuration saved.', permissions={'can_edit': True}, **_overview())


class PlacesTestAPIView(cm._Editor):
    def post(self, request):
        forget()
        cfg = get_config()
        if not cfg['key']:
            return cm._err('No Google Places API key is configured.', 404, code='not_configured')
        problem = probe(cfg['key'], cfg['timeout_seconds'])
        _noted.clear()
        note('google', problem)
        cm.audit(request, 'PLACES_TEST', ROW, [], not problem, problem or '')
        if problem:
            return cm._err(PROBLEMS[problem][1], code=problem)
        return cm._ok('Connection works: Google Places (New) accepted the key.', valid=True)
