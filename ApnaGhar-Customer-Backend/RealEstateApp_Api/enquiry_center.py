"""Admin "Enquiries & Leads": lead management over the EXISTING `property_enquiry` and `project_enquiry` collections.

What the customer submitted is the record. Everything lead management adds (status, priority, follow-ups, notes, activity, soft delete,
an e-mail typed by an admin) lives in one additive `crm` sub-document on the same enquiry, written with the Mongo driver. The Django
models are unchanged, so customer APIs never serialise `crm` and internal notes cannot leak. An enquiry without `crm` is a "new" lead."""
import hashlib
import logging
import re
from datetime import datetime, timedelta

from bson import ObjectId
from django.utils.html import strip_tags

from . import rbac
from . import redis_cache
from .admin_common import (EMAIL_RE, IST, AdminView, Refused, admin_name, admins, audit, aware, db, intval, iso, ist_day, media, now, ok, oid, paginate,
                           read_settings, text, truthy, when_ist)
from .config_manager import _write_row
from .models import Project, ProjectEnquiry, ProjectProperty, Property, PropertyEnquiry, User

log = logging.getLogger('apnaghar.enquiries')

SETTINGS_KEY = 'enquiries:settings'
DEFAULTS = {'staff_can_manage': True, 'staff_can_delete': False}
STATUSES = ('new', 'pending', 'contacted', 'follow_up', 'converted', 'closed')
STATUS_LABELS = {'new': 'New', 'pending': 'Pending', 'contacted': 'Contacted', 'follow_up': 'Follow-up', 'converted': 'Converted', 'closed': 'Closed'}
PRIORITIES = ('high', 'medium', 'low')
SOURCES = ('Website', 'Phone call', 'Walk-in', 'WhatsApp', 'E-mail', 'Referral', 'Other')
CATEGORIES = ('buy', 'rent', 'pg', 'commercial', 'land')
KINDS = ('property', 'project')


def get_settings():
    return read_settings(SETTINGS_KEY, DEFAULTS)


def _coll(kind):
    return db()[(PropertyEnquiry if kind == 'property' else ProjectEnquiry)._meta.db_table]


def _note(v, limit=1000):
    """Plain text only: tags are removed before storing (React escapes on display as well)."""
    return strip_tags(str(v or '')).strip()[:limit]


def _event(action, by, detail=''):
    return {'action': action, 'by': by, 'detail': text(detail, 300), 'at': now()}


def live_filter(extra=None):
    """Mongo condition for enquiries an admin has not deleted."""
    return {'crm.deleted_at': None, **(extra or {})}


def deleted_ids(kind):
    """Ids the customer-facing lists must hide after an admin soft delete."""
    return [d['_id'] for d in _coll(kind).find({'crm.deleted_at': {'$ne': None}}, {'_id': 1})]


def visible(queryset, kind):
    """An enquiry queryset without the ones an admin has deleted."""
    gone = deleted_ids(kind)
    return queryset.exclude(_id__in=gone) if gone else queryset


def prepare_submission(kind, data):
    """Website submissions: plain text only, and the same enquiry sent twice within a minute is stored once.
    Returns (earlier record or None, claim key to release if saving fails)."""
    for field in ('name', 'message'):
        if data.get(field):
            data[field] = strip_tags(str(data[field])).strip()
    same = {k: str(data.get(k) or '') for k in (f'{kind}_id', 'user_id', 'customer_id', 'contact_number', 'message', 'name')}
    key = 'ag:enquiry:submit:' + hashlib.sha256('|'.join([kind, *same.values()]).encode()).hexdigest()[:24]
    if redis_cache.claim(key, 60):
        return None, key
    model = PropertyEnquiry if kind == 'property' else ProjectEnquiry
    earlier = visible(model.objects.filter(**{f'{kind}_id': same[f'{kind}_id'], 'contact_number': same['contact_number'], 'message': same['message']}), kind).order_by('-created_at').first()
    return earlier, key


