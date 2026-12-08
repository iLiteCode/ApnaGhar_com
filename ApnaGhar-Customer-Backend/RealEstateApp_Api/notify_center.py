"""Notification Management: composing, targeting, scheduling, delivery, the customer inbox and templates.

Collections
  notifications            the existing collection. Older records only have title / message / send_to / timestamp: they are shown as
                           history ("delivery not tracked") and are never re-sent. New records add status, channels, audience, schedule ...
  notification_recipients  NEW: one row per (notification, customer, channel): attempts, provider answer, delivered / read / clicked.
                           The unique index is what makes a recipient receive a message at most once per channel.
  notification_templates   NEW: reusable messages with {{placeholders}}.

A worker thread (notification service) sends due scheduled messages and retries failures. All state lives in MongoDB, so nothing is
lost on a restart; rows are claimed atomically, so several workers never send the same thing twice."""
import logging
import re
import threading
import time as time_mod
import uuid
from datetime import datetime, timedelta, timezone as dt_tz
from urllib.parse import urlparse

import requests
from bson import ObjectId
from django.db import connection
from pymongo.errors import DuplicateKeyError
from rest_framework.response import Response

from . import rbac
from . import config_manager as cm
from . import email_service as es
from .account_guard import is_blocked_now
from .admin_common import (IST, AdminView, PublicView, Refused, admin_name, audit, aware, customer, db, intval, iso, ist_day, media, now, ok, oid, paginate, read_settings,
                           text, truthy, when_ist)
from .config_manager import ConfigError, _write_row
from .models import User
from .subscriptions import save_image, state_of

log = logging.getLogger('apnaghar.notify')

SETTINGS_KEY = 'notifications:settings'
DEFAULTS = {
    'in_app_enabled': True, 'email_enabled': True, 'sms_enabled': False, 'push_enabled': True, 'scheduled_enabled': True, 'promotional_enabled': True,
    'max_retries': 2, 'retry_interval_minutes': 5, 'default_priority': 'normal', 'sender_name': 'ApnaGhar', 'sms_template_id': '',
    'quiet_start': '', 'quiet_end': '', 'retention_days': 0, 'staff_can_send': False,
}
INT_LIMITS = {'max_retries': (0, 5), 'retry_interval_minutes': (1, 1440), 'retention_days': (0, 3650)}
CATEGORIES = ('General Announcement', 'Property Update', 'Project Update', 'New Property Alert', 'Subscription Plan Update', 'Offers and Discounts', 'Payment Confirmation',
              'Virtual Tour Reminder', 'Account Update', 'Security Alert', 'Maintenance Announcement', 'Customer Support', 'Custom Notification')
PROMOTIONAL = ('Offers and Discounts', 'Subscription Plan Update', 'New Property Alert')
MANDATORY = ('Security Alert',)                      # ignores marketing preferences and quiet hours
CHANNELS = ('in_app', 'email', 'sms', 'push', 'whatsapp')
PRIORITIES = ('low', 'normal', 'high')
USER_TYPES = {'Owner': 'Owners / Buyers / Tenants', 'Builder': 'Builders / Developers', 'Agent': 'Agents', 'Cp': 'Channel Partners'}
SEGMENTS = {'new': 'New customers (last 30 days)', 'active_subscribers': 'Active subscribers', 'expired_subscribers': 'Expired subscribers'}
PLACEHOLDERS = ('customer_name', 'city', 'plan_name', 'expiry_date', 'property_name', 'project_name', 'amount', 'tour_date', 'offer_name')
PERSONAL = ('customer_name', 'city', 'plan_name', 'expiry_date')          # filled per recipient from their account
PH_RE = re.compile(r'\{\{\s*([a-z_]*)\s*\}\}')
INTERNAL_PATHS = ('/', '/dashboard', '/all-offers', '/contact', '/contact-us', '/download', '/faq', '/about')
BUILTIN = [
    ('Welcome to ApnaGhar', 'General Announcement', 'Welcome to ApnaGhar', 'Hello {{customer_name}}, welcome to ApnaGhar. Find, post and manage properties with ease.'),
    ('Property Approved', 'Property Update', 'Your property is approved', 'Hello {{customer_name}}, your property {{property_name}} is approved and now visible on ApnaGhar.'),
    ('Project Approved', 'Project Update', 'Your project is approved', 'Hello {{customer_name}}, your project {{project_name}} is approved and now visible on ApnaGhar.'),
    ('Property Rejected', 'Property Update', 'Your property needs changes', 'Hello {{customer_name}}, your property {{property_name}} could not be approved. Please review the details and submit it again.'),
    ('New Property Enquiry', 'Property Update', 'New enquiry received', 'Hello {{customer_name}}, you have a new enquiry for {{property_name}}.'),
    ('Virtual Tour Scheduled', 'Virtual Tour Reminder', 'Virtual tour scheduled', 'Hello {{customer_name}}, your virtual tour of {{property_name}} is scheduled for {{tour_date}}.'),
    ('Subscription Activated', 'Subscription Plan Update', 'Subscription activated', 'Hello {{customer_name}}, your plan {{plan_name}} is active until {{expiry_date}}.'),
    ('Subscription Expiring', 'Account Update', 'Your subscription is expiring', 'Hello {{customer_name}}, your plan {{plan_name}} expires on {{expiry_date}}.'),
    ('Payment Successful', 'Payment Confirmation', 'Payment received', 'Hello {{customer_name}}, we have received your payment of {{amount}}.'),
    ('New Offer Available', 'Offers and Discounts', 'A new offer for you', 'Hello {{customer_name}}, the offer {{offer_name}} is now available.'),
    ('Feedback Response', 'Customer Support', 'We replied to your feedback', 'Hello {{customer_name}}, our team has replied to your feedback. Open Contact Us to read it.'),
    ('Account Security Alert', 'Security Alert', 'Security alert for your account', 'Hello {{customer_name}}, we noticed unusual activity on your account. If this was not you, change your password.'),
]
_indexed = {'done': False}


def get_settings():
    return read_settings(SETTINGS_KEY, DEFAULTS)


def _db():
    d = db()
    if not _indexed['done']:
        try:
            d.notification_recipients.create_index([('notification_id', 1), ('user_id', 1), ('channel', 1)], unique=True, name='uq_recipient')
            d.notification_recipients.create_index([('status', 1), ('next_attempt_at', 1)], name='ix_recipient_due')
            d.notification_recipients.create_index([('user_id', 1), ('channel', 1), ('created_at', -1)], name='ix_recipient_inbox')
            d.notifications.create_index([('status', 1), ('scheduled_at', 1)], name='ix_notification_due')
            _indexed['done'] = True
        except Exception as e:     # noqa: BLE001
            log.warning('index creation skipped: %s', type(e).__name__)
    return d


