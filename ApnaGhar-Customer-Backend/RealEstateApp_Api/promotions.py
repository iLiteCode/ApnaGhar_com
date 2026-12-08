"""Offers & Coupons: the rules shared by the website, the checkout and the Admin panel, plus the Admin API.

Collections
  offers             the existing collection. Owner-created property offers keep their fields; admin promotions and the new rule fields
                     are optional additions. Soft delete (`deleted_at`) is the existing mechanism and is shown as "Archived".
  coupons            NEW: coupon codes (unique).
  promo_redemptions  NEW: one row per discount applied to a checkout: reserved -> redeemed (after verified payment) | released.
  promo_usage        NEW: per (promotion, user) counter, so the per-user limit is enforced atomically.
  offer_events       NEW: privacy-conscious view / click / coupon-attempt events (random browser id only, no IP address).

APPROVAL (`status`: Pending / Approved / Disapproved) and PUBLICATION (derived: live / scheduled / expired / inactive / unpublished /
archived) are separate: an approved offer outside its validity window is not live.

A discount is money only at subscription checkout (the one thing ApnaGhar sells online): the server computes it, reserves usage
before the Razorpay order exists and counts it only after the payment is verified."""
import hashlib
import logging
import re
import secrets
import threading
import time as time_mod
import uuid
from datetime import datetime, timedelta, timezone as dt_tz
from decimal import ROUND_HALF_UP, Decimal

import pytz
import requests
from bson import ObjectId
from django.db import connection
from pymongo.errors import DuplicateKeyError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import rbac
from . import config_manager as cm
from . import email_service as es
from . import redis_cache
from .account_guard import is_blocked_now
from .config_manager import ConfigError, _Viewer, _err, _get_row, _ok, _pub, _write_row
from .models import Property, User
from .subscriptions import Refused, dec, effective_price, get_settings as plan_settings, is_admin_request, minor, money, save_image  # noqa: F401

log = logging.getLogger('apnaghar.promotions')

IST = pytz.timezone('Asia/Kolkata')
SETTINGS_KEY = 'offers:settings'
RESERVATION_MINUTES = 20
CATEGORIES = ('Subscription Plan Offer', 'Property Listing Offer', 'Project Listing Offer', 'Featured Property Offer', 'Premium Listing Offer', 'New User Offer',
              'Festival Offer', 'Seasonal Offer', 'Referral Offer', 'City-Specific Offer', 'Custom Promotional Offer')
PROPERTY_CATEGORY = 'Property Offer'          # label for the existing owner-created offers, which have no category field
# the user types the platform actually records (buyers and tenants register as "Owner")
AUDIENCES = {'new_users': 'New users', 'existing_users': 'Existing users', 'Owner': 'Owners / Buyers / Tenants', 'Agent': 'Agents',
             'Builder': 'Builders / Developers', 'Cp': 'Channel Partners'}
APPROVAL = {'Approved': 'approved', 'Pending': 'pending', 'Disapproved': 'rejected', 'Rejected': 'rejected'}
TABS = ('all', 'active', 'pending', 'scheduled', 'expired', 'rejected', 'inactive', 'archived')
SORTS = ('newest', 'oldest', 'expiry', 'discount', 'redeemed', 'name_asc', 'name_desc', 'priority', 'start')
DEFAULTS = {
    'offers_enabled': True, 'coupons_enabled': True, 'homepage_offers': True, 'max_featured': 6, 'default_validity_days': 0, 'default_coupon_limit': 0,
    'require_approval': True, 'allow_stacking': False, 'allow_full_discount': False, 'new_user_days': 30, 'expiry_notifications': False, 'expiry_notice_days': 3,
    'promo_email': False, 'promo_sms': False, 'sms_template_id': '', 'staff_can_manage': False, 'max_image_mb': 5,
}
INT_LIMITS = {'max_featured': (0, 50), 'default_validity_days': (0, 3650), 'default_coupon_limit': (0, 1000000), 'new_user_days': (1, 365),
              'expiry_notice_days': (1, 30), 'max_image_mb': (1, 8)}
CODE_RE = re.compile(r'^[A-Z0-9][A-Z0-9_-]{2,23}$')


# ------------------------------------------------------------------------------------------------------------------ basics
_indexed = {'done': False}


def _db():
    connection.ensure_connection()
    db = connection.connection
    if not _indexed['done']:
        try:
            db.coupons.create_index('code', unique=True, name='uq_coupon_code')
            db.coupons.create_index('end_at', name='ix_coupon_end')
            db.offers.create_index([('status', 1), ('deleted_at', 1), ('end_at', 1)], name='ix_offer_state')
            db.promo_redemptions.create_index([('order_id', 1), ('promo_id', 1)], unique=True, name='uq_redemption_order_promo')
            db.promo_redemptions.create_index([('status', 1), ('expires_at', 1)], name='ix_redemption_expiry')
            db.promo_redemptions.create_index([('promo_id', 1), ('redeemed_at', -1)], name='ix_redemption_promo')
            db.offer_events.create_index([('offer_id', 1), ('type', 1), ('day', 1)], name='ix_event_offer')
            db.offer_events.create_index('dedupe', unique=True, sparse=True, name='uq_event_dedupe')
            _indexed['done'] = True
        except Exception as e:     # noqa: BLE001
            log.warning('index creation skipped: %s', type(e).__name__)
    return db


def _now():
    return datetime.now(dt_tz.utc)


def _aware(v):
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=dt_tz.utc)
    return None


def _iso(v):
    a = _aware(v)
    return a.isoformat() if a else None


def _local(v):
    a = _aware(v)
    return a.astimezone(IST).strftime('%Y-%m-%dT%H:%M') if a else ''


def _oid(v):
    v = str(v or '').strip()
    return ObjectId(v) if ObjectId.is_valid(v) else None


def _text(v, limit):
    return str(v or '').strip()[:limit]


def _truthy(v):
    return v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _int(v, default=0):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def _media(name):
    n = str(name or '').strip()
    if not n:
        return ''
    return n if n.startswith(('http://', 'https://', '/')) else '/media/' + n


def get_settings():
    try:
        row = _get_row(SETTINGS_KEY)
    except Exception:     # noqa: BLE001
        row = None
    return {**DEFAULTS, **{k: v for k, v in _pub(row).items() if k in DEFAULTS}}


def bump():
    for entity in ('offers', 'catalog'):
        redis_cache.bump(entity)


# ------------------------------------------------------------------------------------------------------------------ state
def publication(doc, now=None, *, coupon=False):
    now = now or _now()
    if doc.get('archived_at' if coupon else 'deleted_at'):
        return 'archived'
    if doc.get('is_active') is False:
        return 'inactive'
    end, start = _aware(doc.get('end_at')), _aware(doc.get('start_at'))
    if end and end <= now:
        return 'expired'
    if start and start > now:
        return 'scheduled'
    if not coupon and doc.get('status') != 'Approved':
        return 'unpublished'
    return 'live'


def _property_ids(offer):
    return [p.strip() for p in str(offer.get('property_id') or '').split(',') if p.strip()]


def is_promotion(offer):
    return offer.get('source') == 'admin'


def _viewer(user_id):
    oid = _oid(user_id)
    u = User.objects.filter(_id=oid, deleted_at__isnull=True).first() if oid else None
    return None if u is None or is_blocked_now(u) else u


def audience_problem(promo, user, cfg):
    """None when `user` (None = anonymous visitor) may see / use the promotion. Every restriction must be satisfied."""
    audience, cities = promo.get('audience') or [], [c.lower() for c in promo.get('cities') or []]
    users, plans = promo.get('user_ids') or [], promo.get('sub_plan_ids') or []
    if not (audience or cities or users or plans or promo.get('first_purchase_only')):
        return None
    if user is None:
        return 'Please log in: this offer is for selected customers.'
    uid = str(user._id)
    if users and uid not in users:
        return 'This offer is not available for your account.'
    if cities and (user.city or '').strip().lower() not in cities:
        return 'This offer is not available in your city.'
    if audience:
        types = [a for a in audience if a in ('Owner', 'Agent', 'Builder', 'Cp')]
        if types and user.user_type not in types:
            return 'This offer is not available for your account type.'
        age = (_now() - _aware(user.created_at)).days if user.created_at else 10 ** 6
        wants = [a for a in audience if a in ('new_users', 'existing_users')]
        if len(wants) == 1 and (age <= cfg['new_user_days']) != (wants[0] == 'new_users'):
            return f"This offer is only for {AUDIENCES[wants[0]].lower()}."
    if plans:
        from .subscriptions import state_of
        if not any(p.get('plan_auto_id') in plans and state_of(p) == 'active' for p in _db().purchase_plan_orders.find({'user_id': uid})):
            return 'This offer is only for subscribers of selected plans.'
    if promo.get('first_purchase_only') and _db().purchase_plan_orders.count_documents({'user_id': uid, 'payment_mode': {'$ne': 'Free'}}):
        return 'This offer is only for your first purchase.'
    return None