def project_type_of(project):
    """Projects have no type column of their own: it lives on their unit rows (older records: the sub-sub type)."""
    unit = ProjectProperty.objects.filter(project_id=project._id).first()
    return str((unit.project_type if unit else '') or project.sub_sub_project_type or '')


def release_submission(key):
    redis_cache.release(key)


# ------------------------------------------------------------------------------------------------------------------ reading
def _category(kind, d, listing):
    building = (getattr(listing, 'building_type', '') if listing else '') or d.get('enquiry_building_type') or ''
    ptype = (listing.property_type if listing and kind == 'property' else '') or d.get('enquiry_property_type') or d.get('enquiry_project_type') or ''
    deal = (listing.property_category_type if listing and kind == 'property' else '') or d.get('enquiry_property_category_type') or ''
    if re.search(r'plot|land', ptype, re.I):
        return 'land'
    if building == 'Commercial' or deal.startswith('Commercial'):
        return 'commercial'
    if deal.startswith('PG'):
        return 'pg'
    if deal == 'Rent':
        return 'rent'
    return 'buy'


def _image(obj, field):
    try:
        f = getattr(obj, field)
        return f.url if f and f.name else ''
    except Exception:     # noqa: BLE001
        return ''


def _number(v):
    try:
        n = float(str(v).strip())
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def _followup(f, names, at_now):
    due = aware(f.get('at'))
    return {'id': f['id'], 'at': iso(due), 'note': f.get('note', ''), 'state': f.get('state', 'scheduled'),
            'overdue': f.get('state', 'scheduled') == 'scheduled' and bool(due and due < at_now),
            'assigned_admin': names.get(f.get('assigned_admin_id') or '', {}).get('name', ''), 'assigned_admin_id': f.get('assigned_admin_id') or '',
            'created_by': f.get('created_by', ''), 'created_at': iso(f.get('created_at')), 'done_by': f.get('done_by', ''), 'done_at': iso(f.get('done_at'))}


def _load(kinds=KINDS, query=None):
    docs = [(kind, d) for kind in kinds for d in _coll(kind).find(query if query is not None else live_filter())]
    user_ids = {oid(d.get(k)) for _, d in docs for k in ('user_id', 'customer_id')} - {None}
    users = {str(u._id): u for u in User.objects.filter(_id__in=list(user_ids))} if user_ids else {}
    listings = {}
    for kind, model, key in (('property', Property, 'property_id'), ('project', Project, 'project_id')):
        ids = list({oid(d.get(key)) for k, d in docs if k == kind} - {None})
        for obj in (model.objects.filter(_id__in=ids) if ids else []):
            listings[(kind, str(obj._id))] = obj
    names, at_now = admins(), now()
    return [_row(kind, d, users, listings, names, at_now) for kind, d in docs]


