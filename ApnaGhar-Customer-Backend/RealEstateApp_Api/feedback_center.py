"""Customer Feedback: the website's submission form, the customer's own view of it, and the Admin management screen.

The existing `customer_feedback` collection is used. Original fields (rating, name, email, contact_number, property_name, feedback_msg)
are what the customer wrote and are never edited; everything an admin does (status, replies, internal notes, assignment) is additive.
Attachments are stored under media/feedback_private/, which the web server never serves: admins download them through the API."""
import base64
import io
import logging
import re
import uuid
from datetime import datetime, timedelta

from bson import ObjectId
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from rest_framework.response import Response

from . import email_service as es
from . import notify_center, redis_cache
from .admin_common import (EMAIL_RE, IST, AdminView, PublicView, Refused, admin_name, admins, audit, aware, customer, db, intval, iso, ist_day, now, ok, oid, paginate,
                           read_settings, text, truthy)
from .config_manager import _write_row
from .models import Activity, User

log = logging.getLogger('apnaghar.feedback')

SETTINGS_KEY = 'feedback:settings'
DEFAULTS = {'enabled': True, 'rating_enabled': True, 'attachments_enabled': True, 'admin_email_alerts': False, 'alert_email': '', 'reply_notifications': True,
            'allow_anonymous': False, 'max_length': 555, 'default_priority': 'normal', 'auto_assign': 'none', 'staff_can_manage': True}
CATEGORIES = ('General Feedback', 'Website Experience', 'Property Listing', 'Project Listing', 'Payment Issue', 'Subscription Issue', 'Login and Registration',
              'Technical Issue', 'Customer Support', 'Feature Suggestion', 'Other')
STATUSES = ('new', 'pending', 'in_progress', 'replied', 'resolved')
PRIORITIES = ('low', 'normal', 'high', 'urgent')
TABS = ('all', 'new', 'pending', 'in_progress', 'replied', 'resolved', 'archived')
SORTS = ('newest', 'oldest', 'rating_high', 'rating_low')


def get_settings():
    return read_settings(SETTINGS_KEY, DEFAULTS)


def _c():
    return db().customer_feedback


def _rating(v):
    try:
        n = int(float(str(v).strip()))
    except (TypeError, ValueError):
        return 0
    return n if 1 <= n <= 5 else 0


def _event(action, by, detail=''):
    return {'action': action, 'by': by, 'detail': text(detail, 300), 'at': now()}


# ------------------------------------------------------------------------------------------------------------------ submission
def _attachment(request, cfg):
    f = request.FILES.get('attachment')
    if f is None:
        return None
    if not cfg['attachments_enabled']:
        raise Refused('Attachments are not accepted at the moment.', errors={'attachment': 'Not accepted.'})
    if f.size > 4 * 1024 * 1024:
        raise Refused('The attachment must be 4 MB or smaller.', errors={'attachment': 'Too large.'})
    raw = f.read()
    kind = None
    if raw[:5] == b'%PDF-':
        kind = ('pdf', 'application/pdf')
    else:
        from PIL import Image
        try:
            img = Image.open(io.BytesIO(raw))
            fmt = img.format
            img.verify()
            kind = {'PNG': ('png', 'image/png'), 'JPEG': ('jpg', 'image/jpeg'), 'WEBP': ('webp', 'image/webp')}.get(fmt)
        except Exception:     # noqa: BLE001
            kind = None
    if kind is None:
        raise Refused('Attach a PNG, JPG, WebP image or a PDF.', errors={'attachment': 'Unsupported file.'})
    name = default_storage.save(f'feedback_private/{uuid.uuid4().hex}.{kind[0]}', ContentFile(raw))
    return {'file': name, 'mime': kind[1], 'size': len(raw), 'name': re.sub(r'[^\w. -]', '_', f.name or 'attachment')[:80]}