def public_offers(viewer_id='', search='', placement=''):
    """Ordered offer documents the website may show to this visitor."""
    cfg = get_settings()
    if not cfg['offers_enabled'] or (placement == 'home' and not cfg['homepage_offers']):
        return []
    db, now, user = _db(), _now(), _viewer(viewer_id) if viewer_id else None
    docs = [o for o in db.offers.find({'status': 'Approved', 'deleted_at': None}) if publication(o, now) == 'live']
    pids = list({_oid(p) for o in docs if not is_promotion(o) for p in _property_ids(o)} - {None})
    alive = {str(p._id) for p in Property.objects.filter(_id__in=pids, deleted_at__isnull=True)} if pids else set()
    out = []
    s = str(search or '').strip().lower()
    for o in docs:
        if not is_promotion(o) and not any(p in alive for p in _property_ids(o)):
            continue                                   # a property offer without its property cannot be shown
        if s and s not in f"{o.get('offer_name')} {o.get('offer_description')}".lower():
            continue
        if audience_problem(o, user, cfg):
            continue
        if _int(o.get('total_limit')) and _int(o.get('held')) >= _int(o.get('total_limit')):
            continue
        out.append(o)
    out.sort(key=lambda o: (bool(o.get('is_featured')), _int(o.get('priority')), o['_id']), reverse=True)
    return out


def discount_label(promo):
    value = dec(promo.get('discount_value'))
    if promo.get('discount_type') == 'percentage' and value:
        return f'{money(value)}% OFF'
    if promo.get('discount_type') == 'fixed' and value:
        return f'₹{money(value)} OFF'
    return ''


def public_extras(o):
    """Additive fields for the website's existing offer cards (offer_tag / deal_label are keys the cards already read)."""
    code = o.get('coupon_code') or ''
    return {'is_promotion': is_promotion(o), 'offer_tag': discount_label(o) or None, 'deal_label': f'Use {code}' if code else None, 'coupon_code': code,
            'offer_category': o.get('category') or PROPERTY_CATEGORY, 'terms': o.get('terms') or '', 'is_featured': bool(o.get('is_featured')),
            'valid_till': _iso(o.get('end_at'))}


def live_ids():
    cfg = get_settings()
    if not (cfg['offers_enabled'] and cfg['homepage_offers']):
        return set()
    return {str(o['_id']) for o in public_offers()}


def is_open(offer_id):
    """May a customer still act on this offer (book it, open its properties)?"""
    o = _db().offers.find_one({'_id': _oid(offer_id)}) if _oid(offer_id) else None
    return bool(o and get_settings()['offers_enabled'] and publication(o) == 'live')


def owner_offer_defaults(offer_id):
    """Applied to an offer a property owner has just created: approval and validity are decided by the server, not the request."""
    cfg = get_settings()
    set_ = {'status': 'Pending' if cfg['require_approval'] else 'Approved', 'reason': None, 'deleted_at': None, 'source': 'owner'}
    if cfg['default_validity_days']:
        set_['end_at'] = _now() + timedelta(days=cfg['default_validity_days'])
    _db().offers.update_one({'_id': _oid(offer_id)}, {'$set': set_})
    bump()


# ------------------------------------------------------------------------------------------------------------------ pricing engine
def discount_minor(promo, base):
    value = dec(promo.get('discount_value')) or Decimal(0)
    if promo.get('discount_type') == 'percentage':
        d = int((Decimal(base) * value / Decimal(100)).to_integral_value(rounding=ROUND_HALF_UP))
    elif promo.get('discount_type') == 'fixed':
        d = minor(value)
    else:
        return 0
    cap = dec(promo.get('max_discount'))
    if cap:
        d = min(d, minor(cap))
    return max(0, min(d, base))


def rule_problem(kind, promo, plan_id, base, user, cfg):
    """Why this promotion cannot discount this purchase, or None."""
    coupon = kind == 'coupon'
    state = publication(promo, coupon=coupon)
    if state != 'live':
        return {'scheduled': 'This code is not valid yet.', 'expired': 'This code has expired.'}.get(state, 'This code is not active.' if coupon else 'This offer is not active.')
    if not coupon and not (promo.get('applies_to_subscription') and is_promotion(promo)):
        return 'This offer does not apply to subscription purchases.'
    if promo.get('plan_ids') and plan_id not in promo['plan_ids']:
        return 'This code does not apply to the selected plan.'
    floor = dec(promo.get('min_order'))
    if floor and base < minor(floor):
        return f'This code needs a purchase of at least ₹{money(floor)}.'
    problem = audience_problem(promo, user, cfg)
    if problem:
        return problem
    release_expired()
    uid = str(user._id)
    # a customer's own unfinished checkout never counts against them
    own = _db().promo_redemptions.count_documents({'promo_id': str(promo['_id']), 'user_id': uid, 'status': 'reserved'})
    limit = _int(promo.get('total_limit'))
    if limit and _int(promo.get('held')) - own >= limit:
        return 'This code has reached its usage limit.'
    per = _int(promo.get('per_user_limit'))
    if per:
        usage = _db().promo_usage.find_one({'_id': f"{promo['_id']}:{uid}"}) or {}
        if _int(usage.get('held')) - own >= per:
            return 'You have already used this code.'
    if not discount_minor(promo, base):
        return 'This code gives no discount on the selected plan.'
    return None


def find_coupon(code):
    code = re.sub(r'\s+', '', str(code or '')).upper()
    return _db().coupons.find_one({'code': code}) if CODE_RE.match(code) else None


def price_for(user, plan_id, base, code=''):
    """-> {'original_minor', 'final_minor', 'discount_minor', 'applied': [...], 'note'}. Raises Refused for an unusable code."""
    cfg = get_settings()
    note, coupon = '', None
    if str(code or '').strip():
        if not cfg['coupons_enabled']:
            raise Refused('Coupons are currently unavailable.', code='coupons_disabled')
        coupon = find_coupon(code)
        if coupon is None:
            raise Refused('This coupon code does not exist.', code='invalid_coupon')
        problem = rule_problem('coupon', coupon, plan_id, base, user, cfg)
        if problem:
            raise Refused(problem, code='coupon_not_applicable')
    best = None
    if cfg['offers_enabled'] and base > 0:
        found = [o for o in _db().offers.find({'source': 'admin', 'applies_to_subscription': True, 'status': 'Approved', 'deleted_at': None})
                 if not rule_problem('offer', o, plan_id, base, user, cfg)]
        best = max(found, key=lambda o: (discount_minor(o, base), _int(o.get('priority'))), default=None)
    chosen = []
    if best and coupon:
        if cfg['allow_stacking'] and best.get('combinable') and coupon.get('combinable'):
            first = discount_minor(best, base)
            chosen = [('offer', best, first), ('coupon', coupon, discount_minor(coupon, base - first))]
        elif discount_minor(coupon, base) >= discount_minor(best, base):
            chosen = [('coupon', coupon, discount_minor(coupon, base))]
            note = f"The running offer \"{best.get('offer_name')}\" cannot be combined; your coupon gives the better price."
        else:
            chosen = [('offer', best, discount_minor(best, base))]
            note = f"Your coupon was not applied: the running offer \"{best.get('offer_name')}\" gives a bigger discount and they cannot be combined."
    elif coupon:
        chosen = [('coupon', coupon, discount_minor(coupon, base))]
    elif best:
        chosen = [('offer', best, discount_minor(best, base))]
    chosen = [c for c in chosen if c[2] > 0]
    total = sum(c[2] for c in chosen)
    final = base - total
    if chosen and final < 100:
        if final <= 0 and cfg['allow_full_discount']:
            final = 0
        elif cfg['allow_full_discount'] or final > 0:
            chosen[-1] = (chosen[-1][0], chosen[-1][1], chosen[-1][2] - (100 - final))        # payments below ₹1 are impossible
            total, final = base - 100, 100
        else:
            raise Refused('This discount would make the purchase free, which is not allowed.', code='full_discount_disabled')
    applied = [{'kind': k, 'promo_id': str(p['_id']), 'code': p.get('code') or '', 'name': p.get('name') or p.get('offer_name') or '', 'discount_minor': d,
                'total_limit': _int(p.get('total_limit')), 'per_user_limit': _int(p.get('per_user_limit'))} for k, p, d in chosen]
    return {'original_minor': base, 'discount_minor': base - final, 'final_minor': final, 'applied': applied, 'note': note}


def _coll_of(kind):
    return _db().coupons if kind == 'coupon' else _db().offers


def _unhold(r):
    _coll_of(r['kind']).update_one({'_id': _oid(r['promo_id']), 'held': {'$gt': 0}}, {'$inc': {'held': -1}})
    _db().promo_usage.update_one({'_id': f"{r['promo_id']}:{r['user_id']}", 'held': {'$gt': 0}}, {'$inc': {'held': -1}})


def _release(query, reason):
    for r in list(_db().promo_redemptions.find({**query, 'status': 'reserved'})):
        if _db().promo_redemptions.update_one({'_id': r['_id'], 'status': 'reserved'}, {'$set': {'status': 'released', 'released_at': _now(), 'release_reason': reason}}).modified_count:
            _unhold(r)


def release_expired():
    _release({'expires_at': {'$lte': _now()}}, 'expired')