def _row(kind, d, users, listings, names, at_now):
    crm = d.get('crm') or {}
    cust = users.get(str(d.get('customer_id') or ''))
    listing_id = str(d.get(f'{kind}_id') or '')
    listing = listings.get((kind, listing_id))
    owner = users.get(str((listing.user_id if listing else d.get('user_id')) or ''))
    created = aware(d.get('created_at')) or d['_id'].generation_time
    followups = [_followup(f, names, at_now) for f in crm.get('followups', [])]
    pending = sorted((f for f in followups if f['state'] == 'scheduled'), key=lambda f: f['at'] or '')
    mobile = str(d.get('contact_number') or (cust.mobile_number if cust else '') or (getattr(cust, 'unverified_mobile', '') if cust else '') or '').strip()
    email = str(crm.get('email') or (cust.email if cust else '') or '').strip()
    title = ((listing.property_name if kind == 'property' else listing.project_name) if listing else '') or d.get('enquiry_property_name') or d.get('project_name') or ''
    city = (listing.city_name if listing else '') or d.get('enquiry_property_city') or d.get('project_city') or ''
    price = None
    if kind == 'property':
        if listing:
            price = _number(listing.rent) if listing.property_category_type in ('Rent', 'PG/Co-living', 'Commercial Lease') else _number(listing.property_price)
        price = price or _number(d.get('enquiry_property_price'))
    else:
        price = _number(listing.average_project_price if listing else d.get('enquiry_average_project_price'))
    image = (_image(listing, 'cover_image') if listing else '') or media(d.get('enquiry_cover_image'))
    deal = (listing.property_category_type if listing and kind == 'property' else d.get('enquiry_property_category_type')) or ''
    aid = crm.get('assigned_admin_id') or ''
    return {
        '_id': str(d['_id']), 'kind': kind, 'ref': ('ENQ-' if kind == 'property' else 'PRJ-') + str(d['_id'])[-8:].upper(),
        'name': d.get('name') or (cust.full_name if cust else '') or 'Unknown', 'mobile': mobile, 'email': email, 'message': d.get('message') or '',
        'customer_id': str(d.get('customer_id') or ''), 'customer_image': _image(cust, 'profile_image') if cust else '',
        'status': crm.get('status') or 'new', 'priority': crm.get('priority') or 'medium', 'source': crm.get('source') or '',
        'assigned_admin_id': aid, 'assigned_admin': names.get(aid, {}).get('name', ''),
        'created_at': iso(created), 'updated_at': iso(crm.get('updated_at') or d.get('updated_at')),
        'listing_id': listing_id, 'listing_title': title, 'listing_image': image, 'listing_available': bool(listing and listing.deleted_at is None),
        'category': _category(kind, d, listing), 'deal': deal,
        'listing_type': ((listing.property_type if kind == 'property' else d.get('enquiry_project_type') or listing.sub_sub_project_type) if listing else d.get('enquiry_property_type') or d.get('enquiry_project_type')) or '',
        'city': str(city).strip().title(), 'location': (listing.address if listing else d.get('enquiry_address')) or '', 'price': price,
        'owner': {'id': str(owner._id), 'name': owner.full_name or '', 'type': owner.user_type or '', 'company': owner.company_name or '', 'mobile': str(owner.mobile_number or ''), 'email': owner.email or ''} if owner else None,
        'followup': pending[0] if pending else None, 'overdue': any(f['overdue'] for f in pending), 'followups': followups,
    }


def _summary(r):
    return {k: v for k, v in r.items() if k not in ('followups', 'owner')}


def _filtered(rows, d):
    """Every filter except the status tab, so the tabs and cards can count within the current search."""
    q = text(d.get('search'), 100).lower()
    listing = text(d.get('listing'), 100).lower()
    kind, category, priority = d.get('kind'), d.get('category'), d.get('priority')
    city = text(d.get('city'), 60).lower()
    d1, d2 = text(d.get('date_from'), 10), text(d.get('date_to'), 10)
    out = []
    for r in rows:
        if q:
            digits = re.sub(r'\D', '', q)
            hit = any(q in str(r[k]).lower() for k in ('name', 'email', 'ref')) or (len(digits) >= 3 and digits in re.sub(r'\D', '', r['mobile']))
            if not hit:
                continue
        if listing and listing not in r['listing_title'].lower() and listing not in r['listing_id'].lower():
            continue
        if kind in KINDS and r['kind'] != kind:
            continue
        if category in CATEGORIES and r['category'] != category:
            continue
        if priority in PRIORITIES and r['priority'] != priority:
            continue
        if city and r['city'].lower() != city:
            continue
        day = ist_day(datetime.fromisoformat(r['created_at']))
        if (d1 and day < d1) or (d2 and day > d2):
            continue
        out.append(r)
    return out


def _stats(rows):
    by = {s: sum(r['status'] == s for r in rows) for s in STATUSES}
    return {'total': len(rows), **by, 'pending_followups': sum(bool(r['followup']) for r in rows), 'overdue': sum(r['overdue'] for r in rows)}


def _by_tab(rows, d):
    status = d.get('status')
    if status in STATUSES:
        rows = [r for r in rows if r['status'] == status]
    follow = d.get('followup')
    if follow == 'open':
        rows = [r for r in rows if r['followup']]
    elif follow == 'overdue':
        rows = [r for r in rows if r['overdue']]
    return rows


