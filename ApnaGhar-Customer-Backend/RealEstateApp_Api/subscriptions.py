"""Subscription plans: admin management API plus the rules shared with the customer purchase / payment endpoints.

Collections (existing ones keep their meaning; everything added is optional):
  subscription_plans           the plan catalogue. Extra fields: features_list, extra_limits, target_user_types, display_order,
                               is_recommended, renewable, theme, archived_at, created_at, updated_at.
  purchase_plan_orders         one row per subscription. Extra fields: snapshot (what the customer actually bought), verified,
                               amount_minor, payment_status, managed, history ... Later plan edits never change a snapshot.
  subscription_payment_orders  NEW: server-created payment orders. A subscription is only activated from a row here whose
                               Razorpay signature (or signed webhook) was verified, and each row activates at most once.
Money is handled as Decimal / integer paise. Benefits are exactly the quota counters the backend already keeps in `counts`."""
import io
import logging
import re
import threading
import time as time_mod
import uuid
from datetime import date, datetime, timedelta, timezone as dt_tz
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import pytz
import requests
from bson import ObjectId
from dateutil.relativedelta import relativedelta
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection
from rest_framework.authentication import TokenAuthentication

from . import rbac
from . import config_manager as cm
from . import email_service as es
from .account_guard import is_blocked_now
from .config_manager import ConfigError, _Viewer, _err, _get_row, _ok, _pub, _write_row
from .models import Activity, User

log = logging.getLogger('apnaghar.subscriptions')

IST = pytz.timezone('Asia/Kolkata')
SETTINGS_KEY = 'subscriptions:settings'
# category (the existing `category_type`) -> the quota counter the backend maintains for it
BENEFITS = {
    'Contact Details': ('paid_view_count', 'Owner / builder contact views'),
    'Post Properties': ('paid_post_count', 'Property postings'),
    'Upcoming Projects': ('upcoming_project_count', 'Project postings'),
    'Featured Properties': ('feature_count', 'Featured listings'),
    'Offers': ('offer_count', 'Property offers'),
    'Top Developers': ('mark_as_developer_count', 'Top developer highlights'),
}
COUNT_FIELDS = ('free_view_count', 'free_post_count', 'free_project_view_count', 'free_project_post_count', 'paid_view_count', 'paid_post_count',
                'feature_count', 'offer_count', 'upcoming_project_count', 'mark_as_developer_count')
USER_TYPES = ('Owner', 'Agent', 'Builder', 'Cp')
UNITS = ('Days', 'Month', 'Year')                       # stored spellings used by the existing records
THEMES = ('auto', 'blue', 'purple', 'gold')
PLAN_SORTS = ('order', 'created_desc', 'created_asc', 'price_asc', 'price_desc', 'subscribers_desc', 'subscribers_asc', 'name_asc')
SNAPSHOT_KEYS = ('plan_name', 'plan_price', 'final_price', 'offer_percentage', 'validity', 'validity_unit', 'category_type', 'no_of_units', 'features',
                 'description', 'plan_image')

DEFAULTS = {
    'enabled': True, 'free_plans_enabled': True, 'discounts_enabled': True, 'single_recommended_per_category': True, 'customer_sort': 'newest',
    'email_notifications': True, 'sms_notifications': False, 'sms_template_id': '', 'notify_on_purchase': False, 'expiry_reminder_days': 0,
    'renewal_reminder_days': 0, 'staff_can_manage': False, 'max_image_mb': 5,
}
INT_LIMITS = {'expiry_reminder_days': (0, 60), 'renewal_reminder_days': (0, 60), 'max_image_mb': (1, 8)}
CHOICES = {'customer_sort': ('newest', 'display_order', 'price_asc', 'price_desc')}


class Refused(Exception):
    def __init__(self, message, status=400, code='invalid', errors=None):
        super().__init__(message)
        self.message, self.status, self.code, self.errors = message, status, code, errors


# ------------------------------------------------------------------------------------------------------------------ basics
_indexed = {'done': False}


def _db():
    connection.ensure_connection()
    db = connection.connection
    if not _indexed['done']:
        try:
            db.subscription_payment_orders.create_index('order_id', unique=True, name='uq_subpay_order')
            db.subscription_payment_orders.create_index('payment_id', name='ix_subpay_payment')
            _indexed['done'] = True
        except Exception as e:     # noqa: BLE001
            log.warning('index creation skipped: %s', type(e).__name__)
    return db


def _now():
    return datetime.now(dt_tz.utc)


def today():
    return _now().astimezone(IST).date()


def _iso(v):
    if isinstance(v, datetime):
        return (v if v.tzinfo else v.replace(tzinfo=dt_tz.utc)).isoformat()
    return v.isoformat() if isinstance(v, date) else v


def _oid(v):
    v = str(v or '').strip()
    return ObjectId(v) if ObjectId.is_valid(v) else None


def _day(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v)[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def _text(v, limit):
    return str(v or '').strip()[:limit]


def _truthy(v):
    return v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _int(v, default=0):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return default


def dec(v):
    try:
        d = Decimal(str(v).strip())
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def money(d):
    d = d.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return str(int(d)) if d == d.to_integral_value() else format(d, 'f')


def final_of(price, discount):
    return (price - (price * discount / Decimal(100))).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def minor(amount):
    return int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP))


def get_settings():
    try:
        row = _get_row(SETTINGS_KEY)
    except Exception:     # noqa: BLE001
        row = None
    return {**DEFAULTS, **{k: v for k, v in _pub(row).items() if k in DEFAULTS}}


def add_period(start, validity, unit):
    n = _int(validity)
    if unit == 'Month':
        return start + relativedelta(months=n)
    if unit == 'Year':
        return start + relativedelta(years=n)
    return start + timedelta(days=n)


def _media(name):
    n = str(name or '').strip()
    if not n:
        return ''
    return n if n.startswith(('http://', 'https://', '/')) else '/media/' + n


# ------------------------------------------------------------------------------------------------------------------ plan shape
def features_of(p):
    if isinstance(p.get('features_list'), list):
        return [str(x) for x in p['features_list']]
    return [x.strip() for x in str(p.get('features') or '').split(', ') if x.strip()]


def extras_of(p):
    return {k: _int(v) for k, v in (p.get('extra_limits') or {}).items() if k in BENEFITS and k != p.get('category_type') and _int(v) > 0}


def benefits_of(p):
    """The enforced entitlements of a plan or snapshot: primary category first."""
    out = []
    cat = p.get('category_type')
    if cat in BENEFITS and _int(p.get('no_of_units')) > 0:
        out.append({'category': cat, 'label': BENEFITS[cat][1], 'units': _int(p.get('no_of_units'))})
    out += [{'category': k, 'label': BENEFITS[k][1], 'units': v} for k, v in extras_of(p).items()]
    return out


def effective_price(p, cfg):
    price = dec(p.get('plan_price')) or Decimal(0)
    final = dec(p.get('final_price'))
    final = price if final is None else final
    return (final if cfg['discounts_enabled'] else price).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def plan_row(p, stats=None):
    s = stats or {}
    created = p.get('created_at') or p['_id'].generation_time
    return {
        '_id': str(p['_id']), 'plan_name': p.get('plan_name') or '', 'description': p.get('description') or '', 'category_type': p.get('category_type') or '',
        'target_user_types': p.get('target_user_types') or [], 'plan_price': str(p.get('plan_price') or '0'), 'offer_percentage': str(p.get('offer_percentage') or '0'),
        'final_price': str(p.get('final_price') or '0'), 'is_free': (dec(p.get('final_price')) or Decimal(0)) == 0, 'currency': 'INR',
        'validity': str(p.get('validity') or ''), 'validity_unit': p.get('validity_unit') or 'Days', 'no_of_units': str(p.get('no_of_units') or '0'),
        'features': features_of(p), 'extra_limits': extras_of(p), 'benefits': benefits_of(p), 'plan_image': _media(p.get('plan_image')),
        'status': 'Active' if p.get('status') == 'Active' else 'Inactive', 'archived': bool(p.get('archived_at')), 'archived_at': _iso(p.get('archived_at')),
        'is_recommended': bool(p.get('is_recommended')), 'renewable': p.get('renewable', True) is not False, 'display_order': _int(p.get('display_order')),
        'theme': p.get('theme') or 'auto', 'created_at': _iso(created), 'updated_at': _iso(p.get('updated_at')),
        'subscribers': s.get('subscribers', 0), 'active_subscribers': s.get('active', 0), 'purchases': s.get('purchases', 0),
    }


