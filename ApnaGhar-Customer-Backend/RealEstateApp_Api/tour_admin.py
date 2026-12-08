"""Virtual Tour Management API (Admin panel) and the booking rules shared with the customer tour endpoints.

Same conventions as project_admin / user_admin: DRF Token authentication, authorisation decided here from the authenticated Django
account on every call, JSON {status, message, ...}, and the existing configuration audit log.

STORAGE: the existing `virtual_tour_schedules` collection. The original fields keep their meaning (the customer app and mobile app
read them); everything new is an optional, backward-compatible field. Tour documents are read and written with pymongo because the
new fields (history, notification results ...) are free-form.

STATUS MODEL (no second status column). Stored `status` -> state shown in the Admin panel:
    Pending                      -> pending      (-> rescheduled when reschedule_count > 0)
    Accepted                     -> confirmed
    In Progress / Completed      -> in_progress / completed
    Cancelled / Rejected         -> cancelled
    Expired, or an open tour whose time has passed -> expired
    deleted_at set (soft delete) -> deleted
"Upcoming" is not a status: it is any open tour that has not started yet."""
import logging
import random
import re
import string
import threading
import time as time_mod
from datetime import datetime, timedelta, timezone as dt_tz
from urllib.parse import urlparse

import pytz
import requests
from bson import ObjectId
from django.contrib.auth import get_user_model
from django.db import connection
from django.db.models import Q
from rest_framework.authentication import TokenAuthentication

from . import rbac
from . import config_manager as cm
from . import email_service as es
from .account_guard import is_blocked_now
from .config_manager import ConfigError, _Viewer, _err, _get_row, _ok, _pub, _write_row
from .models import Project, Property, PropertyImage, User

log = logging.getLogger('apnaghar.tour_admin')

IST = pytz.timezone('Asia/Kolkata')
COLLECTION = 'virtual_tour_schedules'
SETTINGS_KEY = 'virtual_tour:settings'
PAGE_SIZES = (10, 25, 50, 100)
PLATFORMS = {'apnaghar': 'ApnaGhar Virtual Tour', 'google_meet': 'Google Meet', 'zoom': 'Zoom', 'teams': 'Microsoft Teams', 'custom': 'Custom Meeting Link'}
PLATFORM_HOSTS = {'google_meet': ('meet.google.com',), 'zoom': ('zoom.us', 'zoom.com'), 'teams': ('teams.microsoft.com', 'teams.live.com')}
STATE_LABEL = {'pending': 'Pending', 'rescheduled': 'Rescheduled', 'confirmed': 'Confirmed', 'in_progress': 'In Progress', 'completed': 'Completed',
               'cancelled': 'Cancelled', 'expired': 'Expired', 'deleted': 'Deleted'}
OPEN_STATES = ('pending', 'rescheduled', 'confirmed')
BUSY_STORED = ('Pending', 'Accepted', 'In Progress')          # stored statuses that occupy a time slot
SCOPES = ('all', 'mine', 'today', 'upcoming', 'pending', 'confirmed', 'in_progress', 'completed', 'cancelled', 'rescheduled', 'expired', 'deleted')
SORTS = ('created_desc', 'created_asc', 'upcoming', 'date_asc', 'date_desc', 'property_asc', 'property_desc', 'customer_asc', 'customer_desc',
         'status_asc', 'status_desc', 'code_asc', 'code_desc', 'admin_asc', 'admin_desc')
REMINDER_POLL_SECONDS = 60
EXPIRY_GRACE_MINUTES = 30

# Defaults reproduce the behaviour that existed before these settings (any day, any time, no limits, no automatic customer messages).
DEFAULTS = {
    'enabled': True, 'default_duration': 30, 'scheduling_days': [0, 1, 2, 3, 4, 5, 6], 'time_slots': [], 'min_advance_minutes': 0, 'max_daily_tours': 0,
    'default_platform': 'apnaghar', 'auto_confirm': False, 'email_notifications': True, 'sms_notifications': False, 'sms_template_id': '',
    'notify_customer_bookings': False, 'reminder_hours_before': 0, 'allow_reschedule': True, 'max_reschedules': 0, 'reschedule_min_notice_minutes': 0,
    'cancel_min_notice_minutes': 0, 'require_cancel_reason': True, 'require_delete_reason': True, 'auto_assign': 'none', 'staff_visibility': 'assigned',
    'staff_can_create': True,
}
INT_LIMITS = {'default_duration': (15, 240), 'min_advance_minutes': (0, 10080), 'max_daily_tours': (0, 1000), 'reminder_hours_before': (0, 168),
              'max_reschedules': (0, 50), 'reschedule_min_notice_minutes': (0, 10080), 'cancel_min_notice_minutes': (0, 10080)}
CHOICES = {'default_platform': tuple(PLATFORMS), 'auto_assign': ('none', 'least_loaded'), 'staff_visibility': ('assigned', 'all')}


class Refused(Exception):
    def __init__(self, message, status=400, code='invalid', errors=None):
        super().__init__(message)
        self.message, self.status, self.code, self.errors = message, status, code, errors


# ------------------------------------------------------------------------------------------------------------------ basics
def _coll():
    connection.ensure_connection()
    return connection.connection[COLLECTION]


def _now():
    return datetime.now(dt_tz.utc)


def _aware(v):
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=dt_tz.utc)
    return None


def _iso(v):
    a = _aware(v)
    return a.isoformat() if a else None


def _oid(v):
    v = str(v or '').strip()
    return ObjectId(v) if ObjectId.is_valid(v) else None


def _text(v, limit):
    return str(v or '').strip()[:limit]


def _truthy(v):
    return v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _media(name):
    n = str(name or '').strip()
    if not n:
        return ''
    return n if n.startswith(('http://', 'https://', '/')) else '/media/' + n


def tour_code(oid):
    return 'VT-' + str(oid)[-8:].upper()


def get_settings():
    try:
        row = _get_row(SETTINGS_KEY)
    except Exception:     # noqa: BLE001
        row = None
    return {**DEFAULTS, **{k: v for k, v in _pub(row).items() if k in DEFAULTS}}


def start_of(doc):
    """schedule_date 'YYYY-MM-DD' + timeslot 'hh:mm' + time_unit AM/PM (India time, as the customer app writes it) -> aware datetime."""
    d, t, u = str(doc.get('schedule_date') or '').strip(), str(doc.get('timeslot') or '').strip(), str(doc.get('time_unit') or '').strip().upper()
    for text, fmt in ((f'{d} {t} {u}', '%Y-%m-%d %I:%M %p'), (f'{d} {t}', '%Y-%m-%d %H:%M')):
        try:
            return IST.localize(datetime.strptime(text, fmt))
        except ValueError:
            continue
    return None


def duration_of(doc, settings=None):
    try:
        n = int(doc.get('duration_minutes') or 0)
    except (TypeError, ValueError):
        n = 0
    return n or (settings or DEFAULTS)['default_duration']


def to_stored_time(start):
    return start.strftime('%Y-%m-%d'), start.strftime('%I:%M'), start.strftime('%p')


def parse_when(date_s, time_s):
    try:
        return IST.localize(datetime.strptime(f'{_text(date_s, 10)} {_text(time_s, 5)}', '%Y-%m-%d %H:%M'))
    except ValueError:
        raise Refused('Choose a valid tour date and time.', errors={'date': 'Choose a valid date and time.'})


def _expiry_of(doc, start):
    return start + timedelta(minutes=max(EXPIRY_GRACE_MINUTES, int(doc.get('duration_minutes') or 0)))


def state_of(doc, now=None):
    if doc.get('deleted_at'):
        return 'deleted'
    stored = str(doc.get('status') or 'Pending')
    if stored in ('Cancelled', 'Rejected'):
        return 'cancelled'
    if stored == 'Completed':
        return 'completed'
    if stored == 'In Progress':
        return 'in_progress'
    if stored == 'Expired':
        return 'expired'
    start = start_of(doc)
    if start and (now or _now()) > _expiry_of(doc, start):
        return 'expired'
    if stored == 'Accepted':
        return 'confirmed'
    return 'rescheduled' if int(doc.get('reschedule_count') or 0) > 0 else 'pending'