# ------------------------------------------------------------------------------------------------------------------ views
class _E(AdminView):
    manage = False

    def check(self, request):
        if self.manage and not rbac.has(request.user, 'enquiries.create', 'enquiries.edit', 'enquiries.delete'):
            raise Refused('Your admin account may view enquiries but not change them.', 403, 'forbidden')


def _viewer(request):
    return {'id': str(request.user.pk), 'is_superuser': bool(request.user.is_superuser), 'can_manage': rbac.has(request.user, 'enquiries.create', 'enquiries.edit'),
            'can_delete': rbac.has(request.user, 'enquiries.delete')}


def _admin_options():
    return [{'id': a['id'], 'name': a['name']} for a in admins().values() if a['is_active']]


class ListView(_E):
    def run(self, request, d):
        everything = _load()
        scoped = _filtered(everything, d)
        rows = _by_tab(scoped, d)
        rows = sorted(rows, key=lambda r: r['created_at'], reverse=d.get('sort') != 'oldest')
        if truthy(d.get('export')):
            audit(request, 'enquiry_export', 'enquiries', detail=f'{len(rows)} rows')
            page, meta = rows, {'total': len(rows), 'page': 1, 'pages': 1, 'page_size': len(rows)}
        else:
            page, meta = paginate(rows, d)
        return ok('OK', enquiries=[_summary(r) for r in page], stats=_stats(everything), counts=_stats(scoped), **meta,
                  cities=sorted({r['city'] for r in everything if r['city']}), admins=_admin_options(), viewer=_viewer(request),
                  database_empty=not everything)


def _find(d):
    kind, _id = d.get('kind'), oid(d.get('enquiry_id'))
    if kind not in KINDS or _id is None:
        raise Refused('Enquiry not found.', 404, 'not_found')
    doc = _coll(kind).find_one(live_filter({'_id': _id}))
    if doc is None:
        raise Refused('Enquiry not found.', 404, 'not_found')
    return kind, doc


def _detail(kind, _id):
    r = _load((kind,), {'_id': _id})[0]
    doc = _coll(kind).find_one({'_id': _id})
    crm = doc.get('crm') or {}
    cust = User.objects.filter(_id=oid(r['customer_id'])).first() if oid(r['customer_id']) else None
    r['customer'] = None if cust is None else {
        'id': str(cust._id), 'name': cust.full_name or '', 'email': cust.email or '', 'mobile': str(cust.mobile_number or getattr(cust, 'unverified_mobile', '') or ''),
        'user_type': cust.user_type or '', 'city': cust.city or '', 'registered_at': iso(cust.created_at), 'method': getattr(cust, 'registration_method', '') or '',
        'removed': cust.deleted_at is not None}
    r['notes'] = [{'text': n['text'], 'by': n.get('by', ''), 'at': iso(n.get('at'))} for n in crm.get('notes', [])][::-1]
    activity = [{'action': a['action'], 'by': a.get('by', ''), 'detail': a.get('detail', ''), 'at': iso(a.get('at'))} for a in crm.get('activity', [])]
    # the only event known for every enquiry is when it was received; nothing else is reconstructed
    if not any(a['action'] == 'Enquiry created' for a in activity):
        activity.insert(0, {'action': 'Enquiry received', 'by': '', 'detail': '', 'at': r['created_at']})
    r['activity'] = activity[::-1]
    return r


class DetailView(_E):
    def run(self, request, d):
        kind, doc = _find(d)
        return ok('OK', enquiry=_detail(kind, doc['_id']), viewer=_viewer(request), admins=_admin_options(), sources=list(SOURCES))


def _contact_fields(d, errors, require):
    out = {}
    if require or 'name' in d:
        name = _note(d.get('name'), 100)
        if len(name) < 2:
            errors['name'] = 'Enter the customer name.'
        out['name'] = name
    if require or 'mobile' in d:
        mobile = re.sub(r'[\s-]', '', str(d.get('mobile') or ''))
        if not re.fullmatch(r'\+?\d{8,14}', mobile):
            errors['mobile'] = 'Enter a valid mobile number (8 to 14 digits).'
        out['contact_number'] = mobile
    if require or 'message' in d:
        message = _note(d.get('message'), 255)
        if len(message) < 2:
            errors['message'] = 'Enter the customer message.'
        out['message'] = message
    if 'email' in d:
        email = text(d.get('email'), 254).lower()
        if email and not EMAIL_RE.match(email):
            errors['email'] = 'Enter a valid e-mail address.'
        out['crm.email'] = email
    if 'source' in d:
        if d.get('source') and d['source'] not in SOURCES:
            errors['source'] = 'Choose a source.'
        out['crm.source'] = d.get('source') or ''
    return out


