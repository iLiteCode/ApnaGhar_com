"""
Mobile OTP lifecycle used by the customer endpoints and the Admin test buttons: number rules, limits, one-time codes,
verification and delivery logs. State is in MongoDB with atomic updates, so every service instance shares it.

Collections: sms_otp_challenges (one per number; codes stored only as a keyed hash), sms_otp_ip (hourly send counter),
sms_otp_logs (delivery / verification history, numbers masked), sms_otp_status (last connection test).
"""
import hashlib
import hmac
import logging
import os
import re
import secrets
from datetime import datetime, timedelta

import pytz
from django.conf import settings
from django.db import connection
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from . import config_manager as cm
from .sms_providers import OTP_PROVIDERS, is_development

log = logging.getLogger('apiconfig')
IST = pytz.timezone('Asia/Kolkata')
LEGACY_TEMPLATE_ID = '68ff6597a1dae35df83906a3'        # the MSG91 template the server used before the Admin settings existed
PROOF_SECONDS = 600                                     # after a verification, how long "set password" may rely on it
# a code works only for the purpose it was requested for ("set password" for mobile-only accounts asks for a login code)
CHALLENGE_FOR = {'register': 'register', 'login': 'login', 'password_set': 'login', 'admin_test': 'admin_test'}
UNAVAILABLE = 'Mobile OTP is currently unavailable.'
_indexed = {'done': False}


def _db():
    connection.ensure_connection()
    db = connection.connection
    if not _indexed['done']:
        try:
            db.sms_otp_logs.create_index([('at', -1)], name='ix_smslog_at')
            db.sms_otp_logs.create_index([('event', 1), ('status', 1)], name='ix_smslog_event_status')
            db.sms_otp_ip.create_index('expires_at', expireAfterSeconds=0, name='ttl_smsip')
            _indexed['done'] = True
        except Exception as e:     # noqa: BLE001 - indexes are an optimisation
            log.warning('sms otp index setup failed: %s', type(e).__name__)
    return db


def _now():
    return datetime.utcnow()


def config():
    """The active settings. With nothing saved in the Admin panel: MSG91 with the server's environment key, same limits."""
    cfg = cm.get_otp_config()
    if cfg is not None:
        return cfg
    return {**cm.OTP_DEFAULTS, 'api_key': os.getenv('MSG91_AUTH_KEY', ''), 'template_id': LEGACY_TEMPLATE_ID, 'legacy': True}


def normalise(country_code, mobile):
    """-> ('+91', '9876543210'). E.164 is the two joined."""
    cc = re.sub(r'\D', '', str(country_code or '')) or '91'
    return '+' + cc, re.sub(r'\D', '', str(mobile or ''))


def mask_number(country_code, mobile):
    return f'{country_code}••••••{mobile[-4:]}'


def allowlist_only(cfg):
    return cfg['provider'] in ('mock', '2factor') or (cfg['provider'] == 'twilio' and (cfg['environment'] == 'sandbox' or cfg.get('account_type') == 'Trial'))


def service_problem(cfg):
    if not cfg['enabled']:
        return 'OTP service is currently disabled.'
    if cfg['provider'] not in OTP_PROVIDERS or not OTP_PROVIDERS[cfg['provider']].available():
        return UNAVAILABLE
    return None


def precheck(country_code, mobile, admin_test=False):
    """Checks that need no state, so a signup can be refused before an account row is created. -> (message, http) or None."""
    try:
        cfg = config()
    except cm.ConfigError:
        return UNAVAILABLE, 403
    problem = None if admin_test else service_problem(cfg)
    if problem:
        return problem, 403          # not 502/503: the gateway would replay the request on another instance
    if cfg['provider'] in OTP_PROVIDERS and not OTP_PROVIDERS[cfg['provider']].available():
        return UNAVAILABLE, 403          # also applies to the Admin test buttons
    cc, number = normalise(country_code, mobile)
    if cc == '+91' and not re.fullmatch(r'[6-9]\d{9}', number):
        return 'Enter a valid 10-digit Indian mobile number.', 400
    if cc != '+91' and not 6 <= len(number) <= 14:
        return 'Enter a valid mobile number.', 400
    if cfg['provider'] in ('twilio', '2factor', 'mock') and cc != cfg['country_code']:
        return f"SMS OTP is available only for {cfg['country_code']} numbers.", 400
    if allowlist_only(cfg) and cc + number not in cfg['test_numbers']:
        return 'This mobile number is not authorised for SMS testing. Please use e-mail login.', 403
    return None