# ------------------------------------------------------------------------------------------------------------------ channels
def channel_status(cfg):
    out = {}
    try:
        otp = cm.get_otp_config()
    except ConfigError:
        otp = None
    try:
        from Api import firebase_helper          # noqa: F401 - loads the credentials file
        push = ''
    except Exception:     # noqa: BLE001
        push = 'Firebase credentials are not available to this service.'
    problems = {
        'in_app': '' if cfg['in_app_enabled'] else 'Switched off in Notification Settings.',
        'email': 'Switched off in Notification Settings.' if not cfg['email_enabled'] else '' if es.email_available() else 'E-mail is not configured (Admin Settings › Email & Authentication).',
        'sms': 'Switched off in Notification Settings.' if not cfg['sms_enabled'] else 'No SMS provider is configured (Admin Settings › Mobile OTP).' if not (otp and otp.get('enabled') and otp.get('api_key'))
               else '' if cfg['sms_template_id'] else 'Add an MSG91 template ID in Notification Settings.',
        'push': 'Switched off in Notification Settings.' if not cfg['push_enabled'] else push,
        'whatsapp': 'No WhatsApp provider is integrated.',
    }
    for k, why in problems.items():
        out[k] = {'available': not why, 'reason': why}
    return out


# ------------------------------------------------------------------------------------------------------------------ audience
def clean_audience(raw):
    a = raw if isinstance(raw, dict) else {}
    out = {'all': truthy(a.get('all')), 'user_types': [x for x in a.get('user_types') or [] if x in USER_TYPES],
           'segment': a.get('segment') if a.get('segment') in SEGMENTS else '', 'cities': [str(c).strip()[:60] for c in a.get('cities') or [] if str(c).strip()][:50],
           'plan_ids': [x for x in a.get('plan_ids') or [] if oid(x)][:50], 'user_ids': [x for x in a.get('user_ids') or [] if oid(x)][:500]}
    return out


def has_target(a):
    return bool(a['all'] or a['user_types'] or a['segment'] or a['cities'] or a['plan_ids'] or a['user_ids'])


def audience_users(a):
    """Existing, not deleted, not blocked accounts. Specific customers override every other filter; the others narrow each other."""
    if not has_target(a):
        return []
    if a['user_ids']:
        users = User.objects.filter(_id__in=[oid(x) for x in a['user_ids']], deleted_at__isnull=True)
    else:
        users = User.objects.filter(deleted_at__isnull=True)
    users = [u for u in users if not is_blocked_now(u)]
    if a['user_ids']:
        return users
    if a['user_types']:
        users = [u for u in users if u.user_type in a['user_types']]
    if a['cities']:
        wanted = {c.lower() for c in a['cities']}
        users = [u for u in users if (u.city or '').strip().lower() in wanted]
    if a['segment'] == 'new':
        users = [u for u in users if u.created_at and (now() - aware(u.created_at)).days <= 30]
    if a['segment'] in ('active_subscribers', 'expired_subscribers') or a['plan_ids']:
        subs = {}
        for p in _db().purchase_plan_orders.find({}):
            subs.setdefault(p.get('user_id'), []).append(p)

        def keep(u):
            mine = subs.get(str(u._id), [])
            active = [p for p in mine if state_of(p) == 'active']
            if a['segment'] == 'active_subscribers' and not active:
                return False
            if a['segment'] == 'expired_subscribers' and (active or not any(state_of(p) == 'expired' for p in mine)):
                return False
            return not a['plan_ids'] or any(p.get('plan_auto_id') in a['plan_ids'] for p in active)
        users = [u for u in users if keep(u)]
    return users


def audience_label(n):
    if n.get('audience'):
        a = n['audience']
        if a.get('user_ids'):
            return f"{len(a['user_ids'])} selected customer(s)"
        parts = [', '.join(USER_TYPES[t] for t in a.get('user_types') or []), SEGMENTS.get(a.get('segment'), ''), 'Cities: ' + ', '.join(a['cities']) if a.get('cities') else '',
                 f"{len(a['plan_ids'])} plan(s)" if a.get('plan_ids') else '']
        return ' · '.join(p for p in parts if p) or ('All customers' if a.get('all') else 'No audience')
    return ', '.join(USER_TYPES.get(t, t) for t in str(n.get('send_to') or '').split('|') if t) or '—'


def prefs_of(raw):
    p = (raw or {}).get('notif_prefs') or {}
    return {'in_app_promotions': p.get('in_app_promotions', True), 'email': p.get('email', True), 'sms': p.get('sms', True), 'push': p.get('push', True),
            'promo_opt_in': bool((raw or {}).get('promo_opt_in'))}


def preference_block(prefs, channel, n):
    """Why this customer must not get this message on this channel (None = allowed)."""
    if n.get('category') in MANDATORY:
        return None
    if n.get('promotional'):
        if channel == 'in_app':
            return None if prefs['in_app_promotions'] else 'switched off promotional notifications'
        if not prefs['promo_opt_in']:
            return 'has not opted in to promotional messages'
    if channel != 'in_app' and not prefs[channel]:
        return f'switched off {channel} notifications'
    return None


# ------------------------------------------------------------------------------------------------------------------ rendering
def used_placeholders(*texts):
    return set(PH_RE.findall(' '.join(texts)))


def personal_values(user):
    out = {'customer_name': (user.full_name or '').strip(), 'city': (user.city or '').strip()}
    for p in _db().purchase_plan_orders.find({'user_id': str(user._id)}).sort('_id', -1):
        if state_of(p) == 'active':
            out.update(plan_name=p.get('plan_name') or '', expiry_date=str(p.get('plan_expiry_date') or ''))
            break
    return out


def render(s, values):
    """Plain substitution only. -> (text, missing placeholder names)"""
    missing = []

    def sub(m):
        v = str(values.get(m.group(1)) or '').strip()
        if not v:
            missing.append(m.group(1) or '(empty)')
        return v
    return PH_RE.sub(sub, str(s or '')), missing


def rendered_for(n, user):
    values = {**(n.get('variables') or {}), **{k: v for k, v in personal_values(user).items() if v}}
    title, m1 = render(n.get('notification_title'), values)
    message, m2 = render(n.get('message'), values)
    left = sorted(set(m1 + m2))
    if '{{' in title + message:
        left.append('malformed placeholder')
    return title, message, left


# ------------------------------------------------------------------------------------------------------------------ delivery
def _quiet_until(cfg, n):
    if not (n.get('promotional') and cfg['quiet_start'] and cfg['quiet_end']) or n.get('category') in MANDATORY:
        return None
    local = now().astimezone(IST)
    hm, a, b = local.strftime('%H:%M'), cfg['quiet_start'], cfg['quiet_end']
    inside = a <= hm < b if a < b else (hm >= a or hm < b)
    if not inside:
        return None
    end = local.replace(hour=int(b[:2]), minute=int(b[3:]), second=0, microsecond=0)
    return (end if end > local else end + timedelta(days=1)).astimezone(dt_tz.utc)


