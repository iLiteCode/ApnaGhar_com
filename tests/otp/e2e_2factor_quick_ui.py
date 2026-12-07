"""One-step 2Factor panel in a real browser (Edge) against a FRESH isolated stack. 2Factor is FAKE: no SMS is sent.
    python tests/otp/otp_stack.py up && python tests/otp/e2e_2factor_quick_ui.py <screenshot folder>     (with `serve` running)"""
import sys
from pathlib import Path

import requests
from playwright.sync_api import expect, sync_playwright

import otp_stack as st

OUT = Path(sys.argv[1])
NUMBER = '9812300001'
tokens = st.accounts()
requests.get(st.MOCK + '/__control/reset', timeout=10)
expect.set_options(timeout=30000)


def state():
    return requests.get(st.MOCK + '/__control/state', timeout=10).json()


with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge')
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900})
    ctx.add_init_script(f"sessionStorage.setItem('token', '{tokens['super']}')")
    page = ctx.new_page()
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.goto(f'{st.ADMIN_SITE}/admin/admin-settings/otp-setting')
    expect(page.get_by_text('2Factor is OFF')).to_be_visible()
    page.get_by_label('API key for quick setup').fill(st.TWOFACTOR_KEY)
    page.get_by_label('Test mobile number').fill(NUMBER)
    page.get_by_role('button', name='Enable 2Factor & Send OTP').click()
    page.get_by_role('dialog').get_by_role('button', name='Enable and send').click()
    expect(page.get_by_text('accepted the request for ***0001')).to_be_visible()
    expect(page.get_by_text('2Factor is ON')).to_be_visible()
    assert len(state()['texts']) == 1, state()['texts']
    print('PASS one click saves, enables and sends exactly one OTP')
    page.screenshot(path=str(OUT / 'admin-quick.png'))
    page.get_by_label('Code received').fill(state()['sessions'][state()['texts'][-1]['session']]['code'])
    page.get_by_role('button', name='Verify Test OTP').click()
    expect(page.get_by_text('Code verified. The round trip works.')).to_be_visible()
    print('PASS the received code verifies')
    page.reload()
    expect(page.get_by_text('2Factor is ON')).to_be_visible()
    assert page.get_by_label('Test mobile number').input_value() == NUMBER
    assert page.get_by_label('API key for quick setup').count() == 0 and st.TWOFACTOR_KEY not in page.content()
    print('PASS after reload the number is remembered and the key is not asked or shown again')
    errors = [e for e in errors if 'requires jQuery' not in e]      # older: public/index.html loads Bootstrap without jQuery
    assert not errors, errors
    browser.close()
print('all passed')
