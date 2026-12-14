"""One mobile number and one e-mail address per customer account, whatever the role.

* An account HOLDS every number in `mobile_number` / `unverified_mobile` and its `email`. Verified, unverified and soft-deleted accounts
  all count. Numbers are compared in E.164, e-mail addresses trimmed and lower-cased (dots and +tags are significant).
* `users.mobile_key` / `users.email_key` carry the canonical value and have partial UNIQUE indexes, so two parallel requests cannot both
  succeed (MongoDB is standalone here: no multi-document transactions).
* Duplicates that already existed are left exactly as they are: those accounts carry no key until a Super Admin resolves the conflict, and
  `assert_free` still refuses the value to anyone else.
Storage format of the existing fields is unchanged (10-digit national number + country_code)."""
import logging
import re
from contextlib import contextmanager

from bson import ObjectId
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import connection
from pymongo.errors import DuplicateKeyError
from rest_framework.exceptions import APIException

log = logging.getLogger('apnaghar.identity')

KINDS = ('mobile', 'email')
INDEXES = {'mobile': 'uq_users_mobile_key', 'email': 'uq_users_email_key'}
MESSAGES = {
    'mobile': 'This mobile number is already registered with ApnaGhar. Please log in to your existing account.',
    'email': 'This email address is already registered with ApnaGhar. Please log in or use a different email address.',
    'account': 'An account already exists with the provided details. Please log in to continue.',
}
CODES = {'mobile': 'mobile_exists', 'email': 'email_exists', 'account': 'account_exists'}
FIELDS = {'mobile': 'mobile_number', 'email': 'email', 'account': 'non_field_errors'}
_PROJECTION = {'mobile_number': 1, 'country_code': 1, 'unverified_mobile': 1, 'unverified_country_code': 1, 'email': 1}
_state = {'indexed': False}


def body(kind):
    return {'status': 0, 'code': CODES[kind], 'message': MESSAGES[kind], 'errors': {FIELDS[kind]: [MESSAGES[kind]]}}


class IdentityTaken(APIException):
    """409 with the structured body above, wherever it is raised from."""
    status_code = 409

    def __init__(self, kind):
        super().__init__(MESSAGES[kind])
        self.kind = kind
        self.detail = body(kind)


# ---------------------------------------------------------------------------------------------------------------- normalisation
def clean_email(value):
    return str(value or '').strip().lower()


def valid_email(value):
    try:
        validate_email(value)
    except ValidationError:
        return False
    return len(value) <= 254


def _parts(raw, country_code):
    """-> (country digits, national digits), forgiving: used for stored values too, which are never rejected."""
    text = str(raw or '').strip()
    digits = re.sub(r'\D', '', text)
    cc = re.sub(r'\D', '', str(country_code or '')) or '91'
    if text.startswith('+') or digits.startswith('00'):
        digits = digits[2:] if digits.startswith('00') else digits
        if digits.startswith('91') and len(digits) >= 12:
            cc = '91'
        if digits.startswith(cc):
            digits = digits[len(cc):]
    if cc == '91' and len(digits) == 12 and digits.startswith('91'):
        digits = digits[2:]
    return cc, digits.lstrip('0')


def canonical_mobile(raw, country_code='+91'):
    """E.164 form of a stored value ('' when there is no number)."""
    cc, number = _parts(raw, country_code)
    return f'+{cc}{number}' if number else ''


def split_mobile(raw, country_code='+91'):
    """Validate typed input. -> ('+91', '9876543210') or None."""
    if not re.fullmatch(r'\+?[\d\s().-]{6,24}', str(raw or '').strip()):
        return None
    cc, number = _parts(raw, country_code)
    ok = re.fullmatch(r'[6-9]\d{9}', number) if cc == '91' else 6 <= len(number) <= 14
    return (f'+{cc}', number) if ok else None


def tidy_mobile(raw, country_code):
    """For lookups: the stored national form when the input is a valid number, otherwise the input untouched."""
    parts = split_mobile(raw, country_code or '+91')
    return (parts[1], parts[0]) if parts else (raw, country_code)


def held(doc, kind):
    """Canonical values of one account, primary first."""
    if kind == 'email':
        email = clean_email(doc.get('email'))
        return [email] if email else []
    values = [canonical_mobile(doc.get('mobile_number'), doc.get('country_code')),
              canonical_mobile(doc.get('unverified_mobile'), doc.get('unverified_country_code') or doc.get('country_code'))]
    return list(dict.fromkeys(v for v in values if v))


# ---------------------------------------------------------------------------------------------------------------- storage
def users():
    connection.ensure_connection()
    coll = connection.connection.users
    if not _state['indexed']:
        try:
            for kind, name in INDEXES.items():
                coll.create_index(f'{kind}_key', name=name, unique=True, partialFilterExpression={f'{kind}_key': {'$type': 'string'}})
            _state['indexed'] = True
        except Exception as e:     # noqa: BLE001 - the application checks still run; `manage.py identity_keys` reports the cause
            log.error('identity index setup failed: %s', type(e).__name__)
    return coll


