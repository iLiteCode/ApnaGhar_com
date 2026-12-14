"""Owner / builder / agent phone numbers on the customer website: who may see them, and what it costs.

Before this module every public listing answer carried the listing's phone number (`connect_to_no`) and the owner's account number
(`mobile_number`), and the browser decided whether to show it; the WhatsApp and Call buttons used the number with no check at all.

* POST /cust_api/contact_access/reveal is now the only way a customer obtains a protected number. It needs the signed customer
  session (customer_session.py), never a user id typed into the request, and applies the rule the Contact button always used:
  free contact views first, then the paid contact views ('Contact Details' benefit, as the primary category or as a bundled extra)
  of a subscription that is active today. Contact, WhatsApp and Call all call it and share that one quota. Each NEW contact (one
  listing, or one agent / builder profile) costs one view, charged atomically; a contact this customer has already unlocked is
  served again without a charge, also after the subscription has ended (the number was already disclosed to them).
* PhoneRedactionMiddleware blanks those numbers in every other JSON answer, except for the listing's own owner and for admins.

Collections: `contact_unlocks` (NEW, one row per customer + contact, unique) and the existing `contact_property` (property unlocks
are mirrored there, so the existing "Contacted properties" list keeps meaning what it says). Quotas stay in the existing `counts`.
"""
import json
import logging
import re
import time
from datetime import datetime, timezone as dt_tz

from bson import ObjectId
from django.http import JsonResponse
from pymongo.errors import DuplicateKeyError
from rest_framework.authentication import TokenAuthentication
from rest_framework.response import Response
from rest_framework.views import APIView

from . import customer_session
from . import subscriptions as subs
from .subscriptions import Refused

log = logging.getLogger('apnaghar.contact_access')

KINDS = ('property', 'project', 'profile')
ACTIONS = ('contact', 'whatsapp', 'call')
CATEGORY = 'Contact Details'                      # the subscription benefit that carries contact views
STALE_SECONDS = 30                                # a claim left in 'charging' this long is treated as unlocked (never charged twice)
REVEAL_PATH = '/cust_api/contact_access/reveal'

MESSAGES = {
    'login': 'Please log in to view contact details.',
    'no_subscription': 'Please purchase a subscription to access contact details.',
    'subscription_expired': 'Your subscription has expired. Renew it to view new contact details.',
    'limit_exhausted': 'Your contact viewing limit has been reached.',
    'contact_unavailable': 'Contact number is currently unavailable.',
    'not_found': 'This listing is no longer available.',
    'busy': 'Your request is already being processed. Please try again in a moment.',
    'server': 'Unable to verify subscription. Please try again.',
}

_indexed = {'done': False}


def _db():
    db = subs._db()
    if not _indexed['done']:
        try:
            db.contact_unlocks.create_index([('user_id', 1), ('kind', 1), ('target_id', 1)], unique=True, name='uq_contact_unlock')
            _indexed['done'] = True
        except Exception as e:     # noqa: BLE001 - without the index a reveal must not run (it is what stops double charges)
            log.error('contact_unlocks index missing: %s', type(e).__name__)
            raise
    return db


def _now():
    return datetime.now(dt_tz.utc)


def _oid(v):
    v = str(v or '').strip()
    return ObjectId(v) if ObjectId.is_valid(v) else None


def _ids(uid):
    """user_id is a string in new rows; some legacy rows may hold the ObjectId."""
    oid = _oid(uid)
    return [uid, oid] if oid else [uid]


# ------------------------------------------------------------------------------------------------------------------ phone numbers
def phone(raw, country_code='+91'):
    """A dialable number, or None. 10-digit national numbers get `country_code` (the app has always assumed +91)."""
    text = str(raw or '').strip()
    digits = re.sub(r'\D', '', text)
    cc = re.sub(r'\D', '', str(country_code or '')) or '91'
    if text.startswith('00'):
        digits, text = digits[2:], '+' + digits[2:]
    if len(digits) == 10:
        national = digits
    elif len(digits) == 11 and digits.startswith('0'):
        national = digits[1:]
    elif digits.startswith(cc) and len(digits) == len(cc) + 10:
        national = digits[len(cc):]
    elif text.startswith('+') and 8 <= len(digits) <= 15:      # already international, another country
        return {'country_code': '', 'national': digits, 'tel': '+' + digits, 'whatsapp': digits, 'display': '+' + digits}
    else:
        return None
    if not re.fullmatch(r'[1-9]\d{9}', national) or len(set(national)) == 1:
        return None
    display = f'+{cc} {national[:5]} {national[5:]}' if cc == '91' else f'+{cc} {national}'
    return {'country_code': '+' + cc, 'national': national, 'tel': f'+{cc}{national}', 'whatsapp': f'{cc}{national}', 'display': display}