def public_plans():
    """What the customer site may sell, in the shape it already consumes (plus a few additive fields)."""
    cfg = get_settings()
    if not cfg['enabled']:
        return []
    rows = []
    for p in _db().subscription_plans.find({'status': 'Active', 'archived_at': None}):
        price = effective_price(p, cfg)
        if price == 0 and not cfg['free_plans_enabled']:
            continue
        r = plan_row(p)
        rows.append({
            '_id': r['_id'], 'plan_name': r['plan_name'], 'category_type': r['category_type'], 'features': ', '.join(r['features']), 'plan_price': r['plan_price'],
            'final_price': money(price), 'plan_image': r['plan_image'] or None, 'validity': r['validity'], 'validity_unit': r['validity_unit'],
            'offer_percentage': r['offer_percentage'] if cfg['discounts_enabled'] else '0', 'description': r['description'], 'no_of_units': r['no_of_units'],
            'status': r['status'], 'feature_list': r['features'], 'benefits': r['benefits'], 'is_recommended': r['is_recommended'], 'is_free': price == 0,
            'target_user_types': r['target_user_types'], '_order': r['display_order'], '_price': price,
        })
    sort = cfg['customer_sort']
    if sort == 'display_order':
        rows.sort(key=lambda r: (r['_order'], r['_id']))
    elif sort in ('price_asc', 'price_desc'):
        rows.sort(key=lambda r: r['_price'], reverse=sort == 'price_desc')
    else:
        rows.sort(key=lambda r: r['_id'], reverse=True)
    for r in rows:
        del r['_order'], r['_price']
    return rows


def snapshot_of(p):
    s = {k: p.get(k) for k in SNAPSHOT_KEYS}
    s.update(features_list=features_of(p), extra_limits=extras_of(p))
    return s


def ensure_snapshots(plan):
    """Before a plan changes, freeze its current terms onto every purchase that has no snapshot yet (rows older than snapshots)."""
    _db().purchase_plan_orders.update_many({'plan_auto_id': str(plan['_id']), 'snapshot': None},
                                           {'$set': {'snapshot': {**snapshot_of(plan), 'captured': 'before_plan_edit', 'captured_at': _now()}}})


def terms_of(purchase):
    """The agreed terms of a subscription: its snapshot, else the plan as it is today."""
    if purchase.get('snapshot'):
        return purchase['snapshot']
    plan = _db().subscription_plans.find_one({'_id': _oid(purchase.get('plan_auto_id'))})
    return snapshot_of(plan) if plan else {}


def validity_for(purchase_id):
    p = _db().purchase_plan_orders.find_one({'_id': _oid(purchase_id)})
    t = terms_of(p) if p else {}
    return _int(t.get('validity')), t.get('validity_unit') or 'Days'


# ------------------------------------------------------------------------------------------------------------------ entitlements
def _set_counts(user_id, values):
    if values:
        _db().counts.update_one({'user_id': str(user_id)}, {'$set': values, '$setOnInsert': {f: 0 for f in COUNT_FIELDS if f not in values}}, upsert=True)


def grant(purchase):
    """Activate the entitlements of a subscription: the primary counter is set to the plan's units (as before); bundled extras are
    raised to their units."""
    terms = terms_of(purchase)
    uid = str(purchase['user_id'])
    values = {}
    cat = purchase.get('category_type')
    if cat in BENEFITS:
        values[BENEFITS[cat][0]] = _int(purchase.get('no_of_units'))
    current = _db().counts.find_one({'user_id': uid}) or {}
    for k, v in extras_of({**terms, 'category_type': cat}).items():
        values[BENEFITS[k][0]] = max(_int(current.get(BENEFITS[k][0])), v)
    _set_counts(uid, values)


def grant_extras(purchase_id):
    """Used after the pre-existing activation code has set the primary counter itself."""
    p = _db().purchase_plan_orders.find_one({'_id': _oid(purchase_id)})
    if not p:
        return
    current = _db().counts.find_one({'user_id': str(p['user_id'])}) or {}
    _set_counts(p['user_id'], {BENEFITS[k][0]: max(_int(current.get(BENEFITS[k][0])), v)
                               for k, v in extras_of({**terms_of(p), 'category_type': p.get('category_type')}).items()})


def state_of(p, day=None):
    stored = str(p.get('plan_status') or '')
    if stored == 'Cancelled':
        return 'cancelled'
    end = _day(p.get('plan_expiry_date'))
    if stored == 'Expired' or (end and end < (day or today())):
        return 'expired'
    return 'scheduled' if stored == 'Pending' else 'active'


def _covers(p):
    return {p.get('category_type'), *extras_of({**terms_of(p), 'category_type': p.get('category_type')})}


def revoke(purchase):
    """Clear the counters a finished subscription granted, unless another running subscription of that user covers them."""
    others = [o for o in _db().purchase_plan_orders.find({'user_id': purchase['user_id'], '_id': {'$ne': purchase['_id']}}) if state_of(o) == 'active']
    held = set().union(*[_covers(o) for o in others]) if others else set()
    _set_counts(purchase['user_id'], {BENEFITS[c][0]: 0 for c in _covers(purchase) if c in BENEFITS and c not in held})


def activate_next(user_id, category):
    c = _db().purchase_plan_orders
    if any(state_of(p) == 'active' for p in c.find({'user_id': user_id, 'category_type': category})):
        return
    for p in c.find({'user_id': user_id, 'category_type': category, 'plan_status': 'Pending'}).sort('_id', 1):
        terms = terms_of(p)
        start = today()
        end = add_period(start, terms.get('validity'), terms.get('validity_unit'))
        if c.update_one({'_id': p['_id'], 'plan_status': 'Pending'}, {'$set': {'plan_status': 'Active', 'plan_start_date': str(start), 'plan_expiry_date': str(end)}}).modified_count:
            grant({**p, 'plan_status': 'Active'})
        return


# ------------------------------------------------------------------------------------------------------------------ purchase rules
def purchase_problem(cfg, plan, user_id):
    if not cfg['enabled']:
        return 'Subscriptions are currently unavailable.'
    if plan is None or plan.get('archived_at') or plan.get('status') != 'Active':
        return 'This plan is no longer available for purchase.'
    user = User.objects.filter(_id=_oid(user_id)).first() if _oid(user_id) else None
    if user is None or user.deleted_at is not None:
        return 'Please log in again to purchase a plan.'
    if is_blocked_now(user):
        return 'Your account is not allowed to purchase plans.'
    targets = plan.get('target_user_types') or []
    if targets and user.user_type not in targets:
        return f"This plan is available only to: {', '.join(targets)}."
    if plan.get('renewable', True) is False and _db().purchase_plan_orders.count_documents({'user_id': str(user_id), 'plan_auto_id': str(plan['_id'])}):
        return 'This plan can be purchased only once.'
    if effective_price(plan, cfg) == 0:
        if not cfg['free_plans_enabled']:
            return 'Free plans are currently unavailable.'
        if _db().purchase_plan_orders.count_documents({'user_id': str(user_id), 'plan_auto_id': str(plan['_id'])}):
            return 'You have already activated this free plan.'
    return None


