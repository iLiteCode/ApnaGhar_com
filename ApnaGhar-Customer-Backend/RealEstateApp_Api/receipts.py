"""Payment finalisation, receipt numbering and storage, and the receipt e-mail outbox.

Everything hangs off the existing `subscription_payment_orders` row of a payment (no parallel payment collection):
  order.customer        who paid, as known when the order was created
  order.pay             what Razorpay reported (method, captured time)
  order.receipt         {status, number, data (purchase-time snapshot), file_id, filename, attempts, error, locked_until}
  order.email           {status, attempts, next_attempt_at, sent_at, error, history[]}
PDF files are private: stored inside MongoDB (GridFS bucket `payment_receipts`), never under the public /media folder.
`receipt_counters` (new, one row per series and year) hands out receipt numbers atomically."""
import html
import io
import logging
import os
import re
import threading
import time as time_mod
from datetime import datetime, timedelta, timezone as dt_tz
from decimal import ROUND_HALF_UP, Decimal

import gridfs
from django.core.files.storage import default_storage
from django.db import connection
from pymongo import ReturnDocument

from . import config_manager as cm
from . import email_service as es
from . import receipt_pdf
from . import subscriptions as subs
from .admin_common import read_settings
from .models import User

log = logging.getLogger('apnaghar.receipts')
SETTINGS_KEY = 'receipts:settings'
GSTIN_RE = re.compile(r'^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$')
DEFAULTS = {
    'company_legal_name': '', 'logo': '', 'address': '', 'support_email': '', 'support_phone': '', 'website_url': '', 'customer_site_url': '',
    'receipt_prefix': 'APG', 'fy_start_month': 4, 'footer_message': 'Keep this receipt for future reference.',
    'gst_enabled': False, 'gst_verified': False, 'gstin': '', 'gst_rate': '', 'sac_code': '', 'place_of_supply': '', 'supply_type': 'intra',
    'prices_include_tax': True,
    'email_subject': 'Payment Successful – ApnaGhar Subscription Receipt | {receipt_number}',
    'email_footer': 'Find. Buy. Rent. Live Better.', 'auto_email': True, 'test_recipients': '',
}
BACKOFF = (1, 5, 15, 60, 360)                  # multiples of the base delay (one minute): at most five automatic retries
MAX_ATTEMPTS = len(BACKOFF) + 1
STUCK_AFTER = timedelta(minutes=10)


def _db():
    db = subs._db()
    if not _indexed['done']:
        try:
            db.subscription_payment_orders.create_index('receipt.number', unique=True, name='uq_receipt_number', partialFilterExpression={'receipt.number': {'$type': 'string'}})
            db.subscription_payment_orders.create_index([('email.status', 1), ('email.next_attempt_at', 1)], name='ix_receipt_outbox')
            db.receipt_counters.create_index('key', unique=True, name='uq_receipt_counter')
            _indexed['done'] = True
        except Exception as e:     # noqa: BLE001
            log.warning('receipt index creation skipped: %s', type(e).__name__)
    return db


_indexed = {'done': False}


def now():
    return datetime.now(dt_tz.utc)


def _aware(v):
    return v.replace(tzinfo=dt_tz.utc) if isinstance(v, datetime) and v.tzinfo is None else v


def _ist(v):
    return _aware(v).astimezone(subs.IST)


def _day(v):
    d = subs._day(v)
    return d.strftime('%d %b %Y') if d else '—'


def _base_delay():
    try:
        return max(1, int(os.environ.get('RECEIPT_RETRY_BASE_SECONDS') or 60))
    except ValueError:
        return 60


# ------------------------------------------------------------------------------------------------------------------ settings
def get_settings():
    return read_settings(SETTINGS_KEY, DEFAULTS)