def expand(n, cfg):
    """Create the recipient rows (idempotent: the unique index rejects repeats)."""
    users = audience_users(clean_audience(n.get('audience')))
    raw = {str(u['_id']): u for u in _db().users.find({'_id': {'$in': [u._id for u in users]}}, {'notif_prefs': 1, 'promo_opt_in': 1})} if users else {}
    quiet = _quiet_until(cfg, n)
    for u in users:
        uid = str(u._id)
        title, message, missing = rendered_for(n, u)
        for channel in n.get('channels') or ['in_app']:
            row = {'notification_id': n['_id'], 'user_id': uid, 'channel': channel, 'attempts': 0, 'created_at': now(), 'next_attempt_at': now(), 'status': 'pending',
                   'title': title, 'message': message, 'error': ''}
            blocked = preference_block(prefs_of(raw.get(uid)), channel, n)
            if missing:
                row.update(status='skipped', error='unresolved placeholder: ' + ', '.join(missing))
            elif blocked:
                row.update(status='skipped', error='customer ' + blocked)
            elif channel != 'in_app' and quiet:
                row['next_attempt_at'] = quiet
            try:
                _db().notification_recipients.insert_one(row)
            except DuplicateKeyError:
                pass
    _db().notifications.update_one({'_id': n['_id']}, {'$set': {'recipient_count': len(users), 'expanded': True}})


def _send_one(n, row, cfg):
    """-> (ok, transient, error)"""
    user = customer(row['user_id'])
    if user is None:
        return False, False, 'account no longer available'
    status = channel_status(cfg)[row['channel']]
    if not status['available']:
        return False, False, status['reason']
    if row['channel'] == 'in_app':
        return True, False, ''
    if row['channel'] == 'email':
        email = (user.email or '').strip().lower()
        if not es.valid_email(email):
            return False, False, 'no e-mail address'
        done, error = es.send_template(email, 'broadcast_notification', {
            'user_name': (user.full_name or '').strip() or 'there', 'title': row['title'], 'message': row['message'],
            'action_line': f"{n.get('action_text')}: {n.get('action_url')}" if n.get('action_url') else ''}, 'en', email_type='notification', user_id=row['user_id'])
        return done, error not in ('service_disabled', 'template_disabled', 'invalid_recipient'), '' if done else error
    if row['channel'] == 'sms':
        mobile = re.sub(r'\D', '', str(user.mobile_number or ''))[-10:]
        if len(mobile) != 10:
            return False, False, 'no verified mobile number'
        otp = cm.get_otp_config()
        try:
            r = requests.post(otp.get('base_url') or cm.Msg91FlowAdapter.DEFAULT_URL, headers={'authkey': otp['api_key']}, timeout=(3, 10), json={
                'template_id': cfg['sms_template_id'], 'recipients': [{'mobiles': str(user.country_code or '+91').replace('+', '') + mobile, 'title': row['title'][:30], 'message': row['message'][:300]}]})
            done = r.status_code == 200 and str(r.json().get('type', '')).lower() == 'success'
            return done, not done, '' if done else 'rejected by SMS provider'
        except (requests.RequestException, ValueError):
            return False, True, 'SMS provider unreachable'
    if row['channel'] == 'push':
        if not user.token:
            return False, False, 'no registered device'
        from Api.firebase_helper import send_push_notification
        response = send_push_notification(str(user.token), row['title'], row['message'], {'category': str(n.get('category') or '')})
        return bool(response), True, '' if response else 'rejected by Firebase'
    return False, False, 'channel not supported'


def deliver_due(limit=500, only=None):
    cfg, c = get_settings(), _db().notification_recipients
    q = {'status': 'pending', 'next_attempt_at': {'$lte': now()}}
    if only is not None:
        q['notification_id'] = only
    touched = set()
    for row in list(c.find(q).limit(limit)):
        claim = uuid.uuid4().hex
        if c.update_one({'_id': row['_id'], 'status': 'pending'}, {'$set': {'status': 'sending', 'claim': claim, 'claimed_at': now()}}).modified_count != 1:
            continue                                      # another worker took it
        n = _db().notifications.find_one({'_id': row['notification_id']})
        if n is None or n.get('status') == 'cancelled':
            c.update_one({'_id': row['_id']}, {'$set': {'status': 'skipped', 'error': 'notification cancelled'}})
            continue
        try:
            done, transient, error = _send_one(n, row, cfg)
        except Exception as e:     # noqa: BLE001
            log.warning('delivery failed: %s', type(e).__name__)
            done, transient, error = False, True, 'unexpected error'
        attempts = row['attempts'] + 1
        if done:
            update = {'status': 'sent', 'sent_at': now(), 'error': ''}
        elif transient and attempts <= cfg['max_retries']:
            update = {'status': 'pending', 'next_attempt_at': now() + timedelta(minutes=cfg['retry_interval_minutes']), 'error': error}
        else:
            update = {'status': 'failed', 'failed_at': now(), 'error': error}
        c.update_one({'_id': row['_id'], 'claim': claim}, {'$set': {**update, 'attempts': attempts}})
        touched.add(row['notification_id'])
    for nid in touched | ({only} if only is not None else set()):
        finalize(nid)


def finalize(nid):
    n = _db().notifications.find_one({'_id': nid})
    if not n or n.get('status') not in ('sending', 'sent', 'partial', 'failed') or not n.get('expanded'):
        return
    states = [r['status'] for r in _db().notification_recipients.find({'notification_id': nid}, {'status': 1})]
    if any(s in ('pending', 'sending') for s in states):
        status = 'sending'
    else:
        sent, failed = states.count('sent'), states.count('failed')
        status = 'sent' if sent and not failed else 'partial' if sent else 'failed'
    update = {'status': status}
    if status != 'sending' and not n.get('sent_at'):
        update['sent_at'] = now()
    _db().notifications.update_one({'_id': nid}, {'$set': update})


def start(nid):
    """Move a claimed notification into delivery."""
    cfg = get_settings()
    n = _db().notifications.find_one({'_id': nid})
    expand(n, cfg)
    deliver_due(only=nid)


def process():
    """One worker pass. Safe to run in several processes at once."""
    d, cfg = _db(), get_settings()
    if cfg['scheduled_enabled']:
        for n in list(d.notifications.find({'status': 'scheduled', 'scheduled_at': {'$lte': now()}})):
            if d.notifications.update_one({'_id': n['_id'], 'status': 'scheduled'}, {'$set': {'status': 'sending', 'started_at': now()}}).modified_count:
                start(n['_id'])
    for n in list(d.notifications.find({'status': 'sending', 'expanded': {'$ne': True}, 'started_at': {'$lte': now() - timedelta(minutes=2)}})):
        start(n['_id'])                                   # a restart interrupted the expansion; repeating it cannot duplicate anyone
    # A row stuck mid-send may or may not have left the provider: never send it twice automatically.
    for r in list(d.notification_recipients.find({'status': 'sending', 'claimed_at': {'$lte': now() - timedelta(minutes=10)}})):
        d.notification_recipients.update_one({'_id': r['_id'], 'status': 'sending'}, {'$set': {'status': 'failed', 'error': 'interrupted while sending; outcome unknown', 'failed_at': now()}})
        finalize(r['notification_id'])
    deliver_due()