def _account_phone(user):
    """The owner's account number, as UserSerializer.contact_mobile chooses it."""
    if not user:
        return None
    return phone(user.get('mobile_number'), user.get('country_code') or '+91') or phone(user.get('unverified_mobile'), user.get('unverified_country_code') or '+91')


# ------------------------------------------------------------------------------------------------------------------ targets
def _owner(db, user_id):
    oid = _oid(user_id)
    return db.users.find_one({'_id': oid, 'deleted_at': None}) if oid else None


def target(kind, target_id):
    """What a customer may contact: a public listing, or the profile of an agent / builder who has one. None when not public."""
    db, oid = _db(), _oid(target_id)
    if oid is None:
        return None
    if kind == 'profile':
        user = db.users.find_one({'_id': oid, 'deleted_at': None})
        uid = str(oid)
        public = user and (db.property.count_documents({'user_id': uid, 'deleted_at': None, 'admin_approval': {'$in': ['Approved', 'Pending']}}, limit=1)
                           or db.project.count_documents({'user_id': uid, 'deleted_at': None, 'admin_approval': 'Approved'}, limit=1))
        if not public:
            return None
        return {'owner_id': uid, 'name': user.get('full_name') or '', 'phone': _account_phone(user)}
    if kind == 'property':
        doc = db.property.find_one({'_id': oid, 'deleted_at': None}, {'user_id': 1, 'admin_approval': 1, 'connect_to_no': 1, 'connect_to_name': 1})
        if not doc or (doc.get('admin_approval') or '') not in ('Approved', 'Pending'):      # same rule as get_property_details
            return None
    else:
        doc = db.project.find_one({'_id': oid, 'deleted_at': None}, {'user_id': 1, 'admin_approval': 1, 'connect_to_no': 1, 'connect_to_name': 1})
        if not doc or (doc.get('admin_approval') or '') != 'Approved':                      # same rule as get_project_details
            return None
    owner = _owner(db, doc.get('user_id'))
    own = _account_phone(owner)
    listed = re.sub(r'\D', '', str(doc.get('connect_to_no') or ''))
    cc = own['country_code'] if own and own['country_code'] and listed[-10:] == own['national'] else '+91'
    return {'owner_id': str(doc.get('user_id') or ''), 'name': (owner or {}).get('full_name') or doc.get('connect_to_name') or '',
            'phone': phone(doc.get('connect_to_no'), cc) or own}          # the listing's number first, the owner's account number as fallback


# ------------------------------------------------------------------------------------------------------------------ entitlement
def _contact_plans(uid):
    """(active today, ended) subscriptions of this customer that include the Contact Details benefit."""
    active, ended = [], []
    for p in _db().purchase_plan_orders.find({'user_id': {'$in': _ids(uid)}}):
        try:
            covers = CATEGORY in subs._covers(p)
        except Exception:     # noqa: BLE001 - an unreadable legacy row grants nothing
            covers = False
        if not covers:
            continue
        state = subs.state_of(p)
        if state == 'active':
            active.append(p)
        elif state in ('expired', 'cancelled'):
            ended.append(p)
    return active, ended


def _refusal(ended):
    """Why a customer without usable contact views is refused. The existing quota code marks a plan Expired as soon as its views
    reach 0, so an ended plan whose date has not passed ran out of views; any other ended plan ran out of time."""
    day = subs.today()
    if any(p.get('plan_status') == 'Expired' and (subs._day(p.get('plan_expiry_date')) or day) > day for p in ended):
        return Refused(MESSAGES['limit_exhausted'], 403, 'limit_exhausted')
    if ended:
        return Refused(MESSAGES['subscription_expired'], 403, 'subscription_expired')
    return Refused(MESSAGES['no_subscription'], 403, 'no_subscription')