def create_order(user_id, plan_id, coupon_code=''):
    """-> dict for the customer endpoint. Plan price, offers and coupon are all computed on the server."""
    import razorpay
    from . import promotions
    cfg = get_settings()
    plan = _db().subscription_plans.find_one({'_id': _oid(plan_id)}) if _oid(plan_id) else None
    problem = purchase_problem(cfg, plan, user_id)
    if problem:
        raise Refused(problem)
    price = effective_price(plan, cfg)
    if price == 0:
        raise Refused('This plan is free: no payment is needed.', code='free_plan')
    if price < 1:
        raise Refused('The plan price is below the payment minimum.')
    user = User.objects.filter(_id=_oid(user_id)).first()
    quote = promotions.price_for(user, str(plan['_id']), minor(price), coupon_code)
    from . import receipts
    tax = receipts.tax_for(quote['final_minor'])                  # nothing unless GST is configured and enabled
    amount = tax.pop('charge_minor')
    snapshot = {**snapshot_of(plan), 'final_price': money(Decimal(amount) / 100), 'price_before_discounts': money(price),
                'discounts': [{k: a[k] for k in ('kind', 'name', 'code', 'discount_minor')} for a in quote['applied']], 'captured': 'at_purchase', 'captured_at': _now()}
    base_doc = {'user_id': str(user_id), 'plan_id': str(plan['_id']), 'amount_minor': amount, 'original_minor': quote['original_minor'], 'snapshot': snapshot,
                'tax': tax, 'customer': receipts.customer_of(user),
                'payment_id': '', 'purchase_id': None, 'refunds': [], 'refunded_minor': 0, 'created_at': _now()}
    rzp = None
    if amount:
        try:
            rzp = cm.get_razorpay_config()
        except ConfigError:
            raise Refused('Payment gateway configuration is unavailable', 503)
        if not rzp['enabled'] or not rzp['key_id'] or not rzp['key_secret']:
            raise Refused('Online payments are currently disabled', 503)
    temp = 'pending:' + uuid.uuid4().hex
    if quote['applied']:
        promotions.reserve(quote, user_id, str(plan['_id']), plan.get('plan_name') or '', temp)
    if not amount:                       # a discount covered everything (only possible when Offer Settings allow it)
        order_id = 'zero:' + uuid.uuid4().hex
        promotions.attach_order(temp, order_id)
        doc = {**base_doc, 'order_id': order_id, 'payment_id': 'coupon-' + uuid.uuid4().hex[:16], 'currency': 'INR', 'environment': 'free', 'status': 'paid', 'paid_at': _now()}
        _db().subscription_payment_orders.insert_one(doc)
        activate(doc)
        return {'zero_payable': True, 'order': {'id': order_id, 'amount': 0, 'currency': 'INR'}, 'key_id': '', 'quote': quote}
    options = {}
    import os
    base = (os.environ.get('RAZORPAY_API_BASE') or '').rstrip('/')          # test hook only (mock server)
    if base:
        options['base_url'] = base[:-3] if base.endswith('/v1') else base
    try:
        client = razorpay.Client(auth=(rzp['key_id'], rzp['key_secret']), **options)
        order = client.order.create(data={'amount': amount, 'currency': rzp['currency'], 'payment_capture': 1,
                                          'notes': {'plan_id': str(plan['_id']), 'user_id': str(user_id)}})
        promotions.attach_order(temp, order['id'])
        _db().subscription_payment_orders.insert_one({**base_doc, 'order_id': order['id'], 'currency': rzp['currency'], 'environment': rzp['environment'], 'status': 'created'})
    except Exception as e:     # noqa: BLE001
        promotions.release_order(temp, reason='order not created')
        rejected = 'authentication failed' in str(e).lower()
        log.warning('razorpay order failed: %s%s', type(e).__name__, ' - Razorpay rejected the configured API keys (Admin > Razorpay Settings)' if rejected else '')
        # 424, not 502/503: the proxy replaces those with a generic "service unavailable" page and the real reason is lost
        if rejected:
            raise Refused('Online payments are unavailable: Razorpay rejected the payment gateway keys. No money has been taken.', 424, 'gateway_keys_rejected')
        raise Refused('The payment gateway could not create the order. No money has been taken. Please try again.', 424, 'gateway_error')
    return {'order': order, 'key_id': rzp['key_id'], 'quote': quote}


def confirm_payment(order_id, payment_id):
    """Call only after the Razorpay signature has been verified. Marks the order paid and activates the subscription once."""
    c = _db().subscription_payment_orders
    order = c.find_one({'order_id': order_id})
    if order is None:
        raise Refused('Unknown payment order.')
    if order['status'] == 'paid' and order['payment_id'] != payment_id:
        raise Refused('This order was already paid with a different payment.', 409)
    c.update_one({'_id': order['_id'], 'status': {'$ne': 'paid'}}, {'$set': {'status': 'paid', 'payment_id': payment_id, 'paid_at': _now()}})
    return activate(c.find_one({'_id': order['_id']}))


def activate(order):
    """One subscription per payment order, however many times (verify, purchase_plan, webhook) it is asked for."""
    orders, purchases = _db().subscription_payment_orders, _db().purchase_plan_orders
    for _ in range(25):
        fresh = orders.find_one({'_id': order['_id']})
        if fresh.get('purchase_id'):
            return purchases.find_one({'_id': fresh['purchase_id']})
        if orders.update_one({'_id': order['_id'], 'purchase_id': None, 'activating': {'$ne': True}}, {'$set': {'activating': True}}).modified_count:
            break
        time_mod.sleep(0.2)
    else:
        raise Refused('This payment is still being processed. Please refresh in a moment.', 409)
    try:
        terms, uid, cat = order['snapshot'], order['user_id'], order['snapshot']['category_type']
        day = today()
        running = [p for p in purchases.find({'user_id': uid, 'category_type': cat}) if state_of(p) in ('active', 'scheduled') and _day(p.get('plan_expiry_date'))]
        start = max([_day(p['plan_expiry_date']) for p in running], default=day)
        start = max(start, day)
        status = 'Pending' if running else 'Active'
        user = User.objects.filter(_id=_oid(uid)).first()
        free = order['amount_minor'] == 0
        doc = {'_id': ObjectId(), 'plan_auto_id': order['plan_id'], 'user_id': uid, 'payment_mode': 'Free' if free else 'Razorpay',
               'plan_name': terms.get('plan_name') or '', 'user_name': (user.full_name or '') if user else '',
               'transaction_id': order['payment_id'], 'transaction_status': 'Success', 'plan_status': status, 'plan_start_date': str(start),
               'plan_purchase_date': str(day), 'plan_expiry_date': str(add_period(start, terms.get('validity'), terms.get('validity_unit'))),
               'category_type': cat, 'no_of_units': str(terms.get('no_of_units') or '0'), 'snapshot': terms, 'managed': True, 'verified': not free,
               'amount_minor': order['amount_minor'], 'currency': order['currency'], 'payment_status': 'free' if free else 'verified',
               'order_id': order['order_id'], 'payment_environment': order['environment'], 'original_minor': order.get('original_minor', order['amount_minor']), 'created_at': _now(), 'history': []}
        purchases.insert_one(doc)
        orders.update_one({'_id': order['_id']}, {'$set': {'purchase_id': doc['_id']}, '$unset': {'activating': ''}})
    except Exception:
        orders.update_one({'_id': order['_id']}, {'$unset': {'activating': ''}})
        raise
    from . import promotions
    try:
        promotions.redeem(order, doc)                      # discounts count only now, after the verified payment
    except Exception:     # noqa: BLE001 - the subscription is already valid; the reservation can be reconciled
        log.exception('discount redemption could not be recorded')
    if status == 'Active':
        grant(doc)
    if not free:
        from . import receipts
        try:
            receipts.queue(order['order_id'])              # the outbox worker finishes anything the request does not
        except Exception:     # noqa: BLE001 - a receipt problem must never undo a paid subscription
            log.exception('receipt could not be queued')
    try:
        if user:
            Activity.objects.create(activity_id=doc['_id'], type='PurchasePlan', sentance='Plan Purchased by', user_id=user._id, username=user.full_name,
                                    user_profile=user.profile_image)
    except Exception as e:     # noqa: BLE001
        log.warning('activity log skipped: %s', type(e).__name__)
    cfg = get_settings()
    if cfg['notify_on_purchase']:
        threading.Thread(target=notify, args=(doc, 'purchased', cfg), daemon=True).start()
    return doc