def submit(request):
    """The existing give_us_feedback endpoint. Accepts the original JSON fields and the new optional ones."""
    cfg, d = get_settings(), request.data
    if not cfg['enabled']:
        raise Refused('Feedback is not being accepted at the moment.', 403, 'disabled')
    user = customer(d.get('user_id'))
    anonymous = truthy(d.get('anonymous')) and cfg['allow_anonymous']
    errors = {}
    name = text(d.get('name'), 100) or (user.full_name if user else '')
    email = (text(d.get('email'), 254) or ((user.email or '') if user else '')).lower()
    phone = text(d.get('contact_number'), 20) or (str(user.mobile_number or '') if user else '')
    if anonymous:
        name, email, phone, user = 'Anonymous', '', '', None
    else:
        if len(name.strip()) < 2:
            errors['name'] = 'Enter your name.'
        if not EMAIL_RE.match(email) and not (user and not email):
            errors['email'] = 'Enter a valid e-mail address.'
        if phone and not re.fullmatch(r'\+?[\d\s\-]{8,16}', phone):
            errors['contact_number'] = 'Enter a valid phone number.'
    message = str(d.get('feedback_msg') or '').strip()
    if not 3 <= len(message) <= cfg['max_length']:
        errors['feedback_msg'] = f"Write 3 to {cfg['max_length']} characters."
    rating = _rating(d.get('rating'))
    if cfg['rating_enabled'] and not rating:
        errors['rating'] = 'Choose a rating from 1 to 5 stars.'
    category = d.get('category') or 'General Feedback'
    if category not in CATEGORIES:
        errors['category'] = 'Choose a category.'
    if errors:
        raise Refused(' '.join(errors.values()), errors=errors)
    who = str(user._id) if user else (email or (request.META.get('HTTP_X_FORWARDED_FOR') or request.META.get('REMOTE_ADDR') or '').split(',')[0])
    recent = {'created_at': {'$gte': now() - timedelta(hours=1)}, **({'user_id': str(user._id)} if user else {'email': email})}
    if redis_cache.hit_limit(f'feedback:{who}', 10 if not (user or email) else 20, 3600) or ((user or email) and _c().count_documents(recent) >= 5):
        raise Refused('You have sent several messages recently. Please try again later.', 429, 'rate_limited')
    q = {'feedback_msg': message, 'deleted_at': None, 'created_at': {'$gte': now() - timedelta(hours=24)}}
    q.update({'user_id': str(user._id)} if user else {'email': email})
    if _c().count_documents(q):
        raise Refused('We already received this message. Thank you!', 409, 'duplicate')
    attachment = _attachment(request, cfg)
    fid = ObjectId()
    doc = {'_id': fid, 'rating': str(rating or ''), 'name': name, 'email': email, 'contact_number': phone, 'feedback_msg': message, 'property_name': text(d.get('property_name'), 255),
           'user_id': str(user._id) if user else '', 'anonymous': anonymous, 'category': category, 'subject': text(d.get('subject'), 120), 'attachment': attachment,
           'status': 'new', 'priority': cfg['default_priority'], 'assigned_admin_id': '', 'replies': [], 'notes': [], 'created_at': now(), 'updated_at': now(),
           'archived_at': None, 'deleted_at': None, 'activity': [_event('submitted', name, 'Submitted from the website.')]}
    if cfg['auto_assign'] == 'least_loaded':
        staff = [a for a in admins().values() if a['is_active']]
        if staff:
            pick = min(staff, key=lambda a: (_c().count_documents({'assigned_admin_id': a['id'], 'status': {'$ne': 'resolved'}, 'deleted_at': None}), int(a['id'])))
            doc['assigned_admin_id'] = pick['id']
            doc['activity'].append(_event('assigned', 'automatic', pick['name']))
    _c().insert_one(doc)
    try:
        Activity.objects.create(activity_id=fid, type='Feedback', sentance='Feedback Posted by', user_id=str(user._id) if user else '', username=name, user_profile='')
    except Exception as e:     # noqa: BLE001
        log.warning('activity log skipped: %s', type(e).__name__)
    if cfg['admin_email_alerts']:
        targets = [cfg['alert_email']] if cfg['alert_email'] else [a['email'] for a in admins().values() if a['is_active'] and a['is_superuser'] and a['email']][:5]
        results = [es.send_template(t, 'broadcast_notification', {'user_name': 'Admin', 'title': 'New customer feedback', 'message': f'{name} sent {category} feedback' + (f' rated {rating}/5.' if rating else '.'),
                                                                  'action_line': 'Open Admin > Customer Feedback to respond.'}, 'en', email_type='feedback_alert') for t in targets if es.valid_email(t)]
        _c().update_one({'_id': fid}, {'$push': {'activity': _event('admin alert', 'system', f'{sum(r[0] for r in results)} of {len(results)} alert e-mail(s) accepted')}})
    return fid