def release_order(order_id, user_id=None, reason='payment not completed'):
    _release({'order_id': order_id, **({'user_id': str(user_id)} if user_id else {})}, reason)


def reserve(quote, user_id, plan_id, plan_name, order_id):
    """Hold one use of every applied promotion for this checkout. Atomic against both limits; all or nothing."""
    uid = str(user_id)
    for a in quote['applied']:
        _release({'promo_id': a['promo_id'], 'user_id': uid}, 'replaced by a new checkout')
    release_expired()
    done = []
    try:
        for a in quote['applied']:
            c, pid = _coll_of(a['kind']), _oid(a['promo_id'])
            key = f"{a['promo_id']}:{uid}"
            try:
                q = {'_id': key}
                if a['per_user_limit']:
                    q['held'] = {'$lt': a['per_user_limit']}
                _db().promo_usage.update_one(q, {'$inc': {'held': 1}}, upsert=True)
            except DuplicateKeyError:
                raise Refused('You have already used this code.', code='per_user_limit')
            q = {'_id': pid}
            if a['total_limit']:
                q['$or'] = [{'held': None}, {'held': {'$lt': a['total_limit']}}]
            if c.update_one(q, {'$inc': {'held': 1}}).modified_count != 1:
                _db().promo_usage.update_one({'_id': key}, {'$inc': {'held': -1}})
                raise Refused('This code has reached its usage limit.', code='total_limit')
            user = User.objects.filter(_id=_oid(uid)).first()
            _db().promo_redemptions.insert_one({
                'kind': a['kind'], 'promo_id': a['promo_id'], 'code': a['code'], 'name': a['name'], 'user_id': uid, 'city': (user.city or '') if user else '',
                'plan_id': plan_id, 'plan_name': plan_name, 'order_id': order_id, 'original_minor': quote['original_minor'], 'discount_minor': a['discount_minor'],
                'final_minor': quote['final_minor'], 'status': 'reserved', 'reserved_at': _now(), 'expires_at': _now() + timedelta(minutes=RESERVATION_MINUTES)})
            done.append(a)
    except Exception:
        release_order(order_id, uid, 'reservation failed')
        raise


def attach_order(temp_id, order_id):
    _db().promo_redemptions.update_many({'order_id': temp_id}, {'$set': {'order_id': order_id}})


def redeem(order, purchase_doc):
    """After a VERIFIED payment. Safe to call repeatedly; a reservation that had lapsed is still honoured (the money was taken)."""
    c = _db().promo_redemptions
    for r in list(c.find({'order_id': order['order_id'], 'status': {'$in': ['reserved', 'released']}})):
        if c.update_one({'_id': r['_id'], 'status': r['status']}, {'$set': {
                'status': 'redeemed', 'redeemed_at': _now(), 'late': r['status'] == 'released', 'transaction_id': order.get('payment_id'), 'purchase_id': purchase_doc['_id'],
                'payment_status': 'free' if order['amount_minor'] == 0 else 'paid', 'environment': order.get('environment')}}).modified_count:
            if r['status'] == 'released':
                _coll_of(r['kind']).update_one({'_id': _oid(r['promo_id'])}, {'$inc': {'held': 1}})
                _db().promo_usage.update_one({'_id': f"{r['promo_id']}:{r['user_id']}"}, {'$inc': {'held': 1}}, upsert=True)
            _coll_of(r['kind']).update_one({'_id': _oid(r['promo_id'])}, {'$inc': {'redeemed_count': 1}})


def refunded(order_id, status):
    _db().promo_redemptions.update_many({'order_id': order_id, 'status': 'redeemed'}, {'$set': {'payment_status': status}})


# ------------------------------------------------------------------------------------------------------------------ events
def record_event(kind, offer_id='', visitor='', user_id='', code='', ok=None):
    user = User.objects.filter(_id=_oid(user_id)).first() if _oid(user_id) else None
    day = _now().astimezone(IST).strftime('%Y-%m-%d')
    who = hashlib.sha256(f'{visitor or user_id}'.encode()).hexdigest()[:24] if (visitor or user_id) else ''
    doc = {'type': kind, 'offer_id': str(offer_id or ''), 'visitor': who, 'city': (user.city or '') if user else '', 'day': day, 'at': _now(),
           'code': str(code or '')[:24].upper(), 'ok': ok}
    if kind == 'view':
        if not who:
            return
        doc['dedupe'] = f'{offer_id}:{who}:{day}'          # one view per browser per offer per day
    try:
        _db().offer_events.insert_one(doc)
    except DuplicateKeyError:
        pass


