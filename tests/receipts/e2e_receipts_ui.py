"""Browser checks of checkout, the success screen, My Plans, Admin Plan History and Receipt Settings against the isolated stack
(fresh `receipt_stack.py up` + `serve`, built sites). Razorpay Checkout is replaced by a stub: no real gateway window is involved."""
import hashlib
import hmac
import sys
import time

import requests
from playwright.sync_api import sync_playwright

import receipt_stack as st

db = st.mongo[st.DB]
SHOTS = sys.argv[1]
RESULTS = []
STUB = "window.Razorpay = function (o) { window.__rzp = o; this.on = function (n, f) { window.__rzpFail = f; }; this.open = function () { window.__rzpOpened = (window.__rzpOpened || 0) + 1; }; };"


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:300]}'), flush=True)
    return ok


def attempt(name, fn):
    try:
        out = fn()
        return check(name, out is None or bool(out), out)
    except Exception as e:     # noqa: BLE001
        return check(name, False, str(e).splitlines()[:3])


def pay(page, status='captured'):
    """What Razorpay would do: create the payment on its side, then call the success handler with a signature."""
    order = page.evaluate('({id: window.__rzp.order_id, amount: window.__rzp.amount})')
    pid = f'pay_MOCK{time.time_ns()}'
    entity = {'id': pid, 'entity': 'payment', 'order_id': order['id'], 'amount': order['amount'], 'currency': 'INR', 'status': status, 'method': 'upi', 'created_at': int(time.time())}
    requests.post(st.MOCK + '/__control/payment', json=entity, timeout=10)
    sig = hmac.new(st.KEY_SECRET.encode(), f"{order['id']}|{pid}".encode(), hashlib.sha256).hexdigest()
    page.evaluate('([o, p, s]) => { window.__rzp.handler({razorpay_order_id: o, razorpay_payment_id: p, razorpay_signature: s}); }', [order['id'], pid, sig])
    return entity


def open_checkout(page, plan):
    page.get_by_role('button', name='All Plans').first.click()
    card = page.locator('h3', has_text=plan).locator('xpath=ancestor::div[.//button[contains(., "Pay Now")]][1]')
    page.evaluate('window.__rzp = undefined')
    card.get_by_role('button', name='Pay Now').click()
    again = page.get_by_role('button', name='Purchase Again')
    page.wait_for_selector('[data-testid=checkout-summary], text=Purchase Again', timeout=60000) if False else None
    for _ in range(60):
        if page.get_by_test_id('checkout-summary').count():
            break
        if again.count():
            again.click()
        page.wait_for_timeout(250)
    page.get_by_role('dialog', name='Checkout').get_by_role('button', name='Pay ₹').click()
    page.wait_for_function('window.__rzp && window.__rzp.order_id', timeout=60000)


def overflow(page):
    return page.evaluate('document.documentElement.scrollWidth - document.documentElement.clientWidth')