def start_worker(interval=20, first=15):
    def loop():
        time_mod.sleep(first)
        while True:
            try:
                process()
            except Exception as e:     # noqa: BLE001
                log.warning('notification worker pass failed: %s', type(e).__name__)
            finally:
                connection.close()
            time_mod.sleep(interval)
    threading.Thread(target=loop, daemon=True, name='notification-worker').start()


def direct(user_id, title, message, category='Customer Support', action_url='', action_text='', created_by='system'):
    """A single in-app message produced by another module (e.g. a feedback reply). -> delivered into the inbox?"""
    cfg = get_settings()
    if not cfg['in_app_enabled'] or customer(user_id) is None:
        return False
    nid = ObjectId()
    _db().notifications.insert_one({'_id': nid, 'notification_title': title[:120], 'message': message[:1000], 'send_to': '', 'timestamp': now(), 'created_at': now(), 'status': 'sending', 'started_at': now(),
                                    'category': category, 'priority': 'normal', 'channels': ['in_app'], 'audience': clean_audience({'user_ids': [str(user_id)]}), 'promotional': False,
                                    'action_url': action_url, 'action_text': action_text, 'created_by': created_by, 'system': True, 'variables': {}})
    start(nid)
    return bool(_db().notification_recipients.count_documents({'notification_id': nid, 'status': 'sent'}))


# ------------------------------------------------------------------------------------------------------------------ admin
def can_send(user, cfg):
    return rbac.has(user, 'notifications.create', 'notifications.edit', 'notifications.delete', 'notifications.export')


class _N(AdminView):
    manage = False

    def check(self, request):
        if self.manage and not can_send(request.user, get_settings()):
            raise Refused('Your admin account may view notifications but not send or change them.', 403, 'forbidden')


def _state(n):
    if n.get('archived_at'):
        return 'archived'
    return n.get('status') or 'historical'


def _recipient_stats(ids=None):
    q = {'notification_id': {'$in': ids}} if ids is not None else {}
    out = {}
    for r in _db().notification_recipients.find(q, {'notification_id': 1, 'status': 1, 'channel': 1, 'read_at': 1, 'delivered_at': 1, 'clicked_at': 1}):
        s = out.setdefault(r['notification_id'], {'total': 0, 'sent': 0, 'delivered': 0, 'failed': 0, 'pending': 0, 'skipped': 0, 'read': 0, 'unread': 0, 'clicked': 0})
        s['total'] += 1
        key = {'sending': 'pending'}.get(r['status'], r['status'])
        s[key] += 1
        s['delivered'] += bool(r.get('delivered_at'))
        s['clicked'] += bool(r.get('clicked_at'))
        if r['channel'] == 'in_app' and r['status'] == 'sent':
            s['read' if r.get('read_at') else 'unread'] += 1
    return out


def _rows(docs):
    stats = _recipient_stats([d['_id'] for d in docs])
    twins = {}
    for n in _db().notifications.find({}, {'notification_title': 1, 'message': 1, 'timestamp': 1}):
        twins.setdefault((n.get('notification_title'), n.get('message')), []).append(aware(n.get('timestamp')))
    rows = []
    for n in docs:
        state, s = _state(n), stats.get(n['_id'])
        mine = aware(n.get('timestamp'))
        near = [t for t in twins.get((n.get('notification_title'), n.get('message')), []) if t and mine and 0 < abs((t - mine).total_seconds()) <= 60]
        rows.append({
            '_id': str(n['_id']), 'title': n.get('notification_title') or '', 'message': n.get('message') or '', 'category': n.get('category') or '', 'priority': n.get('priority') or '',
            'channels': n.get('channels') or [], 'audience': n.get('audience') or None, 'audience_label': audience_label(n), 'recipient_count': n.get('recipient_count'),
            'state': state, 'stats': s, 'historical': not n.get('status'), 'promotional': bool(n.get('promotional')), 'image': media(n.get('image')),
            'action_text': n.get('action_text') or '', 'action_url': n.get('action_url') or '', 'variables': n.get('variables') or {},
            'scheduled_at': iso(n.get('scheduled_at')), 'scheduled_local': aware(n['scheduled_at']).astimezone(IST).strftime('%Y-%m-%dT%H:%M') if n.get('scheduled_at') else '',
            'sent_at': iso(n.get('sent_at') or (n.get('timestamp') if not n.get('status') else None)), 'created_at': iso(n.get('created_at') or n.get('timestamp')),
            'created_by': n.get('created_by') or ('Not recorded' if not n.get('status') else ''), 'test': bool(n.get('test')), 'system': bool(n.get('system')),
            'possible_duplicate': bool(near),
        })
    return rows


def _filtered(d):
    rows = _rows(list(_db().notifications.find({})))
    tab = d.get('tab') or 'all'
    if tab == 'archived':
        rows = [r for r in rows if r['state'] == 'archived']
    else:
        rows = [r for r in rows if r['state'] != 'archived' and not r['system']] if tab != 'system' else [r for r in rows if r['system']]
        if tab == 'sent':
            rows = [r for r in rows if r['state'] in ('sent', 'partial', 'historical', 'sending')]
        elif tab == 'scheduled':
            rows = [r for r in rows if r['state'] == 'scheduled']
        elif tab == 'drafts':
            rows = [r for r in rows if r['state'] == 'draft']
        elif tab == 'failed':
            rows = [r for r in rows if r['state'] in ('failed', 'partial')]
    s = text(d.get('search'), 100).lower()
    if s:
        rows = [r for r in rows if s in (r['title'] + ' ' + r['message']).lower()]
    if d.get('category'):
        rows = [r for r in rows if r['category'] == d['category']]
    if d.get('channel'):
        rows = [r for r in rows if d['channel'] in r['channels']]
    if d.get('audience'):
        rows = [r for r in rows if d['audience'] in r['audience_label']]
    if d.get('status'):
        rows = [r for r in rows if r['state'] == d['status']]
    if d.get('created_by'):
        rows = [r for r in rows if r['created_by'] == d['created_by']]
    day = lambda r: ist_day(datetime.fromisoformat(r['created_at'])) if r['created_at'] else ''
    if d.get('date_from'):
        rows = [r for r in rows if day(r) >= str(d['date_from'])]
    if d.get('date_to'):
        rows = [r for r in rows if day(r) <= str(d['date_to'])]
    return sorted(rows, key=lambda r: r['created_at'] or '', reverse=d.get('sort') != 'oldest')