def _write_log(event, status, cfg, country_code, mobile, purpose, error='', reference='', actor='', code=''):
    try:
        row = {'at': _now(), 'event': event, 'status': status, 'provider': cfg['provider'], 'to': mask_number(country_code, mobile),
               'purpose': purpose, 'error': str(error)[:200], 'reference': str(reference)[:64], 'actor': actor}
        if code and cfg['provider'] == 'mock' and is_development():
            row['mock_code'] = code
        _db().sms_otp_logs.insert_one(row)
    except Exception as e:     # noqa: BLE001 - logging must not change the outcome
        log.error('otp log write failed: %s', type(e).__name__)


def _key(country_code, mobile, purpose):
    return ('admin:' if purpose == 'admin_test' else '') + country_code + mobile


def _hash(key, code):
    """Keyed with a secret every service shares, so a database copy alone does not reveal a short code."""
    secret = (os.environ.get('CONFIG_ENCRYPTION_KEYS') or os.environ.get('CONFIG_ENCRYPTION_KEY') or settings.SECRET_KEY).split(',')[0]
    return hmac.new(secret.encode(), f'{key}:{code}'.encode(), hashlib.sha256).hexdigest()


def _ip_limited(ip):
    if not ip:
        return False
    limit = int(os.environ.get('OTP_IP_HOURLY_LIMIT') or 30)
    now = _now()
    row = _db().sms_otp_ip.find_one_and_update(
        {'_id': f"{ip}|{now.strftime('%Y%m%d%H')}"}, {'$inc': {'n': 1}, '$setOnInsert': {'expires_at': now + timedelta(hours=2)}},
        upsert=True, return_document=ReturnDocument.AFTER)
    return row['n'] > limit


def _reserve(key, cfg):
    """Take one send slot atomically (cooldown + daily limit). -> None, or the refusal message."""
    c, now = _db().sms_otp_challenges, _now()
    day = datetime.now(IST).strftime('%Y-%m-%d')
    doc = c.find_one({'_id': key})
    if doc is None:
        try:
            c.insert_one({'_id': key, 'last_sent_at': now, 'day': day, 'day_count': 1, 'active': False})
            return None
        except DuplicateKeyError:
            doc = c.find_one({'_id': key})
    cooldown = cfg['resend_cooldown_seconds']
    wait = cooldown - (now - doc['last_sent_at']).total_seconds() if doc.get('last_sent_at') else 0
    if wait > 0:
        return f'Please wait {int(wait) + 1} seconds before requesting another OTP.'
    same_day = doc.get('day') == day
    if same_day and doc.get('day_count', 0) >= cfg['daily_limit']:
        return 'Daily OTP limit reached for this number. Please try again tomorrow.'
    taken = c.update_one({'_id': key, 'last_sent_at': doc.get('last_sent_at')},
                         {'$set': {'last_sent_at': now, 'day': day, 'day_count': doc.get('day_count', 0) + 1 if same_day else 1}})
    return None if taken.modified_count else 'An OTP was just requested. Please wait a moment.'