def customer(browser):
    ctx = browser.new_context(viewport={'width': 1366, 'height': 900}, accept_downloads=True)
    ctx.route('https://checkout.razorpay.com/v1/checkout.js', lambda r: r.fulfill(content_type='application/javascript', body=STUB))
    ctx.set_default_timeout(60000)
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)[:200]))
    page.goto(st.CUSTOMER_SITE + '/', wait_until='domcontentloaded')
    page.wait_for_timeout(4000)
    page.mouse.click(1292, 50)
    page.fill('input[type=tel]', '9000000011')
    page.get_by_role('button', name='Get OTP').click()
    page.locator('input[maxlength="1"]').first.wait_for()
    for i, digit in enumerate('0001'):
        page.locator('input[maxlength="1"]').nth(i).fill(digit)
    page.get_by_role('button', name='Verify').click()
    attempt('signing in through the real login window stores the session token', lambda: page.wait_for_function("sessionStorage.getItem('sessionToken') && sessionStorage.getItem('accessToken')", timeout=60000) and None)

    page.wait_for_timeout(6000)          # the sign-in window finishes with its own page change
    page.goto(st.CUSTOMER_SITE + '/dashboard?section=myplans', wait_until='domcontentloaded')
    attempt('My Plans opens from its address and shows the empty state', lambda: page.get_by_text('No Plans Purchased').wait_for(timeout=60000))

    open_checkout(page, 'ApnaGhar Standard Plan')
    options = page.evaluate('({name: window.__rzp.name, color: window.__rzp.theme.color, prefill: window.__rzp.prefill, image: window.__rzp.image.slice(0, 22), amount: window.__rzp.amount, key: window.__rzp.key})')
    check('checkout opens with ApnaGhar branding, red theme, server amount and account details',
          options['name'] == 'ApnaGhar' and options['color'] == '#D61F45' and options['amount'] == 69930 and options['prefill']['email'] == st.BUYER_EMAIL
          and options['image'] == 'data:image/png;base64,' and options['key'] == st.KEY_ID, options)
    entity = pay(page)
    result = page.get_by_test_id('payment-result')
    attempt('success screen appears after server verification', lambda: result.get_by_text('Payment Successful!').wait_for(timeout=60000))
    attempt('success screen reports the e-mail only once the mail server accepted it', lambda: result.get_by_text('Receipt email sent to your registered email address.').wait_for(timeout=60000))
    text = result.inner_text()
    check('success screen shows plan, amount, receipt number, payment id, validity, benefits',
          all(x in text for x in ('ApnaGhar Standard Plan', '699.30', 'APG-TEST-RCPT-', entity['id'], '30 Month', 'Featured listings: 20 units', 'TEST PAYMENT')), text)
    page.wait_for_timeout(900)
    page.screenshot(path=f'{SHOTS}/customer_success.png')
    with page.expect_download() as got:
        result.get_by_role('button', name='Download Receipt').click()
    name = got.value.suggested_filename
    got.value.save_as(f'{SHOTS}/{name}')
    check('Download Receipt saves the PDF under the expected name', name.startswith('ApnaGhar-Receipt-APG-TEST-RCPT-') and open(f'{SHOTS}/{name}', 'rb').read(4) == b'%PDF', name)

    result.get_by_role('button', name='View My Plans').click()
    card = page.get_by_test_id('my-plan-card').first
    attempt('View My Plans shows the purchased plan', lambda: card.wait_for(timeout=60000))
    text = card.inner_text()
    check('card shows status, dates, total paid, receipt number and unit usage', all(x in text for x in ('Active', 'Purchased', 'Expires', '699.30', 'Paid', 'Receipt APG-TEST-RCPT-', 'Total 20 · Used 0 · Remaining 20')), text)
    page.screenshot(path=f'{SHOTS}/customer_my_plans.png', full_page=True)
    card.get_by_role('button', name='Payment Details').click()
    attempt('payment details show the gateway ids', lambda: page.get_by_role('dialog', name='Payment details').get_by_text(entity['id']).wait_for(timeout=60000))
    page.get_by_role('dialog', name='Payment details').get_by_role('button', name='Close').click()
    card.get_by_role('button', name='Plan Details').click()
    attempt('plan details open', lambda: page.get_by_role('dialog', name='Plan details').get_by_text('Featured listings: 20 units').wait_for(timeout=60000))
    page.get_by_role('dialog', name='Plan details').get_by_role('button', name='Close').click()
    card.get_by_role('button', name='Resend Receipt Email').click()
    attempt('resend receipt e-mail from My Plans', lambda: page.get_by_text('Your receipt e-mail has been sent.').first.wait_for(timeout=60000))

    open_checkout(page, 'ApnaGhar Basic Plan')
    page.evaluate('window.__rzp.modal.ondismiss()')
    attempt('closing checkout says nothing was activated', lambda: page.get_by_text('Payment cancelled. No plan was activated.').first.wait_for(timeout=60000))
    for _ in range(60):
        if db.subscription_payment_orders.count_documents({'status': 'cancelled'}):
            break
        page.wait_for_timeout(500)
    check('cancelled checkout created no subscription', db.purchase_plan_orders.count_documents({}) == 1 and db.subscription_payment_orders.count_documents({'status': 'cancelled'}) == 1)

    open_checkout(page, 'ApnaGhar Basic Plan')
    entity = pay(page, status='authorized')
    attempt('uncaptured payment shows the pending screen', lambda: page.get_by_test_id('payment-result').get_by_text('Payment is being confirmed').wait_for(timeout=60000))
    check('pending payment is not activated', db.purchase_plan_orders.count_documents({}) == 1)
    page.screenshot(path=f'{SHOTS}/customer_pending.png')
    requests.post(st.MOCK + '/__control/payment', json={**entity, 'status': 'captured'}, timeout=10)
    attempt('the pending screen turns into success once captured', lambda: page.get_by_test_id('payment-result').get_by_text('Payment Successful!').wait_for(timeout=60000))

    page.set_viewport_size({'width': 390, 'height': 800})
    page.wait_for_timeout(600)
    page.screenshot(path=f'{SHOTS}/customer_success_mobile.png')
    box = page.get_by_test_id('payment-result').bounding_box()
    check('success screen fits a phone', box['x'] >= 0 and box['x'] + box['width'] <= 391, box)
    page.get_by_test_id('payment-result').get_by_role('button', name='Close').click()
    order = db.subscription_payment_orders.find_one({'snapshot.plan_name': 'ApnaGhar Standard Plan', 'status': 'paid'})
    page.goto(f"{st.CUSTOMER_SITE}/dashboard?section=myplans&receipt={order['_id']}", wait_until='domcontentloaded')
    attempt('the e-mail link opens My Plans on that receipt', lambda: page.locator(f"#plan-{order['_id']}.ring-2").wait_for(timeout=60000))
    page.wait_for_timeout(1500)
    check('My Plans has no sideways scrolling on a phone', overflow(page) <= 1, overflow(page))
    page.screenshot(path=f'{SHOTS}/customer_my_plans_mobile.png')
    page.reload(wait_until='domcontentloaded')
    attempt('plans are still there after a refresh', lambda: page.get_by_test_id('my-plan-card').nth(1).wait_for(timeout=60000))

    page.evaluate("sessionStorage.removeItem('sessionToken')")
    page.reload(wait_until='domcontentloaded')
    attempt('an older sign-in without a session token is asked to log in again', lambda: page.get_by_text('please log out and log in again').first.wait_for(timeout=60000))
    check('no page errors from the payment screens', not [e for e in errors if 'jQuery' not in e], errors)
    ctx.close()