def company_of(cfg=None):
    """Receipt Settings first, then what Admin > General Settings holds. Blank stays blank: nothing is invented."""
    cfg = cfg or get_settings()
    from . import site_config
    try:
        general = site_config.values()
    except Exception:     # noqa: BLE001
        general = {}
    address = cfg['address'] or ', '.join(x for x in (general.get('office_address') or general.get('address'), general.get('city'), general.get('state'), general.get('pin_code')) if x)
    return {'name': cfg['company_legal_name'] or general.get('business_name') or general.get('display_name') or 'ApnaGhar', 'address': address,
            'email': cfg['support_email'] or general.get('emaild_id') or '', 'phone': cfg['support_phone'] or general.get('contact') or '',
            'website': cfg['website_url'] or general.get('website_url') or '', 'logo': cfg['logo'] or general.get('logo') or '', 'footer': cfg['footer_message']}


def site_url(cfg=None):
    cfg = cfg or get_settings()
    return (cfg['customer_site_url'] or os.environ.get('PUBLIC_SITE_URL') or 'http://localhost:4000').rstrip('/')


def logo_bytes(name):
    try:
        if name and default_storage.exists(name):
            with default_storage.open(name, 'rb') as f:
                return f.read()
    except Exception:     # noqa: BLE001
        return None
    return None