def purchase(user_id, plan_id, transaction_id):
    """The existing purchase_plan endpoint: succeeds only for a verified payment of exactly this plan by this user, or a free plan."""
    cfg = get_settings()
    plan = _db().subscription_plans.find_one({'_id': _oid(plan_id)}) if _oid(plan_id) else None
    if plan is None:
        raise Refused('Invalid Subscription Plan')
    txn = _text(transaction_id, 120)
    if txn:
        paid = _db().subscription_payment_orders.find_one({'payment_id': txn, 'user_id': str(user_id), 'plan_id': str(plan['_id']), 'status': 'paid'})
        if paid and paid['amount_minor'] > 0:
            return activate(paid)
    if effective_price(plan, cfg) != 0:
        raise Refused('The payment for this plan could not be verified.', 402, 'payment_unverified')
    key = f"free:{user_id}:{plan['_id']}"
    existing = _db().subscription_payment_orders.find_one({'order_id': key})
    if existing is None:
        problem = purchase_problem(cfg, plan, user_id)
        if problem:
            raise Refused(problem)
        _db().subscription_payment_orders.update_one({'order_id': key}, {'$setOnInsert': {
            'order_id': key, 'user_id': str(user_id), 'plan_id': str(plan['_id']), 'amount_minor': 0, 'currency': 'INR', 'environment': 'free',
            'snapshot': {**snapshot_of(plan), 'final_price': '0', 'captured': 'at_purchase', 'captured_at': _now()}, 'status': 'paid', 'payment_id': 'free-' + uuid.uuid4().hex[:16],
            'purchase_id': None, 'refunds': [], 'refunded_minor': 0, 'created_at': _now(), 'paid_at': _now()}}, upsert=True)
        existing = _db().subscription_payment_orders.find_one({'order_id': key})
    return activate(existing)


def handle_webhook(payload):
    """Signature already checked by the webhook view. Safe to receive any event more than once."""
    event = str(payload.get('event') or '')
    body = payload.get('payload') or {}
    pay = ((body.get('payment') or {}).get('entity')) or {}
    orders = _db().subscription_payment_orders
    from . import receipts
    if event in ('payment.captured', 'order.paid'):
        order = orders.find_one({'order_id': pay.get('order_id') or ''})
        if order and pay.get('id'):
            try:
                state, _ = receipts.finalize(order['order_id'], {**pay, 'status': pay.get('status') or 'captured'})
            except Refused as e:
                if e.code not in ('amount_mismatch', 'order_mismatch'):
                    raise                                   # e.g. activation in progress: Razorpay retries
                log.warning('webhook payment does not match its subscription order: %s', e.code)
            else:
                if state == 'paid':
                    receipts.process_async(order['order_id'])
    elif event == 'payment.failed':
        if pay.get('order_id'):
            receipts.mark_attempt(pay['order_id'], 'failed', str(pay.get('id') or ''))
    elif event == 'refund.processed':
        ref = ((body.get('refund') or {}).get('entity')) or {}
        if not (ref.get('id') and ref.get('payment_id')):
            return
        done = orders.update_one({'payment_id': ref['payment_id'], 'refunds.id': {'$ne': ref['id']}},
                                 {'$push': {'refunds': {'id': ref['id'], 'amount': _int(ref.get('amount')), 'at': _now()}}, '$inc': {'refunded_minor': _int(ref.get('amount'))}})
        if done.modified_count:
            o = orders.find_one({'payment_id': ref['payment_id']})
            status = 'refunded' if o['refunded_minor'] >= o['amount_minor'] else 'partially_refunded'
            _db().purchase_plan_orders.update_one({'_id': o.get('purchase_id')}, {'$set': {'payment_status': status, 'refunded_minor': o['refunded_minor']}})
            from . import promotions
            promotions.refunded(o['order_id'], status)


# ------------------------------------------------------------------------------------------------------------------ customer quota endpoint
def lower_only_counts(user_id, data):
    """add_count is called by the browser without a login, so it may only ever USE quota. A negative value subtracts; a non-negative
    value is read as the new remaining amount and applied only if it is lower. Purchases, plans and admins grant quota."""
    db = _db()
    doc = db.counts.find_one({'user_id': str(user_id)})
    if doc is None:
        if not (_oid(user_id) and User.objects.filter(_id=_oid(user_id)).first()):
            return False
        s = db.settings.find_one() or {}
        _set_counts(user_id, {f: max(0, _int(s.get(f))) for f in ('free_view_count', 'free_post_count', 'free_project_view_count', 'free_project_post_count')})
        return True
    values = {}
    for f in COUNT_FIELDS:
        raw = data.get(f)
        if raw is None or str(raw).strip() == '':
            continue
        v, have = _int(raw, None), _int(doc.get(f))
        if v is None:
            continue
        new = max(0, have + v) if v < 0 else min(have, v)
        if new != have:
            values[f] = new
    _set_counts(user_id, values)
    return True


def is_admin_request(request, need_manage=False):
    try:
        found = TokenAuthentication().authenticate(request)
    except Exception:     # noqa: BLE001
        return False
    if not (found and found[0].is_active and found[0].is_staff):
        return False
    return not need_manage or can_manage(found[0], get_settings())


def can_manage(user, cfg):
    return rbac.has(user, 'plans.create', 'plans.edit')


# ------------------------------------------------------------------------------------------------------------------ notifications + maintenance
EVENTS = {
    'purchased': ('Subscription activated', 'Thank you. Your subscription has been recorded.'),
    'expiring': ('Your subscription is expiring soon', 'Your subscription is about to end.'),
    'renewal': ('Renew your subscription', 'Your subscription has ended. You can renew it from the Subscriptions page.'),
}


