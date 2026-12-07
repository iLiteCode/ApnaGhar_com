"""HTTP endpoints for payments and receipts.
Customer routes require the signed session token (customer_session); each customer sees only their own rows.
Admin routes live under admin_plans/ and follow the subscription module's roles: staff may view, managing staff may act, settings are Super Admin."""
import logging
import re
from datetime import datetime, timedelta

from django.http import HttpResponse
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import customer_session, email_service as es, receipt_pdf, receipts, redis_cache
from . import config_manager as cm
from . import subscriptions as subs
from .config_manager import _ok, _write_row
from .models import User

log = logging.getLogger('apnaghar.payments')
PAYMENT_STATES = ('paid', 'pending', 'failed', 'cancelled', 'created', 'refunded', 'partially_refunded', 'free', 'unverified')


def _pdf_response(pdf, filename, inline=False):
    r = HttpResponse(pdf, content_type='application/pdf')
    r['Content-Disposition'] = f'{"inline" if inline else "attachment"}; filename="{filename}"'
    r['Cache-Control'] = 'private, no-store'
    r['Access-Control-Expose-Headers'] = 'Content-Disposition'
    return r


def _email_view(order):
    e = order.get('email') or {}
    return {'status': e.get('status') or 'none', 'attempts': e.get('attempts', 0), 'sent_at': subs._iso(e.get('sent_at')),
            'next_attempt_at': subs._iso(e.get('next_attempt_at')) if e.get('status') == 'failed' else None}


def _receipt_view(order):
    r = order.get('receipt') or {}
    return {'status': r.get('status') or 'none', 'number': r.get('number') or '', 'filename': r.get('filename') or ''}


def customer_row(order, purchase, counts):
    """One payment as its own customer may see it."""
    terms = subs.terms_of(purchase) if purchase else (order.get('snapshot') or {})
    snapshot = order.get('snapshot') or terms
    state = subs.state_of(purchase) if purchase else None
    benefits = []
    for b in (subs.benefits_of({**terms, 'category_type': purchase.get('category_type'), 'no_of_units': purchase.get('no_of_units')}) if purchase else []):
        left = subs._int(counts.get(subs.BENEFITS[b['category']][0])) if state == 'active' else None
        left = None if left is None else max(0, min(left, b['units']))
        benefits.append({**b, 'remaining': left, 'used': None if left is None else b['units'] - left})
    status = order.get('status')
    if status == 'paid' and not order.get('amount_minor'):
        status = 'free'
    if purchase and purchase.get('payment_status') in ('refunded', 'partially_refunded'):
        status = purchase['payment_status']
    return {'transaction_id': str(order['_id']), 'purchase_id': str(purchase['_id']) if purchase else '', 'plan_id': order.get('plan_id'),
            'plan_name': (purchase or {}).get('plan_name') or snapshot.get('plan_name') or 'Subscription', 'plan_image': subs._media(snapshot.get('plan_image')),
            'description': snapshot.get('description') or '', 'subscription_state': state, 'payment_status': status, 'mode': order.get('environment'),
            'amount_minor': order.get('amount_minor'), 'currency': order.get('currency'), 'payment_id': order.get('payment_id') or '', 'order_id': order.get('order_id'),
            'method': (order.get('pay') or {}).get('method') or '', 'paid_at': subs._iso(order.get('paid_at')), 'created_at': subs._iso(order.get('created_at')),
            'purchase_date': (purchase or {}).get('plan_purchase_date'), 'start_date': (purchase or {}).get('plan_start_date'), 'expiry_date': (purchase or {}).get('plan_expiry_date'),
            'validity': f"{terms.get('validity') or ''} {terms.get('validity_unit') or ''}".strip(), 'benefits': benefits,
            'total_units': sum(b['units'] for b in benefits), 'receipt': _receipt_view(order), 'email': _email_view(order)}


# ------------------------------------------------------------------------------------------------------------------ customer
PENDING_MESSAGE = 'Your payment is being confirmed by the bank. Your plan will be activated automatically once it is captured.'


def _row_for(order_id, user):
    db = receipts._db()
    order = db.subscription_payment_orders.find_one({'order_id': order_id})
    purchase = db.purchase_plan_orders.find_one({'_id': order.get('purchase_id')}) if order.get('purchase_id') else None
    return customer_row(order, purchase, db.counts.find_one({'user_id': str(user._id)}) or {})