# ------------------------------------------------------------------------------------------------------------------ customer endpoints
class _Public(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            return self.run(request.data)
        except Refused as e:
            return Response({'status': 0, 'msg': e.message, 'code': e.code}, status=e.status)
        except Exception:     # noqa: BLE001
            log.exception('promotion request failed')
            return Response({'status': 0, 'msg': 'The request could not be completed.'}, status=500)


class CouponQuoteView(_Public):
    """What this customer would pay for this plan, with the optional coupon. Reserves nothing."""

    def run(self, d):
        user = _viewer(d.get('user_id'))
        if user is None:
            raise Refused('Please log in to continue.', 401)
        from . import subscriptions as subs
        plan = _db().subscription_plans.find_one({'_id': _oid(d.get('plan_auto_id'))}) if _oid(d.get('plan_auto_id')) else None
        problem = subs.purchase_problem(plan_settings(), plan, str(user._id))
        if problem:
            raise Refused(problem)
        base = minor(effective_price(plan, plan_settings()))
        code = _text(d.get('coupon_code'), 40)
        if code:
            if redis_cache.hit_limit(f'coupon:{user._id}', 20, 600):
                raise Refused('Too many coupon attempts. Please try again in a few minutes.', 429)
            try:
                q = price_for(user, str(plan['_id']), base, code)
            except Refused:
                record_event('coupon_attempt', user_id=str(user._id), code=code, ok=False)
                raise
            record_event('coupon_attempt', user_id=str(user._id), code=code, ok=any(a['kind'] == 'coupon' for a in q['applied']))
        else:
            q = price_for(user, str(plan['_id']), base)
        cfg = get_settings()
        from . import receipts
        tax = receipts.tax_for(q['final_minor'])                # same calculation as the order itself
        shown = ({'rate': tax['rate'], 'inclusive': tax['inclusive'], 'amount': money(Decimal(tax['tax_minor']) / 100)} if tax['applied'] else None)
        return Response({'status': 1, 'original': money(Decimal(q['original_minor']) / 100), 'discount': money(Decimal(q['discount_minor']) / 100),
                         'tax': shown, 'final': money(Decimal(tax['charge_minor']) / 100), 'note': q['note'], 'coupons_enabled': cfg['coupons_enabled'],
                         'applied': [{'kind': a['kind'], 'name': a['name'], 'code': a['code'], 'discount': money(Decimal(a['discount_minor']) / 100)} for a in q['applied']],
                         'promo_opt_in': bool(_db().users.find_one({'_id': user._id}, {'promo_opt_in': 1}).get('promo_opt_in'))})


class CouponReleaseView(_Public):
    """The customer closed the payment window: free the coupon at once. (A payment that still succeeds is honoured.)"""

    def run(self, d):
        if _viewer(d.get('user_id')) is None:
            raise Refused('Please log in to continue.', 401)
        release_order(_text(d.get('order_id'), 60), d.get('user_id'), 'checkout closed')
        return Response({'status': 1})


class OfferEventView(_Public):
    def run(self, d):
        kind = d.get('type')
        ids = d.get('offer_ids') if isinstance(d.get('offer_ids'), list) else [d.get('offer_id')]
        visitor = _text(d.get('visitor_id'), 64)
        if kind not in ('view', 'click') or redis_cache.hit_limit(f'offerevent:{visitor}', 200, 600):
            return Response({'status': 0}, status=400)
        valid = [o for o in (_oid(x) for x in ids[:30]) if o]
        for o in _db().offers.find({'_id': {'$in': valid}, 'deleted_at': None}, {'_id': 1}):
            record_event(kind, o['_id'], visitor, d.get('user_id'))
        return Response({'status': 1})


class PromoConsentView(_Public):
    """Opt in to / out of promotional messages. Nothing promotional is sent to anyone who has not opted in here."""

    def run(self, d):
        user = _viewer(d.get('user_id'))
        if user is None:
            raise Refused('Please log in to continue.', 401)
        on = _truthy(d.get('opt_in'))
        _db().users.update_one({'_id': user._id}, {'$set': {'promo_opt_in': on, 'promo_opt_in_at': _now()}})
        return Response({'status': 1, 'promo_opt_in': on})


# ------------------------------------------------------------------------------------------------------------------ notifications
def _send(user, title, message, offer_name, code, until, cfg, channels, email_type):
    results = []
    if 'email' in channels:
        email = (user.email or '').strip().lower()
        ok, error = (False, 'no_email_address')
        if es.valid_email(email):
            ok, error = es.send_template(email, 'offer_update', {'user_name': (user.full_name or '').strip() or 'there', 'event_title': title, 'event_message': message,
                                                                'offer_name': offer_name, 'coupon_code': code or '-', 'valid_until': until}, 'en', email_type=email_type, user_id=str(user._id))
        results.append({'channel': 'email', 'ok': ok, 'error': error})
    if 'sms' in channels:
        ok, error = False, 'sms_not_configured'
        mobile = re.sub(r'\D', '', str(user.mobile_number or ''))[-10:]
        try:
            otp = cm.get_otp_config()
        except ConfigError:
            otp = None
        if otp and otp.get('enabled') and otp.get('api_key') and cfg['sms_template_id'] and len(mobile) == 10:
            try:
                r = requests.post(otp.get('base_url') or cm.Msg91FlowAdapter.DEFAULT_URL, headers={'authkey': otp['api_key']}, timeout=(3, 10), json={
                    'template_id': cfg['sms_template_id'], 'recipients': [{'mobiles': str(user.country_code or '+91').replace('+', '') + mobile,
                                                                           'offer': offer_name[:30], 'code': code or '-', 'date': until}]})
                ok = r.status_code == 200 and str(r.json().get('type', '')).lower() == 'success'
                error = '' if ok else 'sms_rejected_by_provider'
            except (requests.RequestException, ValueError):
                error = 'sms_provider_unreachable'
        results.append({'channel': 'sms', 'ok': ok, 'error': error})
    return results


def _until(o):
    end = _aware(o.get('end_at'))
    return end.astimezone(IST).strftime('%d %b %Y, %I:%M %p') if end else 'No expiry'


def run_maintenance():
    """Frees lapsed coupon reservations; tells offer owners about offers that are about to end (when switched on)."""
    release_expired()
    cfg, db, now = get_settings(), _db(), _now()
    if not cfg['expiry_notifications']:
        return
    for o in list(db.offers.find({'status': 'Approved', 'deleted_at': None, 'end_at': {'$gt': now, '$lte': now + timedelta(days=cfg['expiry_notice_days'])}})):
        key = o['end_at'].isoformat()
        if db.offers.update_one({'_id': o['_id'], 'expiry_notice_for': {'$ne': key}}, {'$set': {'expiry_notice_for': key}}).modified_count != 1:
            continue
        user = User.objects.filter(_id=_oid(o.get('user_id') or o.get('created_by_customer')), deleted_at__isnull=True).first()
        email = o.get('created_by_email') or ''
        if user:
            res = _send(user, 'Your offer is ending soon', 'The offer below is about to expire.', o.get('offer_name', ''), o.get('coupon_code'), _until(o), cfg, ['email'], 'offer_expiry')
        elif es.valid_email(email):
            ok, error = es.send_template(email, 'offer_update', {'user_name': o.get('created_by') or 'Admin', 'event_title': 'An offer is ending soon', 'event_message': 'An offer you created is about to expire.',
                                                                 'offer_name': o.get('offer_name', ''), 'coupon_code': o.get('coupon_code') or '-', 'valid_until': _until(o)}, 'en', email_type='offer_expiry')
            res = [{'channel': 'email', 'ok': ok, 'error': error}]
        else:
            res = [{'channel': 'email', 'ok': False, 'error': 'no_recipient'}]
        db.offers.update_one({'_id': o['_id']}, {'$push': {'notifications': {'$each': [{**r, 'event': 'expiry', 'at': _now()} for r in res]}}})


def start_maintenance_worker(interval=300, first=60):
    def loop():
        time_mod.sleep(first)
        while True:
            try:
                run_maintenance()
            except Exception as e:     # noqa: BLE001
                log.warning('offer maintenance failed: %s', type(e).__name__)
            finally:
                connection.close()
            time_mod.sleep(interval)
    threading.Thread(target=loop, daemon=True, name='offer-maintenance').start()


# ------------------------------------------------------------------------------------------------------------------ validation
def _json(v, default):
    if isinstance(v, str):
        import json
        try:
            return json.loads(v)
        except ValueError:
            return None
    return default if v is None else v


def _when(v, field, errors):
    v = _text(v, 16)
    if not v:
        return None
    try:
        return IST.localize(datetime.strptime(v, '%Y-%m-%dT%H:%M')).astimezone(dt_tz.utc)
    except ValueError:
        errors[field] = 'Enter a valid date and time.'
        return None


def clean(d, current, cfg, *, coupon):
    """Validates posted fields (all for a new record, only the posted ones when editing)."""
    new, out, errors = current is None, {}, {}
    cur = current or {}
    has = lambda k: new or k in d
    name_key = 'name' if coupon else 'offer_name'
    if has(name_key):
        name = _text(d.get(name_key), 200)
        if not 2 <= len(name) <= 120:
            errors[name_key] = 'Enter a name of 2 to 120 characters.'
        out[name_key] = name
    desc_key = 'description' if coupon else 'offer_description'
    if has(desc_key):
        text = str(d.get(desc_key) or '').strip()
        if not (0 if coupon else 3) <= len(text) <= 1000:
            errors[desc_key] = 'Enter a description of 3 to 1000 characters.' if not coupon else 'At most 1000 characters.'
        out[desc_key] = text
    if coupon and new:
        code = re.sub(r'\s+', '', str(d.get('code') or '')).upper()
        if not CODE_RE.match(code):
            errors['code'] = '3 to 24 characters: letters, numbers, - or _.'
        elif _db().coupons.count_documents({'code': code}):
            errors['code'] = 'This code already exists.'
        out['code'] = code
    if not coupon:
        if has('category'):
            cat = d.get('category')
            if cat not in CATEGORIES and not (cat == PROPERTY_CATEGORY and cur and not is_promotion(cur)):
                errors['category'] = 'Choose a category.'
            if cat in CATEGORIES:
                out['category'] = cat
        if has('terms'):
            out['terms'] = _text(d.get('terms'), 3000)
        if has('priority'):
            n = _int(d.get('priority') or 0, -1)
            if not 0 <= n <= 1000:
                errors['priority'] = '0 to 1000.'
            out['priority'] = n
        if has('is_featured'):
            out['is_featured'] = _truthy(d.get('is_featured'))
        if has('applies_to_subscription'):
            out['applies_to_subscription'] = _truthy(d.get('applies_to_subscription'))
        if has('coupon_code'):
            code = re.sub(r'\s+', '', str(d.get('coupon_code') or '')).upper()
            if code and not _db().coupons.find_one({'code': code, 'archived_at': None}):
                errors['coupon_code'] = 'No active coupon has this code. Create the coupon first.'
            out['coupon_code'] = code
    if any(has(k) for k in ('discount_type', 'discount_value', 'max_discount', 'min_order', 'applies_to_subscription')):
        kind = d.get('discount_type', cur.get('discount_type') or 'none') or 'none'
        value = dec(d.get('discount_value', cur.get('discount_value') or 0) or 0)
        if kind not in ('percentage', 'fixed', 'none') or (coupon and kind == 'none'):
            errors['discount_type'] = 'Choose percentage or fixed amount.'
        elif kind != 'none':
            if value is None or value <= 0 or value.as_tuple().exponent < -2 or value > Decimal('10000000'):
                errors['discount_value'] = 'Enter a discount above 0 (at most 2 decimals).'
            elif kind == 'percentage' and value > 100:
                errors['discount_value'] = 'A percentage cannot exceed 100.'
        amounts = {}
        for k in ('max_discount', 'min_order'):
            raw = d.get(k, cur.get(k) or '')
            v = dec(raw) if str(raw).strip() not in ('', '0') else Decimal(0)
            if v is None or v < 0 or v.as_tuple().exponent < -2:
                errors[k] = 'Enter 0 or a positive amount.'
                v = Decimal(0)
            amounts[k] = money(v) if v else ''
        if kind == 'fixed' and amounts.get('min_order') and value and value > dec(amounts['min_order']):
            errors['discount_value'] = 'A fixed discount cannot exceed the minimum purchase amount.'
        applies = coupon or _truthy(d.get('applies_to_subscription', cur.get('applies_to_subscription')))
        if applies and kind == 'none':
            errors['discount_type'] = 'A checkout discount needs a discount type.'
        out.update(discount_type=kind, discount_value=money(value) if kind != 'none' and value is not None else '', **amounts)
    if 'plan_ids' in d or new:
        ids = _json(d.get('plan_ids') or [], [])
        if not isinstance(ids, list) or any(not _oid(x) or not _db().subscription_plans.count_documents({'_id': _oid(x)}) for x in ids):
            errors['plan_ids'] = 'Choose existing subscription plans.'
        else:
            out['plan_ids'] = ids
    if any(k in d for k in ('start_at', 'end_at')) or new:
        start = _when(d.get('start_at'), 'start_at', errors) if 'start_at' in d else _aware(cur.get('start_at'))
        end = _when(d.get('end_at'), 'end_at', errors) if 'end_at' in d else _aware(cur.get('end_at'))
        no_expiry = _truthy(d.get('no_expiry'))
        if new and end is None and not no_expiry and cfg['default_validity_days']:
            end = (start or _now()) + timedelta(days=cfg['default_validity_days'])
        if new and end is None and not no_expiry:
            errors['end_at'] = 'Set an expiry date, or tick "No expiry".'
        if no_expiry:
            end = None
        if end and start and end <= start:
            errors['end_at'] = 'The expiry must be after the start.'
        if end and (new or 'end_at' in d) and end != _aware(cur.get('end_at')) and end <= _now():
            errors['end_at'] = 'The expiry must be in the future.'
        out.update(start_at=start, end_at=end)
    for k, valid in (('audience', lambda x: x in AUDIENCES), ('cities', lambda x: 0 < len(x) <= 60), ('user_ids', lambda x: bool(_oid(x))), ('sub_plan_ids', lambda x: bool(_oid(x)))):
        if k in d or new:
            v = _json(d.get(k) or [], [])
            if not isinstance(v, list) or len(v) > 200 or any(not isinstance(x, str) or not valid(x.strip()) for x in v):
                errors[k] = 'Invalid selection.'
            else:
                out[k] = [x.strip() for x in v]
    for k in ('total_limit', 'per_user_limit'):
        if has(k):
            default = cfg['default_coupon_limit'] if (coupon and k == 'total_limit') else 0
            raw = d.get(k)
            n = default if raw in (None, '') else _int(raw, -1)
            if not 0 <= n <= 1000000:
                errors[k] = 'Enter 0 (unlimited) or a positive number.'
            out[k] = n
    for k in ('first_purchase_only', 'combinable'):
        if has(k):
            out[k] = _truthy(d.get(k))
    if has('is_active'):
        out['is_active'] = _truthy(d.get('is_active', True))
    if errors:
        raise Refused('Please correct the highlighted fields.', errors=errors)
    return out


# ------------------------------------------------------------------------------------------------------------------ admin
def can_manage(user, cfg):
    return rbac.has(user, 'offers.create', 'offers.edit', 'offers.delete', 'offers.approve', 'offers.reject')


class _Ofr(_Viewer):
    manage = False
    superuser_only = False

    def post(self, request):
        try:
            cfg = get_settings()
            if self.superuser_only and not request.user.is_superuser:
                raise Refused('Only a Super Admin can do this.', 403, 'forbidden')
            if self.manage and not can_manage(request.user, cfg):
                raise Refused('Your admin account may view offers but not change them.', 403, 'forbidden')
            return self.run(request, request.data, cfg)
        except Refused as e:
            return _err(e.message, e.status, code=e.code, **({'errors': e.errors} if e.errors else {}))
        except ConfigError as e:
            return _err(str(e), 409, code='config')
        except DuplicateKeyError:
            return _err('This code already exists.', 400, code='duplicate', errors={'code': 'This code already exists.'})
        except Exception:     # noqa: BLE001
            log.exception('offer request failed')
            return _err('The request could not be completed. Please try again.', 500, code='server_error')


def _audit(request, action, target, fields=(), detail=''):
    cm.audit(request, action, str(target)[:100], fields=list(fields), detail=_text(detail, 280))
    bump()


def _redemption_stats(env=None):
    out = {}
    for r in _db().promo_redemptions.find({'status': 'redeemed'}):
        s = out.setdefault(r['promo_id'], {'count': 0, 'discount': 0, 'revenue': 0, 'test_discount': 0})
        s['count'] += 1
        if r.get('environment') == 'test':
            s['test_discount'] += _int(r.get('discount_minor'))
        else:
            s['discount'] += _int(r.get('discount_minor'))
            s['revenue'] += _int(r.get('final_minor'))
    return out


def _offer_rows(docs):
    users = {str(u._id): u for u in User.objects.filter(_id__in=list({_oid(o.get('user_id')) for o in docs} - {None}))} if docs else {}
    pids = list({_oid(p) for o in docs for p in _property_ids(o)} - {None})
    props = {str(p._id): p for p in Property.objects.filter(_id__in=pids)} if pids else {}
    stats, now, rows = _redemption_stats(), _now(), []
    appts = {}
    for a in _db().offer_appointments.find({}, {'offer_id': 1}):
        appts[a.get('offer_id')] = appts.get(a.get('offer_id'), 0) + 1
    for o in docs:
        oid = str(o['_id'])
        listing = []
        for p in _property_ids(o):
            obj = props.get(p)
            listing.append({'id': p, 'name': (obj.property_name or 'Unnamed property') if obj else 'Property Unavailable', 'available': bool(obj and obj.deleted_at is None),
                            'city': (obj.city_name or '') if obj else ''})
        owner = users.get(str(o.get('user_id')))
        admin = is_promotion(o)
        end = _aware(o.get('end_at'))
        pub = publication(o, now)
        rows.append({
            '_id': oid, 'offer_name': o.get('offer_name') or '', 'offer_description': o.get('offer_description') or '', 'offer_img': _media(o.get('offer_img')),
            'category': o.get('category') or PROPERTY_CATEGORY, 'source': 'admin' if admin else 'owner', 'approval': APPROVAL.get(o.get('status'), 'pending'),
            'publication': pub, 'reason': o.get('reason') or '', 'terms': o.get('terms') or '', 'priority': _int(o.get('priority')), 'is_featured': bool(o.get('is_featured')),
            'is_active': o.get('is_active') is not False, 'discount_type': o.get('discount_type') or 'none', 'discount_value': o.get('discount_value') or '',
            'discount_label': discount_label(o), 'max_discount': o.get('max_discount') or '', 'min_order': o.get('min_order') or '',
            'applies_to_subscription': bool(o.get('applies_to_subscription')), 'plan_ids': o.get('plan_ids') or [], 'coupon_code': o.get('coupon_code') or '',
            'start_at': _iso(o.get('start_at')), 'end_at': _iso(end), 'start_local': _local(o.get('start_at')), 'end_local': _local(end),
            'days_left': max(0, (end - now).days) if end and end > now else None, 'audience': o.get('audience') or [], 'cities': o.get('cities') or [],
            'user_ids': o.get('user_ids') or [], 'sub_plan_ids': o.get('sub_plan_ids') or [], 'total_limit': _int(o.get('total_limit')), 'per_user_limit': _int(o.get('per_user_limit')),
            'first_purchase_only': bool(o.get('first_purchase_only')), 'combinable': bool(o.get('combinable')),
            'redemptions': stats.get(oid, {}).get('count', 0), 'bookings': appts.get(oid, 0),
            'created_by': o.get('created_by') or ((owner.full_name or 'Customer') if owner else ('Deleted User' if o.get('user_id') else 'Unknown')),
            'created_at': _iso(o.get('created_at')), 'updated_at': _iso(o.get('updated_at')), 'archived_at': _iso(o.get('deleted_at')), 'properties': listing,
            'warning': 'Its property no longer exists, so the website cannot show it.' if not admin and listing and not any(p['available'] for p in listing) else '',
        })
    return rows


def _coupon_rows(docs):
    stats, now = _redemption_stats(), _now()
    rows = []
    for c in docs:
        cid = str(c['_id'])
        reserved = _db().promo_redemptions.count_documents({'promo_id': cid, 'status': 'reserved', 'expires_at': {'$gt': now}})
        rows.append({
            '_id': cid, 'code': c['code'], 'name': c.get('name') or '', 'description': c.get('description') or '', 'discount_type': c.get('discount_type'),
            'discount_value': c.get('discount_value'), 'discount_label': discount_label(c), 'max_discount': c.get('max_discount') or '', 'min_order': c.get('min_order') or '',
            'plan_ids': c.get('plan_ids') or [], 'start_at': _iso(c.get('start_at')), 'end_at': _iso(c.get('end_at')), 'start_local': _local(c.get('start_at')), 'end_local': _local(c.get('end_at')),
            'publication': publication(c, now, coupon=True), 'is_active': c.get('is_active') is not False, 'archived': bool(c.get('archived_at')),
            'audience': c.get('audience') or [], 'cities': c.get('cities') or [], 'user_ids': c.get('user_ids') or [], 'sub_plan_ids': c.get('sub_plan_ids') or [],
            'total_limit': _int(c.get('total_limit')), 'per_user_limit': _int(c.get('per_user_limit')), 'first_purchase_only': bool(c.get('first_purchase_only')),
            'combinable': bool(c.get('combinable')), 'redemptions': stats.get(cid, {}).get('count', 0), 'reserved': reserved,
            'discount_given_minor': stats.get(cid, {}).get('discount', 0), 'created_by': c.get('created_by') or '', 'created_at': _iso(c.get('created_at')), 'updated_at': _iso(c.get('updated_at')),
        })
    return rows


def _in_tab(r, tab):
    if tab == 'all':
        return True
    if tab == 'archived':
        return r['publication'] == 'archived'
    if r['publication'] == 'archived':
        return False
    if tab == 'active':
        return r['publication'] == 'live'
    if tab in ('pending', 'rejected'):
        return r['approval'] == tab
    return r['publication'] == tab


def dashboard_stats(offers, coupons):
    stats = {t: sum(_in_tab(r, t) for r in offers) for t in TABS}
    done = list(_db().promo_redemptions.find({'status': 'redeemed'}))
    stats.update(total=len(offers), coupons=sum(not c['archived'] for c in coupons), active_coupons=sum(c['publication'] == 'live' for c in coupons), redemptions=len(done),
                 discount_minor=sum(_int(r.get('discount_minor')) for r in done if r.get('environment') != 'test'),
                 test_discount_minor=sum(_int(r.get('discount_minor')) for r in done if r.get('environment') == 'test'))
    return stats


def _filtered_offers(d, rows):
    tab = d.get('tab') if d.get('tab') in TABS else 'all'
    rows = [r for r in rows if _in_tab(r, tab)]
    s = _text(d.get('search'), 80).lower()
    if s:
        rows = [r for r in rows if s in f"{r['offer_name']} {r['coupon_code']} {r['offer_description']}".lower()]
    for key, field in (('category', 'category'), ('approval', 'approval'), ('publication', 'publication'), ('discount_type', 'discount_type'), ('created_by', 'created_by')):
        v = d.get(key)
        if v:
            rows = [r for r in rows if r[field] == v]
    if d.get('user_type'):
        rows = [r for r in rows if not any(a in ('Owner', 'Agent', 'Builder', 'Cp') for a in r['audience']) or d['user_type'] in r['audience']]
    city = _text(d.get('city'), 60).lower()
    if city:
        rows = [r for r in rows if city in [c.lower() for c in r['cities']] or city in [p['city'].lower() for p in r['properties']]]
    if d.get('start_from'):
        rows = [r for r in rows if r['start_local'] and r['start_local'][:10] >= str(d['start_from'])]
    if d.get('expiry_to'):
        rows = [r for r in rows if r['end_local'] and r['end_local'][:10] <= str(d['expiry_to'])]
    sort = d.get('sort') if d.get('sort') in SORTS else 'newest'
    keys = {'newest': (lambda r: r['created_at'] or '', True), 'oldest': (lambda r: r['created_at'] or '', False), 'expiry': (lambda r: r['end_at'] or '9999', False),
            'discount': (lambda r: (r['discount_type'] == 'percentage', float(r['discount_value'] or 0)), True), 'redeemed': (lambda r: r['redemptions'], True),
            'name_asc': (lambda r: r['offer_name'].lower(), False), 'name_desc': (lambda r: r['offer_name'].lower(), True), 'priority': (lambda r: r['priority'], True),
            'start': (lambda r: r['start_at'] or '', True)}
    key, reverse = keys[sort]
    return sorted(rows, key=key, reverse=reverse)


def _page(rows, d):
    size = _int(d.get('page_size'), 12)
    size = size if size in (10, 12, 24, 25, 48, 50, 100, 1000) else 12
    pages = max(1, -(-len(rows) // size))
    page = min(max(1, _int(d.get('page'), 1)), pages)
    return rows[(page - 1) * size: page * size], {'total': len(rows), 'page': page, 'pages': pages, 'page_size': size}


class ListView(_Ofr):
    def run(self, request, d, cfg):
        offers = _offer_rows(list(_db().offers.find({})))
        coupons = _coupon_rows(list(_db().coupons.find({})))
        rows, meta = _page(_filtered_offers(d, offers), d)
        plans = [{'_id': str(p['_id']), 'name': p.get('plan_name'), 'price': p.get('final_price'), 'archived': bool(p.get('archived_at'))} for p in _db().subscription_plans.find({})]
        return _ok('OK', offers=rows, **meta, stats=dashboard_stats(offers, coupons), settings=cfg,
                   viewer={'username': request.user.username, 'is_superuser': bool(request.user.is_superuser), 'can_manage': can_manage(request.user, cfg)},
                   options={'categories': list(CATEGORIES), 'property_category': PROPERTY_CATEGORY, 'audiences': AUDIENCES, 'plans': plans,
                            'creators': sorted({r['created_by'] for r in offers}), 'cities': sorted({c for r in offers for c in r['cities'] + [p['city'] for p in r['properties']] if c}),
                            'coupon_codes': [c['code'] for c in coupons if not c['archived']]},
                   email_configured=es.email_available(), opted_in=_db().users.count_documents({'promo_opt_in': True, 'deleted_at': None}))


def _get(coll, value, label):
    doc = coll.find_one({'_id': _oid(value)}) if _oid(value) else None
    if doc is None:
        raise Refused(f'{label} not found.', 404, 'not_found')
    return doc


def _history(target):
    return [{'action': a.get('action'), 'actor': a.get('actor_username'), 'detail': a.get('detail'), 'at': _iso(a.get('created_at'))}
            for a in _db().configuration_audit_log.find({'target': str(target)}).sort('created_at', -1).limit(30)]


class DetailView(_Ofr):
    def run(self, request, d, cfg):
        o = _get(_db().offers, d.get('offer_id'), 'Offer')
        row = _offer_rows([o])[0]
        ev = list(_db().offer_events.find({'offer_id': row['_id']}))
        row['views'], row['clicks'] = sum(e['type'] == 'view' for e in ev), sum(e['type'] == 'click' for e in ev)
        row['notifications'] = [{**n, 'at': _iso(n.get('at'))} for n in o.get('notifications') or []][-20:]
        return _ok('OK', offer=row, history=_history(o['_id']))


def _featured_room(cfg, exclude=None):
    live = [o for o in _db().offers.find({'is_featured': True, 'deleted_at': None, '_id': {'$ne': exclude}}) if publication(o) not in ('expired', 'archived')]
    if len(live) >= cfg['max_featured']:
        raise Refused(f"At most {cfg['max_featured']} offers can be featured (Offer Settings).", 409, errors={'is_featured': 'Featured limit reached.'})


def _row_of(oid):
    return _offer_rows([_db().offers.find_one({'_id': oid})])[0]


def _same(a, b):
    return _aware(a) == _aware(b) if isinstance(a, datetime) or isinstance(b, datetime) else a == b


class CreateView(_Ofr):
    manage = True

    def run(self, request, d, cfg):
        fields = clean(d, None, cfg, coupon=False)
        if fields.get('is_featured'):
            _featured_room(cfg)
        image = _offer_image(request, cfg)
        now = _now()
        status = 'Pending' if cfg['require_approval'] else 'Approved'
        doc = {'_id': ObjectId(), **fields, 'source': 'admin', 'user_id': '', 'property_id': '', 'offer_img': image or '', 'status': status, 'reason': None,
               'created_by': request.user.username, 'created_by_email': request.user.email or '', 'created_at': now, 'updated_at': now, 'deleted_at': None, 'held': 0, 'redeemed_count': 0}
        _db().offers.insert_one(doc)
        _audit(request, 'offer_create', doc['_id'], fields, f"Created '{doc['offer_name']}' ({status})")
        return _ok('Offer created and awaiting approval.' if status == 'Pending' else 'Offer created.', offer=_row_of(doc['_id']))


def _offer_image(request, cfg):
    return save_image(request, cfg, field='offer_img', folder='offer_imgs', prefix='offer') or ''


class UpdateView(_Ofr):
    manage = True

    def run(self, request, d, cfg):
        o = _get(_db().offers, d.get('offer_id'), 'Offer')
        if o.get('deleted_at'):
            raise Refused('Restore the offer before editing it.', 409)
        fields = clean(d, o, cfg, coupon=False)
        if not is_promotion(o):
            for k in ('applies_to_subscription',):
                if fields.get(k):
                    raise Refused('A property owner\'s offer cannot discount subscriptions.', errors={k: 'Not for owner offers.'})
        if fields.get('is_featured') and not o.get('is_featured'):
            _featured_room(cfg, o['_id'])
        if request.FILES.get('offer_img'):
            fields['offer_img'] = _offer_image(request, cfg)
        elif _truthy(d.get('remove_image')):
            fields['offer_img'] = ''
        empty = (None, '', [], False, 0, 'none')
        changed = {k: v for k, v in fields.items() if not _same(v, o.get(k)) and not (o.get(k) is None and v in empty) and not (k == 'is_active' and v is True and k not in o)}
        if not changed:
            return _ok('Nothing to change.', offer=_row_of(o['_id']))
        _db().offers.update_one({'_id': o['_id']}, {'$set': {**changed, 'updated_at': _now()}})
        notes = [f'{k}: {o.get(k)} -> {changed[k]}' for k in ('discount_type', 'discount_value', 'max_discount', 'min_order', 'end_at') if k in changed]
        _audit(request, 'offer_update', o['_id'], list(changed), '; '.join(notes) or 'Updated: ' + ', '.join(changed))
        return _ok('Offer updated.', offer=_row_of(o['_id']))


class ActionView(_Ofr):
    manage = True

    def run(self, request, d, cfg):
        c = _db().offers
        o, action = _get(c, d.get('offer_id'), 'Offer'), d.get('action')
        oid, archived = o['_id'], bool(o.get('deleted_at'))
        if archived and action not in ('restore', 'delete'):
            raise Refused('This offer is archived. Restore it first.', 409)
        set_, message = {}, ''
        if action == 'approve':
            set_, message = {'status': 'Approved', 'reason': None}, 'Offer approved.'
        elif action == 'reject':
            reason = _text(d.get('reason'), 100)
            if len(reason) < 3:
                raise Refused('A rejection reason is required.', errors={'reason': 'At least 3 characters.'})
            set_, message = {'status': 'Disapproved', 'reason': reason}, 'Offer rejected.'
        elif action in ('activate', 'deactivate'):
            set_, message = {'is_active': action == 'activate'}, 'Offer activated.' if action == 'activate' else 'Offer deactivated.'
        elif action == 'schedule':
            errors = {}
            start, end = _when(d.get('start_at'), 'start_at', errors), _when(d.get('end_at'), 'end_at', errors)
            if not errors and (start is None or start <= _now()):
                errors['start_at'] = 'Choose a future start time.'
            end = end or (_aware(o.get('end_at')) if not _truthy(d.get('no_expiry')) else None)
            if not errors and end and end <= start:
                errors['end_at'] = 'The expiry must be after the start.'
            if errors:
                raise Refused('Please correct the schedule.', errors=errors)
            set_, message = {'start_at': start, 'end_at': end, 'is_active': True}, 'Publication scheduled.'
        elif action in ('feature', 'unfeature'):
            if action == 'feature':
                _featured_room(cfg, oid)
            set_, message = {'is_featured': action == 'feature'}, 'Marked as featured.' if action == 'feature' else 'Featured status removed.'
        elif action == 'archive':
            set_, message = {'deleted_at': _now(), 'is_featured': False}, 'Offer archived. History is kept and it can be restored.'
        elif action == 'restore':
            if not archived:
                raise Refused('This offer is not archived.', 409)
            set_, message = {'deleted_at': None, 'is_active': False}, 'Offer restored as inactive. Activate it to publish it again.'
        elif action == 'duplicate':
            copy = {k: v for k, v in o.items() if k not in ('_id', 'held', 'redeemed_count', 'notifications', 'expiry_notice_for')}
            copy.update(_id=ObjectId(), offer_name=f"{str(o.get('offer_name'))[:110]} (Copy)", source='admin', user_id='', property_id='', status='Pending', reason=None, is_active=False,
                        is_featured=False, category=o.get('category') or 'Custom Promotional Offer', deleted_at=None, created_by=request.user.username, created_by_email=request.user.email or '',
                        created_at=_now(), updated_at=_now(), held=0, redeemed_count=0)
            if copy.get('end_at') and _aware(copy['end_at']) <= _now():
                copy['end_at'] = None
            c.insert_one(copy)
            _audit(request, 'offer_duplicate', copy['_id'], detail=f'Copied from {oid}')
            return _ok('Offer duplicated as an inactive promotion awaiting approval.', offer=_row_of(copy['_id']))
        elif action == 'delete':
            if not request.user.is_superuser:
                raise Refused('Only a Super Admin can delete an offer.', 403, 'forbidden')
            if not is_promotion(o):
                raise Refused('A customer\'s offer cannot be permanently deleted. Archive it instead.', 409)
            if _db().promo_redemptions.count_documents({'promo_id': str(oid)}) or _db().offer_appointments.count_documents({'offer_id': str(oid)}):
                raise Refused('This offer has redemption or booking history. Archive it instead.', 409, 'has_history')
            c.delete_one({'_id': oid})
            _db().offer_events.delete_many({'offer_id': str(oid)})
            _audit(request, 'offer_delete', oid, detail=f"Deleted unused promotion '{o.get('offer_name')}'")
            return _ok('Offer deleted.')
        else:
            raise Refused('Unknown action.')
        c.update_one({'_id': oid}, {'$set': {**set_, 'updated_at': _now()}})
        _audit(request, 'offer_' + action, oid, list(set_), _text(d.get('reason'), 200) or message)
        return _ok(message, offer=_row_of(oid))


class CouponListView(_Ofr):
    def run(self, request, d, cfg):
        rows = _coupon_rows(list(_db().coupons.find({})))
        status = d.get('status') or 'current'
        if status == 'archived':
            rows = [r for r in rows if r['archived']]
        elif status != 'all':
            rows = [r for r in rows if not r['archived'] and (status == 'current' or r['publication'] == status)]
        s = _text(d.get('search'), 60).lower()
        if s:
            rows = [r for r in rows if s in f"{r['code']} {r['name']}".lower()]
        if d.get('discount_type'):
            rows = [r for r in rows if r['discount_type'] == d['discount_type']]
        rows.sort(key=lambda r: r['created_at'] or '', reverse=True)
        out, meta = _page(rows, d)
        return _ok('OK', coupons=out, **meta)


class CouponSaveView(_Ofr):
    manage = True

    def run(self, request, d, cfg):
        c = _db().coupons
        if d.get('coupon_id'):
            cur = _get(c, d.get('coupon_id'), 'Coupon')
            if cur.get('archived_at'):
                raise Refused('Restore the coupon before editing it.', 409)
            fields = clean(d, cur, cfg, coupon=True)
            changed = {k: v for k, v in fields.items() if not _same(v, cur.get(k))}
            if changed:
                c.update_one({'_id': cur['_id']}, {'$set': {**changed, 'updated_at': _now()}})
                _audit(request, 'coupon_update', cur['_id'], list(changed), f"{cur['code']}: " + '; '.join(f'{k}: {cur.get(k)} -> {changed[k]}' for k in list(changed)[:5]))
            return _ok('Coupon updated.' if changed else 'Nothing to change.', coupon=_coupon_rows([c.find_one({'_id': cur['_id']})])[0])
        fields = clean(d, None, cfg, coupon=True)
        doc = {'_id': ObjectId(), **fields, 'archived_at': None, 'held': 0, 'redeemed_count': 0, 'created_by': request.user.username, 'created_at': _now(), 'updated_at': _now()}
        c.insert_one(doc)
        _audit(request, 'coupon_create', doc['_id'], fields, f"Created coupon {doc['code']} ({discount_label(doc)})")
        return _ok(f"Coupon {doc['code']} created.", coupon=_coupon_rows([doc])[0])


class CouponActionView(_Ofr):
    manage = True

    def run(self, request, d, cfg):
        c = _db().coupons
        cur, action = _get(c, d.get('coupon_id'), 'Coupon'), d.get('action')
        if action in ('activate', 'deactivate'):
            if cur.get('archived_at'):
                raise Refused('Restore the coupon first.', 409)
            set_ = {'is_active': action == 'activate'}
        elif action == 'archive':
            set_ = {'archived_at': _now(), 'is_active': False}
        elif action == 'restore':
            set_ = {'archived_at': None, 'is_active': False}
        elif action == 'duplicate':
            copy = {k: v for k, v in cur.items() if k not in ('_id', 'held', 'redeemed_count')}
            code = new_code(cur['code'][:14])
            copy.update(_id=ObjectId(), code=code, name=f"{str(cur.get('name'))[:100]} (Copy)", is_active=False, archived_at=None, held=0, redeemed_count=0,
                        created_by=request.user.username, created_at=_now(), updated_at=_now())
            if copy.get('end_at') and _aware(copy['end_at']) <= _now():
                copy['end_at'] = None
            c.insert_one(copy)
            _audit(request, 'coupon_duplicate', copy['_id'], detail=f"{cur['code']} -> {code}")
            return _ok(f'Duplicated as inactive coupon {code}.', coupon=_coupon_rows([copy])[0])
        else:
            raise Refused('Unknown action.')
        c.update_one({'_id': cur['_id']}, {'$set': {**set_, 'updated_at': _now()}})
        _audit(request, 'coupon_' + action, cur['_id'], list(set_), cur['code'])
        return _ok(f"Coupon {cur['code']} {action}d.", coupon=_coupon_rows([c.find_one({'_id': cur['_id']})])[0])


def new_code(prefix=''):
    alphabet = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
    prefix = re.sub(r'[^A-Z0-9]', '', prefix.upper())[:14]
    while True:
        code = prefix + ''.join(secrets.choice(alphabet) for _ in range(6 if prefix else 8))
        if not _db().coupons.count_documents({'code': code}):
            return code


class CouponGenerateView(_Ofr):
    manage = True

    def run(self, request, d, cfg):
        return _ok('OK', code=new_code(_text(d.get('prefix'), 14)))


def _redemption_rows(d):
    q = {'status': {'$in': ['redeemed', 'reserved', 'released']}}
    if d.get('promo_id'):
        q['promo_id'] = str(d['promo_id'])
    status = d.get('status') or 'redeemed'
    if status != 'all':
        q['status'] = status
    docs = list(_db().promo_redemptions.find(q).sort('reserved_at', -1))
    users = {str(u._id): u for u in User.objects.filter(_id__in=list({_oid(r['user_id']) for r in docs} - {None}))} if docs else {}
    rows = []
    for r in docs:
        u = users.get(r['user_id'])
        when = r.get('redeemed_at') or r.get('reserved_at')
        rows.append({'_id': str(r['_id']), 'name': (u.full_name or 'Unnamed user') if u else 'Deleted User', 'email': (u.email or '') if u else '', 'mobile': str(u.mobile_number or '') if u else '',
                     'kind': r['kind'], 'promo_name': r.get('name') or '', 'code': r.get('code') or '', 'plan_name': r.get('plan_name') or '', 'original_minor': r.get('original_minor'),
                     'discount_minor': r.get('discount_minor'), 'final_minor': r.get('final_minor'), 'transaction_id': r.get('transaction_id') or '', 'date': _iso(when),
                     'status': r['status'], 'payment_status': r.get('payment_status') or ('awaiting payment' if r['status'] == 'reserved' else 'not paid'), 'environment': r.get('environment') or ''})
    s = _text(d.get('search'), 80).lower()
    if s:
        rows = [r for r in rows if s in ' '.join([r['name'], r['email'], r['mobile'], r['promo_name'], r['code'], r['plan_name'], r['transaction_id']]).lower()]
    day = lambda r: _aware(datetime.fromisoformat(r['date'])).astimezone(IST).strftime('%Y-%m-%d') if r['date'] else ''
    if d.get('date_from'):
        rows = [r for r in rows if day(r) >= str(d['date_from'])]
    if d.get('date_to'):
        rows = [r for r in rows if day(r) <= str(d['date_to'])]
    return rows


class RedemptionView(_Ofr):
    def run(self, request, d, cfg):
        release_expired()
        rows, meta = _page(_redemption_rows(d), d)
        return _ok('OK', redemptions=rows, **meta)


class AnalyticsView(_Ofr):
    def run(self, request, d, cfg):
        today = _now().astimezone(IST).date()
        d2 = _text(d.get('date_to'), 10) or str(today)
        d1 = _text(d.get('date_from'), 10) or str(today - timedelta(days=29))
        if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', d1) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', d2) and d1 <= d2):
            raise Refused('Choose a valid date range.')
        db = _db()
        events = [e for e in db.offer_events.find({'day': {'$gte': d1, '$lte': d2}}) if not d.get('offer_id') or e['offer_id'] == d['offer_id']]
        reds = []
        for r in db.promo_redemptions.find({'status': 'redeemed'}):
            day = _aware(r['redeemed_at']).astimezone(IST).strftime('%Y-%m-%d')
            if d1 <= day <= d2 and (not d.get('offer_id') or r['promo_id'] == d['offer_id']):
                reds.append({**r, 'day': day})
        live = [r for r in reds if r.get('environment') != 'test']
        views, clicks = sum(e['type'] == 'view' for e in events), sum(e['type'] == 'click' for e in events)
        attempts = [e for e in events if e['type'] == 'coupon_attempt']
        coupon_reds = sum(r['kind'] == 'coupon' for r in reds)
        names = {str(o['_id']): o.get('offer_name') for o in db.offers.find({}, {'offer_name': 1})}
        perf = {}
        for e in events:
            if e['offer_id']:
                p = perf.setdefault(e['offer_id'], {'name': names.get(e['offer_id'], 'Removed offer'), 'views': 0, 'clicks': 0, 'redemptions': 0})
                p['views' if e['type'] == 'view' else 'clicks'] += 1
        coupons, cities, daily, monthly = {}, {}, {}, {}
        for r in reds:
            if r['kind'] == 'offer':
                perf.setdefault(r['promo_id'], {'name': names.get(r['promo_id'], r.get('name')), 'views': 0, 'clicks': 0, 'redemptions': 0})['redemptions'] += 1
            else:
                c = coupons.setdefault(r['code'], {'code': r['code'], 'redemptions': 0, 'discount_minor': 0})
                c['redemptions'] += 1
                c['discount_minor'] += _int(r.get('discount_minor'))
            cities.setdefault(r.get('city') or 'Unknown', {'views': 0, 'clicks': 0, 'redemptions': 0})['redemptions'] += 1
            daily[r['day']] = daily.get(r['day'], 0) + 1
            monthly[r['day'][:7]] = monthly.get(r['day'][:7], 0) + 1
        for e in events:
            if e['type'] in ('view', 'click'):
                cities.setdefault(e.get('city') or 'Unknown', {'views': 0, 'clicks': 0, 'redemptions': 0})[e['type'] + 's'] += 1
        days, cur = [], datetime.strptime(d1, '%Y-%m-%d').date()
        while str(cur) <= d2 and len(days) < 400:
            days.append({'day': str(cur), 'redemptions': daily.get(str(cur), 0), 'views': sum(e['type'] == 'view' and e['day'] == str(cur) for e in events),
                         'clicks': sum(e['type'] == 'click' and e['day'] == str(cur) for e in events)})
            cur += timedelta(days=1)
        return _ok('OK', date_from=d1, date_to=d2, totals={
            'views': views, 'clicks': clicks, 'attempts': len(attempts), 'failed_attempts': sum(e.get('ok') is False for e in attempts), 'redemptions': len(reds),
            'coupon_conversion': round(100 * coupon_reds / len(attempts), 1) if attempts else None, 'click_through': round(100 * clicks / views, 1) if views else None,
            'discount_minor': sum(_int(r.get('discount_minor')) for r in live),
            'revenue_minor': sum({r['order_id']: _int(r.get('final_minor')) for r in live}.values()), 'test_redemptions': len(reds) - len(live)},
            coupons=sorted(coupons.values(), key=lambda x: -x['redemptions'])[:10], offers=sorted(perf.values(), key=lambda x: (-x['redemptions'], -x['clicks'], -x['views']))[:10],
            cities=sorted(({'city': k, **v} for k, v in cities.items()), key=lambda x: (-x['redemptions'], -x['views']))[:15], daily=days,
            monthly=[{'month': k, 'redemptions': v} for k, v in sorted(monthly.items())])


class NotifyView(_Ofr):
    """Promotional message to customers who opted in AND are eligible. Switched off by default; a person must press the button."""
    superuser_only = True

    def run(self, request, d, cfg):
        o = _get(_db().offers, d.get('offer_id'), 'Offer')
        channels = [c for c in ('email', 'sms') if _truthy(d.get('send_' + c)) and cfg['promo_' + c]]
        if not channels:
            raise Refused('Promotional e-mail / SMS is switched off in Offer Settings, or no channel was chosen.', 409)
        if publication(o) != 'live':
            raise Refused('Only a live offer can be promoted.', 409)
        ids = [u['_id'] for u in _db().users.find({'promo_opt_in': True, 'deleted_at': None}, {'_id': 1}).limit(500)]
        users = [u for u in (User.objects.filter(_id__in=ids) if ids else []) if not is_blocked_now(u) and not audience_problem(o, u, cfg)]
        if not _truthy(d.get('confirm')):
            return _ok('Preview', recipients=len(users), sent=None)
        sent = {c: {'ok': 0, 'failed': 0} for c in channels}
        for u in users:
            for r in _send(u, 'A new offer for you', o.get('offer_description', '')[:200], o.get('offer_name', ''), o.get('coupon_code'), _until(o), cfg, channels, 'offer_promotion'):
                sent[r['channel']]['ok' if r['ok'] else 'failed'] += 1
        summary = ', '.join(f"{c}: {v['ok']} accepted, {v['failed']} failed" for c, v in sent.items())
        _db().offers.update_one({'_id': o['_id']}, {'$push': {'notifications': {'event': 'promotion', 'summary': summary, 'recipients': len(users), 'at': _now()}}})
        _audit(request, 'offer_promotion', o['_id'], detail=f'{len(users)} opted-in recipients. {summary}')
        return _ok(f'{len(users)} opted-in customer(s). {summary or "Nothing to send."}', recipients=len(users), sent=sent)


class SettingsView(_Ofr):
    def run(self, request, d, cfg):
        return _ok('OK', settings=cfg, viewer={'is_superuser': bool(request.user.is_superuser)}, email_configured=es.email_available())


class SettingsSaveView(_Ofr):
    superuser_only = True

    def run(self, request, d, cfg):
        out, errors = {}, {}
        for k, default in DEFAULTS.items():
            if k not in d:
                continue
            v = d[k]
            if isinstance(default, bool):
                out[k] = _truthy(v)
            elif k in INT_LIMITS:
                lo, hi = INT_LIMITS[k]
                if lo <= _int(v, lo - 1) <= hi:
                    out[k] = _int(v)
                else:
                    errors[k] = f'Enter a number from {lo} to {hi}.'
            else:
                v = _text(v, 80)
                if v and not re.fullmatch(r'[A-Za-z0-9_-]+', v):
                    errors[k] = 'Letters, numbers, - and _ only.'
                out[k] = v
        if errors:
            raise Refused('Please correct the highlighted settings.', errors=errors)
        new = {**cfg, **out}
        _write_row(SETTINGS_KEY, 'offers', new, None, request.user.username)
        _audit(request, 'offer_settings', SETTINGS_KEY, [k for k in out if out[k] != cfg[k]])
        return _ok('Offer settings saved.', settings=new)


ADMIN_ROUTES = (
    ('list', ListView), ('detail', DetailView), ('create', CreateView), ('update', UpdateView), ('action', ActionView), ('coupons', CouponListView),
    ('coupons/save', CouponSaveView), ('coupons/action', CouponActionView), ('coupons/generate', CouponGenerateView), ('redemptions', RedemptionView),
    ('analytics', AnalyticsView), ('notify', NotifyView), ('settings', SettingsView), ('settings/save', SettingsSaveView),
)
OFFER_PUBLIC_ROUTES = (('offer_event', OfferEventView), ('promo_consent', PromoConsentView))            # served by the offers service
CHECKOUT_ROUTES = (('coupon_quote', CouponQuoteView), ('coupon_release', CouponReleaseView))            # served by billing
