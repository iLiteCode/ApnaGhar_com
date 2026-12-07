"""2Factor in a real browser (Edge) against the isolated stack: Super Admin page and customer mobile login. 2Factor is FAKE.
    python tests/otp/otp_stack.py up && python tests/otp/e2e_2factor_ui.py <screenshot folder>     (with `serve` running)"""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import requests
from playwright.sync_api import expect, sync_playwright

import otp_stack as st

OUT = Path(sys.argv[1])
NUMBER = '9812300001'
RESULTS = []
db = st.mongo[st.DB]


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:400]}'), flush=True)


def code():
    state = requests.get(st.MOCK + '/__control/state', timeout=10).json()
    return state['sessions'][state['texts'][-1]['session']]['code']


tokens = st.accounts()
requests.get(st.MOCK + '/__control/reset', timeout=10)
expect.set_options(timeout=30000)

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge')
    errors, bodies = [], []

    def watch(page):
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('response', lambda r: bodies.append(r) if '/cust_api/' in r.url else None)

    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    ctx.add_init_script(f"sessionStorage.setItem('token', '{tokens['super']}')")
    page = ctx.new_page()
    watch(page)
    page.goto(f'{st.ADMIN_SITE}/admin/admin-settings/otp-setting')
    expect(page.get_by_text('Provider Overview')).to_be_visible()
    field = lambda label: page.locator(f"label:text-is('{label}') + input, label:text-is('{label}') + div input").first
    page.locator("label:text-is('SMS Provider') + select").select_option('2factor')
    field('2Factor API Key').fill(st.TWOFACTOR_KEY)
    field('Authorised test mobile numbers').fill(NUMBER)
    check('2Factor fields are pre-filled with the approved template and sender',
          field('Template Name').input_value() == st.TEMPLATE and field('Sender ID').input_value() == 'APNGHR')
    check('MSG91 and Twilio fields are hidden', page.get_by_text('DLT').count() == 0 and page.get_by_text('Verify Service SID').count() == 0)
    page.get_by_role('button', name='Save Configuration').click()
    expect(page.get_by_text('Activate the service to start using 2Factor SMS OTP')).to_be_visible()
    check('the key field is emptied after saving and only a mask remains',
          field('2Factor API Key').input_value() == '' and st.TWOFACTOR_KEY not in page.content())
    page.get_by_role('button', name='Verify Configuration').click()
    expect(page.get_by_text('Local testing mode')).to_be_visible()
    page.get_by_role('button', name='Test Connection').click()
    expect(page.get_by_text('2Factor accepted the API key').first).to_be_visible()
    page.get_by_role('button', name='Refresh Balance').click()
    expect(page.get_by_text('SMS balance: 42').first).to_be_visible()
    page.get_by_role('button', name='Activate 2Factor').first.click()
    expect(page.get_by_text('OTP service enabled.')).to_be_visible()
    check('Disable OTP Service is offered once active', page.get_by_role('button', name='Disable OTP Service').is_visible())

    page.get_by_label('Test mobile number').fill(NUMBER)
    page.get_by_role('button', name='Send Test OTP').click()
    page.get_by_role('dialog').get_by_role('button', name='Send test OTP').click()
    expect(page.get_by_text('accepted the request for ***0001')).to_be_visible()
    good = code()
    page.get_by_label('Code received').fill(('1' if good[0] != '1' else '2') + good[1:])
    page.get_by_role('button', name='Verify Test OTP').click()
    expect(page.get_by_text('Incorrect OTP')).to_be_visible()
    page.get_by_label('Code received').fill(good)
    page.get_by_role('button', name='Verify Test OTP').click()
    expect(page.get_by_text('Code verified. The round trip works.')).to_be_visible()
    check('admin live test shows request status and verification result', True)
    page.screenshot(path=str(OUT / 'admin-2factor.png'), full_page=True)
    page.set_viewport_size({'width': 390, 'height': 844})
    page.wait_for_timeout(500)
    width = page.evaluate("document.querySelector('.container-fluid.mt-28').scrollWidth - document.querySelector('.container-fluid.mt-28').clientWidth")
    check('settings page does not overflow on a phone', width <= 1, width)
    page.screenshot(path=str(OUT / 'admin-2factor-mobile.png'), full_page=True)
    ctx.close()

    # a verified customer to log in with
    db.sms_otp_challenges.delete_many({})
    body = {'country_code': '+91', 'mobile_number': NUMBER}
    requests.post(st.AUTH + '/cust_api/generate-otp', json=body, timeout=30)
    requests.post(st.AUTH + '/cust_api/verify-otp', json={**body, 'otp': code()}, timeout=30)
    requests.post(st.AUTH + '/cust_api/register_user', json={**body, 'full_name': 'OTP Demo', 'user_type': 'Owner', 'city': 'Pune'}, timeout=30)
    db.sms_otp_challenges.update_many({}, {'$set': {'last_sent_at': datetime.utcnow() - timedelta(seconds=700)}})

    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    page = ctx.new_page()
    watch(page)
    sends = []
    page.on('request', lambda r: sends.append(r.url) if r.url.endswith('generate-login-otp') and r.method == 'POST' else None)
    page.goto(st.CUSTOMER_SITE)
    page.get_by_role('button', name='Post Property').first.click()
    page.locator('#au-login-mobile').fill(NUMBER)
    page.get_by_role('button', name='Get OTP').dblclick()
    expect(page.get_by_text('Verify Your Account')).to_be_visible()
    check('a double click requests one OTP', len(sends) == 1, sends)
    boxes = page.locator("input[aria-label^='OTP digit']")
    check('six boxes and a 60 second resend timer', boxes.count() == 6 and page.get_by_role('button', name='Resend OTP').is_disabled(), boxes.count())
    check('Change mobile number is offered', page.get_by_role('button', name='Edit Mobile No.').is_visible())
    good = code()
    for i, digit in enumerate(('1' if good[0] != '1' else '2') + good[1:]):
        boxes.nth(i).fill(digit)
    page.get_by_role('button', name='Verify', exact=True).click()
    expect(page.locator('.au-err')).to_be_visible()
    check('wrong code shows an error', True)
    page.screenshot(path=str(OUT / 'customer-otp.png'))
    for i, digit in enumerate(good):
        boxes.nth(i).fill(digit)
    page.get_by_role('button', name='Verify', exact=True).click()
    page.wait_for_function("sessionStorage.getItem('Mobile_Number') === '9812300001'")
    check('correct code logs the customer in', True)
    leaked = []
    for r in bodies:
        try:
            text = r.text()
        except Exception:      # noqa: BLE001 - body no longer available after a reload
            continue
        if st.TWOFACTOR_KEY in text:
            leaked.append(r.url)
    check('no browser response carried the API key', not leaked, leaked)
    errors = [e for e in errors if 'requires jQuery' not in e]      # older: public/index.html loads Bootstrap's script without jQuery
    check('no JavaScript errors', not errors, errors[:3])
    browser.close()

print(f'\n{sum(RESULTS)}/{len(RESULTS)} passed')
sys.exit(0 if all(RESULTS) else 1)