def notify(purchase_doc, event, cfg):
    """Sends synchronously and records the real provider answer on the subscription row."""
    user = User.objects.filter(_id=_oid(purchase_doc.get('user_id')), deleted_at__isnull=True).first()
    results = []
    title, message = EVENTS[event]
    end = _day(purchase_doc.get('plan_expiry_date'))
    until = end.strftime('%d %B %Y') if end else '-'
    if cfg['email_notifications']:
        ok, error = False, 'customer_unavailable'
        if user and es.valid_email((user.email or '').strip().lower()):
            amount = purchase_doc.get('amount_minor')
            ok, error = es.send_template(user.email.strip().lower(), 'subscription_update', {
                'user_name': (user.full_name or '').strip() or 'there', 'event_title': title, 'event_message': message,
                'plan_name': purchase_doc.get('plan_name') or 'Subscription', 'amount': f'INR {amount / 100:.2f}' if amount is not None else '-', 'valid_until': until},
                'en', email_type='subscription_' + event, user_id=str(user._id))
        elif user:
            error = 'no_email_address'
        results.append({'channel': 'email', 'event': event, 'ok': ok, 'error': error, 'at': _now()})
    if cfg['sms_notifications']:
        ok, error = False, 'sms_not_configured'
        mobile = re.sub(r'\D', '', str(user.mobile_number or ''))[-10:] if user else ''
        try:
            otp = cm.get_otp_config()
        except ConfigError:
            otp = None
        if otp and otp.get('enabled') and otp.get('api_key') and cfg['sms_template_id'] and len(mobile) == 10:
            try:
                r = requests.post(otp.get('base_url') or cm.Msg91FlowAdapter.DEFAULT_URL, headers={'authkey': otp['api_key']}, timeout=(3, 10), json={
                    'template_id': cfg['sms_template_id'], 'recipients': [{'mobiles': str(user.country_code or '+91').replace('+', '') + mobile,
                                                                           'name': (user.full_name or 'Customer')[:30], 'plan': str(purchase_doc.get('plan_name'))[:30], 'date': until}]})
                ok = r.status_code == 200 and str(r.json().get('type', '')).lower() == 'success'
                error = '' if ok else 'sms_rejected_by_provider'
            except (requests.RequestException, ValueError):
                error = 'sms_provider_unreachable'
        results.append({'channel': 'sms', 'event': event, 'ok': ok, 'error': error, 'at': _now()})
    if results:
        _db().purchase_plan_orders.update_one({'_id': purchase_doc['_id']}, {'$push': {'notifications': {'$each': results}}})
    return results


def run_maintenance():
    """Ends subscriptions created under the new rules when their date passes (and starts the queued one), then sends due reminders."""
    cfg, c, day = get_settings(), _db().purchase_plan_orders, today()
    for p in list(c.find({'managed': True, 'entitlement_revoked': {'$ne': True}, 'plan_status': {'$ne': 'Pending'}})):
        if state_of(p, day) not in ('expired', 'cancelled'):
            continue
        if c.update_one({'_id': p['_id'], 'entitlement_revoked': {'$ne': True}}, {'$set': {
                'entitlement_revoked': True, 'plan_status': 'Cancelled' if p.get('plan_status') == 'Cancelled' else 'Expired'}}).modified_count:
            end = _day(p.get('plan_expiry_date'))
            if end and end < day:          # exhausted-early rows keep whatever the existing quota code left
                revoke(p)
            activate_next(p['user_id'], p.get('category_type'))
    before, after = cfg['expiry_reminder_days'], cfg['renewal_reminder_days']
    if not (cfg['enabled'] and (before or after) and (cfg['email_notifications'] or cfg['sms_notifications'])):
        return
    for p in list(c.find({})):
        end, state = _day(p.get('plan_expiry_date')), state_of(p, day)
        if not end:
            continue
        kind = None
        if before and state == 'active' and 0 <= (end - day).days <= before:
            kind = 'expiring'
        elif after and state == 'expired' and after <= (day - end).days <= after + 2:
            if not any(state_of(o, day) in ('active', 'scheduled') for o in c.find({'user_id': p['user_id'], 'category_type': p.get('category_type')})):
                kind = 'renewal'
        if kind and c.update_one({'_id': p['_id'], f'reminders.{kind}': {'$ne': str(end)}}, {'$set': {f'reminders.{kind}': str(end)}}).modified_count:
            notify(p, kind, cfg)


def start_maintenance_worker(interval=600, first=60):
    def loop():
        time_mod.sleep(first)
        while True:
            try:
                run_maintenance()
            except Exception as e:     # noqa: BLE001
                log.warning('subscription maintenance failed: %s', type(e).__name__)
            finally:
                connection.close()
            time_mod.sleep(interval)
    threading.Thread(target=loop, daemon=True, name='subscription-maintenance').start()


# ------------------------------------------------------------------------------------------------------------------ admin helpers
def _plan_stats():
    day, out = today(), {}
    for p in _db().purchase_plan_orders.find({}, {'plan_auto_id': 1, 'user_id': 1, 'plan_status': 1, 'plan_expiry_date': 1}):
        s = out.setdefault(str(p.get('plan_auto_id')), {'users': set(), 'live': set(), 'purchases': 0})
        s['users'].add(p.get('user_id'))
        s['purchases'] += 1
        if state_of(p, day) == 'active':
            s['live'].add(p.get('user_id'))
    return {k: {'subscribers': len(v['users']), 'active': len(v['live']), 'purchases': v['purchases']} for k, v in out.items()}


def dashboard_stats():
    db, day = _db(), today()
    plans = list(db.subscription_plans.find({}, {'status': 1, 'archived_at': 1}))
    live = [p for p in plans if not p.get('archived_at')]
    purchases = list(db.purchase_plan_orders.find({}))
    states = [state_of(p, day) for p in purchases]
    gross, month, test, refunds = 0, 0, 0, 0
    for o in db.subscription_payment_orders.find({'status': 'paid', 'amount_minor': {'$gt': 0}}):
        net = o['amount_minor'] - _int(o.get('refunded_minor'))
        if o.get('environment') != 'live':
            test += net
            continue
        gross += net
        refunds += _int(o.get('refunded_minor'))
        when = o.get('paid_at')
        if when:
            local = when.replace(tzinfo=dt_tz.utc).astimezone(IST)
            if (local.year, local.month) == (day.year, day.month):
                month += net
    return {'total_plans': len(live), 'active_plans': sum(p.get('status') == 'Active' for p in live), 'inactive_plans': sum(p.get('status') != 'Active' for p in live),
            'archived_plans': len(plans) - len(live), 'total_subscribers': len({p.get('user_id') for p in purchases}),
            'active_subscriptions': states.count('active'), 'expired_subscriptions': states.count('expired'),
            'revenue_minor': gross, 'month_revenue_minor': month, 'refunded_minor': refunds, 'test_revenue_minor': test,
            'unverified_purchases': sum(1 for p in purchases if not p.get('verified') and p.get('payment_mode') != 'Free')}


def _audit(request, action, target, fields=(), detail=''):
    cm.audit(request, action, str(target)[:100], fields=list(fields), detail=_text(detail, 280))
    try:
        from . import redis_cache
        redis_cache.bump('catalog')
    except Exception as e:     # noqa: BLE001
        log.warning('cache bump skipped: %s', type(e).__name__)


def _get_plan(d):
    p = _db().subscription_plans.find_one({'_id': _oid(d.get('plan_id'))}) if _oid(d.get('plan_id')) else None
    if p is None:
        raise Refused('Plan not found.', 404, 'not_found')
    return p


def _row_with_stats(plan_id):
    p = _db().subscription_plans.find_one({'_id': _oid(plan_id)})
    return plan_row(p, _plan_stats().get(str(plan_id)))


def _json(v, default):
    if isinstance(v, str):
        import json
        try:
            return json.loads(v)
        except ValueError:
            return default
    return default if v is None else v