class MyFeedbackView(PublicView):
    """The signed-in customer's own feedback with replies. Internal notes, assignment and priority are never included."""

    def run(self, request, d):
        user = customer(d.get('user_id'))
        if user is None:
            raise Refused('Please log in to see your feedback.', 401, 'login_required')
        label = {'new': 'Received', 'pending': 'Under review', 'in_progress': 'In progress', 'replied': 'Replied', 'resolved': 'Resolved'}
        items = [{'id': str(f['_id']), 'subject': f.get('subject') or '', 'category': f.get('category') or '', 'rating': _rating(f.get('rating')), 'message': f.get('feedback_msg') or '',
                  'status': label.get(f.get('status') or 'new', 'Received'), 'created_at': iso(f.get('created_at') or f['_id'].generation_time),
                  'replies': [{'message': r['message'], 'at': iso(r['at'])} for r in f.get('replies') or []]}
                 for f in _c().find({'user_id': str(user._id), 'deleted_at': None}).sort('_id', -1).limit(50)]
        return Response({'status': 1, 'feedback': items})


class FeedbackOptionsView(PublicView):
    def get(self, request):
        return self._safe(request, {})

    def run(self, request, d):
        cfg = get_settings()
        return Response({'status': 1, 'categories': list(CATEGORIES), **{k: cfg[k] for k in ('enabled', 'rating_enabled', 'attachments_enabled', 'allow_anonymous', 'max_length')}})


# ------------------------------------------------------------------------------------------------------------------ admin
class _F(AdminView):
    manage = False

    def check(self, request):
        if self.manage and not (request.user.is_superuser or get_settings()['staff_can_manage']):
            raise Refused('Your admin account may view feedback but not change it.', 403, 'forbidden')


def _rows(docs):
    names = admins()
    ids = list({oid(f.get('user_id')) for f in docs} - {None})
    users = {str(u._id): u for u in User.objects.filter(_id__in=ids)} if ids else {}
    rows = []
    for f in docs:
        u = users.get(str(f.get('user_id') or ''))
        created = f.get('created_at') or f['_id'].generation_time
        aid = f.get('assigned_admin_id') or ''
        state = 'archived' if f.get('archived_at') else f.get('status') or 'new'
        try:
            image = u.profile_image.url if u and u.profile_image and u.profile_image.name else ''
        except Exception:     # noqa: BLE001
            image = ''
        rows.append({
            '_id': str(f['_id']), 'name': f.get('name') or (u.full_name if u else '') or 'Unknown', 'email': f.get('email') or '', 'mobile': f.get('contact_number') or '',
            'user_id': f.get('user_id') or '', 'account': 'registered' if u and u.deleted_at is None else 'deleted' if f.get('user_id') else 'visitor',
            'user_type': (u.user_type or '') if u else '', 'image': image, 'rating': _rating(f.get('rating')), 'category': f.get('category') or 'Not categorised',
            'subject': f.get('subject') or '', 'message': f.get('feedback_msg') or '', 'property_name': f.get('property_name') or '', 'status': f.get('status') or 'new', 'state': state,
            'priority': f.get('priority') or 'normal', 'assigned_admin': {'id': aid, 'name': names.get(aid, {}).get('name', 'Deleted Admin')} if aid else None,
            'replied': bool(f.get('replies')), 'has_attachment': bool(f.get('attachment')), 'anonymous': bool(f.get('anonymous')), 'created_at': iso(created),
        })
    return rows