def is_upcoming(doc, state=None, now=None):
    start = start_of(doc)
    return bool(start and (state or state_of(doc, now)) in OPEN_STATES and start > (now or _now()))


def expire_due(extra=None):
    """Persist 'Expired' on open tours whose time has passed (the behaviour the customer listing always had)."""
    try:
        c, now = _coll(), _now()
        ids = []
        for d in c.find({'status': {'$in': ['Pending', 'Accepted']}, 'deleted_at': None, **(extra or {})},
                        {'schedule_date': 1, 'timeslot': 1, 'time_unit': 1, 'duration_minutes': 1}):
            s = start_of(d)
            if s and now > _expiry_of(d, s):
                ids.append(d['_id'])
        if ids:
            c.update_many({'_id': {'$in': ids}}, {'$set': {'status': 'Expired', 'updated_at': now}})
    except Exception as e:     # noqa: BLE001
        log.warning('tour expiry skipped: %s', type(e).__name__)


def _event(action, actor, detail='', actor_type='admin'):
    return {'action': action, 'actor': actor, 'actor_type': actor_type, 'detail': _text(detail, 400), 'at': _now()}


# ------------------------------------------------------------------------------------------------------------------ admins
def _admins():
    out = {}
    for u in get_user_model().objects.all():          # boolean filters on auth_user are not supported by the Mongo driver
        if u.is_staff:
            name = ' '.join(x for x in (u.first_name, u.last_name) if x).strip() or u.username
            out[str(u.pk)] = {'id': str(u.pk), 'name': name, 'username': u.username, 'email': u.email or '', 'is_superuser': bool(u.is_superuser),
                              'is_active': bool(u.is_active)}
    return out


def _least_loaded(admins):
    active = [a for a in admins.values() if a['is_active']]
    if not active:
        return ''
    c = _coll()
    return min(active, key=lambda a: (c.count_documents({'assigned_admin_id': a['id'], 'deleted_at': None, 'status': {'$in': list(BUSY_STORED)}}), int(a['id'])))['id']


# ------------------------------------------------------------------------------------------------------------------ rules
def listing_of(tour_type, listing_id):
    oid = _oid(listing_id)
    model = Project if str(tour_type).lower() == 'project' else Property
    return model.objects.filter(_id=oid).first() if oid else None


def _listing_problem(tour_type, listing_id):
    obj = listing_of(tour_type, listing_id)
    label = 'project' if str(tour_type).lower() == 'project' else 'property'
    if obj is None or obj.deleted_at is not None:
        return f'This {label} is no longer available.'
    if (obj.admin_approval or '') != 'Approved':
        return f'This {label} is not published, so tours cannot be booked for it.'
    if label == 'property' and (obj.available_status or '') in ('Sold', 'Rented'):
        return f'This property is already {obj.available_status.lower()}.'
    return None


def _user_problem(user_id, who):
    oid = _oid(user_id)
    u = User.objects.filter(_id=oid).first() if oid else None
    if u is None or u.deleted_at is not None:
        return f'The selected {who} account does not exist or was deleted.'
    if is_blocked_now(u):
        return f'The selected {who} account is blocked.'
    return None


def slot_problems(cfg, start, duration, *, user_id='', owner_id='', property_id='', admin_id='', exclude=None, check_window=True):
    """Every reason this time cannot be booked (empty list = free)."""
    now = _now()
    out = []
    if start <= now:
        return ['The tour date and time must be in the future.']
    end = start + timedelta(minutes=duration)
    if check_window:
        if cfg['min_advance_minutes'] and start < now + timedelta(minutes=cfg['min_advance_minutes']):
            out.append(f"Tours must be booked at least {_span(cfg['min_advance_minutes'])} in advance.")
        if start.weekday() not in cfg['scheduling_days']:
            out.append(f"Tours are not scheduled on {start.strftime('%A')}s.")
        if cfg['time_slots']:
            s_hm, e_hm = start.strftime('%H:%M'), end.strftime('%H:%M') if end.date() == start.date() else '24:00'
            if not any(w['start'] <= s_hm and e_hm <= w['end'] for w in cfg['time_slots']):
                out.append('Tours are only available between ' + ', '.join(f"{w['start']}-{w['end']}" for w in cfg['time_slots']) + ' (IST).')
    q = {'schedule_date': start.strftime('%Y-%m-%d'), 'deleted_at': None, 'status': {'$in': list(BUSY_STORED)}}
    if exclude:
        q['_id'] = {'$ne': exclude}
    same_day = list(_coll().find(q))
    if cfg['max_daily_tours']:
        day_q = {**q, 'status': {'$nin': ['Cancelled', 'Rejected']}}
        if _coll().count_documents(day_q) >= cfg['max_daily_tours']:
            out.append(f"The daily limit of {cfg['max_daily_tours']} tours is already reached for this date.")
    for d in same_day:
        s = start_of(d)
        if not s:
            continue
        if not (start < s + timedelta(minutes=duration_of(d, cfg)) and s < end):
            continue
        code = tour_code(d['_id'])
        if user_id and property_id and d.get('user_id') == user_id and d.get('property_id') == property_id:
            out.append(f'This customer already has a tour for this listing at that time ({code}).')
        elif user_id and user_id in (d.get('user_id'), d.get('property_owner_id')):
            out.append(f'The customer already has another tour at that time ({code}).')
        elif owner_id and owner_id in (d.get('user_id'), d.get('property_owner_id')):
            out.append(f'The owner / builder already has another tour at that time ({code}).')
        elif admin_id and d.get('assigned_admin_id') == admin_id:
            out.append(f'The assigned admin already has another tour at that time ({code}).')
    return list(dict.fromkeys(out))


def _span(minutes):
    if minutes % 1440 == 0:
        return f'{minutes // 1440} day(s)'
    if minutes % 60 == 0:
        return f'{minutes // 60} hour(s)'
    return f'{minutes} minutes'


def reschedule_problem(cfg, doc):
    if not cfg['allow_reschedule']:
        return 'Rescheduling is switched off in Virtual Tour Settings.'
    if cfg['max_reschedules'] and int(doc.get('reschedule_count') or 0) >= cfg['max_reschedules']:
        return f"This tour has already been rescheduled the maximum of {cfg['max_reschedules']} time(s)."
    start = start_of(doc)
    notice = cfg['reschedule_min_notice_minutes']
    if notice and start and start > _now() and start - _now() < timedelta(minutes=notice):
        return f'Rescheduling needs at least {_span(notice)} notice before the tour.'
    return None


def cancel_problem(cfg, doc):
    start = start_of(doc)
    notice = cfg['cancel_min_notice_minutes']
    if notice and start and start > _now() and start - _now() < timedelta(minutes=notice):
        return f'Cancellation needs at least {_span(notice)} notice before the tour.'
    return None


def check_meeting_link(platform, link):
    link = _text(link, 600)
    if not link:
        return ''
    if platform == 'apnaghar':
        raise Refused('ApnaGhar Virtual Tours use the built-in call; remove the meeting link or choose another platform.', errors={'meeting_link': 'Not used for ApnaGhar tours.'})
    p = urlparse(link)
    host = (p.hostname or '').lower()
    ok = p.scheme == 'https' and '.' in host and not p.username and not re.search(r'\s', link)
    if ok and platform in PLATFORM_HOSTS:
        ok = any(host == h or host.endswith('.' + h) for h in PLATFORM_HOSTS[platform]) and len(p.path.strip('/')) > 0
    if not ok:
        want = ' or '.join(PLATFORM_HOSTS.get(platform, ())) or 'any https:// address'
        raise Refused(f'Enter a valid {PLATFORMS[platform]} link ({want}, starting with https://).', errors={'meeting_link': 'Invalid meeting link.'})
    return link