def clean_plan(d, current, cfg):
    """Validates the posted fields (all of them for a new plan, only the posted ones for an edit) -> fields to store."""
    new, errors, out = current is None, {}, {}
    has = lambda k: new or k in d
    if has('plan_name'):
        name = str(d.get('plan_name') or '').strip()
        if not 2 <= len(name) <= 100:
            errors['plan_name'] = 'Enter a name of 2 to 100 characters.'
        elif any(str(p.get('plan_name', '')).strip().lower() == name.lower() and (new or p['_id'] != current['_id']) for p in _db().subscription_plans.find({'archived_at': None}, {'plan_name': 1})):
            errors['plan_name'] = 'Another plan already uses this name.'
        out['plan_name'] = name
    if has('description'):
        text = str(d.get('description') or '').strip()
        if not 5 <= len(text) <= 555:
            errors['description'] = 'Enter a description of 5 to 555 characters.'
        out['description'] = text
    if has('category_type'):
        if d.get('category_type') not in BENEFITS:
            errors['category_type'] = 'Choose a plan category.'
        out['category_type'] = d.get('category_type')
    category = out.get('category_type') or (current or {}).get('category_type')
    if has('no_of_units'):
        n = _int(d.get('no_of_units'), -1)
        if not 1 <= n <= 100000:
            errors['no_of_units'] = 'Enter a limit from 1 to 100000.'
        out['no_of_units'] = str(n)
    if 'extra_limits' in d or new:
        raw = _json(d.get('extra_limits'), None) if d.get('extra_limits') not in (None, '') else {}
        if not isinstance(raw, dict) or any(k not in BENEFITS or not 1 <= _int(v, -1) <= 100000 for k, v in raw.items()):
            errors['extra_limits'] = 'Additional limits must be supported benefits with a value from 1 to 100000.'
        else:
            out['extra_limits'] = {k: _int(v) for k, v in raw.items() if k != category}
    if any(has(k) for k in ('plan_price', 'offer_percentage', 'is_free')):
        free = _truthy(d.get('is_free'))
        price = Decimal(0) if free else dec(d.get('plan_price', (current or {}).get('plan_price')))
        off = Decimal(0) if free else dec(d.get('offer_percentage', (current or {}).get('offer_percentage', 0)) or 0)
        if price is None or price < 0 or price > Decimal('10000000') or price.as_tuple().exponent < -2:
            errors['plan_price'] = 'Enter a price from 0 to 1,00,00,000 with at most 2 decimals.'
        if off is None or off < 0 or off > 100 or off.as_tuple().exponent < -2:
            errors['offer_percentage'] = 'Discount must be between 0 and 100%.'
        if 'plan_price' not in errors and 'offer_percentage' not in errors:
            final = final_of(price, off)
            if not free and (price == 0 or final < 1):
                errors['plan_price'] = 'A paid plan needs a final price of at least 1. Choose "Free plan" for a free one.'
            changed = new or price != dec(current.get('plan_price')) or off != dec(current.get('offer_percentage') or 0)
            if changed:                      # an untouched price is never rewritten
                out.update(plan_price=money(price), offer_percentage=money(off), final_price=money(final))
    if has('validity') or has('validity_unit'):
        n = _int(d.get('validity', (current or {}).get('validity')), -1)
        unit = d.get('validity_unit', (current or {}).get('validity_unit'))
        if not 1 <= n <= 3650:
            errors['validity'] = 'Validity must be from 1 to 3650.'
        if unit not in UNITS:
            errors['validity_unit'] = 'Choose Days, Months or Years.'
        out.update(validity=str(n), validity_unit=unit)
    if 'features' in d or new:
        raw = _json(d.get('features'), None)
        items = [str(x).strip() for x in raw if str(x).strip()] if isinstance(raw, list) else None
        if not items or len(items) > 20 or any(len(x) > 120 for x in items):
            errors['features'] = 'Add 1 to 20 features of up to 120 characters.'
        elif new or items != features_of(current):
            out.update(features_list=items, features=', '.join(x.replace(', ', ' - ') for x in items))
    if 'target_user_types' in d or new:
        raw = _json(d.get('target_user_types'), None) if d.get('target_user_types') not in (None, '') else []
        if not isinstance(raw, list) or any(x not in USER_TYPES for x in raw):
            errors['target_user_types'] = 'Choose valid user types.'
        else:
            out['target_user_types'] = raw
    if has('display_order'):
        n = _int(d.get('display_order') or 0, -1)
        if not 0 <= n <= 9999:
            errors['display_order'] = 'Display order must be from 0 to 9999.'
        out['display_order'] = n
    if has('status'):
        s = d.get('status') or 'Active'
        if s not in ('Active', 'Inactive'):
            errors['status'] = 'Choose Active or Inactive.'
        out['status'] = s
    for k, default in (('is_recommended', False), ('renewable', True)):
        if has(k):
            out[k] = _truthy(d.get(k, default))
    if has('theme'):
        out['theme'] = d.get('theme') if d.get('theme') in THEMES else 'auto'
    if errors:
        raise Refused('Please correct the highlighted fields.', errors=errors)
    return out


def save_image(request, cfg, field='plan_image', folder='plan_images', prefix='plan'):
    f = request.FILES.get(field)
    if f is None:
        return None
    from PIL import Image
    if f.size > cfg['max_image_mb'] * 1024 * 1024:
        raise Refused(f"The image must be {cfg['max_image_mb']} MB or smaller.", errors={field: 'File too large.'})
    raw = f.read()
    try:
        img = Image.open(io.BytesIO(raw))
        fmt, size = img.format, img.size
        img.verify()
    except Exception:     # noqa: BLE001
        fmt, size = None, (0, 0)
    ext = {'PNG': 'png', 'JPEG': 'jpg', 'WEBP': 'webp'}.get(fmt)
    if not ext or size[0] * size[1] > 40_000_000:
        raise Refused('Upload a PNG, JPG or WebP image.', errors={field: 'Unsupported or damaged image.'})
    return default_storage.save(f'{folder}/{prefix}_{uuid.uuid4().hex[:20]}.{ext}', ContentFile(raw))


def _recommend(plan_id, category, cfg):
    q = {'_id': {'$ne': plan_id}, 'is_recommended': True}
    if cfg['single_recommended_per_category']:
        q['category_type'] = category
        _db().subscription_plans.update_many(q, {'$set': {'is_recommended': False, 'updated_at': _now()}})


# ------------------------------------------------------------------------------------------------------------------ admin views
class _Sub(_Viewer):
    manage = False
    superuser_only = False

    def post(self, request):
        try:
            cfg = get_settings()
            if self.superuser_only and not request.user.is_superuser:
                raise Refused('Only a Super Admin can do this.', 403, 'forbidden')
            if self.manage and not can_manage(request.user, cfg):
                raise Refused('Your admin account may view plans but not change them.', 403, 'forbidden')
            return self.run(request, request.data, cfg)
        except Refused as e:
            return _err(e.message, e.status, code=e.code, **({'errors': e.errors} if e.errors else {}))
        except ConfigError as e:
            return _err(str(e), 409, code='config')
        except Exception:     # noqa: BLE001
            log.exception('subscription request failed')
            return _err('The request could not be completed. Please try again.', 500, code='server_error')


def _viewer(request, cfg):
    return {'username': request.user.username, 'is_superuser': bool(request.user.is_superuser), 'can_manage': can_manage(request.user, cfg)}