def _all():
    return _rows(list(_c().find({'deleted_at': None})))


def _in_tab(r, tab):
    if tab == 'archived':
        return r['state'] == 'archived'
    return r['state'] != 'archived' and (tab == 'all' or r['status'] == tab)


def stats_of(rows):
    live = [r for r in rows if r['state'] != 'archived']
    rated = [r['rating'] for r in live if r['rating']]
    return {'total': len(live), 'average': round(sum(rated) / len(rated), 2) if rated else None, 'rated': len(rated),
            'positive': sum(x >= 4 for x in rated), 'neutral': sum(x == 3 for x in rated), 'negative': sum(x <= 2 for x in rated),
            'pending_response': sum(not r['replied'] and r['status'] != 'resolved' for r in live), 'resolved': sum(r['status'] == 'resolved' for r in live),
            'unresolved': sum(r['status'] != 'resolved' for r in live), **{t: sum(_in_tab(r, t) for r in rows) for t in TABS}}


def _filtered(d, rows):
    tab = d.get('tab') if d.get('tab') in TABS else 'all'
    rows = [r for r in rows if _in_tab(r, tab)]
    s = text(d.get('search'), 100).lower()
    if s:
        digits = re.sub(r'\D', '', s) if re.fullmatch(r'[\d\s+\-]+', s) else ''
        rows = [r for r in rows if s in ' '.join([r['name'], r['email'], r['subject'], r['message'], r['mobile']]).lower() or (len(digits) >= 4 and digits in re.sub(r'\D', '', r['mobile']))]
    if d.get('rating'):
        rows = [r for r in rows if r['rating'] == intval(d['rating'], -1)]
    group = d.get('sentiment')
    if group:
        rows = [r for r in rows if r['rating'] and {'positive': r['rating'] >= 4, 'neutral': r['rating'] == 3, 'negative': r['rating'] <= 2}.get(group, True)]
    if truthy(d.get('awaiting')):
        rows = [r for r in rows if not r['replied'] and r['status'] != 'resolved']
    if truthy(d.get('unresolved')):
        rows = [r for r in rows if r['status'] != 'resolved']
    for key in ('category', 'user_type', 'priority'):
        if d.get(key):
            rows = [r for r in rows if r[key] == d[key]]
    assigned = d.get('assigned_admin')
    if assigned == 'unassigned':
        rows = [r for r in rows if not r['assigned_admin']]
    elif assigned:
        rows = [r for r in rows if r['assigned_admin'] and r['assigned_admin']['id'] == str(assigned)]
    day = lambda r: ist_day(datetime.fromisoformat(r['created_at']))
    if d.get('date_from'):
        rows = [r for r in rows if day(r) >= str(d['date_from'])]
    if d.get('date_to'):
        rows = [r for r in rows if day(r) <= str(d['date_to'])]
    sort = d.get('sort') if d.get('sort') in SORTS else 'newest'
    if sort.startswith('rating'):
        return sorted(rows, key=lambda r: (r['rating'], r['created_at']), reverse=sort == 'rating_high')
    return sorted(rows, key=lambda r: r['created_at'], reverse=sort == 'newest')