def _charge(uid):
    """Use one contact view, atomically: free views first (as the Contact button always did), then paid views of an active
    Contact Details subscription. -> ('free' | 'paid', purchase id or None). Raises Refused when there is nothing to use."""
    counts = _db().counts
    if counts.update_one({'user_id': uid, 'free_view_count': {'$gt': 0}}, {'$inc': {'free_view_count': -1}}).modified_count:
        return 'free', None
    active, ended = _contact_plans(uid)
    if not active:
        raise _refusal(ended)
    if not counts.update_one({'user_id': uid, 'paid_view_count': {'$gt': 0}}, {'$inc': {'paid_view_count': -1}}).modified_count:
        raise Refused(MESSAGES['limit_exhausted'], 403, 'limit_exhausted')
    try:
        from .views import check_and_expire_plan_if_needed      # the existing usage rule: a plan whose views reach 0 ends, the next starts
        check_and_expire_plan_if_needed(uid, CATEGORY)
    except Exception:     # noqa: BLE001 - the view is already charged; the maintenance worker repeats this check
        log.exception('plan exhaustion check failed')
    return 'paid', str(active[0]['_id'])


def remaining(uid):
    doc = _db().counts.find_one({'user_id': uid}) or {}
    return {'free': max(0, subs._int(doc.get('free_view_count'))), 'paid': max(0, subs._int(doc.get('paid_view_count')))}


# ------------------------------------------------------------------------------------------------------------------ reveal
def _payload(kind, target_id, t, uid, already, charged):
    p = t['phone']
    return {'kind': kind, 'id': str(target_id), 'name': t['name'], 'country_code': p['country_code'], 'phone': p['national'], 'display': p['display'],
            'tel': p['tel'], 'whatsapp': p['whatsapp'], 'already_unlocked': already, 'charged': charged, 'remaining': remaining(uid)}


def _used(col, row_id, action):
    col.update_one({'_id': row_id}, {'$inc': {f'actions.{action}': 1}, '$set': {'last_used_at': _now()}})


def _claim(col, key, t, action):
    """Insert this customer's claim on the contact. -> (claim id, None) for a new claim, or (None, existing unlocked row)."""
    for _ in range(2):
        try:
            row_id = col.insert_one({**key, 'owner_id': t['owner_id'], 'state': 'charging', 'first_action': action, 'actions': {},
                                     'created_at': _now()}).inserted_id
            return row_id, None
        except DuplicateKeyError:
            pass
        deadline = time.monotonic() + 3                         # another tab is unlocking the same contact right now
        while True:
            row = col.find_one(key)
            if row is None:
                break                                           # that attempt was refused: try once more ourselves
            if row.get('state') == 'unlocked':
                return None, row
            age = (_now() - row['created_at'].replace(tzinfo=row['created_at'].tzinfo or dt_tz.utc)).total_seconds()
            if age >= STALE_SECONDS:                            # crashed while charging: it may have charged, so never charge again
                col.update_one({'_id': row['_id'], 'state': 'charging'}, {'$set': {'state': 'unlocked', 'source': 'recovered', 'unlocked_at': _now()}})
                return None, col.find_one({'_id': row['_id']})
            if time.monotonic() > deadline:
                raise Refused(MESSAGES['busy'], 409, 'busy')
            time.sleep(0.15)
    raise Refused(MESSAGES['busy'], 409, 'busy')


def reveal(uid, kind, target_id, action):
    """The number of a contact for this signed-in customer, charging one contact view if they have not unlocked it before."""
    t = target(kind, target_id)
    if t is None:
        raise Refused(MESSAGES['not_found'], 404, 'not_found')
    if t['phone'] is None:                                      # checked before any charge
        raise Refused(MESSAGES['contact_unavailable'], 422, 'contact_unavailable')
    if t['owner_id'] == uid:                                    # their own listing / profile
        return _payload(kind, target_id, t, uid, True, None)
    col = _db().contact_unlocks
    key = {'user_id': uid, 'kind': kind, 'target_id': str(target_id)}
    row = col.find_one({**key, 'state': 'unlocked'})
    if row is None:
        claim, row = _claim(col, key, t, action)
    else:
        claim = None
    if row is not None:
        _used(col, row['_id'], action)
        return _payload(kind, target_id, t, uid, True, None)
    try:
        source, purchase_id = _charge(uid)
    except Refused:
        col.delete_one({'_id': claim, 'state': 'charging'})    # nothing was charged
        raise
    col.update_one({'_id': claim}, {'$set': {'state': 'unlocked', 'source': source, 'purchase_id': purchase_id, 'unlocked_at': _now()}})
    _used(col, claim, action)
    if kind == 'property':
        try:
            _db().contact_property.update_one({'user_id': uid, 'property_id': str(target_id)}, {'$setOnInsert': {'user_id': uid, 'property_id': str(target_id)}}, upsert=True)
        except Exception:     # noqa: BLE001 - only the "Contacted properties" list depends on it
            log.warning('contact_property mirror skipped')
    return _payload(kind, target_id, t, uid, False, source)