class ListView(_N):
    def run(self, request, d):
        cfg = get_settings()
        everything = _rows(list(_db().notifications.find({})))
        live = [r for r in everything if r['state'] != 'archived' and not r['system']]
        totals = _recipient_stats()
        add = lambda k: sum(s[k] for s in totals.values())
        count = lambda *states: sum(r['state'] in states for r in live)
        stats = {'total': len(live), 'sent': count('sent', 'partial', 'historical', 'sending'), 'scheduled': count('scheduled'), 'drafts': count('draft'),
                 'failed_notifications': count('failed', 'partial'), 'archived': sum(r['state'] == 'archived' for r in everything), 'historical': count('historical'),
                 'delivered': add('delivered'), 'failed': add('failed'), 'read': add('read'), 'unread': add('unread'), 'templates': _db().notification_templates.count_documents({'archived_at': None})}
        rows, meta = paginate(_filtered(d), d)
        plans = [{'_id': str(p['_id']), 'name': p.get('plan_name')} for p in _db().subscription_plans.find({'archived_at': None})]
        return ok('OK', notifications=rows, **meta, stats=stats, settings=cfg, channels=channel_status(cfg),
                  viewer={'is_superuser': bool(request.user.is_superuser), 'can_send': can_send(request.user, cfg), 'username': request.user.username},
                  options={'categories': list(CATEGORIES), 'promotional': list(PROMOTIONAL), 'mandatory': list(MANDATORY), 'user_types': USER_TYPES, 'segments': SEGMENTS, 'plans': plans,
                           'cities': sorted({c.strip() for c in _db().users.distinct('city', {'deleted_at': None}) if isinstance(c, str) and c.strip()}),
                           'placeholders': list(PLACEHOLDERS), 'personal': list(PERSONAL), 'paths': list(INTERNAL_PATHS),
                           'creators': sorted({r['created_by'] for r in live if r['created_by']})})


def clean(d, current, request, *, scheduling):
    errors, cur = {}, current or {}
    pick = lambda k, default='': d.get(k, cur.get(k, default))
    title, message = str(pick('title', cur.get('notification_title', ''))).strip(), str(pick('message')).strip()
    if not 3 <= len(title) <= 120:
        errors['title'] = 'Enter a title of 3 to 120 characters.'
    if not 3 <= len(message) <= 1000:
        errors['message'] = 'Enter a message of 3 to 1000 characters.'
    unknown = used_placeholders(title, message) - set(PLACEHOLDERS)
    if unknown or '{{' in PH_RE.sub('', title + message):
        errors['message'] = 'Unknown or malformed placeholder: ' + (', '.join(sorted(unknown)) or '{{ }}')
    variables = d.get('variables', cur.get('variables') or {})
    variables = {k: text(v, 120) for k, v in (variables or {}).items() if k in PLACEHOLDERS and k not in PERSONAL} if isinstance(variables, dict) else {}
    missing = [k for k in used_placeholders(title, message) if k not in PERSONAL and k in PLACEHOLDERS and not variables.get(k)]
    category = pick('category')
    if category not in CATEGORIES:
        errors['category'] = 'Choose a category.'
    priority = pick('priority', get_settings()['default_priority'])
    if priority not in PRIORITIES:
        errors['priority'] = 'Choose a priority.'
    channels = pick('channels', ['in_app'])
    channels = [c for c in channels if c in CHANNELS] if isinstance(channels, list) else []
    if not channels:
        errors['channels'] = 'Choose at least one channel.'
    audience = clean_audience(d.get('audience', cur.get('audience')))
    action_text, action_url = text(pick('action_text'), 40), text(pick('action_url'), 300)
    if bool(action_text) != bool(action_url):
        errors['action_url'] = 'An action button needs both a label and a destination.'
    if action_url and action_url not in INTERNAL_PATHS:
        p = urlparse(action_url)
        if p.scheme != 'https' or not p.hostname or p.username or re.search(r'[\s<>"]', action_url):
            errors['action_url'] = 'Choose a page of the website or enter an https:// address.'
    out = {'notification_title': title, 'message': message, 'category': category, 'priority': priority, 'channels': channels, 'audience': audience, 'variables': variables,
           'promotional': category in PROMOTIONAL or (truthy(pick('promotional')) and category not in MANDATORY), 'action_text': action_text, 'action_url': action_url,
           'send_to': '|'.join(audience['user_types'])}
    if scheduling:
        cfg = get_settings()
        status = channel_status(cfg)
        bad = [c for c in channels if not status[c]['available']]
        if bad:
            errors['channels'] = ' '.join(f"{c}: {status[c]['reason']}" for c in bad)
        if not has_target(audience):
            errors['audience'] = 'Choose who receives this ("All customers" must be selected explicitly).'
        if out['promotional'] and not cfg['promotional_enabled']:
            errors['category'] = 'Promotional notifications are switched off in Notification Settings.'
        if missing:
            errors['variables'] = 'Fill in: ' + ', '.join(missing)
    if errors:
        raise Refused('Please correct the highlighted fields.', errors=errors)
    return out


def _get(d):
    n = _db().notifications.find_one({'_id': oid(d.get('notification_id'))}) if oid(d.get('notification_id')) else None
    if n is None:
        raise Refused('Notification not found.', 404, 'not_found')
    return n


def _one(nid):
    return _rows([_db().notifications.find_one({'_id': nid})])[0]


def _schedule_time(d):
    errors = {}
    when = when_ist(d.get('scheduled_at'), 'scheduled_at', errors)
    if not errors and (when is None or when <= now()):
        errors['scheduled_at'] = 'Choose a future date and time.'
    if errors:
        raise Refused('Please correct the schedule.', errors=errors)
    return when


