"""End-to-end payment, receipt and e-mail checks against the isolated stack (receipt_stack.py up + serve).
Razorpay is a mock and mail goes to a local catcher: this proves OUR handling, not a real Razorpay Test checkout or inbox delivery."""
import hashlib
import hmac
import io
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from email import message_from_bytes, policy

import pypdf
import requests
from bson import ObjectId

import receipt_stack as st

db = st.mongo[st.DB]
RESULTS = []
API = st.BILLING + '/cust_api/'
SHOTS = None


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:400]}'), flush=True)
    return ok


def post(path, body=None, base=API, **kw):
    return requests.post(base + path, json=body or {}, timeout=60, **kw)


def login(mobile):
    r = post('user_login', {'country_code': '+91', 'mobile_number': mobile, 'otp': '0001'}, base=st.MONO + '/cust_api/')
    return r.json()


def new_order(token, plan, **extra):
    return post('create_razorpay_order', {'plan_auto_id': str(plan['_id']), 'session_token': token, **extra})


def gateway(order_id, amount, status='captured', method='upi', **extra):
    pid = 'pay_MOCK' + hashlib.sha1(f'{order_id}{time.time_ns()}'.encode()).hexdigest()[:14]
    entity = {'id': pid, 'entity': 'payment', 'order_id': order_id, 'amount': amount, 'currency': 'INR', 'status': status, 'method': method,
              'created_at': int(time.time()), **extra}
    requests.post(st.MOCK + '/__control/payment', json=entity, timeout=10)
    return entity


def signature(order_id, payment_id):
    return hmac.new(st.KEY_SECRET.encode(), f'{order_id}|{payment_id}'.encode(), hashlib.sha256).hexdigest()


def verify(token, order_id, payment_id, sig=None):
    return post('verify_payment', {'razorpay_order_id': order_id, 'razorpay_payment_id': payment_id, 'razorpay_signature': sig or signature(order_id, payment_id), 'session_token': token})


def webhook(event, entity, secret=st.WEBHOOK_SECRET, event_id=None):
    raw = json.dumps({'event': event, 'payload': {'payment': {'entity': entity}}}).encode()
    headers = {'Content-Type': 'application/json', 'X-Razorpay-Signature': hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()}
    if event_id:
        headers['X-Razorpay-Event-Id'] = event_id
    return requests.post(API + 'razorpay_webhook', data=raw, headers=headers, timeout=60)


def row(order_id):
    return db.subscription_payment_orders.find_one({'order_id': order_id})