class ContactRevealAPIView(APIView):
    """POST {kind: property|project|profile, id, action: contact|whatsapp|call} with the customer session (X-Customer-Session)."""
    authentication_classes = []           # customers prove who they are with the signed session, nothing typed into the request
    permission_classes = []

    def post(self, request):
        user = customer_session.current_customer(request)
        if user is None:
            sent = bool(request.META.get('HTTP_X_CUSTOMER_SESSION') or request.data.get('session_token'))
            return Response({'status': 0, 'code': 'login_required', 'message': customer_session.LOGIN_REQUIRED if sent else MESSAGES['login']}, status=401)
        kind, target_id, action = str(request.data.get('kind') or ''), str(request.data.get('id') or ''), str(request.data.get('action') or 'contact')
        if kind not in KINDS or action not in ACTIONS or _oid(target_id) is None:
            return Response({'status': 0, 'code': 'not_found', 'message': MESSAGES['not_found']}, status=404)
        try:
            data = reveal(str(user._id), kind, target_id, action)
        except Refused as e:
            return Response({'status': 0, 'code': e.code, 'message': e.message}, status=e.status)
        except Exception:     # noqa: BLE001 - never hand out a number when the check itself failed
            log.exception('contact reveal failed')
            return Response({'status': 0, 'code': 'server', 'message': MESSAGES['server']}, status=500)
        return Response({'status': 1, **data})


# ------------------------------------------------------------------------------------------------------------------ redaction
LISTING_KEYS = ('connect_to_no', 'property_owner_mobile_number', 'connect_to_email')
PERSON_KEYS = ('mobile_number', 'contact_mobile', 'unverified_mobile', 'email')
# answers that carry another customer's full account record (owner / agent / builder profile)
PROFILE_PATHS = frozenset(('/cust_api/get_property_details', '/cust_api/get_project_details', '/cust_api/agent_property_list',
                           '/cust_api/agent_project_list', '/cust_api/get_profile'))
_MARKERS = tuple(f'"{k}"'.encode() for k in LISTING_KEYS)


def scrub(node, viewer, people):
    """Blank protected numbers and e-mail addresses in a decoded JSON answer, in place. A listing's contact details stay only for
    the listing's owner; account details (on the profile answers) only for that account itself. -> True when something was blanked."""
    changed, stack = False, [node]
    while stack:
        n = stack.pop()
        if isinstance(n, dict):
            if any(k in n for k in LISTING_KEYS) and (not viewer or str(n.get('user_id') or '') != viewer):
                for k in LISTING_KEYS:
                    if n.get(k):
                        n[k], changed = '', True
            if people and '_id' in n and 'mobile_number' in n and (not viewer or str(n.get('_id') or '') != viewer):
                for k in PERSON_KEYS:
                    if n.get(k):
                        n[k], changed = '', True
            stack.extend(v for v in n.values() if isinstance(v, (dict, list)))
        elif isinstance(n, list):
            stack.extend(v for v in n if isinstance(v, (dict, list)))
    return changed


def _is_staff(request):
    if not str(request.META.get('HTTP_AUTHORIZATION') or '').startswith('Token '):
        return False
    try:
        found = TokenAuthentication().authenticate(request)
    except Exception:     # noqa: BLE001
        return False
    return bool(found and found[0].is_active and found[0].is_staff)


class PhoneRedactionMiddleware:
    """Removes protected phone numbers and e-mail addresses from JSON answers on every service (all share this base MIDDLEWARE)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if getattr(response, 'streaming', False) or 'json' not in str(response.get('Content-Type') or ''):
            return response
        path = request.path_info.rstrip('/')
        body = response.content
        people = path in PROFILE_PATHS and b'"mobile_number"' in body
        if path == REVEAL_PATH or not (people or any(m in body for m in _MARKERS)) or _is_staff(request):
            return response
        try:
            data = json.loads(body)
            if scrub(data, customer_session.viewer_id(request), people):
                response.content = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
                if response.has_header('Content-Length'):
                    response['Content-Length'] = str(len(response.content))
            return response
        except Exception:     # noqa: BLE001 - fail closed: an answer that could not be cleaned is not sent
            log.exception('phone redaction failed on %s', path)
            return JsonResponse({'status': 0, 'msg': 'Something went wrong. Please try again.'}, status=500)