class CreateView(_E):
    """Manual enquiry taken by an admin (phone, walk-in...). Stored in the same collection, shaped like a website enquiry."""
    manage = True

    def run(self, request, d):
        kind, errors = d.get('kind') or 'property', {}
        listing = None
        if kind in KINDS and oid(d.get('listing_id')):
            listing = (Property if kind == 'property' else Project).objects.filter(_id=oid(d.get('listing_id')), deleted_at__isnull=True).first()
        if listing is None:
            errors['listing_id'] = 'Choose a property or project from the list.'
        fields = _contact_fields(d, errors, require=True)
        priority = d.get('priority') or 'medium'
        if priority not in PRIORITIES:
            errors['priority'] = 'Choose a priority.'
        if errors:
            raise Refused('Please correct the highlighted fields.', errors=errors)
        fingerprint = hashlib.sha256(f"{kind}|{listing._id}|{fields['contact_number']}|{fields['message']}".encode()).hexdigest()[:24]
        recent = {f'{kind}_id': str(listing._id), 'contact_number': fields['contact_number'], 'message': fields['message'],
                  'created_at': {'$gte': now() - timedelta(minutes=10)}, 'crm.deleted_at': None}
        if _coll(kind).count_documents(recent) or not redis_cache.claim(f'ag:enquiry:create:{fingerprint}', 30):
            raise Refused('This enquiry has just been added.', 409, 'duplicate')
        base = {'user_id': str(listing.user_id or ''), 'customer_id': '', 'name': fields['name'], 'contact_number': fields['contact_number'],
                'message': fields['message'], 'user_type': ''}
        if kind == 'property':
            rental = listing.property_category_type in ('Rent', 'PG/Co-living', 'Commercial Lease')
            obj = PropertyEnquiry.objects.create(
                **base, property_id=str(listing._id), enquiry_property_category_type=listing.property_category_type or '', enquiry_address=listing.address or '',
                enquiry_property_price=float((listing.rent if rental else listing.property_price) or 0), rent=float(listing.rent or 0),
                rent_duration=listing.rent_duration or '', enquiry_property_name=listing.property_name or '', enquiry_property_city=listing.city_name or '',
                enquiry_property_type=listing.property_type or '', enquiry_building_type=listing.building_type or '', enquiry_bhk_type=listing.bhk_type or '',
                enquiry_cover_image=str(listing.cover_image or ''))
        else:
            obj = ProjectEnquiry.objects.create(
                **base, project_id=str(listing._id), project_name=listing.project_name or '', project_city=listing.city_name or '',
                enquiry_project_type=project_type_of(listing), enquiry_building_type=listing.building_type or '', enquiry_address=listing.address or '',
                enquiry_average_project_price=str(listing.average_project_price or ''), enquiry_cover_image=str(listing.cover_image or ''))
        who = admin_name(request)
        crm = {'status': 'new', 'priority': priority, 'source': fields.get('crm.source') or 'Phone call', 'email': fields.get('crm.email', ''),
               'created_by': who, 'updated_at': now(), 'activity': [_event('Enquiry created', who, 'Added by an administrator')]}
        _coll(kind).update_one({'_id': ObjectId(str(obj._id))}, {'$set': {'crm': crm}})
        audit(request, 'enquiry_create', obj._id, ['enquiry'], kind)
        return ok('Enquiry added.', enquiry=_detail(kind, ObjectId(str(obj._id))))