def send(country_code, mobile, purpose, ip='', actor=''):
    """-> {'ok', 'message', 'detail', 'http', 'otp_length', 'resend_after'}."""
    admin_test = purpose == 'admin_test'

    def refuse(message, http, detail=''):
        return {'ok': False, 'message': message, 'detail': detail or message, 'http': http}

    blocked = precheck(country_code, mobile, admin_test)
    if blocked:
        return refuse(*blocked)
    cfg = config()
    cc, number = normalise(country_code, mobile)
    adapter = OTP_PROVIDERS[cfg['provider']]
    key = _key(cc, number, purpose)
    if not admin_test and _ip_limited(ip):
        _write_log('send', 'blocked', cfg, cc, number, purpose, 'ip_hourly_limit')
        return refuse('Too many OTP requests from your network. Please try again later.', 429)
    refusal = _reserve(key, cfg)
    if refusal:
        return refuse(refusal, 429)
    length = int(cfg['otp_length'])
    code = None if adapter.generates_code else ''.join(secrets.choice('0123456789') for _ in range(length))
    result = adapter.send_otp(cfg, cc, number, code)
    if not result.ok:
        _db().sms_otp_challenges.update_one({'_id': key, 'day_count': {'$gt': 0}}, {'$inc': {'day_count': -1}})
        _write_log('send', 'failed', cfg, cc, number, purpose, result.error, actor=actor)
        return refuse(result.message, 424, result.detail)
    now = _now()
    _db().sms_otp_challenges.update_one({'_id': key}, {
        '$set': {'provider': cfg['provider'], 'purpose': purpose, 'session_id': result.reference, 'code_hash': _hash(key, code) if code else '', 'issued_at': now,
                 'expires_at': now + timedelta(seconds=cfg['expiry_seconds']), 'attempts': 0, 'active': True},
        '$unset': {'proof_hash': '', 'proof_expires_at': ''}})
    reference = result.reference[:8] + '…' if cfg['provider'] == '2factor' else result.reference
    _write_log('send', 'sent', cfg, cc, number, purpose, reference=reference, actor=actor, code=code or '')
    return {'ok': True, 'message': 'OTP sent successfully', 'detail': '', 'http': 200, 'otp_length': length,
            'resend_after': int(cfg['resend_cooldown_seconds'])}


def _test_bypass(cfg, entered):
    """Automated tests of OTHER features only: needs APP_ENV=development, OTP_TEST_BYPASS=true and no saved OTP settings."""
    return (bool(cfg.get('legacy')) and is_development() and os.environ.get('OTP_TEST_BYPASS', '').strip().lower() == 'true'
            and entered == '0001')


def verify(country_code, mobile, entered, purpose):
    """-> (ok, message or None). A code works once. purpose 'password_set' may also rely on the verification just made."""
    try:
        cfg = config()
    except cm.ConfigError:
        return False, UNAVAILABLE
    problem = None if purpose == 'admin_test' else service_problem(cfg)
    if problem:
        return False, problem
    cc, number = normalise(country_code, mobile)
    entered = str(entered or '').strip()
    if _test_bypass(cfg, entered):
        return True, None
    if not re.fullmatch(r'\d{4,10}', entered):
        return False, None
    key = _key(cc, number, purpose)
    c, now = _db().sms_otp_challenges, _now()
    doc = c.find_one({'_id': key})
    if purpose == 'password_set' and doc and doc.get('proof_hash') and doc.get('proof_expires_at', now) > now \
            and hmac.compare_digest(doc['proof_hash'], _hash(key, entered)):
        return True, None

    def failed(status, message):
        _write_log('verify', status, cfg, cc, number, purpose)
        return False, message

    again = 'This OTP has expired or was already used. Please request a new one.'
    locked = 'Too many incorrect attempts. Please request a new OTP.'
    if not doc or not doc.get('active') or doc.get('provider') != cfg['provider'] or doc.get('purpose') != CHALLENGE_FOR.get(purpose):
        return failed('expired', again)
    if doc['expires_at'] <= now:
        return failed('expired', 'This OTP has expired. Please request a new one.')
    # count the attempt BEFORE checking, so parallel guesses cannot exceed the limit
    claimed = c.find_one_and_update({'_id': key, 'active': True, 'issued_at': doc['issued_at'], 'attempts': {'$lt': cfg['max_attempts']}},
                                    {'$inc': {'attempts': 1}}, return_document=ReturnDocument.AFTER)
    if claimed is None:
        return failed('locked', locked)
    adapter = OTP_PROVIDERS[cfg['provider']]
    if adapter.generates_code:
        result = adapter.check_otp(cfg, cc, number, entered, doc.get('session_id', ''))
        if result.outcome == 'error':
            c.update_one({'_id': key, 'issued_at': doc['issued_at']}, {'$inc': {'attempts': -1}})
            _write_log('verify', 'error', cfg, cc, number, purpose, result.error)
            return False, 'The OTP could not be checked right now. Please try again.'
        if result.outcome == 'gone':
            c.update_one({'_id': key}, {'$set': {'active': False}})
            return failed('expired', again)
        if result.outcome == 'locked':
            c.update_one({'_id': key}, {'$set': {'active': False}})
            return failed('locked', locked)
        correct = result.outcome == 'approved'
    else:
        correct = hmac.compare_digest(doc.get('code_hash') or '', _hash(key, entered))
    if not correct:
        if claimed['attempts'] >= cfg['max_attempts']:
            return failed('locked', locked)
        return failed('rejected', None)
    used = c.update_one({'_id': key, 'active': True, 'issued_at': doc['issued_at']},
                        {'$set': {'active': False, 'used_at': now, 'code_hash': '', 'session_id': '', 'proof_hash': _hash(key, entered),
                                  'proof_expires_at': now + timedelta(seconds=PROOF_SECONDS)}})
    if not used.modified_count:
        return failed('expired', again)
    _write_log('verify', 'verified', cfg, cc, number, purpose)
    return True, None