class SaveView(_N):
    """mode: draft | send | schedule. Creates, or edits a draft / scheduled notification. Sent messages can never be edited."""
    manage = True

    def run(self, request, d):
        mode = d.get('mode') or 'draft'
        if mode not in ('draft', 'send', 'schedule'):
            raise Refused('Unknown mode.')
        current = _get(d) if d.get('notification_id') else None
        if current and _state(current) not in ('draft', 'scheduled'):
            raise Refused('Only drafts and scheduled notifications can be edited.', 409)
        data = d.dict() if hasattr(d, 'dict') else dict(d)      # a multipart QueryDict would otherwise give lists
        for k in ('channels', 'audience', 'variables'):                      # multipart sends these as JSON text
            if isinstance(data.get(k), str):
                import json
                try:
                    data[k] = json.loads(data[k])
                except ValueError:
                    data.pop(k)
        fields = clean(data, current, request, scheduling=mode != 'draft')
        when = _schedule_time(data) if mode == 'schedule' else None
        if mode == 'schedule' and not get_settings()['scheduled_enabled']:
            raise Refused('Scheduled notifications are switched off in Notification Settings.', 409)
        if request.FILES.get('image'):
            fields['image'] = save_image(request, {'max_image_mb': 3}, field='image', folder='notification_images', prefix='note')
        elif truthy(data.get('remove_image')):
            fields['image'] = ''
        if mode == 'send' and not audience_users(fields['audience']):
            raise Refused('No eligible customer matches this audience.', 409, errors={'audience': 'No recipients.'})
        # a double click (or a retried request) must not create the same broadcast twice
        if mode != 'draft' and not truthy(data.get('allow_repeat')):
            twin = _db().notifications.find_one({'_id': {'$ne': current['_id'] if current else None}, 'notification_title': fields['notification_title'], 'message': fields['message'],
                                                 'send_to': fields['send_to'], 'status': {'$in': ['sending', 'sent', 'partial', 'scheduled']}, 'created_at': {'$gte': now() - timedelta(minutes=10)}})
            if twin and twin.get('audience') == fields['audience']:
                raise Refused('The same message to the same audience was created a few minutes ago. Tick "send again anyway" to repeat it.', 409, 'duplicate')
        stamp = now()
        status = {'draft': 'draft', 'schedule': 'scheduled', 'send': 'sending'}[mode]
        extra = {'status': status, 'updated_at': stamp, 'scheduled_at': when}
        if mode == 'send':
            extra['started_at'] = stamp
        if current:
            if _db().notifications.update_one({'_id': current['_id'], 'status': current['status']}, {'$set': {**fields, **extra}}).matched_count != 1:
                raise Refused('This notification changed meanwhile. Refresh and try again.', 409, 'conflict')
            nid = current['_id']
        else:
            nid = ObjectId()
            _db().notifications.insert_one({'_id': nid, **fields, **extra, 'timestamp': stamp, 'created_at': stamp, 'created_by': admin_name(request)})
        audit(request, {'draft': 'notification_draft', 'schedule': 'notification_schedule', 'send': 'notification_send'}[mode], nid, list(fields),
              f"'{fields['notification_title']}' -> {audience_label({'audience': fields['audience']})} via {', '.join(fields['channels'])}")
        if mode == 'send':
            start(nid)
        row = _one(nid)
        if mode != 'send':
            return ok('Draft saved.' if mode == 'draft' else 'Notification scheduled.', notification=row)
        s = row['stats'] or {}
        return ok(f"Processed {row['recipient_count']} recipient(s): {s.get('sent', 0)} sent, {s.get('failed', 0)} failed, {s.get('skipped', 0)} skipped, {s.get('pending', 0)} queued.", notification=row)


class EstimateView(_N):
    def run(self, request, d):
        a = clean_audience(d.get('audience'))
        users = audience_users(a)
        raw = {str(u['_id']): u for u in _db().users.find({'_id': {'$in': [u._id for u in users]}}, {'notif_prefs': 1, 'promo_opt_in': 1})} if users else {}
        n = {'category': d.get('category'), 'promotional': d.get('category') in PROMOTIONAL or truthy(d.get('promotional'))}
        per = {c: sum(1 for u in users if not preference_block(prefs_of(raw.get(str(u._id))), c, n) and
                      (c == 'in_app' or (c == 'email' and es.valid_email((u.email or '').lower())) or (c == 'sms' and len(re.sub(r'\D', '', str(u.mobile_number or ''))) >= 10) or (c == 'push' and u.token)))
               for c in ('in_app', 'email', 'sms', 'push')}
        return ok('OK', recipients=len(users), by_channel=per)


class ActionView(_N):
    manage = True

    def run(self, request, d):
        n, action = _get(d), d.get('action')
        c, nid, state = _db().notifications, n['_id'], _state(n)
        if action == 'duplicate':
            copy = {k: v for k, v in n.items() if k not in ('_id', 'sent_at', 'scheduled_at', 'started_at', 'recipient_count', 'expanded', 'archived_at', 'test', 'system')}
            copy.update(_id=ObjectId(), status='draft', timestamp=now(), created_at=now(), updated_at=now(), created_by=admin_name(request),
                        category=n.get('category') or 'General Announcement', priority=n.get('priority') or 'normal', channels=n.get('channels') or ['in_app'],
                        audience=n.get('audience') or clean_audience({'user_types': str(n.get('send_to') or '').split('|')}), variables=n.get('variables') or {})
            c.insert_one(copy)
            audit(request, 'notification_duplicate', copy['_id'], detail=f'Copied from {nid}')
            return ok('Copied to a new draft.', notification=_one(copy['_id']))
        if action == 'cancel':
            if c.update_one({'_id': nid, 'status': 'scheduled'}, {'$set': {'status': 'cancelled', 'cancelled_at': now()}}).modified_count != 1:
                raise Refused('Only a scheduled notification can be cancelled (it may already be sending).', 409)
            message = 'Scheduled notification cancelled.'
        elif action == 'reschedule':
            if state not in ('scheduled', 'cancelled'):
                raise Refused('Only a scheduled or cancelled notification can be rescheduled.', 409)
            when = _schedule_time(d)
            clean({}, n, request, scheduling=True)
            if c.update_one({'_id': nid, 'status': n['status']}, {'$set': {'status': 'scheduled', 'scheduled_at': when}}).matched_count != 1:
                raise Refused('This notification changed meanwhile.', 409)
            message = 'Notification rescheduled.'
        elif action == 'retry':
            if state not in ('failed', 'partial'):
                raise Refused('There is nothing to retry.', 409)
            res = _db().notification_recipients.update_many({'notification_id': nid, 'status': 'failed'}, {'$set': {'status': 'pending', 'attempts': 0, 'next_attempt_at': now()}})
            c.update_one({'_id': nid}, {'$set': {'status': 'sending'}})
            deliver_due(only=nid)
            message = f'Retried {res.modified_count} failed delivery(ies). Successful recipients were not contacted again.'
        elif action in ('archive', 'restore'):
            if action == 'archive' and state in ('scheduled', 'sending'):
                raise Refused('Cancel it before archiving.', 409)
            c.update_one({'_id': nid}, {'$set': {'archived_at': now() if action == 'archive' else None}})
            message = 'Archived.' if action == 'archive' else 'Restored.'
        elif action == 'delete':
            if state not in ('draft', 'cancelled'):
                raise Refused('Only drafts can be deleted. Archive sent notifications instead.', 409)
            if _db().notification_recipients.count_documents({'notification_id': nid}):
                raise Refused('This notification has delivery records. Archive it instead.', 409)
            c.delete_one({'_id': nid})
            audit(request, 'notification_delete', nid, detail=n.get('notification_title'))
            return ok('Draft deleted.')
        else:
            raise Refused('Unknown action.')
        audit(request, 'notification_' + action, nid, detail=n.get('notification_title'))
        return ok(message, notification=_one(nid))