def until(fn, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        value = fn()
        if value:
            return value
        time.sleep(0.5)
    return fn()


def mails(to=st.BUYER_EMAIL, contains=''):
    out = []
    for f in sorted(st.MAIL.glob('*.eml')):
        if to in f.name:
            m = message_from_bytes(f.read_bytes(), policy=policy.default)
            if contains in str(m['Subject']):
                out.append(m)
    return out


def pdf_text(data):
    reader = pypdf.PdfReader(io.BytesIO(data))
    return len(reader.pages), reader.pages[0].extract_text()


def main():
    global SHOTS
    SHOTS = sys.argv[1] if len(sys.argv) > 1 else None
    admin = st.accounts()
    A = lambda path, body=None, who='super': post('admin_plans/' + path, body, headers={'Authorization': f'Token {admin[who]}'} if who else {})
    plans = {p['plan_name'].split()[1]: p for p in db.subscription_plans.find({})}
    expected = {'Basic': 42415, 'Standard': 69930, 'Premium': 700}

    buyer, other = login('9000000011'), login('9000000012')
    token, other_token = buyer.get('session_token'), other.get('session_token')
    check('sign-in answers carry a signed session token', token and other_token, buyer)
    r = requests.post(st.MONO + '/cust_api/user_login', json={'country_code': '+91', 'mobile_number': '9000000011', 'otp': '9999'}, timeout=30)
    check('a failed sign-in gets no token', 'session_token' not in r.json(), r.text)
    listed = requests.post(API + 'get_subscription_plans', timeout=30)
    listed = listed if listed.ok else requests.get(API + 'get_subscription_plans', timeout=30)
    check('plans load', listed.ok and len(listed.json().get('data', [])) == 3, listed.text)

    r = post('create_razorpay_order', {'user_id': str(st.BUYER), 'plan_auto_id': str(plans['Basic']['_id'])})
    check('order creation without a session is refused', r.status_code == 401 and r.json()['code'] == 'login_required', r.text)
    r = new_order(token, plans['Basic'], user_id=str(st.OTHER))
    check('order creation for another account is refused', r.status_code == 403, r.text)
    r = new_order(token + 'x', plans['Basic'])
    check('a tampered session token is refused', r.status_code == 401, r.text)

    orders = {}
    for name, plan in plans.items():
        r = new_order(token, plan, amount=1, final_price='0.01', price=1)
        body = r.json()
        check(f'{name}: the server decides the amount ({expected[name]} paise) whatever the browser sends', r.ok and body['order']['amount'] == expected[name], body)
        check(f'{name}: only the public key id reaches the browser', body.get('key_id') == st.KEY_ID and st.KEY_SECRET not in r.text and st.WEBHOOK_SECRET not in r.text)
        check(f'{name}: checkout is pre-filled from the account', body.get('prefill', {}).get('email') == st.BUYER_EMAIL, body.get('prefill'))
        orders[name] = body['order']

    # invalid proof never activates
    basic = orders['Basic']
    pay = gateway(basic['id'], basic['amount'])
    r = verify(token, basic['id'], pay['id'], sig='0' * 64)
    check('invalid signature rejected, nothing activated', r.status_code == 400 and row(basic['id'])['status'] == 'created' and not db.purchase_plan_orders.count_documents({}), r.text)
    r = verify(other_token, basic['id'], pay['id'])
    check("another customer cannot verify someone else's order", r.status_code == 404 and not db.purchase_plan_orders.count_documents({}), r.text)
    wrong = gateway(basic['id'], 100)
    r = verify(token, basic['id'], wrong['id'])
    check('a payment of a different amount is rejected', r.status_code == 400 and r.json()['code'] == 'amount_mismatch' and not db.purchase_plan_orders.count_documents({}), r.text)
    foreign = gateway(orders['Premium']['id'], basic['amount'])
    r = verify(token, basic['id'], foreign['id'])
    check('a payment belonging to another order is rejected', r.status_code == 400 and r.json()['code'] == 'order_mismatch', r.text)
    usd = gateway(basic['id'], basic['amount'], currency='USD')
    r = verify(token, basic['id'], usd['id'])
    check('a non-INR payment is rejected', r.status_code == 400 and not db.purchase_plan_orders.count_documents({}), r.text)

    # authorised but not captured -> pending -> captured
    pay = gateway(basic['id'], basic['amount'], status='authorized')
    r = verify(token, basic['id'], pay['id'])
    check('an uncaptured payment is reported pending and activates nothing', r.status_code == 202 and r.json()['state'] == 'pending' and row(basic['id'])['status'] == 'pending'
          and not db.purchase_plan_orders.count_documents({}) and not row(basic['id']).get('receipt'), r.text)
    requests.post(st.MOCK + '/__control/payment', json={**pay, 'status': 'captured'}, timeout=10)
    done = until(lambda: row(basic['id'])['status'] == 'paid' and (row(basic['id']).get('receipt') or {}).get('status') == 'generated', 60)
    check('once captured it is activated automatically with a receipt', done, row(basic['id']))

    # captured through checkout
    std = orders['Standard']
    pay = gateway(std['id'], std['amount'], method='netbanking', bank='HDFC')
    t0 = time.time()
    r = verify(token, std['id'], pay['id'])
    body = r.json()
    p = body.get('payment', {})
    number = p.get('receipt', {}).get('number', '')
    check('captured payment is verified and activated', r.ok and body['status'] == 1 and p['subscription_state'] == 'active' and p['payment_status'] == 'paid', body)
    check('a unique test receipt number is assigned immediately', number.startswith('APG-TEST-RCPT-2026-') and time.time() - t0 < 30, number)
    counts = db.counts.find_one({'user_id': str(st.BUYER)}) or {}
    check('plan benefits are granted exactly once', int(counts.get('feature_count') or 0) == 20 and int(counts.get('paid_view_count') or 0) == 5, counts)
    purchase = db.purchase_plan_orders.find_one({'order_id': std['id']})
    check('start and expiry honour the validity unit (30 months)', purchase['plan_expiry_date'][:4] == '2029', (purchase['plan_start_date'], purchase['plan_expiry_date']))

    # duplicates: checkout again, webhook twice, in parallel
    event = f'evt_{time.time_ns()}'
    with ThreadPoolExecutor(8) as pool:
        again = list(pool.map(lambda i: verify(token, std['id'], pay['id']) if i % 2 else webhook('payment.captured', pay, event_id=event if i < 4 else None), range(8)))
    time.sleep(6)
    check('repeated callbacks and webhooks all succeed or ask to retry', all(x.status_code in (200, 409, 500) for x in again), [x.status_code for x in again])
    webhook('order.paid', pay)
    check('one purchase, one receipt number, benefits unchanged after duplicates',
          db.purchase_plan_orders.count_documents({'order_id': std['id']}) == 1 and row(std['id'])['receipt']['number'] == number
          and int(db.counts.find_one({'user_id': str(st.BUYER)})['feature_count']) == 20)

    got = until(lambda: mails(contains=number))
    time.sleep(5)
    got = mails(contains=number)
    check('exactly one automatic receipt e-mail reached the mail catcher', len(got) == 1, len(got))
    if got:
        m = got[0]
        html = m.get_body(('html',)).get_content()
        plain = m.get_body(('plain',)).get_content()
        attached = list(m.iter_attachments())
        check('subject is marked [TEST] and carries the receipt number', str(m['Subject']) == f'[TEST] Payment Successful – ApnaGhar Subscription Receipt | {number}', m['Subject'])
        check('e-mail goes to the registered address', st.BUYER_EMAIL in str(m['To']), m['To'])
        check('e-mail wording and details', all(x in plain for x in ('Dear QA Demo Buyer', 'your subscription has been activated', '₹699.30', number, pay['id'], 'Valid Until', 'Team ApnaGhar'))
              and 'Download Receipt' in html and 'View My Plans' in html and st.CUSTOMER_SITE + '/dashboard?section=myplans' in html, plain)
        ok = len(attached) == 1 and attached[0].get_content_type() == 'application/pdf' and attached[0].get_filename() == f'ApnaGhar-Receipt-{number}.pdf'
        check('the PDF itself is attached (application/pdf, expected file name)', ok, [(a.get_content_type(), a.get_filename()) for a in attached])
        if ok:
            data = attached[0].get_content()
            pages, text = pdf_text(data)
            check('attached PDF opens: one page, correct number, plan, amount, payment id, customer, test marking',
                  pages == 1 and all(x in text for x in (number, 'ApnaGhar Standard Plan', '699.30', pay['id'], std['id'], 'QA Demo Buyer', st.BUYER_EMAIL,
                                                         'TEST PAYMENT', 'NOT A VALID TAX INVOICE', 'Net banking (HDFC)', 'Rupees Six Hundred Ninety Nine')), text)
            check('rupee sign renders (no fallback or broken glyph)', '₹699.30' in text, text[:600])
            check('no tax invoice or GSTIN on an unconfigured receipt', 'TAX INVOICE CUM' not in text and 'GSTIN' not in text)
            if SHOTS:
                open(f'{SHOTS}/receipt_attached.pdf', 'wb').write(data)
                open(f'{SHOTS}/receipt_email.html', 'w', encoding='utf-8').write(html)

    # webhook only (browser closed before returning)
    prem = orders['Premium']
    pay3 = gateway(prem['id'], prem['amount'], method='card')
    r = webhook('payment.captured', pay3, secret='wrong-secret')
    check('webhook with a bad signature is rejected', r.status_code == 400 and row(prem['id'])['status'] != 'paid', r.text)
    r = webhook('payment.captured', {**pay3, 'amount': 1})
    check('webhook with a wrong amount activates nothing', r.ok and row(prem['id'])['status'] != 'paid', r.text)
    r = webhook('payment.captured', pay3)
    done = until(lambda: (row(prem['id']).get('email') or {}).get('status') == 'sent')
    check('a signed webhook alone activates, issues the receipt and e-mails it', r.ok and done and row(prem['id'])['receipt']['number'] != number, row(prem['id']))

    # failed and cancelled
    o = new_order(token, plans['Basic']).json()['order']
    bad = gateway(o['id'], o['amount'], status='failed')
    webhook('payment.failed', bad)
    check('failed payment: marked failed, no activation, no receipt, no e-mail',
          row(o['id'])['status'] == 'failed' and not row(o['id']).get('receipt') and not db.purchase_plan_orders.count_documents({'order_id': o['id']}))
    r = verify(token, o['id'], bad['id'])
    check('verifying a failed payment is refused', r.status_code == 402 and not db.purchase_plan_orders.count_documents({'order_id': o['id']}), r.text)
    o = new_order(token, plans['Basic']).json()['order']
    r = post('payment_closed', {'order_id': o['id'], 'session_token': token})
    check('cancelled checkout is recorded without activation', r.ok and row(o['id'])['status'] == 'cancelled', r.text)
    r = post('payment_closed', {'order_id': std['id'], 'outcome': 'failed', 'session_token': token})
    check('a paid order cannot be downgraded', row(std['id'])['status'] == 'paid')

    # concurrency of numbering
    batch = []
    for _ in range(5):
        o = new_order(other_token, plans['Basic']).json()['order']
        batch.append((o, gateway(o['id'], o['amount'])))
    with ThreadPoolExecutor(5) as pool:
        list(pool.map(lambda x: verify(other_token, x[0]['id'], x[1]['id']), batch))
    until(lambda: all((row(o['id']).get('receipt') or {}).get('status') == 'generated' for o, _ in batch), 60)
    numbers = [r_['receipt']['number'] for r_ in db.subscription_payment_orders.find({'receipt.number': {'$exists': True}})]
    check('receipt numbers stay unique under concurrency', len(numbers) == len(set(numbers)) == 8, sorted(numbers))
    check('numbers form one gap-free test sequence', sorted(int(n[-6:]) for n in numbers) == list(range(1, 9)), sorted(numbers))

    # SMTP outage
    (st.MAIL / 'fail').write_text('x')
    o = new_order(token, plans['Premium']).json()['order']
    pay4 = gateway(o['id'], o['amount'])
    r = verify(token, o['id'], pay4['id'])
    failed = until(lambda: (row(o['id']).get('email') or {}).get('status') == 'failed')
    state = row(o['id'])
    check('SMTP outage: payment, subscription and PDF are kept', r.ok and state['status'] == 'paid' and state['receipt']['status'] == 'generated' and state['purchase_id'], state)
    check('SMTP outage: e-mail marked failed with a sanitised reason and a scheduled retry',
          failed and state['email']['status'] == 'failed' and row(o['id'])['email']['error'] and row(o['id'])['email']['next_attempt_at'], row(o['id'])['email'])
    n4 = state['receipt']['number']
    (st.MAIL / 'fail').unlink()
    sent = until(lambda: row(o['id'])['email']['status'] == 'sent', 90)
    time.sleep(4)
    check('the e-mail is retried automatically and delivered once', sent and len(mails(contains=n4)) == 1, (row(o['id'])['email'], len(mails(contains=n4))))

    # customer access
    mine = post('my_payments', {'session_token': token}).json()
    check('My Plans lists only my purchases', mine['status'] == 1 and len(mine['payments']) == 4 and all(x['payment_status'] == 'paid' for x in mine['payments']), mine)
    std_row = next(x for x in mine['payments'] if x['order_id'] == std['id'])
    feature = next(b for b in std_row['benefits'] if b['category'] == 'Featured Properties')
    check('benefit totals and remaining units are shown', feature['units'] == 20 and feature['remaining'] == 20 and feature['used'] == 0, std_row['benefits'])
    r = post('receipt/download', {'transaction_id': std_row['transaction_id'], 'session_token': token})
    check('I can download my receipt', r.ok and r.headers['Content-Type'] == 'application/pdf' and number in r.headers['Content-Disposition'] and pdf_text(r.content)[0] == 1, r.headers)
    r = post('receipt/download', {'transaction_id': std_row['transaction_id'], 'session_token': other_token})
    check("another customer cannot download it", r.status_code == 404, r.status_code)
    r = post('receipt/download', {'transaction_id': std_row['transaction_id'], 'user_id': str(st.BUYER)})
    check('a typed user id is not enough', r.status_code == 401, r.status_code)
    r = post('payment_status', {'order_id': std['id'], 'session_token': other_token})
    check("another customer cannot read my payment", r.status_code == 404)
    r = requests.get(st.BILLING + f'/media/payment_receipts/ApnaGhar-Receipt-{number}.pdf', timeout=20)
    check('there is no public receipt URL', r.status_code == 404 and not list(st.MEDIA.rglob('*.pdf')))
    before = len(mails(contains=number))
    r = post('receipt/resend', {'transaction_id': std_row['transaction_id'], 'session_token': token})
    check('I can resend my receipt e-mail', r.ok and until(lambda: len(mails(contains=number)) == before + 1), r.text)
    r = post('receipt/resend', {'transaction_id': std_row['transaction_id'], 'session_token': token})
    check('resend is rate limited', r.status_code == 429, r.text)

    # plan edits do not rewrite history
    db.subscription_plans.update_one({'_id': plans['Standard']['_id']}, {'$set': {'plan_name': 'ApnaGhar Standard Plan RENAMED', 'plan_price': '5000'}})
    again = A('payments/action', {'transaction_id': std_row['transaction_id'], 'action': 'regenerate'})
    r = post('receipt/download', {'transaction_id': std_row['transaction_id'], 'session_token': token})
    text = pdf_text(r.content)[1]
    check('a later plan edit changes neither the receipt nor its number', again.ok and number in text and 'RENAMED' not in text and '699.30' in text and '5,000' not in text, (again.text, text[:300]))
    db.subscription_plans.replace_one({'_id': plans['Standard']['_id']}, plans['Standard'])

    # admin
    check('admin payment APIs need an admin sign-in', all(A(p_, who=None).status_code in (401, 403) for p_ in ('payments', 'payments/receipt', 'receipt-settings', 'payments/action')))
    r = A('payments').json()
    s = r['stats']
    check('admin history shows the real records with correct totals', s['successful'] == 9, s)
    check('test payments are excluded from revenue', s['revenue_minor'] == 0 and s['test_revenue_minor'] > 0 and s['receipts'] == s['successful'], s)
    r = A('payments', {'search': number}).json()
    check('search by receipt number', r['total'] == 1 and r['payments'][0]['payment_status'] == 'paid', r)
    r = A('payments', {'payment_status': 'failed'}).json()
    check('filter by payment status', r['total'] == 1, r['total'])
    r = A('payments', {'mode': 'live'}).json()
    check('live view is empty: test and live are separate', r['total'] == 0, r['total'])
    d = A('payments/detail', {'transaction_id': std_row['transaction_id']}).json()
    check('detail shows customer, subscription and verification', d['customer']['email'] == st.BUYER_EMAIL and d['subscription']['subscription_state'] == 'active'
          and d['verification']['gateway_status'] == 'captured' and d['verification']['email_history'], d)
    check('no secret in admin answers', st.KEY_SECRET not in json.dumps(d))
    r = A('payments/receipt', {'transaction_id': std_row['transaction_id']})
    check('admin can download a receipt', r.ok and r.content[:4] == b'%PDF', r.status_code)
    before = len(mails(contains=number))
    r = A('payments/action', {'transaction_id': std_row['transaction_id'], 'action': 'resend'})
    check('admin can resend a receipt e-mail', r.ok and until(lambda: len(mails(contains=number)) == before + 1), r.text)
    check('sensitive admin actions are audited', db.configuration_audit_log.count_documents({'action': {'$regex': 'receipt_'}}) >= 2)

    # receipt settings
    r = A('receipt-settings/save', {'footer_message': 'x'}, who='staff')
    check('only a Super Admin saves receipt settings', r.status_code == 403, r.text)
    r = A('receipt-settings/save', {'gstin': 'BAD', 'gst_enabled': True, 'receipt_prefix': '!'})
    check('invalid settings are refused with field errors', r.status_code == 400 and {'gstin', 'gst_rate', 'receipt_prefix'} <= set(r.json()['errors']), r.text)
    r = A('receipt-settings/sample', {})
    pages, text = pdf_text(r.content)
    check('sample receipt is marked as not valid for payment', r.ok and pages == 1 and 'SAMPLE' in text and 'NOT VALID FOR PAYMENT' in text, text[:300])
    before = len(mails(to='qa.admin@example.invalid'))
    r = A('receipt-settings/test-email', {'to': 'qa.admin@example.invalid'})
    check('test e-mail with the sample attached', r.ok and until(lambda: len(mails(to='qa.admin@example.invalid')) == before + 1), r.text)
    r = A('receipt-settings/save', {'gst_enabled': True, 'gst_rate': '18', 'prices_include_tax': False, 'footer_message': 'Footer <script>x</script>ok'})
    check('GST settings save and markup is stripped', r.ok and r.json()['settings']['footer_message'] == 'Footer xok', r.text)
    q = post('coupon_quote', {'user_id': str(st.OTHER), 'plan_auto_id': str(plans['Premium']['_id'])}).json()
    o = new_order(other_token, plans['Premium']).json()['order']
    check('exclusive GST: quote and order both add the tax server-side', o['amount'] == 826 and float(q['final']) == 8.26 and q['tax']['rate'] == '18', (o, q))
    pay5 = gateway(o['id'], o['amount'])
    verify(other_token, o['id'], pay5['id'])
    tid = str(row(o['id'])['_id'])
    text = pdf_text(A('payments/receipt', {'transaction_id': tid}).content)[1]
    check('unverified GST shows a split but is not a tax invoice', 'CGST' in text and 'SGST' in text and '8.26' in text and 'TAX INVOICE CUM' not in text, text)
    A('receipt-settings/save', {'gst_enabled': False})

    # test-mode mail safety and live key guard (inside the billing image)
    out = st.shell("from RealEstateApp_Api import receipts as r, config_manager as cm\n"
                   "c = r.get_settings()\n"
                   "print(r._recipient_problem({'environment':'test'}, c, {'environment':'production'}, 'real.person@example.com')[0])\n"
                   "print(r._recipient_problem({'environment':'test'}, {**c,'test_recipients':'ok@example.com'}, {'environment':'production'}, 'ok@example.com'))\n"
                   "print(cm._test_mode_guard({'key_id':'rzp_live_x','key_secret':'y','enabled':True})['enabled'])\n")
    check('with a real mail server, test receipts are held unless the address is authorised; live keys refused in test mode', out.split() == ['held', 'None', 'False'], out)

    # restart: receipt survives
    st.docker('restart', 'rcpt-test-billing')
    st.wait(18132)
    r = until(lambda: (lambda x: x if x.ok else None)(post('receipt/download', {'transaction_id': std_row['transaction_id'], 'session_token': token})))
    check('after a container restart the receipt is still downloadable', r is not None and r.content[:4] == b'%PDF')

    # expiry
    db.purchase_plan_orders.update_one({'order_id': std['id']}, {'$set': {'plan_start_date': '2024-01-01', 'plan_expiry_date': '2024-02-01'}})
    st.shell("from RealEstateApp_Api import subscriptions as s\ns.run_maintenance()\n")
    counts = db.counts.find_one({'user_id': str(st.BUYER)})
    mine = post('my_payments', {'session_token': token}).json()['payments']
    old = next(x for x in mine if x['order_id'] == std['id'])
    check('an expired subscription loses its benefits and shows as expired', old['subscription_state'] == 'expired' and int(counts.get('feature_count') or 0) == 0, (old['subscription_state'], counts))

    logs = ''.join(st.docker('logs', n).stdout + st.docker('logs', n).stderr for n in st.CONTAINERS)
    check('no gateway secret, webhook secret or session token in container logs', not any(x in logs for x in (st.KEY_SECRET, st.WEBHOOK_SECRET, token)))
    print(f'\n{sum(RESULTS)}/{len(RESULTS)} checks passed')
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == '__main__':
    main()