class ListView(_F):
    def run(self, request, d):
        everything = _all()
        rows, meta = paginate(_filtered(d, everything), d)
        cfg = get_settings()
        return ok('OK', feedback=rows, **meta, stats=stats_of(everything), settings=cfg,
                  viewer={'id': str(request.user.pk), 'is_superuser': bool(request.user.is_superuser), 'can_manage': bool(request.user.is_superuser or cfg['staff_can_manage'])},
                  options={'categories': list(CATEGORIES), 'statuses': list(STATUSES), 'priorities': list(PRIORITIES), 'user_types': ['Owner', 'Agent', 'Builder', 'Cp'],
                           'admins': [{'id': a['id'], 'name': a['name']} for a in admins().values() if a['is_active']]})


def _get(d):
    f = _c().find_one({'_id': oid(d.get('feedback_id')), 'deleted_at': None}) if oid(d.get('feedback_id')) else None
    if f is None:
        raise Refused('Feedback not found.', 404, 'not_found')
    return f


def _detail(fid):
    f = _c().find_one({'_id': fid})
    row = _rows([f])[0]
    att = f.get('attachment')
    row.update(replies=[{**r, 'at': iso(r['at'])} for r in f.get('replies') or []], notes=[{**n, 'at': iso(n['at'])} for n in f.get('notes') or []],
               activity=[{**a, 'at': iso(a['at'])} for a in reversed(f.get('activity') or [{'action': 'submitted', 'by': row['name'], 'detail': '', 'at': aware(f.get('created_at') or fid.generation_time)}])],
               attachment={k: att[k] for k in ('name', 'mime', 'size')} if att else None)
    return row


class DetailView(_F):
    def run(self, request, d):
        f = _get(d)
        if (f.get('status') or 'new') == 'new' and (request.user.is_superuser or get_settings()['staff_can_manage']):
            _c().update_one({'_id': f['_id']}, {'$set': {'status': 'pending'}, '$push': {'activity': _event('opened', admin_name(request), 'Marked as pending after viewing.')}})
        return ok('OK', feedback=_detail(f['_id']), email_configured=es.email_available())


class AttachmentView(_F):
    def run(self, request, d):
        att = _get(d).get('attachment')
        if not att or not default_storage.exists(att['file']):
            raise Refused('The attachment is not available.', 404)
        with default_storage.open(att['file'], 'rb') as fh:
            return ok('OK', name=att['name'], mime=att['mime'], data=base64.b64encode(fh.read()).decode())


def _save(request, f, set_, action, detail='', push=None):
    set_ = {**set_, 'updated_at': now()}
    update = {'$set': set_, '$push': {'activity': _event(action, admin_name(request), detail), **(push or {})}}
    _c().update_one({'_id': f['_id']}, update)
    audit(request, 'feedback_' + action.replace(' ', '_'), f['_id'], [k for k in set_ if k != 'updated_at'], detail)