def admin(browser):
    tokens = st.accounts()

    def context(who, width=1440):
        ctx = browser.new_context(viewport={'width': width, 'height': 950}, accept_downloads=True)
        ctx.set_default_timeout(60000)
        ctx.add_init_script(f"sessionStorage.setItem('token', '{tokens[who]}');")
        return ctx

    ctx = context('super')
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)[:200]))
    page.goto(st.ADMIN_SITE + '/admin/plans-purchase-history', wait_until='domcontentloaded')
    center = page.get_by_test_id('payments-center')
    attempt('Plan History shows the payments view', lambda: center.get_by_text('QA Demo Buyer').first.wait_for(timeout=60000))
    text = center.inner_text()
    check('all eight summary cards are there', all(x in text for x in ('Total Transactions', 'Successful Payments', 'Failed / Cancelled', 'Pending Payments', 'Active Subscriptions', 'Total Revenue (live)', 'Receipts Generated', 'Email Delivery Failures')), text[:600])
    page.screenshot(path=f'{SHOTS}/admin_plan_history.png', full_page=True)

    def actions():
        center.locator('tr', has_text='ApnaGhar Standard Plan').get_by_role('button', name='Actions for').click()
        return page.get_by_role('menu')

    items = actions().inner_text()
    check('row actions are offered', all(x in items for x in ('View Transaction', 'View Customer', 'View Subscription', 'Preview Receipt PDF', 'Download Receipt PDF', 'Resend Receipt Email', 'Retry Receipt Generation', 'View Verification Details', 'Export This Record')), items)
    page.get_by_role('menuitem', name='View Verification Details').click()
    attempt('verification details show gateway status', lambda: page.get_by_role('dialog', name='Payment record').get_by_text('captured').first.wait_for(timeout=60000))
    page.screenshot(path=f'{SHOTS}/admin_verification.png')
    page.get_by_role('dialog', name='Payment record').get_by_role('button', name='Close').click()
    actions().get_by_role('menuitem', name='Preview Receipt PDF').click()
    attempt('receipt preview loads in the panel', lambda: page.locator('iframe[title="Receipt PDF"]').wait_for(timeout=60000))
    page.get_by_role('dialog', name='Receipt preview').get_by_role('button', name='Close').click()
    with page.expect_download() as got:
        actions().get_by_role('menuitem', name='Download Receipt PDF').click()
    check('admin downloads the receipt', got.value.suggested_filename.startswith('ApnaGhar-Receipt-'), got.value.suggested_filename)
    actions().get_by_role('menuitem', name='Resend Receipt Email').click()
    attempt('admin resends the receipt e-mail', lambda: page.get_by_text('Receipt e-mail accepted by the mail server.').wait_for(timeout=60000))
    with page.expect_download() as got:
        center.get_by_role('button', name='Export CSV').click()
    check('authorised export downloads a CSV', got.value.suggested_filename.endswith('.csv'), got.value.suggested_filename)
    center.get_by_label('Payment', exact=True).select_option('cancelled')
    attempt('filtering by payment status', lambda: page.wait_for_function("document.querySelectorAll('[data-testid=payments-center] tbody tr').length === 1", timeout=60000) and None)
    center.get_by_role('button', name='Clear filters').click()
    center.get_by_role('tab', name='Live payments').click()
    attempt('live view excludes the test payments', lambda: center.get_by_text('No payment records').wait_for(timeout=60000))
    page.get_by_role('tab', name='Manage Subscriptions').click()
    attempt('subscription management is still available', lambda: page.get_by_label('Search subscriptions').wait_for(timeout=60000))

    page.goto(st.ADMIN_SITE + '/admin/admin-settings/receipt-setting', wait_until='domcontentloaded')
    attempt('Receipt & Invoice Settings page opens', lambda: page.get_by_text('Numbering and text').wait_for(timeout=60000))
    page.get_by_label('Company legal name').fill('QA Demonstration Company')
    page.get_by_role('button', name='Save', exact=True).click()
    attempt('settings save', lambda: page.get_by_text('Receipt settings saved.').wait_for(timeout=60000))
    page.get_by_role('button', name='Preview Receipt').click()
    attempt('sample preview opens', lambda: page.locator('iframe[title="Sample receipt PDF"]').wait_for(timeout=60000))
    page.get_by_role('dialog', name='Sample receipt').get_by_role('button', name='Close').click()
    with page.expect_download() as got:
        page.get_by_role('button', name='Download Sample Receipt').click()
    got.value.save_as(f'{SHOTS}/sample.pdf')
    check('sample receipt downloads', open(f'{SHOTS}/sample.pdf', 'rb').read(4) == b'%PDF')
    page.get_by_label('Test e-mail address', exact=True).fill('qa.admin@example.invalid')
    page.get_by_role('button', name='Send Test Email').click()
    attempt('test e-mail is accepted by the mail server', lambda: page.get_by_text('Sample e-mail accepted by the mail server').wait_for(timeout=60000))
    page.screenshot(path=f'{SHOTS}/admin_receipt_settings.png', full_page=True)
    attempt('the menu offers the new settings page', lambda: page.get_by_text('Receipt & Invoice Settings').first.wait_for(timeout=60000))
    check('no page errors in the admin screens', not [e for e in errors if 'jQuery' not in e], errors)          # the panel's bootstrap/jQuery warning predates this work
    ctx.close()

    ctx = context('staff', 390)
    page = ctx.new_page()
    page.goto(st.ADMIN_SITE + '/admin/admin-settings/receipt-setting', wait_until='domcontentloaded')
    attempt('staff see the settings read-only', lambda: page.get_by_text('Only a Super Admin can change these settings').wait_for(timeout=60000))
    check('staff cannot press Save', page.get_by_role('button', name='Save', exact=True).is_disabled())
    page.goto(st.ADMIN_SITE + '/admin/plans-purchase-history', wait_until='domcontentloaded')
    page.get_by_test_id('payments-center').wait_for(timeout=60000)
    page.wait_for_timeout(3000)
    check('admin history has no sideways page scrolling on a phone', overflow(page) <= 1, overflow(page))
    page.screenshot(path=f'{SHOTS}/admin_history_mobile.png')
    ctx.close()