# ------------------------------------------------------------------------------------------------------------------ notifications
EVENTS = {
    'scheduled': ('Virtual tour scheduled', 'Your virtual tour has been scheduled. The details are below.'),
    'confirmed': ('Virtual tour confirmed', 'Your virtual tour is confirmed. We look forward to showing you around.'),
    'rescheduled': ('Virtual tour rescheduled', 'Your virtual tour has a new date and time.'),
    'reminder': ('Virtual tour reminder', 'This is a reminder of your upcoming virtual tour.'),
    'cancelled': ('Virtual tour cancelled', 'Your virtual tour has been cancelled.'),
    'completed': ('Virtual tour completed', 'Thank you for taking the virtual tour.'),
}


def _instructions(event, platform):
    if event == 'cancelled':
        return 'You can book a new tour from the listing page at any time.'
    if event == 'completed':
        return 'If you would like to know more or visit in person, reply to this e-mail.'
    if platform == 'apnaghar':
        return 'Please join from the ApnaGhar mobile app a few minutes before the start time.'
    return 'Please open the meeting link a few minutes early and check your camera and microphone.'


def _listing_name(doc):
    obj = listing_of(doc.get('tour_type'), doc.get('property_id'))
    if obj is None:
        return 'Property Unavailable'
    return (getattr(obj, 'project_name', '') if str(doc.get('tour_type')).lower() == 'project' else getattr(obj, 'property_name', '')) or 'Listing'


def _send_email(doc, user, event, property_name):
    email = (user.email or '').strip().lower()
    if not es.valid_email(email):
        return False, 'no_email_address', ''
    start = start_of(doc)
    platform = doc.get('meeting_platform') or 'apnaghar'
    title, message = EVENTS[event]
    link = doc.get('meeting_link') or ''
    join = link if link and event not in ('cancelled', 'completed') else ('ApnaGhar mobile app' if platform == 'apnaghar' else ('Will be shared shortly' if event not in ('cancelled', 'completed') else '-'))
    ok, error = es.send_template(email, 'virtual_tour_update', {
        'user_name': (user.full_name or '').strip() or 'there', 'event_title': title, 'event_message': message, 'property_name': property_name,
        'tour_date': start.strftime('%A, %d %B %Y') if start else str(doc.get('schedule_date')),
        'tour_time': (start.strftime('%I:%M %p') + ' IST') if start else f"{doc.get('timeslot')} {doc.get('time_unit')}",
        'platform': PLATFORMS.get(platform, platform), 'join_info': join, 'instructions': _instructions(event, platform),
    }, 'en', email_type='virtual_tour_' + event, user_id=str(user._id))
    return ok, error, es.mask_email(email)


def _send_sms(cfg, doc, user, property_name):
    """MSG91 Flow with the tour template configured in Virtual Tour Settings, authenticated with the Admin's existing SMS provider."""
    mobile = re.sub(r'\D', '', str(user.mobile_number or user.unverified_mobile or ''))[-10:]
    if len(mobile) != 10:
        return False, 'no_mobile_number', ''
    masked = '******' + mobile[-4:]
    try:
        otp = cm.get_otp_config()
    except ConfigError:
        otp = None
    if not otp or not otp.get('enabled') or not otp.get('api_key'):
        return False, 'sms_provider_not_configured', masked
    if not cfg['sms_template_id']:
        return False, 'sms_template_not_configured', masked
    start = start_of(doc)
    cc = str((user.country_code if user.mobile_number else user.unverified_country_code) or '+91').replace('+', '')
    payload = {'template_id': cfg['sms_template_id'], 'recipients': [{
        'mobiles': cc + mobile, 'name': (user.full_name or 'Customer')[:30], 'property': property_name[:30],
        'date': start.strftime('%d %b %Y') if start else '', 'time': start.strftime('%I:%M %p') if start else ''}]}
    try:
        r = requests.post(otp.get('base_url') or cm.Msg91FlowAdapter.DEFAULT_URL, json=payload,
                          headers={'authkey': otp['api_key'], 'Content-Type': 'application/json'}, timeout=(3, 10))
        body = r.json()
    except (requests.RequestException, ValueError) as e:
        log.warning('tour sms failed: %s', type(e).__name__)
        return False, 'sms_provider_unreachable', masked
    ok = r.status_code == 200 and str(body.get('type', '')).lower() == 'success'
    return ok, '' if ok else 'sms_rejected_by_provider', masked


ERROR_TEXT = {
    'service_disabled': 'e-mail is not configured or is disabled', 'template_disabled': 'the e-mail template is disabled',
    'no_email_address': 'the customer has no e-mail address', 'no_mobile_number': 'the customer has no mobile number',
    'sms_provider_not_configured': 'no SMS provider is configured', 'sms_template_not_configured': 'no tour SMS template ID is configured',
    'sms_provider_unreachable': 'the SMS provider could not be reached', 'sms_rejected_by_provider': 'the SMS provider rejected the message',
    'switched_off': 'this channel is switched off in Virtual Tour Settings', 'customer_unavailable': 'the customer account no longer exists',
}


def notify(doc, event, *, email=False, sms=False, cfg=None, actor='system'):
    """Sends synchronously and records the REAL provider result on the tour. Returns the list of results."""
    cfg = cfg or get_settings()
    wanted = [c for c, on in (('email', email), ('sms', sms)) if on]
    if not wanted:
        return []
    oid = _oid(doc.get('user_id'))
    user = User.objects.filter(_id=oid, deleted_at__isnull=True).first() if oid else None
    name = _listing_name(doc)
    results = []
    for channel in wanted:
        ok, error, to = False, '', ''
        try:
            if not cfg['email_notifications' if channel == 'email' else 'sms_notifications']:
                error = 'switched_off'
            elif user is None:
                error = 'customer_unavailable'
            elif channel == 'email':
                ok, error, to = _send_email(doc, user, event, name)
            else:
                ok, error, to = _send_sms(cfg, doc, user, name)
        except Exception as e:     # noqa: BLE001 - a notification problem never undoes the saved change
            log.error('tour notification failed: %s', type(e).__name__)
            error = 'unexpected_error'
        results.append({'channel': channel, 'event': event, 'ok': ok, 'error': error, 'message': '' if ok else ERROR_TEXT.get(error, f'delivery failed ({error})'),
                        'recipient': to, 'at': _now(), 'by': actor})
    _coll().update_one({'_id': doc['_id']}, {'$push': {'notifications': {'$each': results}}})
    return results


def send_due_reminders():
    cfg = get_settings()
    hours = cfg['reminder_hours_before']
    if not (cfg['enabled'] and hours):
        return 0
    c, now, sent = _coll(), _now(), 0
    for doc in c.find({'status': 'Accepted', 'deleted_at': None}):
        start = start_of(doc)
        if not (start and now < start <= now + timedelta(hours=hours)):
            continue
        key = start.isoformat()
        if c.update_one({'_id': doc['_id'], 'reminder_sent_for': {'$ne': key}}, {'$set': {'reminder_sent_for': key}}).modified_count != 1:
            continue                                  # another worker claimed it
        res = notify(doc, 'reminder', email=cfg['email_notifications'], sms=cfg['sms_notifications'], cfg=cfg, actor='automatic reminder')
        c.update_one({'_id': doc['_id']}, {'$push': {'history': _event('reminder', 'system', _summary(res) or 'No notification channel is enabled.', 'system')}})
        sent += 1
    return sent


def start_reminder_worker():
    def loop():
        while True:
            time_mod.sleep(REMINDER_POLL_SECONDS)
            try:
                send_due_reminders()
            except Exception as e:     # noqa: BLE001
                log.warning('reminder run failed: %s', type(e).__name__)
            finally:
                connection.close()
    threading.Thread(target=loop, daemon=True, name='tour-reminders').start()


def _summary(results):
    return '; '.join(f"{r['channel']}: {'accepted by provider' if r['ok'] else 'not sent - ' + r['message']}" for r in results)


