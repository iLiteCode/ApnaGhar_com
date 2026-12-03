"""Download App page: availability, launch-notification sign-ups, "send me the link", and the Admin list of sign-ups.

Everything shown is derived from Admin > General Settings > Mobile Application. Nothing is sent unless a real provider is configured,
and success is reported only after that provider accepted the message.

Collections (NEW)
  app_launch_registrations   one row per phone number; sign-ups require explicit consent.
  app_link_requests          masked log of "send me the link" attempts.
  app_link_locks             one short-lived lock per recipient, so double clicks / parallel requests send only once."""
import hashlib
import logging
import re
from datetime import timedelta

import requests
from pymongo.errors import DuplicateKeyError
from rest_framework.response import Response

from . import config_manager as cm
from . import email_service as es
from . import notify_center, redis_cache, site_config
from .admin_common import EMAIL_RE, AdminView, PublicView, Refused, admin_name, audit, customer, db, ist_day, iso, media, now, ok, oid, paginate, text, truthy

log = logging.getLogger('apnaghar.app_download')

# supported phone countries: national number without trunk prefix. The browser receives the same table, so both sides agree.
COUNTRIES = (
    ('IN', '+91', 'India', r'[6-9]\d{9}', 10), ('US', '+1', 'United States / Canada', r'[2-9]\d{2}[2-9]\d{6}', 10),
    ('GB', '+44', 'United Kingdom', r'7\d{9}', 10), ('AE', '+971', 'United Arab Emirates', r'5\d{8}', 9),
    ('SA', '+966', 'Saudi Arabia', r'5\d{8}', 9), ('QA', '+974', 'Qatar', r'[3567]\d{7}', 8),
    ('SG', '+65', 'Singapore', r'[89]\d{7}', 8), ('AU', '+61', 'Australia', r'4\d{8}', 9),
)
PLATFORMS = ('android', 'ios', 'both')
SHOTS = ('home', 'search', 'details', 'saved', 'post', 'profile')
STATUSES = ('pending', 'sending', 'notified', 'failed')
LABEL = {'android': 'Android', 'ios': 'iOS', 'both': 'Android and iOS'}
_indexed = {'done': False}


def _db():
    d = db()
    if not _indexed['done']:
        try:
            d.app_launch_registrations.create_index([('country_code', 1), ('mobile', 1)], unique=True, name='uq_app_registration')
            d.app_launch_registrations.create_index([('created_at', -1)], name='ix_app_registration_created')
            d.app_link_requests.create_index([('recipient_hash', 1), ('created_at', -1)], name='ix_app_link_recipient')
            d.app_link_requests.create_index([('created_at', 1)], expireAfterSeconds=90 * 86400, name='ttl_app_link')
            _indexed['done'] = True
        except Exception as e:     # noqa: BLE001
            log.warning('index creation skipped: %s', type(e).__name__)
    return d