# ------------------------------------------------------------------------------------------------------------------ tax
def _paise(d):
    return int(d.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def tax_rate(cfg):
    rate = subs.dec(cfg['gst_rate']) if cfg['gst_rate'] not in ('', None) else None
    return rate if cfg['gst_enabled'] and rate is not None and 0 < rate <= 100 else None


def tax_for(amount_minor, cfg=None):
    """Tax terms of an order. `amount_minor` is the price after discounts; the result says what to charge and how it splits.
    Nothing is applied unless an administrator enabled GST and entered a rate."""
    cfg = cfg or get_settings()
    rate = tax_rate(cfg)
    if rate is None or amount_minor <= 0:
        return {'applied': False, 'charge_minor': amount_minor}
    inclusive = bool(cfg['prices_include_tax'])
    if inclusive:
        total = amount_minor
        taxable = _paise(Decimal(total) * 100 / (100 + rate))
    else:
        taxable = amount_minor
        total = taxable + _paise(Decimal(taxable) * rate / 100)
    tax = total - taxable
    if cfg['supply_type'] == 'inter':
        lines = [['IGST', str(rate), tax]]
    else:
        lines = [['CGST', str(rate / 2), tax // 2], ['SGST', str(rate / 2), tax - tax // 2]]
    valid = bool(cfg['gst_verified'] and GSTIN_RE.match(cfg['gstin']) and cfg['company_legal_name'] and company_of(cfg)['address'] and cfg['sac_code'] and cfg['place_of_supply'])
    return {'applied': True, 'inclusive': inclusive, 'rate': str(rate), 'taxable_minor': taxable, 'tax_minor': tax, 'lines': lines, 'charge_minor': total,
            'sac': cfg['sac_code'], 'place': cfg['place_of_supply'], 'gstin': cfg['gstin'], 'invoice_ready': valid}


def customer_of(user):
    if user is None:
        return {'id': '', 'name': '', 'email': '', 'mobile': '', 'address': ''}
    mobile = user.mobile_number or getattr(user, 'unverified_mobile', '') or ''
    return {'id': str(user._id), 'name': user.full_name or '', 'email': (user.email or '').strip().lower(), 'mobile': str(mobile),
            'address': str(user.city or '')}


# ------------------------------------------------------------------------------------------------------------------ payment finalisation
def _credentials(environment=None):
    all_ = cm.razorpay_candidates()
    return next((c for c in all_ if c['environment'] == environment and c['key_id']), None) or next((c for c in all_ if c['key_id']), None)


def fetch_payment(order, payment_id):
    """Razorpay's own record of the payment, or None when it cannot be asked right now."""
    import razorpay
    cred = _credentials(order.get('environment'))
    if cred is None:
        return None
    options = {}
    base = (os.environ.get('RAZORPAY_API_BASE') or '').rstrip('/')          # test hook only (mock server)
    if base:
        options['base_url'] = base[:-3] if base.endswith('/v1') else base
    try:
        return razorpay.Client(auth=(cred['key_id'], cred['key_secret']), **options).payment.fetch(payment_id)
    except Exception as e:     # noqa: BLE001
        log.warning('payment lookup failed: %s', type(e).__name__)
        return None


def finalize(order_id, entity):
    """The one place that turns a Razorpay payment into a subscription: used by checkout verification, the webhook and reconciliation.
    `entity` is Razorpay's payment object. -> (state, purchase) with state paid | pending | failed. Safe to repeat."""
    orders = _db().subscription_payment_orders
    order = orders.find_one({'order_id': order_id})
    if order is None:
        raise subs.Refused('Unknown payment order.', 404)
    pid, status = str(entity.get('id') or ''), str(entity.get('status') or '')
    if not pid or entity.get('order_id') != order_id:
        raise subs.Refused('This payment does not belong to this order.', 400, 'order_mismatch')
    if subs._int(entity.get('amount'), -1) != order['amount_minor'] or str(entity.get('currency')) != order['currency']:
        log.warning('payment amount/currency mismatch for a subscription order')
        raise subs.Refused('The paid amount does not match this order. Please contact support.', 400, 'amount_mismatch')
    if status in ('captured', 'refunded') or (status == 'authorized' and order['status'] == 'paid'):
        paid_at = entity.get('created_at')
        orders.update_one({'_id': order['_id']}, {'$set': {'pay': {
            'method': str(entity.get('method') or ''), 'status': 'captured', 'bank': str(entity.get('bank') or entity.get('wallet') or ''),
            'created_at': datetime.fromtimestamp(subs._int(paid_at), dt_tz.utc) if paid_at else now()}}})
        purchase = subs.confirm_payment(order_id, pid)
        return 'paid', purchase
    if status == 'failed':
        mark_attempt(order_id, 'failed', pid)
        return 'failed', None
    orders.update_one({'_id': order['_id'], 'status': {'$in': ['created', 'failed', 'cancelled']}}, {'$set': {'status': 'pending', 'pending_payment_id': pid, 'pending_at': now()}})
    return 'pending', None


def mark_pending(order_id, payment_id):
    _db().subscription_payment_orders.update_one({'order_id': order_id, 'status': {'$in': ['created', 'failed', 'cancelled']}},
                                                 {'$set': {'status': 'pending', 'pending_payment_id': payment_id, 'pending_at': now()}})


def mark_attempt(order_id, status, payment_id=''):
    """A failed or abandoned checkout. Never touches a paid order; a later captured payment still completes it."""
    allowed = ['created', 'pending'] if status == 'failed' else ['created']
    done = _db().subscription_payment_orders.update_one({'order_id': order_id, 'status': {'$in': allowed}},
                                                        {'$set': {'status': status, f'{status}_at': now(), **({'failed_payment_id': payment_id} if payment_id else {})}})
    if done.modified_count:
        from . import promotions
        try:
            promotions.release_order(order_id, reason='payment ' + status)
        except Exception:     # noqa: BLE001
            log.exception('coupon release failed')
    return bool(done.modified_count)


def reconcile_pending():
    """Payments that were not captured yet when the customer came back (or whose webhook never arrived)."""
    for order in list(_db().subscription_payment_orders.find({'status': 'pending', 'pending_at': {'$gte': now() - timedelta(days=3)}}).limit(20)):
        entity = fetch_payment(order, order.get('pending_payment_id'))
        if entity:
            try:
                state, _ = finalize(order['order_id'], entity)
                if state == 'paid':
                    process(order['order_id'])
            except subs.Refused as e:
                log.warning('reconciliation skipped: %s', e.code)


# ------------------------------------------------------------------------------------------------------------------ receipts
def queue(order_id):
    """Called once a paid order activated: asks for a receipt (only for real money, only once)."""
    _db().subscription_payment_orders.update_one(
        {'order_id': order_id, 'status': 'paid', 'amount_minor': {'$gt': 0}, 'receipt': None},
        {'$set': {'receipt': {'status': 'pending', 'attempts': 0, 'queued_at': now()}, 'email': {'status': 'waiting', 'attempts': 0, 'history': []}}})


def _next_number(cfg, mode, when):
    start = subs._int(cfg['fy_start_month'], 4) or 4
    year = when.year if when.month >= start else when.year - 1
    series = f"{cfg['receipt_prefix']}-{'' if mode == 'live' else 'TEST-'}RCPT-{year}"
    row = _db().receipt_counters.find_one_and_update({'key': series}, {'$inc': {'value': 1}}, upsert=True, return_document=ReturnDocument.AFTER)
    fy = f'{year}-{year + 1}' if start != 1 else str(year)
    return f"{series}-{row['value']:06d}", fy


def receipt_data(order, purchase, cfg, number, financial_year):
    """The frozen content of a receipt. Later changes to the plan, the customer or the settings do not alter it."""
    terms = order.get('snapshot') or {}
    user = User.objects.filter(_id=subs._oid(order['user_id'])).first() if subs._oid(order['user_id']) else None
    customer = order.get('customer') or customer_of(user)
    pay = order.get('pay') or {}
    when = _ist(pay.get('created_at') or order.get('paid_at') or now())
    tax = order.get('tax') or {'applied': False}
    mode = 'live' if order.get('environment') == 'live' else 'test'
    company = company_of(cfg)
    if tax.get('applied'):
        company['gstin'] = tax.get('gstin') or ''
    benefits = subs.benefits_of({**terms, 'category_type': purchase.get('category_type'), 'no_of_units': purchase.get('no_of_units')})
    price = subs.dec(terms.get('plan_price'))
    original = subs.minor(price) if price is not None else order.get('original_minor', order['amount_minor'])
    method = {'card': 'Card', 'upi': 'UPI', 'netbanking': 'Net banking', 'wallet': 'Wallet', 'emi': 'EMI'}.get(pay.get('method'), (pay.get('method') or '').title()) or 'Online (Razorpay)'
    if pay.get('bank'):
        method += f" ({pay['bank']})"
    discount = round(float((original - (tax.get('charge_minor', order['amount_minor']) - (0 if tax.get('inclusive', True) else tax.get('tax_minor', 0)))) * 100 / original), 2) if original else 0
    unit = {'Month': 'month(s)', 'Year': 'year(s)'}.get(terms.get('validity_unit'), 'day(s)')
    return {'number': number, 'financial_year': financial_year, 'date': when.strftime('%d %b %Y'), 'transaction_id': str(order['_id']), 'mode': mode,
            'tax_invoice': bool(mode == 'live' and tax.get('applied') and tax.get('invoice_ready')), 'company': company, 'customer': customer,
            'subscription': {'plan_name': purchase.get('plan_name') or terms.get('plan_name') or 'Subscription', 'description': str(terms.get('description') or '')[:300],
                             'start': _day(purchase.get('plan_start_date')), 'expiry': _day(purchase.get('plan_expiry_date')),
                             'validity': f"{terms.get('validity') or ''} {unit}", 'benefits': benefits, 'units': sum(b['units'] for b in benefits)},
            'payment': {'status': 'paid', 'paid_minor': order['amount_minor'], 'original_minor': original, 'discount_percent': (f'{discount:g}' if discount > 0 else ''),
                        'method': method, 'payment_id': order['payment_id'], 'order_id': order['order_id'], 'paid_at': when.strftime('%d %b %Y, %I:%M %p IST')},
            'tax': tax}


def _fs():
    return gridfs.GridFS(_db(), collection='payment_receipts')


def ensure_receipt(order_id, force=False):
    """Generate the receipt of a paid order if it does not exist yet (force: re-create the file from the stored snapshot).
    One caller at a time; the number is assigned once and kept across retries. -> the order row."""
    orders = _db().subscription_payment_orders
    queue(order_id)
    stale = now()
    states = ['pending', 'failed'] + (['generated'] if force else [])
    claimed = orders.find_one_and_update(
        {'order_id': order_id, 'receipt.status': {'$in': states}, '$or': [{'receipt.locked_until': None}, {'receipt.locked_until': {'$lt': stale}}]},
        {'$set': {'receipt.locked_until': stale + timedelta(minutes=2)}, '$inc': {'receipt.attempts': 1}}, return_document=ReturnDocument.AFTER)
    if claimed is None:
        return orders.find_one({'order_id': order_id})
    try:
        purchase = _db().purchase_plan_orders.find_one({'_id': claimed.get('purchase_id')})
        if purchase is None:
            raise RuntimeError('subscription not activated yet')
        cfg = get_settings()
        receipt = claimed['receipt']
        data = receipt.get('data')
        if not data:
            number, fy = receipt.get('number'), receipt.get('financial_year')
            if not number:
                number, fy = _next_number(cfg, 'live' if claimed.get('environment') == 'live' else 'test', _ist(claimed.get('paid_at') or now()))
                orders.update_one({'_id': claimed['_id']}, {'$set': {'receipt.number': number, 'receipt.financial_year': fy}})
            data = receipt_data(claimed, purchase, cfg, number, fy)
        pdf = receipt_pdf.render(data, logo_bytes(data['company'].get('logo')))
        filename = f"ApnaGhar-Receipt-{data['number']}.pdf"
        fs = _fs()
        file_id = fs.put(pdf, filename=filename, contentType='application/pdf', order_id=order_id)
        if receipt.get('file_id'):
            fs.delete(receipt['file_id'])
        update = {'receipt.status': 'generated', 'receipt.data': data, 'receipt.file_id': file_id, 'receipt.filename': filename, 'receipt.size': len(pdf),
                  'receipt.generated_at': now(), 'receipt.error': '', 'receipt.locked_until': None}
        orders.update_one({'_id': claimed['_id']}, {'$set': update})
        orders.update_one({'_id': claimed['_id'], 'email.status': 'waiting'},
                          {'$set': {'email.status': 'pending' if cfg['auto_email'] else 'disabled', 'email.next_attempt_at': now()}})
        _db().purchase_plan_orders.update_one({'_id': purchase['_id']}, {'$set': {'receipt_number': data['number']}})
    except Exception as e:     # noqa: BLE001 - the payment and the subscription stay valid; the worker tries again
        log.exception('receipt generation failed')
        orders.update_one({'_id': claimed['_id']}, {'$set': {'receipt.status': 'failed', 'receipt.error': type(e).__name__, 'receipt.locked_until': None}})
    return orders.find_one({'order_id': order_id})


def pdf_of(order):
    receipt = order.get('receipt') or {}
    if receipt.get('status') != 'generated' or not receipt.get('file_id'):
        return None
    try:
        return _fs().get(receipt['file_id']).read()
    except gridfs.errors.NoFile:
        return None


# ------------------------------------------------------------------------------------------------------------------ e-mail
def _inr(minor):
    return '₹' + receipt_pdf.indian(minor)


def email_content(data, cfg, order_id=''):
    s, p, c = data['subscription'], data['payment'], data['company']
    test = data['mode'] != 'live'
    base = site_url(cfg)
    download, plans = f'{base}/dashboard?section=myplans&receipt={data["transaction_id"]}', f'{base}/dashboard?section=myplans'
    subject = cfg['email_subject'].replace('{receipt_number}', data['number']).replace('{plan_name}', s['plan_name'])
    if '{receipt_number}' not in cfg['email_subject'] and data['number'] not in subject:
        subject += f" | {data['number']}"
    subject = re.sub(r'[\r\n]+', ' ', ('[TEST] ' if test else '') + subject)[:250]
    rows = [('Plan Name', s['plan_name']), ('Amount Paid', _inr(p['paid_minor'])), ('Receipt Number', data['number']), ('Payment Date', p['paid_at']),
            ('Payment ID', p['payment_id']), ('Subscription Validity', s['validity']), ('Valid From', s['start']), ('Valid Until', s['expiry'])]
    name = data['customer']['name'] or 'Customer'
    text = (f"Dear {name},\n\nThank you for choosing ApnaGhar!\n\nYour payment has been successfully received, and your subscription has been activated.\n\n"
            "Subscription Details:\n" + ''.join(f'{k}: {v}\n' for k, v in rows) +
            "\nYour payment receipt is attached to this email in PDF format.\n\nYou can also view your subscription details and download your receipt anytime from the "
            f"My Plans section of your ApnaGhar account (sign-in required):\nDownload receipt: {download}\nView My Plans: {plans}\n\n"
            + (f"Support: {c['email']} {c['phone']}\n\n" if c.get('email') or c.get('phone') else '') +
            f"Thank you for being a valued member of ApnaGhar.\n\nBest Regards,\nTeam ApnaGhar\n{cfg['email_footer']}\n"
            + ('\nTEST PAYMENT – NOT A VALID TAX INVOICE\n' if test else ''))
    e = lambda v: html.escape(str(v), quote=True)
    table = ''.join(f'<tr><td style="padding:9px 14px;color:#6b7280;font-size:13px;border-bottom:1px solid #f3e1e5">{e(k)}</td>'
                    f'<td style="padding:9px 14px;color:#17253a;font-size:13px;font-weight:700;text-align:right;border-bottom:1px solid #f3e1e5;word-break:break-all">{e(v)}</td></tr>' for k, v in rows)
    button = lambda url, label, solid: (f'<a href="{e(url)}" style="display:inline-block;margin:4px;padding:12px 22px;border-radius:8px;font-size:14px;font-weight:700;text-decoration:none;'
                                        f'border:2px solid #D61F45;{"background:#D61F45;color:#ffffff" if solid else "background:#ffffff;color:#D61F45"}">{label}</a>')
    support = ' &middot; '.join(e(x) for x in (c.get('email'), c.get('phone'), c.get('website')) if x)
    body = f"""<!doctype html><html><body style="margin:0;padding:0;background:#f6f7fb;font-family:Arial,Helvetica,sans-serif">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f6f7fb;padding:24px 10px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border-radius:14px;overflow:hidden;border:1px solid #eceef3">
<tr><td style="background:#D61F45;padding:20px 28px;color:#ffffff;font-size:22px;font-weight:800">&#127968; ApnaGhar<div style="font-size:12px;font-weight:400;opacity:.9">Find. Buy. Rent. Live Better.</div></td></tr>
{'<tr><td style="background:#fff4e5;color:#92400e;padding:10px 28px;font-size:12px;font-weight:700;text-align:center">TEST PAYMENT – NOT A VALID TAX INVOICE</td></tr>' if test else ''}
<tr><td style="padding:28px 28px 8px;text-align:center"><div style="display:inline-block;width:62px;height:62px;line-height:62px;border-radius:50%;background:#dcfce7;color:#15803d;font-size:32px">&#10003;</div>
<h1 style="margin:14px 0 4px;color:#17253a;font-size:22px">Payment Successful</h1></td></tr>
<tr><td style="padding:8px 28px;color:#374151;font-size:14px;line-height:1.6">Dear {e(name)},<br><br>Thank you for choosing ApnaGhar!<br>Your payment has been successfully received, and your subscription has been activated.</td></tr>
<tr><td style="padding:12px 28px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#fff7f9;border-radius:10px">{table}</table></td></tr>
<tr><td style="padding:6px 28px;color:#374151;font-size:14px;line-height:1.6">Your payment receipt is attached to this email in PDF format. You can also view your subscription details and download your receipt anytime from the <b>My Plans</b> section of your ApnaGhar account.</td></tr>
<tr><td style="padding:14px 24px;text-align:center">{button(download, 'Download Receipt', True)}{button(plans, 'View My Plans', False)}</td></tr>
<tr><td style="padding:8px 28px 22px;color:#374151;font-size:14px;line-height:1.6">Thank you for being a valued member of ApnaGhar.<br><br>Best Regards,<br><b>Team ApnaGhar</b></td></tr>
<tr><td style="background:#17253a;color:#cbd5e1;padding:16px 28px;font-size:12px;text-align:center;line-height:1.7">{e(cfg['email_footer'])}<br>{('Need help? ' + support) if support else ''}</td></tr>
</table></td></tr></table></body></html>"""
    return subject, body, text


def _recipient_problem(order, cfg, mail_cfg, to):
    if not es.valid_email(to):
        return 'no_address', 'The customer account has no usable e-mail address.'
    if order.get('environment') != 'live' and (mail_cfg or {}).get('environment') != 'development':
        allowed = {x.strip().lower() for x in re.split(r'[,;\s]+', cfg['test_recipients']) if x.strip()}
        if to not in allowed:
            return 'held', 'Test payment: this address is not in the authorised test recipients of Receipt Settings.'
    return None


def send_receipt(order_id, manual=False):
    """Deliver one receipt e-mail. The row is claimed first, so two workers never send the same message. -> e-mail status."""
    orders = _db().subscription_payment_orders
    allowed = ['pending', 'failed', 'sent', 'held', 'disabled', 'no_address', 'unconfirmed'] if manual else ['pending', 'failed']
    q = {'order_id': order_id, 'receipt.status': 'generated', 'email.status': {'$in': allowed}}
    if not manual:
        q['email.next_attempt_at'] = {'$lte': now()}
        q['email.attempts'] = {'$lt': MAX_ATTEMPTS}
    order = orders.find_one_and_update(q, {'$set': {'email.status': 'sending', 'email.claimed_at': now()}, '$inc': {'email.attempts': 1}}, return_document=ReturnDocument.AFTER)
    if order is None:
        row = orders.find_one({'order_id': order_id}) or {}
        return (row.get('email') or {}).get('status', 'waiting')
    cfg = get_settings()
    data = order['receipt']['data']
    user = User.objects.filter(_id=subs._oid(order['user_id'])).first() if subs._oid(order['user_id']) else None
    to = ((user.email if user else '') or data['customer'].get('email') or '').strip().lower()
    status, error = 'failed', ''
    try:
        try:
            mail_cfg = es.get_email_config()
        except cm.ConfigError:
            mail_cfg = None
        problem = _recipient_problem(order, cfg, mail_cfg, to)
        if problem:
            status, error = problem
        elif mail_cfg is None:
            error = 'E-mail service is disabled or not configured.'
        else:
            pdf = pdf_of(order)
            if pdf is None:
                orders.update_one({'_id': order['_id']}, {'$set': {'receipt.status': 'failed', 'receipt.error': 'file_missing'}})
                error = 'The receipt file is missing; it will be generated again.'
            else:
                subject, html_body, text_body = email_content(data, cfg, order_id)
                ok, error = es.send_prepared(mail_cfg, to, subject, html_body, text_body, [(order['receipt']['filename'], pdf, 'application', 'pdf')],
                                             'payment_receipt', order['user_id'])
                status = 'sent' if ok else 'failed'
    except Exception as e:     # noqa: BLE001
        log.exception('receipt e-mail failed')
        error = type(e).__name__
    attempts = order['email']['attempts']
    update = {'email.status': status, 'email.error': '' if status == 'sent' else str(error)[:200], 'email.recipient_masked': es.mask_email(to) if to else ''}
    if status == 'sent':
        update['email.sent_at'] = now()          # "sent" = accepted by the SMTP server, not proof of inbox delivery
    elif status == 'failed':
        update['email.next_attempt_at'] = now() + timedelta(seconds=_base_delay() * BACKOFF[min(attempts, len(BACKOFF)) - 1]) if attempts < MAX_ATTEMPTS else None
    orders.update_one({'_id': order['_id']}, {'$set': update, '$push': {'email.history': {
        '$each': [{'at': now(), 'status': status, 'manual': manual, 'error': '' if status == 'sent' else str(error)[:200]}], '$slice': -20}}})
    return status


def process(order_id):
    """Receipt, then the first e-mail attempt."""
    order = ensure_receipt(order_id)
    if order and (order.get('receipt') or {}).get('status') == 'generated':
        send_receipt(order_id)


def process_async(order_id):
    def run():
        try:
            process(order_id)
        except Exception:     # noqa: BLE001
            log.exception('receipt processing failed')
        finally:
            connection.close()
    threading.Thread(target=run, daemon=True).start()


def run_outbox():
    """Everything the immediate attempt did not finish: missing receipts, due e-mail retries, pending payments."""
    orders = _db().subscription_payment_orders
    for o in list(orders.find({'status': 'paid', 'amount_minor': {'$gt': 0}, 'receipt.status': {'$in': ['pending', 'failed']}, 'receipt.attempts': {'$lt': 10}}).limit(20)):
        ensure_receipt(o['order_id'])
    # a process that died mid-send: the provider may or may not have accepted it, so a person decides (no blind second copy)
    orders.update_many({'email.status': 'sending', 'email.claimed_at': {'$lt': now() - STUCK_AFTER}},
                       {'$set': {'email.status': 'unconfirmed', 'email.error': 'Delivery was interrupted. Resend manually if the customer did not receive it.'}})
    for o in list(orders.find({'receipt.status': 'generated', 'email.status': {'$in': ['pending', 'failed']}, 'email.next_attempt_at': {'$lte': now()},
                               'email.attempts': {'$lt': MAX_ATTEMPTS}}).limit(20)):
        send_receipt(o['order_id'])
    reconcile_pending()


def start_outbox_worker(interval=None, first=20):
    interval = interval or max(2, min(30, _base_delay()))

    def loop():
        time_mod.sleep(min(first, interval))
        while True:
            try:
                run_outbox()
            except Exception as e:     # noqa: BLE001
                log.warning('receipt outbox failed: %s', type(e).__name__)
            finally:
                connection.close()
            time_mod.sleep(interval)
    threading.Thread(target=loop, daemon=True, name='receipt-outbox').start()


def sample_data(cfg=None):
    """Clearly marked sample for the settings screen: no customer, payment or number series is touched."""
    cfg = cfg or get_settings()
    tax = tax_for(100000, cfg)
    company = company_of(cfg)
    if tax.get('applied'):
        company['gstin'] = tax.get('gstin') or ''
    total = tax['charge_minor']
    today = _ist(now())
    return {'number': 'SAMPLE-0000', 'financial_year': 'SAMPLE', 'date': today.strftime('%d %b %Y'), 'transaction_id': 'SAMPLE', 'mode': 'test', 'sample': True,
            'tax_invoice': False, 'company': company,
            'customer': {'id': 'SAMPLE', 'name': 'Sample Customer', 'email': 'sample@example.invalid', 'mobile': '0000000000', 'address': 'Sample address'},
            'subscription': {'plan_name': 'Sample Plan', 'description': 'Illustration of a receipt layout.', 'start': today.strftime('%d %b %Y'),
                             'expiry': (today + timedelta(days=30)).strftime('%d %b %Y'), 'validity': '30 day(s)', 'units': 10,
                             'benefits': [{'label': 'Property postings', 'units': 10}]},
            'payment': {'status': 'paid', 'paid_minor': total, 'original_minor': 100000, 'discount_percent': '', 'method': 'Sample', 'payment_id': 'SAMPLE', 'order_id': 'SAMPLE',
                        'paid_at': today.strftime('%d %b %Y, %I:%M %p IST')},
            'tax': tax}