def consume_proof(country_code, mobile):
    cc, number = normalise(country_code, mobile)
    _db().sms_otp_challenges.update_one({'_id': cc + number}, {'$unset': {'proof_hash': '', 'proof_expires_at': ''}})


# ------------------------------------------------------------------------------------------------ Admin dashboard data
def record_balance(value):
    _db().sms_otp_status.update_one({'_id': 'balance'}, {'$set': {'value': value, 'at': _now()}}, upsert=True)


def last_balance():
    row = _db().sms_otp_status.find_one({'_id': 'balance'})
    return None if row is None else {'value': row['value'], 'at': row['at'].isoformat() + 'Z'}


def record_connection(ok, message, provider):
    _db().sms_otp_status.update_one({'_id': 'connection'}, {'$set': {'ok': bool(ok), 'message': message, 'provider': provider, 'at': _now()}},
                                    upsert=True)


def last_connection(provider):
    row = _db().sms_otp_status.find_one({'_id': 'connection', 'provider': provider})
    return None if row is None else {'ok': row['ok'], 'message': row['message'], 'at': row['at'].isoformat() + 'Z'}


def stats():
    """Counted from the log. 'SMS sent' means accepted by a real provider; Mock messages are counted separately."""
    c = _db().sms_otp_logs
    midnight = datetime.now(IST).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(pytz.utc).replace(tzinfo=None)

    def count(extra):
        return {'total': c.count_documents(extra), 'today': c.count_documents({**extra, 'at': {'$gte': midnight}})}

    return {'sms_sent': count({'event': 'send', 'status': 'sent', 'provider': {'$ne': 'mock'}}),
            'send_failed': count({'event': 'send', 'status': {'$in': ['failed', 'blocked']}}),
            'mock_sent': count({'event': 'send', 'status': 'sent', 'provider': 'mock'}),
            'verified': count({'event': 'verify', 'status': 'verified'}),
            'verify_failed': count({'event': 'verify', 'status': {'$ne': 'verified'}})}


def logs(page=1, size=15, include_mock_codes=False):
    c = _db().sms_otp_logs
    rows = []
    for r in c.find({}).sort('at', -1).skip((page - 1) * size).limit(size):
        row = {k: r.get(k, '') for k in ('event', 'status', 'provider', 'to', 'purpose', 'error', 'reference', 'actor')}
        row['at'] = r['at'].isoformat() + 'Z'
        if include_mock_codes and r.get('mock_code') and is_development():
            row['mock_code'] = r['mock_code']
        rows.append(row)
    return rows, c.count_documents({})