class PlanListView(_Sub):
    def run(self, request, d, cfg):
        stats = _plan_stats()
        rows = [plan_row(p, stats.get(str(p['_id']))) for p in _db().subscription_plans.find({})]
        status = d.get('status') or 'current'
        if status == 'archived':
            rows = [r for r in rows if r['archived']]
        elif status != 'all':
            rows = [r for r in rows if not r['archived'] and (status == 'current' or r['status'] == status)]
        s = _text(d.get('search'), 80).lower()
        if s:
            rows = [r for r in rows if s in r['plan_name'].lower()]
        if d.get('category'):
            rows = [r for r in rows if r['category_type'] == d['category']]
        if d.get('user_type'):
            rows = [r for r in rows if not r['target_user_types'] or d['user_type'] in r['target_user_types']]
        lo, hi = dec(d.get('price_min')) if d.get('price_min') not in (None, '') else None, dec(d.get('price_max')) if d.get('price_max') not in (None, '') else None
        if lo is not None:
            rows = [r for r in rows if (dec(r['final_price']) or 0) >= lo]
        if hi is not None:
            rows = [r for r in rows if (dec(r['final_price']) or 0) <= hi]
        if d.get('validity_unit') in UNITS:
            rows = [r for r in rows if r['validity_unit'] == d['validity_unit']]
        if d.get('discount') in ('yes', 'no'):
            rows = [r for r in rows if ((dec(r['offer_percentage']) or 0) > 0) == (d['discount'] == 'yes')]
        if d.get('featured') in ('yes', 'no'):
            rows = [r for r in rows if r['is_recommended'] == (d['featured'] == 'yes')]
        sort = d.get('sort') if d.get('sort') in PLAN_SORTS else 'order'
        key = {'order': lambda r: (r['display_order'], r['created_at']), 'created': lambda r: r['created_at'], 'price': lambda r: dec(r['final_price']) or Decimal(0),
               'subscribers': lambda r: r['subscribers'], 'name': lambda r: r['plan_name'].lower()}[sort.split('_')[0]]
        rows.sort(key=key, reverse=sort.endswith('_desc'))
        return _ok('OK', plans=rows, total=len(rows), stats=dashboard_stats(), settings=cfg, viewer=_viewer(request, cfg),
                   categories=[{'value': k, 'label': v[1]} for k, v in BENEFITS.items()], user_types=list(USER_TYPES), gateway=_gateway())


def _gateway():
    try:
        r = cm.get_razorpay_config()
        return {'enabled': bool(r['enabled'] and r['key_id'] and r['key_secret']), 'environment': r['environment'], 'currency': r['currency'], 'webhook': bool(r['webhook_secret'])}
    except ConfigError:
        return {'enabled': False, 'environment': '', 'currency': 'INR', 'webhook': False}


class PlanDetailView(_Sub):
    def run(self, request, d, cfg):
        p = _get_plan(d)
        history = []
        for a in _db().configuration_audit_log.find({'target': str(p['_id']), 'action': {'$regex': '^plan_'}}).sort('created_at', -1).limit(30):
            history.append({'action': a.get('action'), 'actor': a.get('actor_username'), 'detail': a.get('detail'), 'at': _iso(a.get('created_at'))})
        return _ok('OK', plan=_row_with_stats(p['_id']), history=history)


class PlanCreateView(_Sub):
    manage = True

    def run(self, request, d, cfg):
        fields = clean_plan(d, None, cfg)
        image = save_image(request, cfg)
        doc = {'_id': ObjectId(), **fields, 'plan_image': image or '', 'archived_at': None, 'created_at': _now(), 'updated_at': _now()}
        _db().subscription_plans.insert_one(doc)
        if doc.get('is_recommended'):
            _recommend(doc['_id'], doc['category_type'], cfg)
        _audit(request, 'plan_create', doc['_id'], fields, f"Created '{doc['plan_name']}' at {doc['final_price']}")
        return _ok('Plan created.', plan=_row_with_stats(doc['_id']))


class PlanUpdateView(_Sub):
    manage = True

    def run(self, request, d, cfg):
        p = _get_plan(d)
        if p.get('archived_at'):
            raise Refused('Restore the plan before editing it.', 409)
        fields = clean_plan(d, p, cfg)
        image = save_image(request, cfg)
        if image:
            fields['plan_image'] = image
        elif _truthy(d.get('remove_image')):
            fields['plan_image'] = ''
        changed = {k: v for k, v in fields.items() if v != p.get(k) and not (p.get(k) is None and v in ({}, [], 0, False, 'auto'))
                   and not (k == 'renewable' and v is True and k not in p)}
        if not changed:
            return _ok('Nothing to change.', plan=_row_with_stats(p['_id']))
        ensure_snapshots(p)
        _db().subscription_plans.update_one({'_id': p['_id']}, {'$set': {**changed, 'updated_at': _now()}})
        if changed.get('is_recommended'):
            _recommend(p['_id'], changed.get('category_type') or p.get('category_type'), cfg)
        notes = [f"{k}: {p.get(k)} -> {changed[k]}" for k in ('plan_price', 'offer_percentage', 'final_price', 'validity', 'validity_unit', 'no_of_units', 'status') if k in changed]
        _audit(request, 'plan_update', p['_id'], [k for k in changed], '; '.join(notes) or 'Updated: ' + ', '.join(changed))
        return _ok('Plan updated.', plan=_row_with_stats(p['_id']))


class PlanActionView(_Sub):
    manage = True

    def run(self, request, d, cfg):
        p, action = _get_plan(d), d.get('action')
        pid, c = p['_id'], _db().subscription_plans
        if p.get('archived_at') and action not in ('restore', 'delete'):
            raise Refused('This plan is archived. Restore it first.', 409)
        if action in ('activate', 'deactivate'):
            c.update_one({'_id': pid}, {'$set': {'status': 'Active' if action == 'activate' else 'Inactive', 'updated_at': _now()}})
            message = 'Plan activated.' if action == 'activate' else 'Plan deactivated. Existing subscriptions are unaffected.'
        elif action in ('recommend', 'unrecommend'):
            c.update_one({'_id': pid}, {'$set': {'is_recommended': action == 'recommend', 'updated_at': _now()}})
            if action == 'recommend':
                _recommend(pid, p.get('category_type'), cfg)
            message = 'Marked as recommended.' if action == 'recommend' else 'Recommendation removed.'
        elif action == 'archive':
            ensure_snapshots(p)
            c.update_one({'_id': pid}, {'$set': {'archived_at': _now(), 'status': 'Inactive', 'is_recommended': False, 'updated_at': _now()}})
            message = 'Plan archived. It can no longer be purchased; existing subscriptions continue.'
        elif action == 'restore':
            if not p.get('archived_at'):
                raise Refused('This plan is not archived.', 409)
            c.update_one({'_id': pid}, {'$set': {'archived_at': None, 'status': 'Inactive', 'updated_at': _now()}})
            message = 'Plan restored as Inactive. Activate it to sell it again.'
        elif action == 'duplicate':
            copy = {k: v for k, v in p.items() if k != '_id'}
            name, n = f"{str(p.get('plan_name'))[:88]} (Copy)", 2
            while c.count_documents({'plan_name': name, 'archived_at': None}):
                name, n = f"{str(p.get('plan_name'))[:85]} (Copy {n})", n + 1
            copy.update(_id=ObjectId(), plan_name=name, status='Inactive', is_recommended=False, archived_at=None, created_at=_now(), updated_at=_now(),
                        features_list=features_of(p))
            c.insert_one(copy)
            _audit(request, 'plan_duplicate', copy['_id'], detail=f"Copied from {pid}")
            return _ok('Plan duplicated as an inactive copy.', plan=_row_with_stats(copy['_id']))
        elif action == 'delete':
            if not request.user.is_superuser:
                raise Refused('Only a Super Admin can delete a plan.', 403, 'forbidden')
            if _db().purchase_plan_orders.count_documents({'plan_auto_id': str(pid)}) or _db().subscription_payment_orders.count_documents({'plan_id': str(pid)}):
                raise Refused('This plan has purchases or payment records, so it cannot be deleted. Archive it instead.', 409, 'has_purchases')
            c.delete_one({'_id': pid})
            _audit(request, 'plan_delete', pid, detail=f"Deleted unused plan '{p.get('plan_name')}'")
            return _ok('Plan deleted.')
        else:
            raise Refused('Unknown action.')
        _audit(request, 'plan_' + action, pid, detail=message)
        return _ok(message, plan=_row_with_stats(pid))