def verify_checkout(user, order_id, payment_id):
    """After a valid checkout signature -> (response body, HTTP status)."""
    db = receipts._db()
    order = db.subscription_payment_orders.find_one({'order_id': order_id, 'user_id': str(user._id)})
    if order is None:
        raise subs.Refused('Payment order not found for your account.', 404, 'not_found')
    legacy = {'transaction_id': payment_id, 'payment_mode': 'Razorpay'}
    if not (order['status'] == 'paid' and order.get('payment_id') == payment_id and order.get('purchase_id')):
        entity = receipts.fetch_payment(order, payment_id)
        if entity is None:
            receipts.mark_pending(order_id, payment_id)
            state = 'pending'
        else:
            state, _ = receipts.finalize(order_id, entity)
        if state == 'pending':
            return {'status': 0, 'state': 'pending', 'msg': PENDING_MESSAGE, 'payment': _row_for(order_id, user), **legacy}, 202
        if state == 'failed':
            return {'status': 0, 'state': 'failed', 'msg': 'The payment failed. No subscription was activated.', **legacy}, 402
    fresh = receipts.ensure_receipt(order_id)                      # quick; the e-mail goes out in the background
    if ((fresh or {}).get('email') or {}).get('status') == 'pending':
        receipts.process_async(order_id)
    return {'status': 1, 'state': 'paid', 'msg': 'Payment verified successfully', 'transaction_status': 'Success', 'payment': _row_for(order_id, user), **legacy}, 200