# ------------------------------------------------------------------------------------------------------------------ customer endpoint hooks
def check_customer_booking(data):
    """Rules for the public add_virtual_tour_schedule endpoint. Returns a message for the customer, or None."""
    cfg = get_settings()
    if not cfg['enabled']:
        return 'Virtual tour booking is currently unavailable.'
    tour_type = 'Project' if str(data.get('tour_type') or '').lower() == 'project' else 'Property'
    start = start_of(data)
    if start is None:
        return 'Choose a valid tour date and time.'
    from .site_config import values as general_settings          # General Settings > limits (0 = no limit)
    cap = int(general_settings().get('max_open_tours') or 0)
    if cap and _coll().count_documents({'user_id': str(data.get('user_id') or ''), 'deleted_at': None, 'status': {'$in': list(BUSY_STORED)}}) >= cap:
        return f'You can have at most {cap} open virtual tour booking(s) at a time.'
    problem = _user_problem(data.get('user_id'), 'customer') or _listing_problem(tour_type, data.get('property_id'))
    if problem:
        return problem
    problems = slot_problems(cfg, start, cfg['default_duration'], user_id=str(data.get('user_id') or ''), owner_id=str(data.get('property_owner_id') or ''),
                             property_id=str(data.get('property_id') or ''))
    return problems[0] if problems else None


def after_customer_booking(tour_id):
    try:
        cfg = get_settings()
        oid = _oid(tour_id)
        doc = _coll().find_one({'_id': oid})
        if not doc:
            return
        set_ = {'duration_minutes': cfg['default_duration'], 'meeting_platform': 'apnaghar', 'source': 'customer'}
        events = [_event('booked', 'customer', 'Booked from the ApnaGhar website / app.', 'customer')]
        if cfg['auto_confirm']:
            set_.update(status='Accepted', confirmed_at=_now())
            events.append(_event('confirmed', 'system', 'Automatic confirmation.', 'system'))
        if cfg['auto_assign'] == 'least_loaded':
            admins = _admins()
            aid = _least_loaded(admins)
            if aid:
                set_['assigned_admin_id'] = aid
                events.append(_event('assigned', 'system', f"Automatically assigned to {admins[aid]['name']}.", 'system'))
        _coll().update_one({'_id': oid}, {'$set': set_, '$push': {'history': {'$each': events}}})
        if cfg['notify_customer_bookings']:
            doc.update(set_)
            event = 'confirmed' if cfg['auto_confirm'] else 'scheduled'
            threading.Thread(target=notify, args=(doc, event), kwargs={'email': cfg['email_notifications'], 'sms': cfg['sms_notifications'], 'cfg': cfg}, daemon=True).start()
    except Exception as e:     # noqa: BLE001 - the booking itself is already saved
        log.error('post-booking step failed: %s', type(e).__name__)


def customer_change_problem(tour_id, new_status=None, new_when=None):
    """Rules for the public update_tour_status / reschedule_virtual_tour endpoints. Returns (message, http_status) or None."""
    doc = _coll().find_one({'_id': _oid(tour_id)}) if _oid(tour_id) else None
    if doc is None:
        return None                                   # the view answers "not found" itself
    if doc.get('deleted_at'):
        return 'Tour schedule not found', 404
    if doc.get('status') in ('Completed', 'Cancelled', 'In Progress'):
        return f"This tour is {doc['status'].lower()} and can no longer be changed.", 409
    cfg = get_settings()
    if new_when is not None:
        problem = reschedule_problem(cfg, doc)
        if problem:
            return problem, 409
        merged = {**doc, **{k: v for k, v in new_when.items() if v}}
        start = start_of(merged)
        if start is None:
            return 'Choose a valid tour date and time.', 400
        problems = slot_problems(cfg, start, duration_of(doc, cfg), user_id=doc.get('user_id', ''), owner_id=doc.get('property_owner_id', ''),
                                 property_id=doc.get('property_id', ''), admin_id=doc.get('assigned_admin_id', ''), exclude=doc['_id'])
        if problems:
            return problems[0], 409
    if new_status == 'Rejected' and doc.get('status') == 'Accepted':
        problem = cancel_problem(cfg, doc)
        if problem:
            return problem, 409
    return None


def after_customer_change(tour_id, action, detail, count_reschedule=False):
    try:
        upd = {'$push': {'history': _event(action, 'customer / owner', detail, 'customer')}}
        if count_reschedule:
            upd['$inc'] = {'reschedule_count': 1}
            upd['$set'] = {'rescheduled_at': _now()}
        _coll().update_one({'_id': _oid(tour_id)}, upd)
    except Exception as e:     # noqa: BLE001
        log.warning('tour history write failed: %s', type(e).__name__)


def is_admin_request(request):
    try:
        found = TokenAuthentication().authenticate(request)
    except Exception:     # noqa: BLE001
        return False
    return bool(found and found[0].is_active and found[0].is_staff)


# ------------------------------------------------------------------------------------------------------------------ permissions
def can_see(user, doc, cfg):
    return bool(user.is_superuser or cfg['staff_visibility'] == 'all' or doc.get('assigned_admin_id') == str(user.pk))


def allowed_actions(user, doc, cfg, state=None):
    state = state or state_of(doc)
    sup = bool(user.is_superuser)
    if not can_see(user, doc, cfg):
        return []
    if state == 'deleted':
        return ['view'] + (['restore'] if sup else [])
    start, now = start_of(doc), _now()
    a = ['view', 'edit']
    if state in ('pending', 'rescheduled') and start and start > now:
        a.append('confirm')
    if sup:
        a.append('assign')
    if state in OPEN_STATES + ('expired',):
        a.append('reschedule')
    if state == 'confirmed' and start and start - timedelta(minutes=15) <= now:
        a.append('start')
    if state in ('confirmed', 'in_progress', 'expired') and start and start <= now:
        a.append('complete')
    if state in OPEN_STATES + ('in_progress', 'confirmed') and doc.get('meeting_link'):
        a += ['join', 'copy_link']
    if is_upcoming(doc, state, now):
        a.append('remind')
    if state in OPEN_STATES + ('in_progress',):
        a.append('cancel')
    if sup:
        a.append('delete')
        return a
    held = rbac.permissions_for(user)          # a Staff Admin only sees the actions the account may perform
    need = {'view': 'view', 'join': 'view', 'copy_link': 'view', 'confirm': 'approve', 'cancel': 'reject'}
    return [x for x in a if f"virtual_tours.{need.get(x, 'edit')}" in held]


# ------------------------------------------------------------------------------------------------------------------ rows
def _user_card(uid, users):
    u = users.get(str(uid or ''))
    if u is None:
        return {'id': str(uid or ''), 'available': False, 'removed': True, 'name': 'Deleted User', 'email': '', 'mobile': '', 'user_type': '', 'image': ''}
    mobile = str(u.mobile_number or u.unverified_mobile or '').strip()
    cc = (u.country_code if u.mobile_number else u.unverified_country_code) or '+91'
    try:
        image = u.profile_image.url if u.profile_image and u.profile_image.name else ''
    except Exception:     # noqa: BLE001
        image = ''
    return {'id': str(u._id), 'available': True, 'removed': u.deleted_at is not None, 'name': u.full_name or 'Unnamed user', 'email': u.email or '',
            'mobile': f'{cc} {mobile}' if mobile else '', 'user_type': u.user_type or '', 'image': image}


def _listing_card(doc, listings, images):
    kind = 'Project' if str(doc.get('tour_type')).lower() == 'project' else 'Property'
    lid = str(doc.get('property_id') or '')
    o = listings.get((kind, lid))
    if o is None:
        return {'id': lid, 'kind': kind, 'available': False, 'removed': True, 'name': f'{kind} Unavailable', 'type': '', 'city': '', 'location': '', 'image': ''}
    if kind == 'Project':
        name, ptype = o.project_name, o.property_category_type or o.building_type or ''
    else:
        name, ptype = o.property_name, o.property_type or o.property_category_type or ''
    location = ', '.join(x for x in (o.address_area, o.city_name) if x) or (o.address or '')
    return {'id': lid, 'kind': kind, 'available': True, 'removed': o.deleted_at is not None, 'name': name or f'Unnamed {kind.lower()}', 'type': ptype,
            'city': (o.city_name or '').strip(), 'location': location, 'image': _media(str(o.cover_image or '')) or images.get(lid, '')}