def _purchase_rows(docs):
    db, day = _db(), today()
    ids = list({_oid(p.get('user_id')) for p in docs} - {None})
    users = {str(u._id): u for u in User.objects.filter(_id__in=ids)} if ids else {}
    counts = {c['user_id']: c for c in db.counts.find({'user_id': {'$in': [str(i) for i in ids]}})}
    rows = []
    for p in docs:
        u, state = users.get(str(p.get('user_id'))), state_of(p, day)
        terms = terms_of(p)
        benefits = []
        for b in benefits_of({**terms, 'category_type': p.get('category_type'), 'no_of_units': p.get('no_of_units')}):
            left = _int(counts.get(str(p.get('user_id')), {}).get(BENEFITS[b['category']][0])) if state == 'active' else None
            benefits.append({**b, 'remaining': left, 'used': b['units'] - left if left is not None and 0 <= left <= b['units'] else None})
        payment = p.get('payment_status') or ('free' if p.get('payment_mode') == 'Free' else 'unverified')
        rows.append({'_id': str(p['_id']), 'user_id': p.get('user_id'), 'user_available': u is not None,
                     'name': (u.full_name or 'Unnamed user') if u else 'Deleted User', 'email': (u.email or '') if u else '',
                     'mobile': (str(u.mobile_number or u.unverified_mobile or '') if u else ''), 'user_type': (u.user_type or '') if u else '',
                     'plan_id': p.get('plan_auto_id'), 'plan_name': p.get('plan_name') or terms.get('plan_name') or 'Plan',
                     'purchase_date': str(p.get('plan_purchase_date') or '')[:10], 'start_date': str(p.get('plan_start_date') or '')[:10], 'expiry_date': str(p.get('plan_expiry_date') or '')[:10],
                     'payment_status': payment, 'payment_mode': p.get('payment_mode') or '', 'environment': p.get('payment_environment') or '',
                     'amount_minor': p.get('amount_minor'), 'refunded_minor': p.get('refunded_minor', 0), 'state': state, 'benefits': benefits,
                     'transaction_id': p.get('transaction_id') or '', 'transaction_status': p.get('transaction_status') or '',
                     'agreed_price': terms.get('final_price') if p.get('snapshot') else None, 'validity': f"{terms.get('validity') or ''} {terms.get('validity_unit') or ''}".strip(),
                     'has_snapshot': bool(p.get('snapshot')), 'history': [{**h, 'at': _iso(h.get('at'))} for h in p.get('history') or []]})
    return rows


class SubscriptionListView(_Sub):
    def run(self, request, d, cfg):
        q = {}
        if d.get('plan_id'):
            q['plan_auto_id'] = str(d['plan_id'])
        rows = _purchase_rows(list(_db().purchase_plan_orders.find(q).sort('_id', -1)))
        s = _text(d.get('search'), 80).lower()
        if s:
            rows = [r for r in rows if s in ' '.join([r['name'], r['email'], r['mobile'], r['transaction_id'], r['plan_name']]).lower()]
        if d.get('state'):
            rows = [r for r in rows if r['state'] == d['state']]
        if d.get('payment_status'):
            rows = [r for r in rows if r['payment_status'] == d['payment_status']]
        if d.get('user_type'):
            rows = [r for r in rows if r['user_type'] == d['user_type']]
        if d.get('date_from'):
            rows = [r for r in rows if r['purchase_date'] >= str(d['date_from'])]
        if d.get('date_to'):
            rows = [r for r in rows if r['purchase_date'] <= str(d['date_to'])]
        size = _int(d.get('page_size'), 10)
        size = size if size in (10, 25, 50, 100, 1000) else 10
        pages = max(1, -(-len(rows) // size))
        page = min(max(1, _int(d.get('page'), 1)), pages)
        return _ok('OK', subscriptions=rows[(page - 1) * size: page * size], total=len(rows), page=page, pages=pages, page_size=size)


class SubscriptionAdjustView(_Sub):
    superuser_only = True

    def run(self, request, d, cfg):
        c = _db().purchase_plan_orders
        p = c.find_one({'_id': _oid(d.get('subscription_id'))}) if _oid(d.get('subscription_id')) else None
        if p is None:
            raise Refused('Subscription not found.', 404, 'not_found')
        reason, action, state = _text(d.get('reason'), 300), d.get('action'), state_of(p)
        if len(reason) < 3:
            raise Refused('A reason is required.', errors={'reason': 'At least 3 characters.'})
        if state == 'cancelled':
            raise Refused('A cancelled subscription cannot be changed.', 409)
        set_ = {}
        if action == 'extend':
            n = _int(d.get('days'), -1)
            if not 1 <= n <= 3650:
                raise Refused('Enter 1 to 3650 days.', errors={'days': '1 to 3650.'})
            if state != 'active':
                raise Refused('Only a running subscription can be extended.', 409)
            set_['plan_expiry_date'] = str(_day(p['plan_expiry_date']) + timedelta(days=n))
            note = f"Expiry {p.get('plan_expiry_date')} -> {set_['plan_expiry_date']} (+{n} days)"
        elif action == 'set_units':
            category, n = d.get('category') or p.get('category_type'), _int(d.get('units'), -1)
            if state != 'active' or category not in _covers(p) or category not in BENEFITS:
                raise Refused('Only a benefit of a running subscription can be adjusted.', 409)
            if not 0 <= n <= 100000:
                raise Refused('Enter 0 to 100000.', errors={'units': '0 to 100000.'})
            before = _int((_db().counts.find_one({'user_id': p['user_id']}) or {}).get(BENEFITS[category][0]))
            _set_counts(p['user_id'], {BENEFITS[category][0]: n})
            note = f'Remaining {BENEFITS[category][1]}: {before} -> {n}'
        elif action == 'cancel':
            if state not in ('active', 'scheduled'):
                raise Refused('Only a running or scheduled subscription can be cancelled.', 409)
            set_.update(plan_status='Cancelled', entitlement_revoked=True)
            note = 'Subscription cancelled (no refund is issued from here).'
        else:
            raise Refused('Unknown action.')
        update = {'$push': {'history': {'action': action, 'by': request.user.username, 'reason': reason, 'note': note, 'at': _now()}}}
        if set_:
            update['$set'] = set_
        c.update_one({'_id': p['_id']}, update)
        if action == 'cancel' and state == 'active':
            revoke(p)
            activate_next(p['user_id'], p.get('category_type'))
        _audit(request, 'subscription_' + action, p['_id'], list(set_), f'{note} Reason: {reason}')
        return _ok('Subscription updated.', subscription=_purchase_rows([c.find_one({'_id': p['_id']})])[0])


class SubscriptionSettingsView(_Sub):
    def run(self, request, d, cfg):
        return _ok('OK', settings=cfg, viewer=_viewer(request, cfg), gateway=_gateway(), email_configured=es.email_available())


class SubscriptionSettingsSaveView(_Sub):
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
            elif k in CHOICES:
                if v in CHOICES[k]:
                    out[k] = v
                else:
                    errors[k] = 'Invalid choice.'
            else:
                v = _text(v, 80)
                if v and not re.fullmatch(r'[A-Za-z0-9_-]+', v):
                    errors[k] = 'Letters, numbers, - and _ only.'
                out[k] = v
        if errors:
            raise Refused('Please correct the highlighted settings.', errors=errors)
        new = {**cfg, **out}
        _write_row(SETTINGS_KEY, 'subscriptions', new, None, request.user.username)
        _audit(request, 'subscription_settings', SETTINGS_KEY, [k for k in out if out[k] != cfg[k]])
        return _ok('Subscription settings saved.', settings=new)


ROUTES = (
    ('list', PlanListView), ('detail', PlanDetailView), ('create', PlanCreateView), ('update', PlanUpdateView), ('action', PlanActionView),
    ('subscriptions', SubscriptionListView), ('subscriptions/adjust', SubscriptionAdjustView), ('settings', SubscriptionSettingsView),
    ('settings/save', SubscriptionSettingsSaveView),
)