class ListingSearchView(_E):
    """Type-ahead for the Add Enquiry form."""

    def run(self, request, d):
        kind = d.get('kind') if d.get('kind') in KINDS else 'property'
        model, name = (Property, 'property_name') if kind == 'property' else (Project, 'project_name')
        q = text(d.get('search'), 80)
        if not oid(q):
            q = ' '.join(re.sub(r'[^\w ]+', ' ', q).split())      # the Mongo driver turns icontains into a pattern
        if oid(q):
            found = model.objects.filter(_id=oid(q), deleted_at__isnull=True)
        elif q:
            found = model.objects.filter(**{f'{name}__icontains': q}, deleted_at__isnull=True)[:20]
        else:
            found = model.objects.filter(deleted_at__isnull=True).order_by('-_id')[:20]
        return ok('OK', listings=[{'id': str(o._id), 'title': getattr(o, name) or 'Untitled', 'city': o.city_name or ''} for o in found])


class ActionView(_E):
    """Every change to a lead. Each one appends a real activity entry (who, when) and an audit row."""
    manage = True

    def run(self, request, d):
        kind, doc = _find(d)
        action = str(d.get('action') or '')
        handler = getattr(self, 'do_' + action, None)
        if handler is None:
            raise Refused('Unknown action.', code='unknown_action')
        crm = doc.get('crm') or {}
        who = admin_name(request)
        message, changes, events = handler(request, d, doc, crm, who)
        update = {'$set': {**changes, 'crm.updated_at': now()}}
        if events:
            update['$push'] = {'crm.activity': {'$each': events}}
        _coll(kind).update_one({'_id': doc['_id']}, update)
        audit(request, 'enquiry_' + action, doc['_id'], [k.replace('crm.', '') for k in changes][:8], '; '.join(e['action'] for e in events))
        return ok(message, enquiry=None if action == 'delete' else _detail(kind, doc['_id']))

    def _status(self, new, crm, who, reason=''):
        old = crm.get('status') or 'new'
        if new == old:
            return {}, []
        changes = {'crm.status': new}
        stamp = {'contacted': 'crm.contacted_at', 'converted': 'crm.converted_at', 'closed': 'crm.closed_at'}.get(new)
        if stamp:
            changes[stamp] = now()
        label = {'contacted': 'Customer contacted', 'converted': 'Lead converted', 'closed': 'Enquiry closed'}.get(new, 'Status updated')
        return changes, [_event(label, who, f'{STATUS_LABELS[old]} → {STATUS_LABELS[new]}' + (f'. {reason}' if reason else ''))]

    def do_status(self, request, d, doc, crm, who):
        new = d.get('status')
        if new not in STATUSES:
            raise Refused('Choose a valid status.')
        changes, events = self._status(new, crm, who, _note(d.get('reason'), 200))
        if not changes:
            raise Refused(f'This enquiry is already {STATUS_LABELS[new]}.', 409, 'no_change')
        return f'Status changed to {STATUS_LABELS[new]}.', changes, events

    def do_priority(self, request, d, doc, crm, who):
        new = d.get('priority')
        if new not in PRIORITIES:
            raise Refused('Choose a valid priority.')
        old = crm.get('priority') or 'medium'
        if new == old:
            raise Refused(f'Priority is already {new.title()}.', 409, 'no_change')
        return 'Priority updated.', {'crm.priority': new}, [_event('Priority changed', who, f'{old.title()} → {new.title()}')]

    def _admin(self, value):
        value = str(value or '')
        if value and not (admins().get(value) or {}).get('is_active'):
            raise Refused('Choose an active administrator.', errors={'assigned_admin_id': 'Unknown administrator.'})
        return value

    def do_assign(self, request, d, doc, crm, who):
        aid = self._admin(d.get('assigned_admin_id'))
        if aid == (crm.get('assigned_admin_id') or ''):
            raise Refused('No change in assignment.', 409, 'no_change')
        name = (admins().get(aid) or {}).get('name', '')
        return 'Assignment updated.', {'crm.assigned_admin_id': aid}, [_event('Administrator assigned' if aid else 'Assignment removed', who, name)]

    def do_note(self, request, d, doc, crm, who):
        note = _note(d.get('note'))
        if len(note) < 2:
            raise Refused('Write a note first.', errors={'note': 'Required.'})
        notes = crm.get('notes', [])
        if notes and notes[-1]['text'] == note and (now() - aware(notes[-1]['at'])).total_seconds() < 60:
            raise Refused('This note has just been saved.', 409, 'duplicate')
        return 'Note added.', {'crm.notes': notes + [{'text': note, 'by': who, 'at': now()}]}, [_event('Note added', who)]

    def do_edit(self, request, d, doc, crm, who):
        errors = {}
        fields = _contact_fields(d, errors, require=False)
        if errors:
            raise Refused('Please correct the highlighted fields.', errors=errors)
        current = {'name': doc.get('name'), 'contact_number': doc.get('contact_number'), 'message': doc.get('message'),
                   'crm.email': crm.get('email') or '', 'crm.source': crm.get('source') or ''}
        if 'crm.email' in fields and not crm.get('email'):
            linked = User.objects.filter(_id=oid(doc.get('customer_id'))).first() if oid(doc.get('customer_id')) else None
            if linked and fields['crm.email'] == str(linked.email or '').lower():
                del fields['crm.email']         # unchanged value that comes from the customer account stays linked to it
        changes = {k: v for k, v in fields.items() if v != current.get(k)}
        if not changes:
            raise Refused('Nothing was changed.', 409, 'no_change')
        labels = {'name': 'name', 'contact_number': 'mobile', 'message': 'message', 'crm.email': 'e-mail', 'crm.source': 'source'}
        # keep what the customer originally submitted the first time it is edited
        if 'original' not in crm and any(not k.startswith('crm.') for k in changes):
            changes['crm.original'] = {k: doc.get(k) for k in ('name', 'contact_number', 'message')}
        return 'Enquiry updated.', changes, [_event('Enquiry edited', who, 'Changed ' + ', '.join(labels[k] for k in changes if k in labels))]

    def _due(self, d):
        errors = {}
        due = when_ist(d.get('at'), 'at', errors)
        if due is None:
            errors.setdefault('at', 'Choose the follow-up date and time.')
        elif due < now() - timedelta(minutes=1):
            errors['at'] = 'The follow-up must be in the future.'
        if errors:
            raise Refused(errors['at'], errors=errors)
        return due

    def do_schedule(self, request, d, doc, crm, who):
        due = self._due(d)
        aid = self._admin(d.get('assigned_admin_id'))
        note = _note(d.get('note'))
        items = [dict(f) for f in crm.get('followups', [])]
        replace = str(d.get('followup_id') or '')
        if replace:
            target = next((f for f in items if f['id'] == replace and f.get('state') == 'scheduled'), None)
            if target is None:
                raise Refused('That follow-up is no longer open.', 409, 'invalid_state')
            target.update(state='rescheduled', done_by=who, done_at=now())
        elif any(f.get('state') == 'scheduled' and aware(f['at']) == due for f in items):
            raise Refused('A follow-up is already scheduled for that time.', 409, 'duplicate')
        items.append({'id': str(ObjectId()), 'at': due, 'note': note, 'state': 'scheduled', 'assigned_admin_id': aid, 'created_by': who, 'created_at': now()})
        shown = due.astimezone(IST).strftime('%d %b %Y, %I:%M %p')
        events = [_event('Follow-up rescheduled' if replace else 'Follow-up scheduled', who, shown)]
        changes = {'crm.followups': items}
        if note:
            changes['crm.notes'] = crm.get('notes', []) + [{'text': note, 'by': who, 'at': now()}]
            events.append(_event('Note added', who, 'With the follow-up'))
        if aid and aid != (crm.get('assigned_admin_id') or ''):
            changes['crm.assigned_admin_id'] = aid
            events.append(_event('Administrator assigned', who, admins()[aid]['name']))
        status = d.get('status') or ('follow_up' if (crm.get('status') or 'new') in ('new', 'pending', 'contacted') else '')
        if status:
            if status not in STATUSES:
                raise Refused('Choose a valid status.')
            more, extra = self._status(status, crm, who)
            changes.update(more)
            events += extra
        return 'Follow-up rescheduled.' if replace else 'Follow-up scheduled.', changes, events

    def do_complete_followup(self, request, d, doc, crm, who):
        items = [dict(f) for f in crm.get('followups', [])]
        target = next((f for f in items if f['id'] == str(d.get('followup_id') or '') and f.get('state') == 'scheduled'), None)
        if target is None:
            raise Refused('That follow-up is no longer open.', 409, 'invalid_state')
        target.update(state='completed', done_by=who, done_at=now())
        return 'Follow-up marked as completed.', {'crm.followups': items}, [_event('Follow-up completed', who)]

    def do_delete(self, request, d, doc, crm, who):
        if not _viewer(request)['can_delete']:
            raise Refused('Your admin account is not allowed to delete enquiries.', 403, 'forbidden')
        reason = _note(d.get('reason'), 200)
        return 'Enquiry deleted.', {'crm.deleted_at': now(), 'crm.deleted_by': who, 'crm.delete_reason': reason}, [_event('Enquiry deleted', who, reason)]