def _context(docs):
    uids = {_oid(d.get(k)) for d in docs for k in ('user_id', 'property_owner_id')} - {None}
    users = {str(u._id): u for u in User.objects.filter(_id__in=list(uids))} if uids else {}
    listings = {}
    for kind, model in (('Property', Property), ('Project', Project)):
        ids = list({_oid(d.get('property_id')) for d in docs if (str(d.get('tour_type')).lower() == 'project') == (kind == 'Project')} - {None})
        if ids:
            listings.update({(kind, str(o._id)): o for o in model.objects.filter(_id__in=ids)})
    images = {}
    need = [ObjectId(lid) for (kind, lid), o in listings.items() if kind == 'Property' and not str(o.cover_image or '')]
    if need:
        try:
            for im in PropertyImage.objects.filter(property_id__in=need):
                images.setdefault(str(im.property_id), _media(str(im.image)))
        except Exception as e:     # noqa: BLE001 - a missing thumbnail is not an error
            log.info('thumbnails skipped: %s', type(e).__name__)
    return users, listings, images


def build_rows(docs, request_user, cfg):
    users, listings, images = _context(docs)
    admins = _admins()
    now = _now()
    rows = []
    for d in docs:
        state = state_of(d, now)
        aid = str(d.get('assigned_admin_id') or '')
        admin = admins.get(aid)
        start = start_of(d)
        platform = d.get('meeting_platform') or 'apnaghar'
        rows.append({
            '_id': str(d['_id']), 'code': tour_code(d['_id']), 'state': state, 'state_label': STATE_LABEL[state], 'upcoming': is_upcoming(d, state, now),
            'stored_status': d.get('status') or '', 'tour_type': d.get('tour_type') or 'Property', 'schedule_date': d.get('schedule_date') or '',
            'time_text': f"{d.get('timeslot') or ''} {d.get('time_unit') or ''}".strip(), 'start_at': start.isoformat() if start else None,
            'time_24': start.strftime('%H:%M') if start else '', 'duration': duration_of(d, cfg), 'platform': platform, 'platform_label': PLATFORMS.get(platform, platform),
            'meeting_link': d.get('meeting_link') or '', 'property': _listing_card(d, listings, images), 'customer': _user_card(d.get('user_id'), users),
            'owner': _user_card(d.get('property_owner_id'), users),
            'assigned_admin': ({'id': aid, 'name': admin['name']} if admin else ({'id': aid, 'name': 'Deleted Admin'} if aid else None)),
            'created_at': _iso(d.get('created_at') or d.get('timestamp')), 'updated_at': _iso(d.get('updated_at')), 'deleted_at': _iso(d.get('deleted_at')),
            'source': d.get('source') or 'customer', 'reschedule_count': int(d.get('reschedule_count') or 0),
            'actions': allowed_actions(request_user, d, cfg, state),
        })
    return rows


def _visible_rows(request, cfg):
    expire_due()
    q = {}
    if not request.user.is_superuser and cfg['staff_visibility'] != 'all':
        q['assigned_admin_id'] = str(request.user.pk)
    return build_rows(list(_coll().find(q, {'agora_token': 0})), request.user, cfg)


def _today():
    return _now().astimezone(IST).strftime('%Y-%m-%d')


def _in_scope(r, scope, me):
    if scope == 'deleted':
        return r['state'] == 'deleted'
    if r['state'] == 'deleted':
        return False
    if scope == 'all':
        return True
    if scope == 'mine':
        return bool(r['assigned_admin'] and r['assigned_admin']['id'] == me)
    if scope == 'today':
        return r['schedule_date'] == _today() and r['state'] != 'cancelled'
    if scope == 'upcoming':
        return r['upcoming']
    return r['state'] == scope


def filtered(request, cfg):
    d = request.data
    me = str(request.user.pk)
    scope = str(d.get('scope') or 'all')
    scope = scope if scope in SCOPES else 'all'
    rows = [r for r in _visible_rows(request, cfg) if _in_scope(r, scope, me)]
    s = _text(d.get('search'), 120).lower()
    if s:
        digits = re.sub(r'\D', '', s) if re.fullmatch(r'[\d\s+\-()]+', s) else ''

        def hit(r):
            blob = ' '.join([r['code'], r['_id'], r['property']['name'], r['property']['id']] +
                            [r[k][f] for k in ('customer', 'owner') for f in ('name', 'email', 'mobile')]).lower()
            return s in blob or (len(digits) >= 4 and any(digits in re.sub(r'\D', '', r[k]['mobile']) for k in ('customer', 'owner')))
        rows = [r for r in rows if hit(r)]
    city, ptype = _text(d.get('city'), 80).lower(), _text(d.get('property_type'), 80).lower()
    if city:
        rows = [r for r in rows if r['property']['city'].lower() == city]
    if ptype:
        rows = [r for r in rows if r['property']['type'].lower() == ptype]
    status = _text(d.get('status'), 20)
    if status in STATE_LABEL:
        rows = [r for r in rows if r['state'] == status]
    elif status == 'upcoming':
        rows = [r for r in rows if r['upcoming']]
    platform = _text(d.get('platform'), 20)
    if platform in PLATFORMS:
        rows = [r for r in rows if r['platform'] == platform]
    admin = _text(d.get('assigned_admin'), 20)
    if admin == 'unassigned':
        rows = [r for r in rows if not r['assigned_admin']]
    elif admin:
        rows = [r for r in rows if r['assigned_admin'] and r['assigned_admin']['id'] == admin]
    d1, d2 = _text(d.get('date_from'), 10), _text(d.get('date_to'), 10)
    if d1:
        rows = [r for r in rows if r['schedule_date'] >= d1]
    if d2:
        rows = [r for r in rows if r['schedule_date'] <= d2]
    sort = str(d.get('sort') or 'created_desc')
    sort = sort if sort in SORTS else 'created_desc'
    if sort == 'upcoming':          # soonest upcoming first, then everything else newest first
        up = sorted((r for r in rows if r['upcoming']), key=lambda r: r['start_at'] or '')
        rest = sorted((r for r in rows if not r['upcoming']), key=lambda r: r['start_at'] or '', reverse=True)
        return up + rest
    field, direction = sort.rsplit('_', 1)
    keys = {'created': lambda r: r['created_at'] or '', 'date': lambda r: r['start_at'] or '', 'property': lambda r: r['property']['name'].lower(),
            'customer': lambda r: r['customer']['name'].lower(), 'status': lambda r: r['state_label'], 'code': lambda r: r['code'],
            'admin': lambda r: (r['assigned_admin'] or {}).get('name', '').lower()}
    return sorted(rows, key=keys[field], reverse=direction == 'desc')


# ------------------------------------------------------------------------------------------------------------------ views
class _Tour(_Viewer):
    """Every staff account may call; each handler then applies the per-tour rules."""
    superuser_only = False

    def post(self, request):
        try:
            if self.superuser_only and not request.user.is_superuser:
                raise Refused('Only a Super Admin can do this.', 403, 'forbidden')
            return self.run(request, request.data, get_settings())
        except Refused as e:
            return _err(e.message, e.status, code=e.code, **({'errors': e.errors} if e.errors else {}))
        except ConfigError as e:
            return _err(str(e), 409, code='config')
        except Exception:     # noqa: BLE001
            log.exception('virtual tour request failed')
            return _err('The request could not be completed. Please try again.', 500, code='server_error')

    def run(self, request, d, cfg):
        raise NotImplementedError


def _load(request, cfg, action=None):
    expire_due({'_id': _oid(request.data.get('tour_id'))})
    doc = _coll().find_one({'_id': _oid(request.data.get('tour_id'))}) if _oid(request.data.get('tour_id')) else None
    if doc is None:
        raise Refused('Tour not found.', 404, 'not_found')
    if not can_see(request.user, doc, cfg):
        raise Refused('This tour is not assigned to you.', 403, 'forbidden')
    if action and action not in allowed_actions(request.user, doc, cfg):
        sup_only = action in ('assign', 'delete', 'restore') and not request.user.is_superuser
        raise Refused('Only a Super Admin can do this.' if sup_only else f"This action is not available for a {STATE_LABEL[state_of(doc)].lower()} tour.",
                      403 if sup_only else 409, 'forbidden' if sup_only else 'invalid_state')
    return doc