class ActionView(_F):
    manage = True

    def run(self, request, d):
        f, action = _get(d), d.get('action')
        if f.get('archived_at') and action not in ('restore', 'delete'):
            raise Refused('Restore the feedback first.', 409)
        sup = bool(request.user.is_superuser)
        if action == 'note':
            note = text(d.get('text'), 1000)
            if len(note) < 2:
                raise Refused('Write the note.', errors={'text': 'Required.'})
            _save(request, f, {}, 'note added', '', push={'notes': {'text': note, 'by': admin_name(request), 'at': now()}})
            message = 'Internal note added.'
        elif action == 'assign':
            if not sup:
                raise Refused('Only a Super Admin can assign feedback.', 403, 'forbidden')
            aid, staff = text(d.get('assigned_admin_id'), 20), admins()
            if aid and not staff.get(aid, {}).get('is_active'):
                raise Refused('Choose an active admin.', errors={'assigned_admin_id': 'Unknown admin.'})
            _save(request, f, {'assigned_admin_id': aid}, 'assigned', staff[aid]['name'] if aid else 'assignment removed')
            message = 'Assignment saved.'
        elif action == 'priority':
            if d.get('priority') not in PRIORITIES:
                raise Refused('Choose a priority.', errors={'priority': 'Required.'})
            _save(request, f, {'priority': d['priority']}, 'priority changed', f"{f.get('priority') or 'normal'} -> {d['priority']}")
            message = 'Priority changed.'
        elif action in ('in_progress', 'resolve', 'reopen'):
            status = {'in_progress': 'in_progress', 'resolve': 'resolved', 'reopen': 'pending'}[action]
            if action == 'reopen' and f.get('status') != 'resolved':
                raise Refused('Only resolved feedback can be reopened.', 409)
            _save(request, f, {'status': status, 'resolved_at': now() if status == 'resolved' else None}, {'in_progress': 'in progress', 'resolve': 'resolved', 'reopen': 'reopened'}[action])
            message = {'in_progress': 'Marked as in progress.', 'resolve': 'Marked as resolved.', 'reopen': 'Feedback reopened.'}[action]
        elif action in ('archive', 'restore'):
            _save(request, f, {'archived_at': now() if action == 'archive' else None}, 'archived' if action == 'archive' else 'restored')
            message = 'Feedback archived.' if action == 'archive' else 'Feedback restored.'
        elif action == 'delete':
            if not sup:
                raise Refused('Only a Super Admin can delete feedback.', 403, 'forbidden')
            _save(request, f, {'deleted_at': now()}, 'deleted', text(d.get('reason'), 200))
            return ok('Feedback deleted. The record is kept for audit.')
        else:
            raise Refused('Unknown action.')
        return ok(message, feedback=_detail(f['_id']))


class ReplyView(_F):
    """Stores the reply and reports the REAL outcome of each way of delivering it."""
    manage = True

    def run(self, request, d):
        f = _get(d)
        message = str(d.get('message') or '').strip()
        if not 3 <= len(message) <= 2000:
            raise Refused('Write a reply of 3 to 2000 characters.', errors={'message': 'Required.'})
        if f.get('archived_at'):
            raise Refused('Restore the feedback first.', 409)
        if any(r['message'] == message and (now() - aware(r['at'])).total_seconds() < 60 for r in f.get('replies') or []):
            raise Refused('This reply was just sent.', 409, 'duplicate')
        cfg = get_settings()
        deliveries = []
        user = customer(f.get('user_id'))
        if truthy(d.get('send_in_app', True)):
            if user is None:
                deliveries.append({'channel': 'in-app', 'ok': False, 'detail': 'the sender has no active account'})
            else:
                done = notify_center.direct(str(user._id), 'We replied to your feedback', message[:1000], 'Customer Support', '/contact', 'View feedback', admin_name(request))
                deliveries.append({'channel': 'in-app', 'ok': done, 'detail': '' if done else 'in-app notifications are switched off'})
        if truthy(d.get('send_email')):
            email = (f.get('email') or '').strip().lower()
            if not cfg['reply_notifications']:
                done, error = False, 'reply e-mails are switched off in Feedback Settings'
            elif not es.valid_email(email):
                done, error = False, 'no e-mail address'
            else:
                done, error = es.send_template(email, 'broadcast_notification', {'user_name': f.get('name') or 'there', 'title': 'Reply to your feedback', 'message': message,
                                                                                 'action_line': 'Your original message: ' + (f.get('feedback_msg') or '')[:200]}, 'en', email_type='feedback_reply', user_id=f.get('user_id') or '')
            deliveries.append({'channel': 'e-mail', 'ok': done, 'detail': '' if done else error})
        visible = user is not None                       # a signed-in sender reads the reply under "My feedback"
        reached = visible or any(x['ok'] for x in deliveries)
        reply = {'message': message, 'by': admin_name(request), 'at': now(), 'deliveries': deliveries}
        _save(request, f, {'status': 'replied'} if reached and f.get('status') != 'resolved' else {}, 'reply', '; '.join(f"{x['channel']}: {'sent' if x['ok'] else 'failed - ' + x['detail']}" for x in deliveries) or 'saved',
              push={'replies': reply})
        failed = [x for x in deliveries if not x['ok']]
        sent = [x['channel'] for x in deliveries if x['ok']]
        out = ('Reply saved' + (f" and sent by {', '.join(sent)}" if sent else '') + '.') if reached else 'Reply saved but NOT delivered to the customer.'
        return ok(out, warning=' '.join(f"{x['channel']} was NOT sent: {x['detail']}." for x in failed), feedback=_detail(f['_id']))