class _Customer(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            user = customer_session.current_customer(request)
            if user is None:
                raise subs.Refused(customer_session.LOGIN_REQUIRED, 401, 'login_required')
            return self.run(request, request.data, user)
        except subs.Refused as e:
            return Response({'status': 0, 'msg': e.message, 'message': e.message, 'code': e.code}, status=e.status)
        except Exception:     # noqa: BLE001
            log.exception('customer payment request failed')
            return Response({'status': 0, 'msg': 'The request could not be completed. Please try again.', 'code': 'server_error'}, status=500)

    def own_order(self, d, user):
        """The caller's own order by transaction, purchase or Razorpay order id. Someone else's looks exactly like a missing one."""
        q = {'user_id': str(user._id)}
        if d.get('transaction_id'):
            q['_id'] = subs._oid(d['transaction_id'])
        elif d.get('purchase_id'):
            q['purchase_id'] = subs._oid(d['purchase_id'])
        elif d.get('order_id'):
            q['order_id'] = str(d['order_id'])[:80]
        else:
            raise subs.Refused('Payment not found.', 404, 'not_found')
        order = receipts._db().subscription_payment_orders.find_one(q) if None not in q.values() else None
        if order is None:
            raise subs.Refused('Payment not found.', 404, 'not_found')
        return order


class MyPaymentsView(_Customer):
    def run(self, request, d, user):
        db, uid = receipts._db(), str(user._id)
        counts = db.counts.find_one({'user_id': uid}) or {}
        orders = list(db.subscription_payment_orders.find({'user_id': uid, 'status': {'$in': ['paid', 'pending']}}).sort('_id', -1).limit(200))
        purchases = {p['_id']: p for p in db.purchase_plan_orders.find({'user_id': uid})}
        rows = [customer_row(o, purchases.get(o.get('purchase_id')), counts) for o in orders]
        linked = {o.get('purchase_id') for o in orders}
        for pid, p in purchases.items():                 # bought before payment orders were recorded: shown, but without a receipt
            if pid not in linked:
                rows.append(customer_row({'_id': pid, 'plan_id': p.get('plan_auto_id'), 'status': 'free' if p.get('payment_mode') == 'Free' else 'unverified',
                                          'amount_minor': p.get('amount_minor'), 'currency': p.get('currency') or 'INR', 'payment_id': p.get('transaction_id'),
                                          'environment': p.get('payment_environment') or ''}, p, counts))
        rows.sort(key=lambda r: (r['purchase_date'] or '', r['created_at'] or ''), reverse=True)
        return Response({'status': 1, 'payments': rows})


class PaymentStatusView(_Customer):
    def run(self, request, d, user):
        order = self.own_order(d, user)
        db = receipts._db()
        if order['status'] == 'pending' and redis_cache.claim(f"ag:payment:check:{order['_id']}", 5):
            entity = receipts.fetch_payment(order, order.get('pending_payment_id'))
            if entity:
                state, _ = receipts.finalize(order['order_id'], entity)
                if state == 'paid':
                    receipts.process_async(order['order_id'])
                order = db.subscription_payment_orders.find_one({'_id': order['_id']})
        purchase = db.purchase_plan_orders.find_one({'_id': order.get('purchase_id')}) if order.get('purchase_id') else None
        return Response({'status': 1, 'payment': customer_row(order, purchase, db.counts.find_one({'user_id': str(user._id)}) or {})})


class PaymentClosedView(_Customer):
    """The checkout window was closed or reported a failed attempt. Only ever downgrades an unpaid order."""

    def run(self, request, d, user):
        order = self.own_order(d, user)
        receipts.mark_attempt(order['order_id'], 'failed' if d.get('outcome') == 'failed' else 'cancelled')
        return Response({'status': 1})


class ReceiptDownloadView(_Customer):
    def run(self, request, d, user):
        order = self.own_order(d, user)
        if order.get('status') != 'paid' or not order.get('amount_minor'):
            raise subs.Refused('There is no receipt for this payment.', 404, 'no_receipt')
        pdf = receipts.pdf_of(order)
        if pdf is None:
            order = receipts.ensure_receipt(order['order_id'], force=(order.get('receipt') or {}).get('status') == 'generated')
            pdf = receipts.pdf_of(order)
        if pdf is None:
            raise subs.Refused('Your receipt is still being prepared. Please try again in a minute.', 409, 'receipt_pending')
        return _pdf_response(pdf, order['receipt']['filename'])


class ReceiptResendView(_Customer):
    def run(self, request, d, user):
        order = self.own_order(d, user)
        if (order.get('receipt') or {}).get('status') != 'generated':
            raise subs.Refused('The receipt is not ready yet.', 409, 'receipt_pending')
        if not redis_cache.claim(f"ag:receipt:resend:{order['_id']}", 120):
            raise subs.Refused('A receipt e-mail was just requested. Please wait two minutes.', 429, 'rate_limited')
        since = receipts.now() - timedelta(days=1)
        manual = [h for h in (order.get('email') or {}).get('history', []) if h.get('manual') and receipts._aware(h['at']) > since]
        if len(manual) >= 5:
            raise subs.Refused('The daily resend limit for this receipt has been reached.', 429, 'rate_limited')
        status = receipts.send_receipt(order['order_id'], manual=True)
        if status == 'sent':
            return Response({'status': 1, 'msg': 'Your receipt e-mail has been sent.', 'email_status': status})
        message = {'no_address': 'Add an e-mail address to your account to receive receipts. You can download the PDF here.'}.get(
            status, 'The e-mail could not be sent right now. You can download the PDF here.')
        return Response({'status': 0, 'msg': message, 'email_status': status}, status=409)


CUSTOMER_ROUTES = (('my_payments', MyPaymentsView), ('payment_status', PaymentStatusView), ('payment_closed', PaymentClosedView),
                   ('receipt/download', ReceiptDownloadView), ('receipt/resend', ReceiptResendView))


# ------------------------------------------------------------------------------------------------------------------ admin
def _admin_rows():
    db, day = receipts._db(), subs.today()
    orders = list(db.subscription_payment_orders.find({}).sort('_id', -1))
    purchases = {p['_id']: p for p in db.purchase_plan_orders.find({})}
    ids = list({subs._oid(o.get('user_id')) for o in orders} | {subs._oid(p.get('user_id')) for p in purchases.values()})
    users = {str(u._id): u for u in User.objects.filter(_id__in=[i for i in ids if i])}
    rows, linked = [], set()
    for o in orders:
        p = purchases.get(o.get('purchase_id'))
        linked.add(o.get('purchase_id'))
        snap, cust = o.get('snapshot') or {}, o.get('customer') or {}
        u = users.get(str(o.get('user_id')))
        status = o.get('status')
        if status == 'paid' and not o.get('amount_minor'):
            status = 'free'
        if p and p.get('payment_status') in ('refunded', 'partially_refunded'):
            status = p['payment_status']
        price = subs.dec(snap.get('plan_price'))
        original = subs.minor(price) if price is not None else o.get('original_minor', o.get('amount_minor'))
        rows.append({'transaction_id': str(o['_id']), 'legacy': False, 'user_id': o.get('user_id'),
                     'name': (u.full_name if u else cust.get('name')) or 'Deleted user', 'email': (u.email if u else cust.get('email')) or '',
                     'plan_id': o.get('plan_id'), 'plan_name': snap.get('plan_name') or (p or {}).get('plan_name') or 'Plan',
                     'original_minor': original, 'discount_minor': max(0, (original or 0) - (o.get('amount_minor') or 0)), 'amount_minor': o.get('amount_minor'),
                     'refunded_minor': o.get('refunded_minor', 0), 'method': (o.get('pay') or {}).get('method') or '', 'payment_id': o.get('payment_id') or o.get('pending_payment_id') or '',
                     'order_id': o.get('order_id'), 'payment_status': status, 'subscription_status': subs.state_of(p, day) if p else 'none',
                     'receipt': _receipt_view(o), 'email_delivery': _email_view(o), 'mode': o.get('environment') or '',
                     'date': subs._iso(o.get('paid_at') or o.get('created_at'))})
    for pid, p in purchases.items():          # purchases recorded before payment orders existed: shown as they are, never counted as verified money
        if pid in linked:
            continue
        u = users.get(str(p.get('user_id')))
        rows.append({'transaction_id': str(pid), 'legacy': True, 'user_id': p.get('user_id'), 'name': (u.full_name if u else p.get('user_name')) or 'Deleted user',
                     'email': (u.email if u else '') or '', 'plan_id': p.get('plan_auto_id'), 'plan_name': p.get('plan_name') or 'Plan', 'original_minor': None, 'discount_minor': None,
                     'amount_minor': p.get('amount_minor'), 'refunded_minor': 0, 'method': p.get('payment_mode') or '', 'payment_id': p.get('transaction_id') or '', 'order_id': '',
                     'payment_status': 'free' if p.get('payment_mode') == 'Free' else 'unverified', 'subscription_status': subs.state_of(p, day),
                     'receipt': {'status': 'none', 'number': '', 'filename': ''}, 'email_delivery': {'status': 'none', 'attempts': 0, 'sent_at': None, 'next_attempt_at': None},
                     'mode': '', 'date': subs._iso(p['_id'].generation_time)})
    rows.sort(key=lambda r: r['date'] or '', reverse=True)
    return rows


def _filter(rows, d):
    q = subs._text(d.get('search'), 100).lower()
    out = []
    for r in rows:
        if q and not any(q in str(x).lower() for x in (r['name'], r['email'], r['payment_id'], r['order_id'], r['receipt']['number'], r['transaction_id'])):
            continue
        if d.get('plan_id') and r['plan_id'] != d['plan_id']:
            continue
        if d.get('payment_status') and r['payment_status'] != d['payment_status']:
            continue
        if d.get('subscription_status') and r['subscription_status'] != d['subscription_status']:
            continue
        if d.get('receipt_status') and r['receipt']['status'] != d['receipt_status']:
            continue
        if d.get('email_status') and r['email_delivery']['status'] != d['email_status']:
            continue
        day = receipts._ist(datetime.fromisoformat(r['date'])).strftime('%Y-%m-%d') if r['date'] else ''
        if (d.get('date_from') and day < str(d['date_from'])) or (d.get('date_to') and day > str(d['date_to'])):
            continue
        out.append(r)
    return out


def _stats(rows):
    paid = [r for r in rows if r['payment_status'] in ('paid', 'refunded', 'partially_refunded')]
    net = lambda mode: sum((r['amount_minor'] or 0) - (r['refunded_minor'] or 0) for r in paid if r['mode'] == mode)
    return {'total': len(rows), 'successful': len(paid), 'failed': sum(r['payment_status'] in ('failed', 'cancelled') for r in rows),
            'pending': sum(r['payment_status'] in ('pending', 'created') for r in rows), 'active': sum(r['subscription_status'] == 'active' for r in rows),
            'revenue_minor': net('live'), 'test_revenue_minor': net('test'), 'receipts': sum(r['receipt']['status'] == 'generated' for r in rows),
            'email_failures': sum(r['email_delivery']['status'] in ('failed', 'unconfirmed') for r in rows)}


class PaymentListView(subs._Sub):
    def run(self, request, d, cfg):
        everything = _admin_rows()
        mode = d.get('mode') if d.get('mode') in ('test', 'live') else ''
        scoped = [r for r in everything if not mode or r['mode'] == mode]
        rows = _filter(scoped, d)
        if subs._truthy(d.get('export')):
            if not subs.can_manage(request.user, cfg):
                raise subs.Refused('Your admin account may not export payment data.', 403, 'forbidden')
            subs._audit(request, 'payment_export', 'payments', detail=f'{len(rows)} rows')
            return _ok('OK', payments=rows, total=len(rows))
        size = subs._int(d.get('page_size'), 10)
        size = size if size in (10, 25, 50, 100) else 10
        pages = max(1, -(-len(rows) // size))
        page = min(max(1, subs._int(d.get('page'), 1)), pages)
        plans = sorted({(r['plan_id'], r['plan_name']) for r in everything if r['plan_id']}, key=lambda x: x[1])
        return _ok('OK', payments=rows[(page - 1) * size: page * size], total=len(rows), page=page, pages=pages, page_size=size, stats=_stats(scoped),
                   plans=[{'id': a, 'name': b} for a, b in plans], viewer=subs._viewer(request, cfg), gateway=subs._gateway(), email_configured=es.email_available())


def _admin_order(d):
    oid = subs._oid(d.get('transaction_id'))
    order = receipts._db().subscription_payment_orders.find_one({'_id': oid}) if oid else None
    if order is None:
        raise subs.Refused('Payment record not found.', 404, 'not_found')
    return order


class PaymentDetailView(subs._Sub):
    def run(self, request, d, cfg):
        row = next((r for r in _admin_rows() if r['transaction_id'] == str(d.get('transaction_id'))), None)
        if row is None:
            raise subs.Refused('Payment record not found.', 404, 'not_found')
        db = receipts._db()
        order = None if row['legacy'] else _admin_order(d)
        purchase = db.purchase_plan_orders.find_one({'_id': (order or {}).get('purchase_id') or subs._oid(row['transaction_id'])})
        u = User.objects.filter(_id=subs._oid(row['user_id'])).first() if subs._oid(row['user_id']) else None
        customer = receipts.customer_of(u) if u else (order or {}).get('customer')
        subscription = None
        if purchase:
            counts = db.counts.find_one({'user_id': purchase['user_id']}) or {}
            subscription = {**customer_row(order or {'_id': purchase['_id']}, purchase, counts), 'purchase_id': str(purchase['_id'])}
        verification = None
        if order:
            pay, e, r = order.get('pay') or {}, order.get('email') or {}, order.get('receipt') or {}
            webhooks = list(db.razorpay_webhook_events.find({}, {'_id': 0}).sort('_id', -1).limit(1))
            verification = {'order_id': order['order_id'], 'environment': order.get('environment'), 'expected_minor': order.get('amount_minor'), 'currency': order.get('currency'),
                            'order_status': order.get('status'), 'gateway_status': pay.get('status') or '', 'gateway_method': pay.get('method') or '',
                            'created_at': subs._iso(order.get('created_at')), 'paid_at': subs._iso(order.get('paid_at')), 'activated': bool(order.get('purchase_id')),
                            'webhook_seen': bool(webhooks), 'receipt_attempts': r.get('attempts', 0), 'receipt_error': r.get('error') or '',
                            'email_error': e.get('error') or '', 'email_recipient': e.get('recipient_masked') or '',
                            'email_history': [{**h, 'at': subs._iso(h.get('at'))} for h in e.get('history', [])][::-1]}
        return _ok('OK', payment=row, customer=customer, subscription=subscription, verification=verification, viewer=subs._viewer(request, cfg))


class PaymentReceiptView(subs._Sub):
    def run(self, request, d, cfg):
        order = _admin_order(d)
        pdf = receipts.pdf_of(order)
        if pdf is None:
            raise subs.Refused('No receipt file exists for this payment.', 404, 'no_receipt')
        subs._audit(request, 'receipt_download', order['_id'], detail=order['receipt'].get('number', ''))
        return _pdf_response(pdf, order['receipt']['filename'], subs._truthy(d.get('preview')))


class PaymentActionView(subs._Sub):
    manage = True

    def run(self, request, d, cfg):
        order, action = _admin_order(d), d.get('action')
        if order.get('status') != 'paid' or not order.get('amount_minor'):
            raise subs.Refused('Receipts exist only for successful payments.', 409, 'not_paid')
        if action == 'resend':
            if (order.get('receipt') or {}).get('status') != 'generated':
                raise subs.Refused('Generate the receipt first.', 409, 'receipt_pending')
            if not redis_cache.claim(f"ag:receipt:admin-resend:{order['_id']}", 30):
                raise subs.Refused('This receipt was just sent. Please wait a moment.', 429, 'rate_limited')
            status = receipts.send_receipt(order['order_id'], manual=True)
            subs._audit(request, 'receipt_resend', order['_id'], detail=status)
            row = receipts._db().subscription_payment_orders.find_one({'_id': order['_id']})
            if status != 'sent':
                raise subs.Refused(f"The e-mail was not sent: {(row.get('email') or {}).get('error') or status}", 409, 'email_not_sent')
            return _ok('Receipt e-mail accepted by the mail server.')
        if action == 'regenerate':
            fresh = receipts.ensure_receipt(order['order_id'], force=True)
            state = (fresh.get('receipt') or {}).get('status')
            subs._audit(request, 'receipt_regenerate', order['_id'], detail=state)
            if state != 'generated':
                raise subs.Refused('The receipt could not be generated. See the server log.', 409, 'receipt_failed')
            return _ok('Receipt generated.')
        raise subs.Refused('Unknown action.')


def _save_logo(request, cfg):
    return subs.save_image(request, {**subs.get_settings(), 'max_image_mb': 2}, 'logo', 'receipt_logo', 'receipt')


class ReceiptSettingsView(subs._Sub):
    def run(self, request, d, cfg):
        s = receipts.get_settings()
        company = receipts.company_of(s)
        return _ok('OK', settings=s, effective={**company, 'logo': subs._media(company.get('logo'))}, site_url=receipts.site_url(s), viewer=subs._viewer(request, cfg),
                   email_configured=es.email_available(), gateway=subs._gateway(), tax_invoice_ready=bool(receipts.tax_for(100000, s).get('invoice_ready')))


def _clean_settings(d, current):
    out, errors = dict(current), {}
    limits = {'company_legal_name': 120, 'address': 300, 'support_email': 254, 'support_phone': 20, 'website_url': 200, 'customer_site_url': 200, 'receipt_prefix': 10,
              'footer_message': 200, 'gstin': 15, 'gst_rate': 6, 'sac_code': 8, 'place_of_supply': 60, 'email_subject': 180, 'email_footer': 200, 'test_recipients': 600}
    for k, n in limits.items():
        if k in d:
            out[k] = re.sub(r'<[^>]*>', '', str(d[k] or '')).strip()[:n]
    for k in ('gst_enabled', 'gst_verified', 'prices_include_tax', 'auto_email'):
        if k in d:
            out[k] = subs._truthy(d[k])
    if 'supply_type' in d:
        out['supply_type'] = 'inter' if d['supply_type'] == 'inter' else 'intra'
    if 'fy_start_month' in d:
        out['fy_start_month'] = subs._int(d['fy_start_month'], 0)
        if not 1 <= out['fy_start_month'] <= 12:
            errors['fy_start_month'] = 'Choose a month.'
    out['gstin'] = out['gstin'].upper()
    out['receipt_prefix'] = out['receipt_prefix'].upper()
    if not re.fullmatch(r'[A-Z0-9]{2,10}', out['receipt_prefix']):
        errors['receipt_prefix'] = '2 to 10 letters or digits.'
    if out['support_email'] and not es.valid_email(out['support_email']):
        errors['support_email'] = 'Enter a valid e-mail address.'
    for k in ('website_url', 'customer_site_url'):
        if out[k] and not re.match(r'^https?://[^\s<>"]+$', out[k]):
            errors[k] = 'Start with http:// or https://.'
    bad = [x for x in re.split(r'[,;\s]+', out['test_recipients']) if x and not es.valid_email(x)]
    if bad:
        errors['test_recipients'] = 'Separate valid e-mail addresses with commas.'
    if out['gstin'] and not receipts.GSTIN_RE.match(out['gstin']):
        errors['gstin'] = 'This is not a valid GSTIN.'
    rate = subs.dec(out['gst_rate']) if out['gst_rate'] else None
    if out['gst_rate'] and (rate is None or not 0 < rate <= 100):
        errors['gst_rate'] = 'Enter a rate between 0 and 100.'
    if out['sac_code'] and not out['sac_code'].isdigit():
        errors['sac_code'] = 'Digits only.'
    if out['gst_enabled'] and not out['gst_rate']:
        errors['gst_rate'] = 'A rate is required while GST is enabled.'
    if out['gst_verified']:
        for k, label in (('company_legal_name', 'legal name'), ('gstin', 'GSTIN'), ('sac_code', 'SAC code'), ('place_of_supply', 'place of supply'), ('gst_rate', 'rate')):
            if not out[k]:
                errors.setdefault(k, f'The {label} is required to confirm tax details.')
    if errors:
        raise subs.Refused('Please correct the highlighted settings.', errors=errors)
    return out


class ReceiptSettingsSaveView(subs._Sub):
    superuser_only = True

    def run(self, request, d, cfg):
        current = receipts.get_settings()
        new = _clean_settings(d, current)
        logo = _save_logo(request, cfg)
        if logo:
            new['logo'] = logo
        elif subs._truthy(d.get('remove_logo')):
            new['logo'] = ''
        _write_row(receipts.SETTINGS_KEY, 'receipts', new, None, request.user.username)
        subs._audit(request, 'receipt_settings', receipts.SETTINGS_KEY, [k for k in new if new[k] != current.get(k)])
        return _ok('Receipt settings saved.', settings=new)


class ReceiptSampleView(subs._Sub):
    def run(self, request, d, cfg):
        s = receipts.get_settings()
        data = receipts.sample_data(s)
        pdf = receipt_pdf.render(data, receipts.logo_bytes(data['company'].get('logo')))
        return _pdf_response(pdf, 'ApnaGhar-SAMPLE-Receipt.pdf', subs._truthy(d.get('preview')))


class ReceiptTestEmailView(subs._Sub):
    superuser_only = True

    def run(self, request, d, cfg):
        to = subs._text(d.get('to'), 254).lower()
        if not es.valid_email(to):
            raise subs.Refused('Enter the address to send the test to.', errors={'to': 'Valid e-mail required.'})
        if not redis_cache.claim(f'ag:receipt:test-email:{request.user.pk}', 30):
            raise subs.Refused('Please wait before sending another test.', 429, 'rate_limited')
        try:
            mail = es.get_email_config()
        except cm.ConfigError:
            mail = None
        if mail is None:
            raise subs.Refused('E-mail is not configured. Set it up under Email OTP / SMTP Settings.', 409, 'email_not_configured')
        s = receipts.get_settings()
        data = receipts.sample_data(s)
        subject, html_body, text_body = receipts.email_content(data, s)
        pdf = receipt_pdf.render(data, receipts.logo_bytes(data['company'].get('logo')))
        ok, error = es.send_prepared(mail, to, '[SAMPLE] ' + subject, html_body, 'SAMPLE – NOT VALID FOR PAYMENT\n\n' + text_body,
                                     [('ApnaGhar-SAMPLE-Receipt.pdf', pdf, 'application', 'pdf')], 'receipt_test', '')
        subs._audit(request, 'receipt_test_email', 'receipts', detail='sent' if ok else error)
        if not ok:
            raise subs.Refused(f'The mail server did not accept the message: {error}', 409, 'email_not_sent')
        return _ok(f'Sample e-mail accepted by the mail server for {es.mask_email(to)}.')


ADMIN_ROUTES = (('payments', PaymentListView), ('payments/detail', PaymentDetailView), ('payments/receipt', PaymentReceiptView), ('payments/action', PaymentActionView),
                ('receipt-settings', ReceiptSettingsView), ('receipt-settings/save', ReceiptSettingsSaveView), ('receipt-settings/sample', ReceiptSampleView),
                ('receipt-settings/test-email', ReceiptTestEmailView))