def _actor(request):
    return str(request.user.username)


def _save(request, doc, set_, action, detail='', unset=None, inc=None, expect_status=True):
    """Write + history + audit. `expect_status` refuses the write if someone else changed the status meanwhile."""
    set_ = {**set_, 'updated_at': _now()}
    upd = {'$set': set_, '$push': {'history': _event(action, _actor(request), detail)}}
    if unset:
        upd['$unset'] = {k: '' for k in unset}
    if inc:
        upd['$inc'] = inc
    q = {'_id': doc['_id']}
    if expect_status:
        q['status'] = doc.get('status')
    if _coll().update_one(q, upd).matched_count != 1:
        raise Refused('This tour was changed by someone else just now. Refresh and try again.', 409, 'conflict')
    cm.audit(request, 'virtual_tour_' + action, tour_code(doc['_id']), fields=[k for k in set_ if k != 'updated_at'], detail=_text(detail, 280))
    return _coll().find_one({'_id': doc['_id']})


def _done(request, cfg, doc, message, notifications=()):
    failed = [r for r in notifications if not r['ok']]
    sent = [r for r in notifications if r['ok']]
    if sent:
        message += ' ' + ', '.join(r['channel'] for r in sent) + ' notification accepted by the provider.'
    warning = ' '.join(f"{r['channel'].upper()} was NOT sent: {r['message']}." for r in failed)
    return _ok(message, warning=warning, notifications=[{**r, 'at': _iso(r['at'])} for r in notifications], tour=build_rows([doc], request.user, cfg)[0])


def _notify_from(request, d, cfg, doc, event):
    return notify(doc, event, email=_truthy(d.get('send_email')), sms=_truthy(d.get('send_sms')), cfg=cfg, actor=_actor(request))


class TourListView(_Tour):
    def run(self, request, d, cfg):
        rows = filtered(request, cfg)
        try:
            size = int(d.get('page_size') or 10)
            page = int(d.get('page') or 1)
        except (TypeError, ValueError):
            size, page = 10, 1
        size = size if size in PAGE_SIZES else 10
        pages = max(1, -(-len(rows) // size))
        page = min(max(1, page), pages)
        return _ok('OK', tours=rows[(page - 1) * size: page * size], total=len(rows), page=page, pages=pages, page_size=size)


class TourStatsView(_Tour):
    def run(self, request, d, cfg):
        rows = _visible_rows(request, cfg)
        me = str(request.user.pk)
        stats = {s: sum(_in_scope(r, s, me) for r in rows) for s in SCOPES}
        stats['total'] = stats['all']
        live = [r for r in rows if r['state'] != 'deleted']
        admins = _admins()
        sup = bool(request.user.is_superuser)
        return _ok('OK', stats=stats,
                   options={'cities': sorted({r['property']['city'] for r in live if r['property']['city']}),
                            'property_types': sorted({r['property']['type'] for r in live if r['property']['type']}),
                            'platforms': [{'value': k, 'label': v} for k, v in PLATFORMS.items()],
                            'admins': [{'id': a['id'], 'name': a['name'], 'is_superuser': a['is_superuser']} for a in admins.values()
                                       if a['is_active'] and (sup or a['id'] == me)]},
                   viewer={'id': me, 'username': request.user.username, 'is_superuser': sup,
                           'can_create': bool(cfg['enabled'] and rbac.has(request.user, 'virtual_tours.create')), 'sees_all': bool(sup or cfg['staff_visibility'] == 'all')},
                   settings=cfg, email_configured=es.email_available(), timezone='Asia/Kolkata')


class TourDetailView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg)
        row = build_rows([doc], request.user, cfg)[0]
        history = [{**h, 'at': _iso(h.get('at'))} for h in doc.get('history') or []]
        if not any(h['action'] in ('booked', 'created') for h in history):      # records made before history existed: their own creation time
            history.insert(0, {'action': 'booked', 'actor': 'customer', 'actor_type': 'customer', 'detail': '', 'at': row['created_at']})
        row.update(customer_message=doc.get('customer_message') or '', admin_notes=doc.get('admin_notes') or '', cancellation_reason=doc.get('cancellation_reason') or '',
                   delete_reason=doc.get('delete_reason') or '', channel_name=doc.get('channel_name') or '', created_by=doc.get('created_by') or '',
                   history=list(reversed(history)), notifications=[{**n, 'at': _iso(n.get('at'))} for n in reversed(doc.get('notifications') or [])])
        return _ok('OK', tour=row)


def _duration_from(d, fallback):
    if d.get('duration') in (None, ''):
        return fallback
    try:
        n = int(d.get('duration'))
    except (TypeError, ValueError):
        n = 0
    if not 15 <= n <= 240:
        raise Refused('Duration must be between 15 and 240 minutes.', errors={'duration': '15 to 240 minutes.'})
    return n


def _admin_choice(aid):
    admins = _admins()
    if aid and (aid not in admins or not admins[aid]['is_active']):
        raise Refused('Choose an active admin account.', errors={'assigned_admin_id': 'Unknown admin.'})
    return admins


class TourCreateView(_Tour):
    def run(self, request, d, cfg):
        sup = bool(request.user.is_superuser)
        if not cfg['enabled']:
            raise Refused('The Virtual Tour service is disabled in Virtual Tour Settings.', 409, 'disabled')
        if not rbac.has(request.user, 'virtual_tours.create'):
            raise Refused('Staff admins are not allowed to schedule tours.', 403, 'forbidden')
        errors = {}
        tour_type = 'Project' if str(d.get('tour_type')).lower() == 'project' else 'Property'
        listing_id, customer_id = _text(d.get('listing_id'), 24), _text(d.get('customer_id'), 24)
        platform = _text(d.get('platform'), 20) or cfg['default_platform']
        for key, value, label in (('listing_id', listing_id, 'a property or project'), ('customer_id', customer_id, 'a customer'),
                                  ('date', d.get('date'), 'a tour date'), ('time', d.get('time'), 'a tour time')):
            if not value:
                errors[key] = f'Select {label}.'
        if platform not in PLATFORMS:
            errors['platform'] = 'Choose a meeting platform.'
        if errors:
            raise Refused('Please complete the required fields.', errors=errors)
        problem = _listing_problem(tour_type, listing_id)
        if problem:
            raise Refused(problem, errors={'listing_id': problem})
        owner_id = _text(d.get('owner_id'), 24) or str(listing_of(tour_type, listing_id).user_id or '')
        for key, uid, who in (('customer_id', customer_id, 'customer'), ('owner_id', owner_id, 'owner / builder')):
            problem = _user_problem(uid, who)
            if problem:
                raise Refused(problem, errors={key: problem})
        if customer_id == owner_id:
            raise Refused('The customer and the owner / builder must be different people.', errors={'customer_id': 'Same as the owner.'})
        aid = _text(d.get('assigned_admin_id'), 20)
        admins = _admin_choice(aid)
        if not sup:
            if aid and aid != str(request.user.pk):
                raise Refused('Only a Super Admin can assign a tour to someone else.', 403, 'forbidden')
            aid = str(request.user.pk)
        elif not aid and cfg['auto_assign'] == 'least_loaded':
            aid = _least_loaded(admins)
        start = parse_when(d.get('date'), d.get('time'))
        duration = _duration_from(d, cfg['default_duration'])
        link = check_meeting_link(platform, d.get('meeting_link'))
        if platform == 'custom' and not link:
            raise Refused('Enter the meeting link.', errors={'meeting_link': 'Required for a custom meeting.'})
        problems = slot_problems(cfg, start, duration, user_id=customer_id, owner_id=owner_id, property_id=listing_id, admin_id=aid)
        if problems:
            raise Refused(' '.join(problems), 409, 'slot_unavailable', errors={'time': problems[0]})
        oid, channel, token = ObjectId(), '', ''
        if platform == 'apnaghar':          # the existing in-app (Agora) integration
            from .views import build_agora_token
            rnd = ''.join(random.SystemRandom().choice(string.hexdigits.lower()[:16]) for _ in range(24))
            channel = f'{tour_type.lower()}_{rnd}_virtual_tour'
            token = build_agora_token(channel)
        confirm = cfg['auto_confirm'] and (platform == 'apnaghar' or bool(link))
        date_s, slot, unit = to_stored_time(start)
        now = _now()
        doc = {'_id': oid, 'user_id': customer_id, 'property_owner_id': owner_id, 'property_id': listing_id, 'agora_token': token, 'channel_name': channel,
               'schedule_date': date_s, 'timeslot': slot, 'time_unit': unit, 'status': 'Accepted' if confirm else 'Pending', 'tour_type': tour_type,
               'timestamp': now, 'created_at': now, 'updated_at': now, 'deleted_at': None, 'duration_minutes': duration, 'meeting_platform': platform,
               'meeting_link': link, 'customer_message': _text(d.get('customer_message'), 1000), 'admin_notes': _text(d.get('admin_notes'), 2000),
               'assigned_admin_id': aid, 'source': 'admin', 'created_by': _actor(request),
               'history': [_event('created', _actor(request), f"Scheduled from the Admin panel{' and automatically confirmed' if confirm else ''}.")]}
        if confirm:
            doc['confirmed_at'] = now
        _coll().insert_one(doc)
        cm.audit(request, 'virtual_tour_create', tour_code(oid), fields=['schedule'], detail=f'{tour_type} tour on {date_s} {slot} {unit}')
        results = _notify_from(request, d, cfg, doc, 'confirmed' if confirm else 'scheduled')
        return _done(request, cfg, _coll().find_one({'_id': oid}), f'Tour {tour_code(oid)} scheduled.', results)


class TourUpdateView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'edit')
        platform = _text(d.get('platform'), 20) or doc.get('meeting_platform') or 'apnaghar'
        if platform not in PLATFORMS:
            raise Refused('Choose a meeting platform.', errors={'platform': 'Unknown platform.'})
        state = state_of(doc)
        link = check_meeting_link(platform, d.get('meeting_link') if 'meeting_link' in d else ('' if platform == 'apnaghar' else doc.get('meeting_link')))
        if state in ('confirmed', 'in_progress') and platform != 'apnaghar' and not link:
            raise Refused('A confirmed tour needs a meeting link.', errors={'meeting_link': 'Required.'})
        duration = _duration_from(d, duration_of(doc, cfg))
        if state in OPEN_STATES and duration > duration_of(doc, cfg) and is_upcoming(doc, state):
            problems = slot_problems(cfg, start_of(doc), duration, user_id=doc.get('user_id'), owner_id=doc.get('property_owner_id'), property_id=doc.get('property_id'),
                                     admin_id=doc.get('assigned_admin_id', ''), exclude=doc['_id'], check_window=False)
            if problems:
                raise Refused(' '.join(problems), 409, 'slot_unavailable', errors={'duration': problems[0]})
        set_ = {'meeting_platform': platform, 'meeting_link': link, 'duration_minutes': duration}
        for key, limit in (('customer_message', 1000), ('admin_notes', 2000)):
            if key in d:
                set_[key] = _text(d.get(key), limit)
        owner = _text(d.get('owner_id'), 24)
        if owner and owner != doc.get('property_owner_id'):
            problem = _user_problem(owner, 'owner / builder') or ('The customer and the owner / builder must be different people.' if owner == doc.get('user_id') else None)
            if problem:
                raise Refused(problem, errors={'owner_id': problem})
            set_['property_owner_id'] = owner
        if platform == 'apnaghar' and not doc.get('channel_name'):
            from .views import build_agora_token
            set_['channel_name'] = f"{str(doc.get('tour_type')).lower()}_{ObjectId()}_virtual_tour"
            set_['agora_token'] = build_agora_token(set_['channel_name'])
        changed = {k: v for k, v in set_.items() if v != doc.get(k) and not (v in ('', None) and doc.get(k) in ('', None))}
        if not changed:
            return _done(request, cfg, doc, 'Nothing to change.')
        doc = _save(request, doc, changed, 'update', 'Changed: ' + ', '.join(sorted(k.replace('_', ' ') for k in changed if k != 'agora_token')))
        return _done(request, cfg, doc, 'Tour updated.')