class AnalyticsView(_E):
    def run(self, request, d):
        today = now().astimezone(IST).date()
        d1, d2 = text(d.get('date_from'), 10), text(d.get('date_to'), 10)
        if not (d1 or d2):
            days = intval(d.get('days'), 30)
            days = days if days in (7, 30, 90) else 30
            d1, d2 = (today - timedelta(days=days - 1)).isoformat(), today.isoformat()
        try:
            start = datetime.strptime(d1 or d2, '%Y-%m-%d').date()
            end = datetime.strptime(d2 or today.isoformat(), '%Y-%m-%d').date()
        except ValueError:
            raise Refused('Enter valid dates.')
        if end < start or (end - start).days > 731:
            raise Refused('Choose a date range of up to two years, start before end.')
        rows = [r for r in _load() if start.isoformat() <= ist_day(datetime.fromisoformat(r['created_at'])) <= end.isoformat()]
        monthly = (end - start).days > 92
        buckets = {}
        day = start
        while day <= end:
            buckets.setdefault(day.isoformat()[:7 if monthly else 10], 0)
            day += timedelta(days=1)
        for r in rows:
            buckets[ist_day(datetime.fromisoformat(r['created_at']))[:7 if monthly else 10]] += 1

        def tally(key):
            out = {}
            for r in rows:
                out[r[key] or 'Not recorded'] = out.get(r[key] or 'Not recorded', 0) + 1
            return [{'label': k, 'count': v} for k, v in sorted(out.items(), key=lambda x: -x[1])]

        stats = _stats(rows)
        return ok('OK', date_from=start.isoformat(), date_to=end.isoformat(), total=len(rows), converted=stats['converted'],
                  conversion_rate=round(100 * stats['converted'] / len(rows), 1) if rows else None,
                  over_time=[{'label': k, 'count': v} for k, v in buckets.items()], categories=tally('category'), cities=tally('city')[:10],
                  statuses=[{'label': STATUS_LABELS[s], 'count': stats[s]} for s in STATUSES])


class SettingsView(_E):
    def run(self, request, d):
        return ok('OK', settings=get_settings(), viewer=_viewer(request))


class SettingsSaveView(_E):
    superuser_only = True

    def run(self, request, d):
        cfg = get_settings()
        merged = {k: truthy(d[k]) if k in d else cfg[k] for k in DEFAULTS}
        _write_row(SETTINGS_KEY, 'enquiries', merged, None, admin_name(request))
        changed = [k for k in merged if merged[k] != cfg[k]]
        audit(request, 'enquiry_settings', SETTINGS_KEY, changed, '; '.join(f'{k}: {cfg[k]} -> {merged[k]}' for k in changed))
        return ok('Enquiry permissions saved.', settings=merged)


ADMIN_ROUTES = (('list', ListView), ('detail', DetailView), ('create', CreateView), ('listings', ListingSearchView), ('action', ActionView),
                ('analytics', AnalyticsView), ('settings', SettingsView), ('settings/save', SettingsSaveView))