class AnalyticsView(_F):
    def run(self, request, d):
        rows = [r for r in _all() if r['state'] != 'archived']
        day = lambda r: ist_day(datetime.fromisoformat(r['created_at']))
        d1, d2 = text(d.get('date_from'), 10), text(d.get('date_to'), 10)
        rows = [r for r in rows if (not d1 or day(r) >= d1) and (not d2 or day(r) <= d2)]
        s = stats_of(rows)
        monthly, categories = {}, {}
        for r in rows:
            m = monthly.setdefault(day(r)[:7], {'month': day(r)[:7], 'count': 0, 'ratings': []})
            m['count'] += 1
            if r['rating']:
                m['ratings'].append(r['rating'])
            categories[r['category']] = categories.get(r['category'], 0) + 1
        return ok('OK', stats=s, satisfaction=round(100 * s['positive'] / s['rated'], 1) if s['rated'] else None,
                  distribution=[{'stars': n, 'count': sum(r['rating'] == n for r in rows)} for n in (5, 4, 3, 2, 1)],
                  monthly=[{'month': m['month'], 'count': m['count'], 'average': round(sum(m['ratings']) / len(m['ratings']), 2) if m['ratings'] else None} for _, m in sorted(monthly.items())],
                  categories=[{'category': k, 'count': v} for k, v in sorted(categories.items(), key=lambda x: -x[1])])


class SettingsView(_F):
    def run(self, request, d):
        return ok('OK', settings=get_settings(), viewer={'is_superuser': bool(request.user.is_superuser)}, email_configured=es.email_available())


class SettingsSaveView(_F):
    superuser_only = True

    def run(self, request, d):
        cfg, out, errors = get_settings(), {}, {}
        for k, default in DEFAULTS.items():
            if k not in d:
                continue
            v = d[k]
            if isinstance(default, bool):
                out[k] = truthy(v)
            elif k == 'max_length':
                if 50 <= intval(v, 0) <= 2000:
                    out[k] = intval(v)
                else:
                    errors[k] = 'Enter a number from 50 to 2000.'
            elif k == 'alert_email':
                v = text(v, 254)
                if v and not EMAIL_RE.match(v):
                    errors[k] = 'Enter a valid e-mail address.'
                out[k] = v
            elif k == 'default_priority':
                out[k] = v if v in PRIORITIES else 'normal'
            elif k == 'auto_assign':
                out[k] = v if v in ('none', 'least_loaded') else 'none'
        if errors:
            raise Refused('Please correct the highlighted settings.', errors=errors)
        merged = {**cfg, **out}
        _write_row(SETTINGS_KEY, 'feedback', merged, None, admin_name(request))
        changed = [k for k in out if out[k] != cfg[k]]
        audit(request, 'feedback_settings', SETTINGS_KEY, changed, '; '.join(f'{k}: {cfg[k]} -> {out[k]}' for k in changed[:5]))
        redis_cache.bump('settings')
        return ok('Feedback settings saved.', settings=merged)


ADMIN_ROUTES = (('list', ListView), ('detail', DetailView), ('attachment', AttachmentView), ('action', ActionView), ('reply', ReplyView), ('analytics', AnalyticsView),
                ('settings', SettingsView), ('settings/save', SettingsSaveView))
CUSTOMER_ROUTES = (('my_feedback', MyFeedbackView), ('feedback_options', FeedbackOptionsView))