class TourConfirmView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'confirm')
        platform = doc.get('meeting_platform') or 'apnaghar'
        link = doc.get('meeting_link') or ''
        if d.get('meeting_link'):
            link = check_meeting_link(platform, d.get('meeting_link'))
        if platform != 'apnaghar' and not link:
            raise Refused(f'Add the {PLATFORMS[platform]} link before confirming.', errors={'meeting_link': 'Required.'}, code='link_required')
        doc = _save(request, doc, {'status': 'Accepted', 'confirmed_at': _now(), 'meeting_link': link}, 'confirm', 'Tour confirmed.')
        return _done(request, cfg, doc, 'Tour confirmed.', _notify_from(request, d, cfg, doc, 'confirmed'))


class TourStartView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'start')
        doc = _save(request, doc, {'status': 'In Progress', 'started_at': _now()}, 'start', 'Tour marked as in progress.')
        return _done(request, cfg, doc, 'Tour is now in progress.')


class TourAssignView(_Tour):
    superuser_only = True

    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'assign')
        aid = _text(d.get('assigned_admin_id'), 20)
        admins = _admin_choice(aid)
        start = start_of(doc)
        if aid and is_upcoming(doc):
            problems = [p for p in slot_problems(cfg, start, duration_of(doc, cfg), admin_id=aid, exclude=doc['_id'], check_window=False) if 'assigned admin' in p]
            if problems:
                raise Refused(problems[0], 409, 'slot_unavailable', errors={'assigned_admin_id': problems[0]})
        name = admins[aid]['name'] if aid else ''
        doc = _save(request, doc, {'assigned_admin_id': aid}, 'assign', f'Assigned to {name}.' if aid else 'Assignment removed.')
        return _done(request, cfg, doc, f'Tour assigned to {name}.' if aid else 'Assignment removed.')


class TourRescheduleView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'reschedule')
        problem = reschedule_problem(cfg, doc)
        if problem:
            raise Refused(problem, 409, 'rule')
        start = parse_when(d.get('date'), d.get('time'))
        if start == start_of(doc) and d.get('duration') in (None, ''):
            raise Refused('Choose a different date or time.', errors={'time': 'Unchanged.'})
        duration = _duration_from(d, duration_of(doc, cfg))
        problems = slot_problems(cfg, start, duration, user_id=doc.get('user_id'), owner_id=doc.get('property_owner_id'), property_id=doc.get('property_id'),
                                 admin_id=doc.get('assigned_admin_id', ''), exclude=doc['_id'])
        if problems:
            raise Refused(' '.join(problems), 409, 'slot_unavailable', errors={'time': problems[0]})
        date_s, slot, unit = to_stored_time(start)
        platform = doc.get('meeting_platform') or 'apnaghar'
        confirm = cfg['auto_confirm'] and (platform == 'apnaghar' or bool(doc.get('meeting_link')))
        old = f"{doc.get('schedule_date')} {doc.get('timeslot')} {doc.get('time_unit')}"
        reason = _text(d.get('reason'), 300)
        doc = _save(request, doc, {'schedule_date': date_s, 'timeslot': slot, 'time_unit': unit, 'duration_minutes': duration,
                                   'status': 'Accepted' if confirm else 'Pending', 'rescheduled_at': _now()},
                    'reschedule', f"From {old} to {date_s} {slot} {unit}.{' Reason: ' + reason if reason else ''}", inc={'reschedule_count': 1},
                    unset=['reminder_sent_for'])
        return _done(request, cfg, doc, 'Tour rescheduled.', _notify_from(request, d, cfg, doc, 'rescheduled'))