class TestSendView(_N):
    """Sends exactly one copy to one chosen account, marked as a test."""
    manage = True

    def run(self, request, d):
        uid = text(d.get('user_id'), 24)
        if customer(uid) is None:
            raise Refused('Choose an existing customer account for the test.', errors={'user_id': 'Required.'})
        fields = clean({**d, 'audience': {'user_ids': [uid]}}, None, request, scheduling=True)
        nid = ObjectId()
        _db().notifications.insert_one({'_id': nid, **fields, 'notification_title': ('[Test] ' + fields['notification_title'])[:120], 'status': 'sending', 'started_at': now(), 'timestamp': now(),
                                        'created_at': now(), 'created_by': admin_name(request), 'test': True, 'promotional': False})
        audit(request, 'notification_test', nid, detail=f"to {uid} via {', '.join(fields['channels'])}")
        start(nid)
        row = _one(nid)
        results = [{'channel': r['channel'], 'status': r['status'], 'error': r.get('error', '')} for r in _db().notification_recipients.find({'notification_id': nid})]
        return ok('Test processed: ' + ', '.join(f"{r['channel']} {r['status']}{' (' + r['error'] + ')' if r['error'] else ''}" for r in results), results=results, notification=row)


def _mask(user, channel, full):
    if user is None:
        return ''
    if channel == 'email':
        return (user.email or '') if full else es.mask_email(user.email or '')
    if channel == 'sms':
        m = str(user.mobile_number or '')
        return m if full else ('******' + m[-4:] if m else '')
    return ''


class ReportView(_N):
    def run(self, request, d):
        n = _get(d)
        rows = list(_db().notification_recipients.find({'notification_id': n['_id']}))
        ids = list({oid(r['user_id']) for r in rows} - {None})
        users = {str(u._id): u for u in User.objects.filter(_id__in=ids)} if ids else {}
        out = [{'recipient': (users[r['user_id']].full_name or 'Unnamed') if r['user_id'] in users else 'Deleted User', 'contact': _mask(users.get(r['user_id']), r['channel'], request.user.is_superuser),
                'channel': r['channel'], 'status': r['status'], 'attempts': r['attempts'], 'sent_at': iso(r.get('sent_at')), 'delivered_at': iso(r.get('delivered_at')),
                'read_at': iso(r.get('read_at')), 'clicked_at': iso(r.get('clicked_at')), 'error': r.get('error', '')} for r in rows]
        if d.get('status'):
            out = [r for r in out if r['status'] == d['status']]
        items, meta = paginate(out, d)
        history = [{'action': a.get('action'), 'actor': a.get('actor_username'), 'detail': a.get('detail'), 'at': iso(a.get('created_at'))}
                   for a in _db().configuration_audit_log.find({'target': str(n['_id'])}).sort('created_at', -1).limit(30)]
        return ok('OK', notification=_one(n['_id']), recipients=items, **meta, history=history)


class AnalyticsView(_N):
    def run(self, request, d):
        today = now().astimezone(IST).date()
        d2, d1 = text(d.get('date_to'), 10) or str(today), text(d.get('date_from'), 10) or str(today - timedelta(days=29))
        rows = [r for r in _db().notification_recipients.find({}) if d1 <= ist_day(r.get('created_at')) <= d2]
        channels, daily = {}, {}
        for r in rows:
            c = channels.setdefault(r['channel'], {'channel': r['channel'], 'total': 0, 'sent': 0, 'delivered': 0, 'failed': 0, 'skipped': 0, 'pending': 0, 'read': 0, 'clicked': 0})
            c['total'] += 1
            c[{'sending': 'pending'}.get(r['status'], r['status'])] += 1
            c['delivered'] += bool(r.get('delivered_at'))
            c['read'] += bool(r.get('read_at'))
            c['clicked'] += bool(r.get('clicked_at'))
            day = ist_day(r.get('created_at'))
            daily[day] = daily.get(day, 0) + (r['status'] == 'sent')
        total = {k: sum(c[k] for c in channels.values()) for k in ('total', 'sent', 'delivered', 'failed', 'skipped', 'pending', 'read', 'clicked')}
        inbox = [r for r in rows if r['channel'] == 'in_app' and r['status'] == 'sent']
        total['unread'] = sum(not r.get('read_at') for r in inbox)
        attempted = total['sent'] + total['failed']
        total['delivery_rate'] = round(100 * total['delivered'] / total['sent'], 1) if total['sent'] else None
        total['success_rate'] = round(100 * total['sent'] / attempted, 1) if attempted else None
        total['read_rate'] = round(100 * sum(bool(r.get('read_at')) for r in inbox) / len(inbox), 1) if inbox else None
        return ok('OK', date_from=d1, date_to=d2, totals=total, channels=list(channels.values()), daily=[{'day': k, 'sent': v} for k, v in sorted(daily.items())])


def _seed_templates():
    c = _db().notification_templates
    if c.count_documents({}) == 0:
        for name, category, title, message in BUILTIN:
            c.insert_one({'name': name, 'category': category, 'title': title, 'message': message, 'channels': ['in_app'], 'builtin': True, 'archived_at': None, 'created_at': now(), 'updated_at': now()})


def _tpl(t):
    return {'_id': str(t['_id']), 'name': t['name'], 'category': t['category'], 'title': t['title'], 'message': t['message'], 'channels': t.get('channels') or ['in_app'],
            'builtin': bool(t.get('builtin')), 'archived': bool(t.get('archived_at')), 'placeholders': sorted(used_placeholders(t['title'], t['message'])), 'updated_at': iso(t.get('updated_at'))}


class TemplateListView(_N):
    def run(self, request, d):
        _seed_templates()
        rows = [_tpl(t) for t in _db().notification_templates.find().sort('name', 1)]
        return ok('OK', templates=[r for r in rows if r['archived'] == truthy(d.get('archived'))])


class TemplateSaveView(_N):
    manage = True

    def run(self, request, d):
        c = _db().notification_templates
        t = c.find_one({'_id': oid(d.get('template_id'))}) if oid(d.get('template_id')) else None
        action = d.get('action')
        if action:
            if t is None:
                raise Refused('Template not found.', 404)
            if action == 'duplicate':
                copy = {**{k: v for k, v in t.items() if k != '_id'}, 'name': f"{t['name'][:70]} (Copy)", 'builtin': False, 'archived_at': None, 'created_at': now(), 'updated_at': now()}
                c.insert_one(copy)
            elif action in ('archive', 'restore'):
                c.update_one({'_id': t['_id']}, {'$set': {'archived_at': now() if action == 'archive' else None, 'updated_at': now()}})
            else:
                raise Refused('Unknown action.')
            audit(request, 'notification_template_' + action, t['_id'], detail=t['name'])
            return ok(f'Template {action}d.')
        errors = {}
        name, title, message, category = text(d.get('name'), 80), str(d.get('title') or '').strip(), str(d.get('message') or '').strip(), d.get('category')
        if len(name) < 3:
            errors['name'] = 'Name the template.'
        elif any(x['name'].lower() == name.lower() and (not t or x['_id'] != t['_id']) for x in c.find({'archived_at': None})):
            errors['name'] = 'Another template has this name.'
        if not 3 <= len(title) <= 120:
            errors['title'] = '3 to 120 characters.'
        if not 3 <= len(message) <= 1000:
            errors['message'] = '3 to 1000 characters.'
        unknown = used_placeholders(title, message) - set(PLACEHOLDERS)
        if unknown or '{{' in PH_RE.sub('', title + message):
            errors['message'] = 'Unknown or malformed placeholder: ' + (', '.join(sorted(unknown)) or '{{ }}')
        if category not in CATEGORIES:
            errors['category'] = 'Choose a category.'
        channels = [x for x in d.get('channels') or ['in_app'] if x in CHANNELS] or ['in_app']
        if errors:
            raise Refused('Please correct the highlighted fields.', errors=errors)
        fields = {'name': name, 'title': title, 'message': message, 'category': category, 'channels': channels, 'updated_at': now()}
        if t:
            c.update_one({'_id': t['_id']}, {'$set': fields})
            tid = t['_id']
        else:
            tid = c.insert_one({**fields, 'builtin': False, 'archived_at': None, 'created_at': now()}).inserted_id
        audit(request, 'notification_template_save', tid, list(fields), name)
        return ok('Template saved.', template=_tpl(c.find_one({'_id': tid})))