def holders(kind, value, exclude=None):
    """Ids of the OTHER accounts (deleted ones included) that hold this canonical value."""
    if not value:
        return []
    if kind == 'email':
        pattern = {'$regex': rf'^\s*{re.escape(value)}\s*$', '$options': 'i'}
        query = {'$or': [{'email': pattern}, {'email_key': value}]}
    else:
        # the last digits in any stored format; held() below settles country code and prefixes
        tail = r'\D*'.join(re.sub(r'\D', '', value)[-9:]) + r'\D*$'
        query = {'$or': [{'mobile_number': {'$regex': tail}}, {'unverified_mobile': {'$regex': tail}}, {'mobile_key': value}]}
    mine = str(exclude or '')
    return [d['_id'] for d in users().find(query, _PROJECTION) if str(d['_id']) != mine and value in held(d, kind)]


def taken(mobile=None, country_code='+91', email=None, exclude=None):
    """Which of the supplied identities belong to another account: [] | ['mobile'] | ['email'] | ['mobile', 'email']."""
    found = []
    if mobile and holders('mobile', canonical_mobile(mobile, country_code), exclude):
        found.append('mobile')
    if email and holders('email', clean_email(email), exclude):
        found.append('email')
    return found


def assert_free(mobile=None, country_code='+91', email=None, exclude=None):
    found = taken(mobile, country_code, email, exclude)
    if found:
        raise IdentityTaken(found[0] if len(found) == 1 else 'account')


def keys_for(user_id, changes):
    """Call before writing identity fields. Refuses a NEW value that another account holds; returns the key fields to store with it."""
    old = (users().find_one({'_id': user_id}, _PROJECTION) if user_id else None) or {}
    new = {**old, **{k: v for k, v in changes.items() if k in _PROJECTION}}
    keys = {}
    for kind in KINDS:
        values = held(new, kind)
        before = held(old, kind)
        for value in values:
            if value not in before and holders(kind, value, user_id):
                raise IdentityTaken(kind)
        primary = values[0] if values else None
        # A NEW value always carries its key: if a parallel request stored it after the check above, the unique index must refuse this
        # one. Only a value the account already held (a duplicate from before the rule) goes without a key.
        keys[f'{kind}_key'] = primary if primary and (primary not in before or not holders(kind, primary, user_id)) else None
    return keys


def _duplicate_kind(exc):
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        text = f'{exc} {getattr(exc, "details", "")}'
        if isinstance(exc, DuplicateKeyError) or 'E11000' in text:
            return next((k for k, name in INDEXES.items() if name in text or f'{k}_key' in text), 'account')
        exc = exc.__cause__ or exc.__context__
    return None


@contextmanager
def guard():
    """Turns a unique-index violation (a parallel request won the race) into the same 409 as the ordinary check."""
    try:
        yield
    except IdentityTaken:
        raise
    except Exception as e:
        kind = _duplicate_kind(e)
        if kind:
            raise IdentityTaken(kind) from e
        raise


def active_conflicts(user_id):
    """Kinds for which a live account already uses one of this (deleted) account's identities: restoring it would break that login."""
    doc = users().find_one({'_id': user_id}, _PROJECTION) or {}
    return [kind for kind in KINDS for value in held(doc, kind)
            if users().find_one({'_id': {'$in': holders(kind, value, user_id)}, 'deleted_at': None}, {'_id': 1})]


# ---------------------------------------------------------------------------------------------------------------- existing data
def duplicate_groups():
    """[{'kind', 'value', 'user_ids'}] for every identity held by more than one account."""
    seen = {}
    for doc in users().find({}, _PROJECTION):
        for kind in KINDS:
            for value in held(doc, kind):
                seen.setdefault((kind, value), []).append(str(doc['_id']))
    return [{'kind': k, 'value': v, 'user_ids': ids} for (k, v), ids in sorted(seen.items()) if len(ids) > 1]


def planned_keys():
    """[(user _id, key fields that differ from what is stored)]. Only the key fields are ever written."""
    docs = list(users().find({}, {**_PROJECTION, 'mobile_key': 1, 'email_key': 1}))
    count = {}
    for doc in docs:
        for kind in KINDS:
            for value in held(doc, kind):
                count[(kind, value)] = count.get((kind, value), 0) + 1
    plan = []
    for doc in docs:
        changes = {}
        for kind in KINDS:
            values = held(doc, kind)
            key = values[0] if values and count[(kind, values[0])] == 1 else None
            if doc.get(f'{kind}_key') != key:
                changes[f'{kind}_key'] = key
        if changes:
            plan.append((doc['_id'], changes))
    return plan


def sync_keys():
    plan = planned_keys()
    # clear first, then set, so a value moving between accounts never collides on the way
    for wanted_none in (True, False):
        for uid, changes in plan:
            part = {k: v for k, v in changes.items() if (v is None) == wanted_none}
            if part:
                try:
                    users().update_one({'_id': ObjectId(str(uid))}, {'$set': part})
                except DuplicateKeyError:
                    log.warning('identity key not stored for %s: the value is in use', uid)
    return len(plan)