class TourCancelView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'cancel')
        reason = _text(d.get('reason'), 500)
        if cfg['require_cancel_reason'] and len(reason) < 3:
            raise Refused('A cancellation reason is required.', errors={'reason': 'At least 3 characters.'}, code='reason_required')
        problem = cancel_problem(cfg, doc)
        if problem:
            raise Refused(problem, 409, 'rule')
        doc = _save(request, doc, {'status': 'Cancelled', 'cancelled_at': _now(), 'cancellation_reason': reason}, 'cancel', reason or 'Tour cancelled.')
        return _done(request, cfg, doc, 'Tour cancelled.', _notify_from(request, d, cfg, doc, 'cancelled'))


class TourCompleteView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'complete')
        doc = _save(request, doc, {'status': 'Completed', 'completed_at': _now()}, 'complete', 'Tour marked as completed.')
        return _done(request, cfg, doc, 'Tour marked as completed.', _notify_from(request, d, cfg, doc, 'completed'))


class TourDeleteView(_Tour):
    superuser_only = True

    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'delete')
        reason = _text(d.get('reason'), 500)
        if cfg['require_delete_reason'] and len(reason) < 3:
            raise Refused('A delete reason is required.', errors={'reason': 'At least 3 characters.'}, code='reason_required')
        doc = _save(request, doc, {'deleted_at': _now(), 'deleted_by': _actor(request), 'delete_reason': reason}, 'delete', reason or 'Tour deleted.')
        return _done(request, cfg, doc, 'Tour deleted. It can be restored from the Deleted tab.')


class TourRestoreView(_Tour):
    superuser_only = True

    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'restore')
        doc = _save(request, doc, {'deleted_at': None}, 'restore', 'Tour restored.', unset=['deleted_by', 'delete_reason'])
        return _done(request, cfg, doc, 'Tour restored.')


class TourRemindView(_Tour):
    def run(self, request, d, cfg):
        doc = _load(request, cfg, 'remind')
        email, sms = _truthy(d.get('send_email')), _truthy(d.get('send_sms'))
        if not (email or sms):
            raise Refused('Choose e-mail and/or SMS.', errors={'send_email': 'Choose a channel.'})
        results = notify(doc, 'reminder', email=email, sms=sms, cfg=cfg, actor=_actor(request))
        ok = any(r['ok'] for r in results)
        cm.audit(request, 'virtual_tour_reminder', tour_code(doc['_id']), ok=ok, detail=_summary(results)[:280])
        _coll().update_one({'_id': doc['_id']}, {'$push': {'history': _event('reminder', _actor(request), _summary(results))}})
        if not ok:
            raise Refused('Reminder NOT sent. ' + _summary(results), 502, 'delivery_failed')
        return _done(request, cfg, doc, 'Reminder processed.', results)


class TourCalendarView(_Tour):
    def run(self, request, d, cfg):
        d1, d2 = _text(d.get('date_from'), 10), _text(d.get('date_to'), 10)
        if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', d1) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', d2) and d1 <= d2):
            raise Refused('A valid date range is required.')
        rows = filtered(request, cfg)          # the same filtering as the table, so both views always agree
        events = sorted((r for r in rows if d1 <= r['schedule_date'] <= d2), key=lambda r: r['start_at'] or '')
        return _ok('OK', events=events, total=len(events))


class TourExportView(_Tour):
    def run(self, request, d, cfg):
        rows = filtered(request, cfg)
        cm.audit(request, 'virtual_tour_export', 'tour list', detail=f'{len(rows)} rows')
        return _ok('OK', tours=rows, total=len(rows))


class TourLookupView(_Tour):
    """Type-ahead for the scheduling form: only listings / accounts that can actually be booked."""

    def run(self, request, d, cfg):
        if not rbac.has(request.user, 'virtual_tours.create'):
            raise Refused('Staff admins are not allowed to schedule tours.', 403, 'forbidden')
        kind, s = _text(d.get('kind'), 10), _text(d.get('q'), 80)
        if kind == 'user':
            qs = User.objects.filter(deleted_at__isnull=True)
            if s:
                qs = qs.filter(Q(full_name__icontains=s) | Q(email__icontains=s) | Q(mobile_number__icontains=s) | Q(company_name__icontains=s))
            found = [u for u in qs[:60] if not is_blocked_now(u)][:20]
            users = {str(u._id): u for u in found}
            return _ok('OK', items=[_user_card(k, users) for k in users])
        if kind not in ('property', 'project'):
            raise Refused('Unknown lookup.')
        model, field = (Project, 'project_name') if kind == 'project' else (Property, 'property_name')
        qs = model.objects.filter(deleted_at__isnull=True, admin_approval='Approved')
        if s:
            qs = qs.filter(Q(**{field + '__icontains': s}) | Q(city_name__icontains=s))
        found = [o for o in qs[:60] if kind == 'project' or (o.available_status or '') not in ('Sold', 'Rented')][:20]
        docs = [{'tour_type': kind.title(), 'property_id': str(o._id), 'user_id': o.user_id, 'property_owner_id': o.user_id} for o in found]
        users, listings, images = _context(docs)
        return _ok('OK', items=[{**_listing_card(x, listings, images), 'owner': _user_card(x['property_owner_id'], users)} for x in docs])


def _clean_settings(d):
    out, errors = {}, {}
    for k, default in DEFAULTS.items():
        if k not in d:
            continue
        v = d[k]
        if isinstance(default, bool):
            out[k] = _truthy(v)
        elif k in INT_LIMITS:
            lo, hi = INT_LIMITS[k]
            try:
                n = int(v)
            except (TypeError, ValueError):
                n = lo - 1
            if lo <= n <= hi:
                out[k] = n
            else:
                errors[k] = f'Enter a number from {lo} to {hi}.'
        elif k in CHOICES:
            if v in CHOICES[k]:
                out[k] = v
            else:
                errors[k] = 'Invalid choice.'
        elif k == 'scheduling_days':
            days = sorted({int(x) for x in v if str(x) in list('0123456')}) if isinstance(v, list) else []
            if days:
                out[k] = days
            else:
                errors[k] = 'Select at least one day.'
        elif k == 'time_slots':
            slots = []
            for w in v if isinstance(v, list) else []:
                a, b = str((w or {}).get('start', '')), str((w or {}).get('end', ''))
                if not (re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', a) and re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d|24:00', b) and a < b):
                    errors[k] = 'Each time slot needs a start time earlier than its end time.'
                    break
                slots.append({'start': a, 'end': b})
            else:
                out[k] = sorted(slots, key=lambda w: w['start'])[:12]
        elif k == 'sms_template_id':
            v = _text(v, 80)
            if v and not re.fullmatch(r'[A-Za-z0-9_-]+', v):
                errors[k] = 'Letters, numbers, - and _ only.'
            else:
                out[k] = v
    if errors:
        raise Refused('Please correct the highlighted settings.', errors=errors)
    return out


class TourSettingsView(_Tour):
    def run(self, request, d, cfg):
        return _ok('OK', settings=cfg, can_edit=bool(request.user.is_superuser), email_configured=es.email_available())


class TourSettingsSaveView(_Tour):
    superuser_only = True

    def run(self, request, d, cfg):
        changes = _clean_settings(d)
        new = {**cfg, **changes}
        _write_row(SETTINGS_KEY, 'virtual_tour', new, None, _actor(request))
        changed = [k for k in changes if changes[k] != cfg[k]]
        cm.audit(request, 'virtual_tour_settings', SETTINGS_KEY, fields=changed)
        return _ok('Virtual Tour settings saved.', settings=new)


ROUTES = (
    ('list', TourListView), ('stats', TourStatsView), ('detail', TourDetailView), ('create', TourCreateView), ('update', TourUpdateView),
    ('confirm', TourConfirmView), ('start', TourStartView), ('assign', TourAssignView), ('reschedule', TourRescheduleView), ('cancel', TourCancelView),
    ('complete', TourCompleteView), ('delete', TourDeleteView), ('restore', TourRestoreView), ('remind', TourRemindView), ('calendar', TourCalendarView),
    ('export', TourExportView), ('lookup', TourLookupView), ('settings', TourSettingsView), ('settings/save', TourSettingsSaveView),
)