def email_picture(browser):
    from email import message_from_bytes, policy
    mail = next(m for m in (message_from_bytes(f.read_bytes(), policy=policy.default) for f in sorted(st.MAIL.glob('*.eml'))) if 'Standard' in m.get_body(('plain',)).get_content())
    page = browser.new_page(viewport={'width': 700, 'height': 1000})
    attached = [a.get_filename() for a in mail.iter_attachments()]
    head = (f'<div style="font:13px Arial;padding:12px 16px;border-bottom:2px solid #ddd"><b>Caught by the local mail catcher</b><br>Subject: {mail["Subject"]}<br>'
            f'To: {st.BUYER_EMAIL}<br>Attachment: {", ".join(attached)} (application/pdf)</div>')
    page.set_content(head + mail.get_body(('html',)).get_content())
    page.screenshot(path=f'{SHOTS}/email_received.png', full_page=True)
    check('the received e-mail carries the PDF attachment', len(attached) == 1 and attached[0].endswith('.pdf'), attached)
    page.close()


with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    for part in (customer, email_picture, admin):
        try:
            part(browser)
        except Exception as e:     # noqa: BLE001
            check(f'{part.__name__} run', False, str(e).splitlines()[:6])
            print(str(e)[-1200:])
    browser.close()
print(f'\n{sum(RESULTS)}/{len(RESULTS)} checks passed')
sys.exit(0 if all(RESULTS) else 1)