class SettingsView(_N):
    def run(self, request, d):
        cfg = get_settings()
        return ok('OK', settings=cfg, channels=channel_status(cfg), viewer={'is_superuser': bool(request.user.is_superuser)})


class SettingsSaveView(_N):
    superuser_only = True

    def run(self, request, d):
        cfg, out, errors = get_settings(), {}, {}
        for k, default in DEFAULTS.items():
            if k not in d:
                continue
            v = d[k]
            if isinstance(default, bool):
                out[k] = truthy(v)
            elif k in INT_LIMITS:
                lo, hi = INT_LIMITS[k]
                if lo <= intval(v, lo - 1) <= hi:
                    out[k] = intval(v)
                else:
                    errors[k] = f'Enter a number from {lo} to {hi}.'
            elif k == 'default_priority':
                out[k] = v if v in PRIORITIES else 'normal'
            elif k in ('quiet_start', 'quiet_end'):
                v = text(v, 5)
                if v and not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', v):
                    errors[k] = 'Use HH:MM.'
                out[k] = v
            else:
                v = text(v, 80)
                if k == 'sms_template_id' and v and not re.fullmatch(r'[A-Za-z0-9_-]+', v):
                    errors[k] = 'Letters, numbers, - and _ only.'
                out[k] = v
        merged = {**cfg, **out}
        if bool(merged['quiet_start']) != bool(merged['quiet_end']):
            errors['quiet_end'] = 'Give both quiet-hour times or neither.'
        if errors:
            raise Refused('Please correct the highlighted settings.', errors=errors)
        _write_row(SETTINGS_KEY, 'notifications', merged, None, admin_name(request))
        changed = [k for k in out if out[k] != cfg[k]]
        audit(request, 'notification_settings', SETTINGS_KEY, changed, '; '.join(f'{k}: {cfg[k]} -> {out[k]}' for k in changed[:5]))
        from . import redis_cache
        redis_cache.bump('settings')
        return ok('Notification settings saved.', settings=merged, channels=channel_status(merged))


# ------------------------------------------------------------------------------------------------------------------ customer inbox
class _Customer(PublicView):
    def user(self, d):
        u = customer(d.get('user_id'))
        if u is None:
            raise Refused('Please log in to see your notifications.', 401, 'login_required')
        return u


def _inbox_rows(uid):
    cfg = get_settings()
    q = {'user_id': uid, 'channel': 'in_app', 'status': 'sent'}
    if cfg['retention_days']:
        q['sent_at'] = {'$gte': now() - timedelta(days=cfg['retention_days'])}
    return list(_db().notification_recipients.find(q).sort('sent_at', -1).limit(200))


class MyNotificationsView(_Customer):
    def run(self, request, d):
        uid = str(self.user(d)._id)
        if not get_settings()['in_app_enabled']:
            return Response({'status': 1, 'notifications': [], 'unread': 0, 'enabled': False})
        rows = _inbox_rows(uid)
        notes = {n['_id']: n for n in _db().notifications.find({'_id': {'$in': [r['notification_id'] for r in rows]}})}
        fresh = [r['_id'] for r in rows if not r.get('delivered_at')]
        if fresh:                                            # the customer's own browser has now received them
            _db().notification_recipients.update_many({'_id': {'$in': fresh}}, {'$set': {'delivered_at': now()}})
        items = []
        for r in rows:
            n = notes.get(r['notification_id']) or {}
            items.append({'id': str(r['_id']), 'title': r.get('title'), 'message': r.get('message'), 'category': n.get('category') or '', 'priority': n.get('priority') or 'normal',
                          'image': media(n.get('image')), 'action_text': n.get('action_text') or '', 'action_url': n.get('action_url') or '', 'time': iso(r.get('sent_at')), 'read': bool(r.get('read_at'))})
        size = 50 if truthy(d.get('all')) else 15
        return Response({'status': 1, 'notifications': items if truthy(d.get('all')) else items[:size], 'unread': sum(not i['read'] for i in items), 'total': len(items), 'enabled': True})


class MarkReadView(_Customer):
    def run(self, request, d):
        uid = str(self.user(d)._id)
        q = {'user_id': uid, 'channel': 'in_app'}
        if not truthy(d.get('all')):
            if not oid(d.get('id')):
                raise Refused('Choose a notification.')
            q['_id'] = oid(d.get('id'))
        c = _db().notification_recipients
        c.update_many({**q, 'read_at': None}, {'$set': {'read_at': now()}})
        if truthy(d.get('clicked')) and '_id' in q:
            c.update_one({**q, 'clicked_at': None}, {'$set': {'clicked_at': now()}})
        return Response({'status': 1, 'unread': sum(not r.get('read_at') for r in _inbox_rows(uid))})


class PreferencesView(_Customer):
    def run(self, request, d):
        u = self.user(d)
        raw = _db().users.find_one({'_id': u._id}, {'notif_prefs': 1, 'promo_opt_in': 1})
        prefs = prefs_of(raw)
        posted = d.get('preferences')
        if isinstance(posted, dict):
            new = {k: truthy(posted.get(k, prefs[k])) for k in ('in_app_promotions', 'email', 'sms', 'push')}
            update = {'notif_prefs': new}
            if 'promo_opt_in' in posted:
                update.update(promo_opt_in=truthy(posted['promo_opt_in']), promo_opt_in_at=now())
            _db().users.update_one({'_id': u._id}, {'$set': update})
            prefs = prefs_of(_db().users.find_one({'_id': u._id}, {'notif_prefs': 1, 'promo_opt_in': 1}))
        return Response({'status': 1, 'preferences': prefs})


ADMIN_ROUTES = (('list', ListView), ('save', SaveView), ('estimate', EstimateView), ('action', ActionView), ('test', TestSendView), ('report', ReportView),
                ('analytics', AnalyticsView), ('templates', TemplateListView), ('templates/save', TemplateSaveView), ('settings', SettingsView), ('settings/save', SettingsSaveView))
CUSTOMER_ROUTES = (('my_notifications', MyNotificationsView), ('my_notifications/read', MarkReadView), ('notification_preferences', PreferencesView))