def _ip(request):
    # nginx sets X-Real-IP from the socket address; X-Forwarded-For can be client-supplied so it is not trusted
    return (request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR') or 'unknown')[:64]


def _limit(bucket, limit, window=3600):
    if redis_cache.hit_limit(bucket, limit, window):
        raise Refused('Too many requests. Please wait a while and try again.', 429, 'rate_limited')


def sms_ready(v):
    """-> (provider config, None) or (None, reason)"""
    try:
        otp = cm.get_otp_config()
    except cm.ConfigError:
        otp = None
    if not otp or not otp.get('enabled') or not otp.get('api_key'):
        return None, 'No SMS provider is configured.'
    if not v['app_sms_template_id']:
        return None, 'No SMS template is configured for the app link.'
    return otp, None


def _send_sms(v, country_code, mobile, link):
    otp, why = sms_ready(v)
    if otp is None:
        return False, why
    try:
        r = requests.post(otp.get('base_url') or cm.Msg91FlowAdapter.DEFAULT_URL, headers={'authkey': otp['api_key'], 'Content-Type': 'application/json'}, timeout=(3, 10),
                          json={'template_id': v['app_sms_template_id'], 'recipients': [{'mobiles': country_code.lstrip('+') + mobile, 'link': link}]})
        done = r.status_code == 200 and str(r.json().get('type', '')).lower() == 'success'
    except (requests.RequestException, ValueError, AttributeError) as e:
        log.warning('app link sms failed: %s', type(e).__name__)
        return False, 'The SMS provider could not be reached.'
    return done, '' if done else 'The SMS provider rejected the message.'


def _send_email(to, title, message, lines, user_id=''):
    done, error = es.send_template(to, 'broadcast_notification', {'user_name': 'there', 'title': title, 'message': message, 'action_line': lines},
                                   'en', email_type='app_download', user_id=user_id)
    if done:
        return True, ''
    return False, 'E-mail is not configured or is disabled.' if error in ('service_disabled', 'template_disabled') else 'The e-mail could not be sent.'


def _phone(d, errors):
    country = next((c for c in COUNTRIES if c[1] == str(d.get('country_code') or '').strip()), None)
    mobile = re.sub(r'[\s\-()]', '', str(d.get('mobile') or '').strip())
    if country is None:
        errors['country_code'] = 'Choose a supported country.'
    elif not re.fullmatch(country[3], mobile, re.ASCII):
        errors['mobile'] = 'Enter a valid 10-digit Indian mobile number.' if country[0] == 'IN' else f'Enter a valid {country[4]}-digit mobile number for {country[2]}.'
    return (country[1] if country else ''), mobile


def page_config():
    v = site_config.values()
    state = site_config.app_state(v)
    live = state['status'] == 'live'
    email = es.email_available()
    missing = [p for p in ('android', 'ios') if not state[p]]
    return {
        'status': state['status'],
        'platforms': {p: {'available': bool(state[p]), 'url': state[p]} for p in ('android', 'ios')},
        'version': v['app_version'] if live else '',
        'launch_date': v['app_launch_date'] if state['status'] == 'coming_soon' and v['app_launch_date'] >= ist_day(now()) else '',
        'hero_heading': v['app_hero_heading'], 'hero_description': v['app_hero_description'], 'message': v['app_launch_message'],
        'qr_enabled': live and bool(v['app_qr_enabled']),
        'send_link': {'enabled': live and bool(v['app_send_link_enabled']), 'sms': sms_ready(v)[0] is not None, 'email': email},
        'notify': {'enabled': state['status'] != 'unavailable' and bool(v['app_notify_enabled']) and bool(missing), 'platforms': missing, 'email_updates': email},
        'countries': [{'iso': a, 'dial': b, 'name': c, 'pattern': f'^{p}$', 'length': n} for a, b, c, p, n in COUNTRIES],
        'previews': {s: media(v[f'app_shot_{s}']) for s in SHOTS},
        'support': {'phone': v['contact'], 'email': v['emaild_id']},
    }


class ConfigView(PublicView):
    def get(self, request):
        return self._safe(request, {})

    def run(self, request, d):
        r = Response({'status': 1, 'data': page_config()})
        r['Cache-Control'] = 'no-store'
        return r


class NotifyView(PublicView):
    def run(self, request, d):
        cfg = page_config()
        if not cfg['notify']['enabled']:
            raise Refused('Launch notifications are not open at the moment.', 409, 'not_open')
        _limit('appnotify-ip:' + _ip(request), 15)
        errors = {}
        country_code, mobile = _phone(d, errors)
        email = text(d.get('email'), 254).lower()
        wants_email = truthy(d.get('email_updates'))
        if email and not EMAIL_RE.match(email):
            errors['email'] = 'Enter a valid e-mail address.'
        elif wants_email and not email:
            errors['email'] = 'Enter your e-mail address to receive updates by e-mail.'
        platform = str(d.get('platform') or 'both')
        if platform not in PLATFORMS or (platform != 'both' and platform not in cfg['notify']['platforms']):
            errors['platform'] = 'Choose a platform that is not yet available.'
        if not truthy(d.get('consent')):
            errors['consent'] = 'Please agree to be contacted about the app launch.'
        if errors:
            raise Refused(next(iter(errors.values())), errors=errors)
        user = customer(d.get('user_id'))
        # the website identifies customers by id only, so the account is linked only when the contact details are really its own
        if user is not None and not (re.sub(r'\D', '', str(user.mobile_number or ''))[-len(mobile):] == mobile or (email and (user.email or '').strip().lower() == email)):
            user = None
        try:
            _db().app_launch_registrations.insert_one({
                'country_code': country_code, 'mobile': mobile, 'email': email, 'email_updates': wants_email, 'platform': platform,
                'user_id': str(user._id) if user else '', 'consent': True, 'consent_at': now(), 'created_at': now(),
                'status': 'pending', 'notified_platforms': [], 'notified_at': None, 'last_error': ''})
        except DuplicateKeyError:
            raise Refused('This mobile number is already registered for launch updates.', 409, 'already_registered')
        return Response({'status': 1, 'msg': 'You are on the list. We will contact you when the app is available.'}, status=201)


def _claim(key, seconds):
    """Atomic per-recipient cooldown."""
    try:
        _db().app_link_locks.update_one({'_id': key, 'until': {'$lte': now()}}, {'$set': {'until': now() + timedelta(seconds=seconds)}}, upsert=True)
        return True
    except DuplicateKeyError:
        return False


class SendLinkView(PublicView):
    def run(self, request, d):
        cfg = page_config()
        if cfg['status'] != 'live':
            raise Refused('The app is not available for download right now.', 409, 'not_available')
        if not cfg['send_link']['enabled']:
            raise Refused('Sending the download link is switched off. Please use the store buttons.', 409, 'disabled')
        channel = str(d.get('channel') or 'sms')
        if channel not in ('sms', 'email'):
            raise Refused('Choose SMS or e-mail.')
        if not cfg['send_link'][channel]:
            raise Refused(f"Sending by {'SMS' if channel == 'sms' else 'e-mail'} is not available at the moment. Please use the store buttons.", 503, 'provider_unavailable')
        available = [p for p in ('android', 'ios') if cfg['platforms'][p]['available']]
        platform = str(d.get('platform') or (available[0] if len(available) == 1 else ''))
        errors = {}
        if platform not in available:
            errors['platform'] = 'Choose an available platform.'
        country_code = mobile = ''
        if channel == 'sms':
            country_code, mobile = _phone(d, errors)
            recipient, masked = country_code + mobile, '******' + mobile[-4:]
        else:
            recipient = text(d.get('email'), 254).lower()
            masked = es.mask_email(recipient)
            if not EMAIL_RE.match(recipient):
                errors['email'] = 'Enter a valid e-mail address.'
        if errors:
            raise Refused(next(iter(errors.values())), errors=errors)
        _limit('applink-ip:' + _ip(request), 10)
        key = hashlib.sha256(recipient.encode()).hexdigest()
        attempts = _db().app_link_requests
        if attempts.count_documents({'recipient_hash': key, 'status': 'sent', 'created_at': {'$gte': now() - timedelta(days=1)}}) >= 3:
            raise Refused('The link has already been sent here several times today. Please check your messages.', 429, 'daily_limit')
        if not _claim(key, 60):
            raise Refused('A link was just requested for this recipient. Please wait a minute before trying again.', 429, 'duplicate')
        url, done, why = cfg['platforms'][platform]['url'], False, 'The message could not be sent.'
        try:
            if channel == 'sms':
                done, why = _send_sms(site_config.values(), country_code, mobile, url)
            else:
                done, why = _send_email(recipient, 'Your ApnaGhar app download link', f'here is the {LABEL[platform]} download link you asked for.', url)
        finally:
            if not done:                                     # a failed attempt may be retried almost immediately
                _db().app_link_locks.update_one({'_id': key}, {'$set': {'until': now() + timedelta(seconds=5)}})
            attempts.insert_one({'recipient_hash': key, 'recipient_masked': masked, 'channel': channel, 'platform': platform,
                                 'status': 'sent' if done else 'failed', 'error': why, 'created_at': now()})
        if not done:
            raise Refused(why + ' Please try again.', 502, 'send_failed')
        return Response({'status': 1, 'msg': 'The download link has been sent by SMS.' if channel == 'sms' else 'The download link has been sent to your e-mail.'})


# ------------------------------------------------------------------------------------------------------------------ admin
def _row(r):
    return {'id': str(r['_id']), 'country_code': r['country_code'], 'mobile': r['mobile'], 'email': r.get('email') or '', 'email_updates': bool(r.get('email_updates')),
            'platform': r['platform'], 'user_id': r.get('user_id') or '', 'consent': bool(r.get('consent')), 'created_at': iso(r.get('created_at')),
            'status': r.get('status') or 'pending', 'notified_platforms': r.get('notified_platforms') or [], 'notified_at': iso(r.get('notified_at')),
            'last_error': r.get('last_error') or ''}


def _filtered(d):
    rows = list(_db().app_launch_registrations.find().sort('created_at', -1).limit(20000))
    q = text(d.get('search'), 80).lower()
    platform, status, kind = d.get('platform'), d.get('status'), d.get('account')
    start, end = text(d.get('date_from'), 10), text(d.get('date_to'), 10)
    out = []
    for r in rows:
        day = ist_day(r.get('created_at'))
        if q and q not in f"{r['country_code']}{r['mobile']} {r.get('email') or ''} {r.get('user_id') or ''}".lower():
            continue
        if (platform in PLATFORMS and r['platform'] != platform) or (status in STATUSES and r.get('status') != status):
            continue
        if (kind == 'customer' and not r.get('user_id')) or (kind == 'guest' and r.get('user_id')):
            continue
        if (start and day < start) or (end and day > end):
            continue
        out.append(r)
    return out


class _A(AdminView):
    manage = False

    def check(self, request):
        if self.manage and not notify_center.can_send(request.user, notify_center.get_settings()):
            raise Refused('Your admin account may view registrations but not export, notify or delete them.', 403, 'forbidden')


def _delivery():
    v = site_config.values()
    state = site_config.app_state(v)
    otp, why = sms_ready(v)
    return {'status': state['status'], 'email': es.email_available(), 'sms': otp is not None, 'sms_reason': why or '',
            'platforms': [p for p in ('android', 'ios') if state[p]]}


class ListView(_A):
    def run(self, request, d):
        items, meta = paginate([_row(r) for r in _filtered(d)], d)
        c = _db().app_launch_registrations
        return ok('OK', registrations=items, **meta, counts={'all': c.count_documents({}), **{s: c.count_documents({'status': s}) for s in ('pending', 'notified', 'failed')}},
                  delivery=_delivery(), can_manage=notify_center.can_send(request.user, notify_center.get_settings()))


class ExportView(_A):
    manage = True

    def run(self, request, d):
        rows = [_row(r) for r in _filtered(d)]
        audit(request, 'app_registrations_export', 'app_launch_registrations', [], f'{len(rows)} rows')
        return ok('OK', registrations=rows)


def _notify_one(v, state, r):
    """Tell one consenting registrant about the platforms that are now live. -> (platforms told, error); error None = nothing due."""
    wanted = ('android', 'ios') if r['platform'] == 'both' else (r['platform'],)
    due = [p for p in wanted if state[p] and p not in (r.get('notified_platforms') or [])]
    if not due:
        return [], None
    lines = '  '.join(f'{LABEL[p]}: {state[p]}' for p in due)
    sent, errors = False, []
    message = v['app_launch_message'] or 'the ApnaGhar app you asked about is now available.'
    if r.get('email') and r.get('email_updates'):
        done, why = _send_email(r['email'], 'The ApnaGhar app is available', message, lines, r.get('user_id') or '')
        sent, errors = sent or done, errors + ([] if done else [why])
    if sms_ready(v)[0] is not None:
        done, why = _send_sms(v, r['country_code'], r['mobile'], state[due[0]])
        sent, errors = sent or done, errors + ([] if done else [why])
    if r.get('user_id') and notify_center.direct(r['user_id'], 'The ApnaGhar app is available', message[:900], category='General Announcement', action_url='/download', action_text='Get the app'):
        sent = True
    if sent:
        return due, ''
    return [], '; '.join(errors) or 'No delivery channel is available for this registration.'


class ActionView(_A):
    manage = True

    def run(self, request, d):
        c, action = _db().app_launch_registrations, d.get('action')
        ids = [oid(i) for i in (d.get('ids') if isinstance(d.get('ids'), list) else []) if oid(i)][:200]
        if action == 'delete':
            if not ids:
                raise Refused('Select at least one registration.')
            n = c.delete_many({'_id': {'$in': ids}}).deleted_count
            audit(request, 'app_registrations_delete', 'app_launch_registrations', [], f'{n} deleted')
            return ok(f'{n} registration(s) deleted.')
        if action != 'notify':
            raise Refused('Unknown action.')
        v = site_config.values()
        state = site_config.app_state(v)
        if state['status'] != 'live':
            raise Refused('Launch notices can only be sent once the app is live (add a store link and mark the platform available).', 409, 'not_live')
        q = {'consent': True, 'status': {'$in': ['pending', 'failed']}}
        if ids:
            q['_id'] = {'$in': ids}
        sent = failed = skipped = 0
        for r in list(c.find(q).sort('created_at', 1)):
            if sent + failed >= 50:
                break
            if c.update_one({'_id': r['_id'], 'status': r['status']}, {'$set': {'status': 'sending'}}).modified_count != 1:
                continue
            try:
                told, error = _notify_one(v, state, r)
            except Exception as e:     # noqa: BLE001
                log.warning('launch notice failed: %s', type(e).__name__)
                told, error = [], 'Unexpected delivery error.'
            if error is None:                                  # nothing new for this platform yet
                c.update_one({'_id': r['_id']}, {'$set': {'status': r['status']}})
                skipped += 1
                continue
            done = sorted(set(r.get('notified_platforms') or []) | set(told))
            wanted = {'android', 'ios'} if r['platform'] == 'both' else {r['platform']}
            update = {'notified_platforms': done, 'last_error': error, 'status': 'failed' if error else ('notified' if wanted <= set(done) else 'pending')}
            if told:
                update['notified_at'] = now()
            c.update_one({'_id': r['_id']}, {'$set': update})
            sent, failed = sent + bool(told), failed + (not told)
        audit(request, 'app_launch_notice', 'app_launch_registrations', [], f'by {admin_name(request)}: sent {sent}, failed {failed}, skipped {skipped}')
        return ok(f'Launch notice: {sent} sent, {failed} failed, {skipped} waiting for their platform.', sent=sent, failed=failed, skipped=skipped)


PUBLIC_ROUTES = (('app_download', ConfigView), ('app_download/notify', NotifyView), ('app_download/send_link', SendLinkView))
ADMIN_ROUTES = (('list', ListView), ('export', ExportView), ('action', ActionView))
