"""Browser checks for the duplicate-account screens: sign up refusal, dashboard e-mail change and the Super Admin resolution page.

    python tests/identity/identity_stack.py up
    python tests/identity/e2e_identity_ui.py [screenshot-folder]     # needs Playwright (Edge) and both frontends built
    python tests/identity/identity_stack.py down

The built sites call http://localhost:8000; the browser's requests are redirected to the isolated test backend, never to the live one."""
import mimetypes
import re
import socketserver
import sys
import threading
import time
from datetime import datetime, timezone
from email import message_from_string
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from bson import ObjectId
from playwright.sync_api import expect, sync_playwright

import identity_stack as st

db = st.mongo[st.DB]
SHOTS = Path(sys.argv[1]) if len(sys.argv) > 1 else None
RESULTS, MAILS, CONSOLE = [], [], []
ANY_MSG = 'An account already exists with the provided details. Please log in to continue.'
CUSTOMER, ADMIN = 'http://localhost:18261', 'http://localhost:18262'
API = 'http://localhost:8000'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:300]}'), flush=True)


def step(name, fn):
    try:
        fn()
        check(name, True)
    except Exception as e:     # noqa: BLE001
        check(name, False, e)


class Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        def say(line):
            self.wfile.write((line + '\r\n').encode())

        say('220 sink')
        to = []
        for raw in iter(self.rfile.readline, b''):
            verb = raw[:4].decode('ascii', 'replace').upper()
            if verb == 'RCPT':
                to.append(re.search(rb'<([^>]*)>', raw).group(1).decode().lower())
            if verb == 'DATA':
                say('354 go')
                msg = message_from_string(b''.join(iter(self.rfile.readline, b'.\r\n')).decode('utf-8', 'replace'))
                text = ' '.join((p.get_payload(decode=True) or b'').decode('utf-8', 'replace') for p in msg.walk() if p.get_content_type() == 'text/plain')
                MAILS.append({'to': to, 'text': text})
                to = []
                say('250 stored')
            elif verb == 'QUIT':
                say('221 bye')
                return
            else:
                say('250 ok')


def mail_code(address):
    for _ in range(100):
        for m in reversed(MAILS):
            if address in m['to']:
                found = re.search(r'(?<!\d)(\d{6})(?!\d)', m['text'])
                if found:
                    return found.group(1)
        time.sleep(0.2)
    raise AssertionError(f'no code e-mailed to {address}')


def site(root, prefix=''):
    class Site(BaseHTTPRequestHandler):
        def do_GET(self):
            path = self.path.split('?')[0]
            path = path[len(prefix):] if prefix and path.startswith(prefix) else path
            f = root / path.lstrip('/')
            if not f.is_file():
                f = root / 'index.html'
            self.send_response(200)
            self.send_header('Content-Type', mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
            self.end_headers()
            self.wfile.write(f.read_bytes())

        def log_message(self, *a):
            pass

    return Site


def to_test_backend(route):
    """Everything meant for the live API goes to the test backend instead."""
    req = route.request
    cors = {'access-control-allow-origin': req.headers.get('origin', '*'), 'access-control-allow-headers': '*',
            'access-control-allow-methods': 'GET,POST,PUT,PATCH,DELETE,OPTIONS'}
    if req.method == 'OPTIONS':
        return route.fulfill(status=204, headers=cors)
    headers = {k: v for k, v in req.headers.items() if k.lower() in ('authorization', 'content-type', 'accept')}
    r = requests.request(req.method, st.MONO + req.url[len(API):], data=req.post_data_buffer, headers=headers, timeout=60)
    route.fulfill(status=r.status_code, body=r.content, headers={**cors, 'content-type': r.headers.get('content-type', 'application/json')})


def page_for(browser, storage=None):
    ctx = browser.new_context(viewport={'width': 1366, 'height': 900})
    ctx.route(API + '/**', to_test_backend)
    if storage:
        ctx.add_init_script(f'if (!sessionStorage.getItem("__seeded")) {{ for (const [k, v] of Object.entries({storage})) sessionStorage.setItem(k, v); sessionStorage.setItem("__seeded", "1"); }}')
    page = ctx.new_page()
    page.set_default_timeout(20000)
    page.on('pageerror', lambda e: CONSOLE.append(f'pageerror: {e}'))
    page.on('console', lambda m: m.type == 'error' and CONSOLE.append(m.text))
    return page


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / f'{name}.png'))


# ------------------------------------------------------------------------------------------------ setup
for server, port in ((socketserver.ThreadingTCPServer, st.SMTP_PORT),):
    sink = server(('0.0.0.0', port), Smtp)
    sink.daemon_threads = True
    threading.Thread(target=sink.serve_forever, daemon=True).start()
for port, handler in ((18261, site(st.ROOT / 'ApnaGhar-Customer' / 'build')), (18262, site(st.ROOT / 'admin' / 'build', '/admin'))):
    srv = ThreadingHTTPServer(('localhost', port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

st.shell("from RealEstateApp_Api import config_manager as cm\n"
         "cm._write_row('otp:main', 'otp', {**cm.OTP_DEFAULTS, 'provider': 'mock', 'environment': 'sandbox', 'otp_length': 6, 'daily_limit': 100,"
         " 'test_numbers': ['+9198000000%02d' % i for i in range(100)]}, {}, 'qa')\n")
SUPER = st.shell("from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
                 "u = User.objects.create_user('qaadmin', 'qaadmin@example.invalid', '" + st.PASSWORD + "')\n"
                 "u.is_staff = True; u.is_superuser = True; u.save()\nprint('T=' + Token.objects.get_or_create(user=u)[0].key)\n").split('T=')[1].split()[0]
now = datetime.now(timezone.utc).replace(tzinfo=None)


def account(**fields):
    doc = {'_id': ObjectId(), 'full_name': 'Legacy', 'country_code': '+91', 'mobile_number': '', 'status': 'Verified', 'user_type': 'Owner', 'city': 'QA City',
           'otp': None, 'experience': None, 'proprietorship': '', 'company_name': None, 'email': None, 'created_at': now, 'updated_at': now,
           'deleted_at': None, 'account_type': 'public', 'profile_image': '', **fields}
    db.users.insert_one(doc)
    return doc['_id']


KEEP = account(mobile_number='9800000001', full_name='Qa Keeper')
OTHER = account(unverified_mobile='9800000001', unverified_country_code='+91', email='second@example.invalid', full_name='Qa Second')
TAKEN = account(mobile_number='9800000002', email='taken@example.invalid', full_name='Qa Taken')
ME = account(mobile_number='9800000003', email='me@example.invalid', email_verified=1, full_name='Qa Myself')
st.docker('exec', '-w', '/app', 'id-test-mono', 'python', 'manage.py', 'identity_keys', '--apply')
TOKEN = st.shell(f"from RealEstateApp_Api.customer_session import issue\nprint('T=' + issue('{ME}'))\n").split('T=')[1].split()[0]


# ------------------------------------------------------------------------------------------------ customer sign up
def open_signup(page):
    page.goto(CUSTOMER + '/', wait_until='domcontentloaded')
    page.locator('button:has(span.ng-free)').first.click()
    page.get_by_role('button', name='Sign Up', exact=True).last.click()
    expect(page.get_by_role('tab', name='Email Sign Up')).to_be_visible()


def fill_signup(page, tab, email, mobile):
    page.get_by_role('tab', name=tab).click()
    page.fill('#au-su-name', 'Qa Newcomer')
    page.fill('#au-su-email', email)
    page.fill('#au-su-city', 'Pune')
    page.fill('#au-su-mobile', mobile)
    for box in ('#au-su-pw', '#au-su-pw2'):
        if page.locator(box).count():
            page.fill(box, 'Zx9!qa-Strong-pass')
    page.locator('input[type=checkbox]').last.check()
    page.locator('button[type=submit].au-sticky').click()


def refused(page):
    expect(page.get_by_text(ANY_MSG).first).to_be_visible()
    expect(page.get_by_role('button', name='Login', exact=True).last).to_be_visible()
    expect(page.get_by_role('button', name='Forgot Password?')).to_be_visible()
    page.wait_for_timeout(900)     # smooth scroll
    for target in (page.locator('form').get_by_text(ANY_MSG), page.locator('form button.au-btn', has_text='Login')):
        assert target.evaluate('''el => { const r = el.getBoundingClientRect(); return el.contains(document.elementFromPoint(r.x + 40, r.y + r.height / 2)); }'''), 'covered or off screen'


with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', args=['--disable-features=LocalNetworkAccessChecks'])
    rows = db.users.count_documents({})

    page = page_for(browser)
    step('e-mail sign up with a registered address shows the notice, Login and Forgot Password',
         lambda: (open_signup(page), fill_signup(page, 'Email Sign Up', 'TAKEN@example.invalid', '9800000010'), refused(page)))
    shot(page, 'signup-email-duplicate')
    step('Forgot Password opens the reset screen', lambda: (page.get_by_role('button', name='Forgot Password?').click(),
                                                          expect(page.get_by_text(re.compile('reset|forgot', re.I)).first).to_be_visible()))
    page = page_for(browser)
    step('mobile sign up with a registered number is refused the same way',
         lambda: (open_signup(page), fill_signup(page, 'Mobile Sign Up', 'fresh@example.invalid', '9800000002'), refused(page)))
    shot(page, 'signup-mobile-duplicate')
    check('refused sign ups created no account and sent no code', db.users.count_documents({}) == rows and not db.sms_otp_logs.count_documents({'event': 'send'})
          and not MAILS, (db.users.count_documents({}), rows, len(MAILS)))

    # -------------------------------------------------------------------------------------------- dashboard e-mail change
    page = page_for(browser, {'accessToken': str(ME), 'sessionToken': TOKEN, 'user_type': 'Owner', 'user_email': 'me@example.invalid'})
    email_box = page.locator('input[name=email]')
    save = page.get_by_role('button', name='Update Profile')

    def open_edit():
        page.goto(CUSTOMER + '/dashboard', wait_until='domcontentloaded')
        expect(page.get_by_text('me@example.invalid').first).to_be_visible()
        page.get_by_role('button', name=re.compile('edit', re.I)).first.click()
        expect(email_box).to_be_visible()

    step('profile editor opens', open_edit)
    step("another customer's e-mail is refused with a message",
         lambda: (email_box.fill('taken@example.invalid'), save.click(), expect(page.get_by_role('alert').filter(has_text='already')).to_be_visible()))
    shot(page, 'profile-email-refused')
    check('the refused address was not saved', db.users.find_one({'_id': ME})['email'] == 'me@example.invalid')

    def change():
        email_box.fill('Me.New@example.invalid')
        save.click()
        box = page.get_by_label('Email verification code')
        expect(box).to_be_visible()
        assert db.users.find_one({'_id': ME})['email'] == 'me@example.invalid', 'saved before verification'
        box.fill(mail_code('me.new@example.invalid'))
        shot(page, 'profile-email-code')
        page.get_by_role('button', name='Verify & Save').click()
        expect(email_box).to_be_hidden()

    step('a free address is saved only after its code is entered', change)
    check('database holds the verified new address and its unique key',
          db.users.find_one({'_id': ME}).get('email_key') == 'me.new@example.invalid', db.users.find_one({'_id': ME}))

    # -------------------------------------------------------------------------------------------- Super Admin
    page = page_for(browser, {'token': SUPER})

    def admin_list():
        page.goto(ADMIN + '/admin/customers', wait_until='domcontentloaded')
        expect(page.get_by_text('accounts share a mobile number')).to_be_visible()
        page.get_by_role('button', name='Duplicate Accounts (2)').click()
        expect(page.get_by_text('Duplicate Mobile', exact=True)).to_have_count(2)
        expect(page.locator('tbody tr')).to_have_count(2)

    step('admin sees the count, the filter and the Duplicate Mobile indicators', admin_list)
    shot(page, 'admin-duplicates-filter')

    def resolve():
        page.get_by_role('button', name='Review duplicates').click()
        dialog = page.get_by_role('dialog', name='Duplicate Accounts')
        expect(dialog.get_by_text('+919800000001')).to_be_visible()
        expect(dialog.get_by_text('Properties: 0').first).to_be_visible()
        shot(page, 'admin-duplicates-details')
        dialog.locator('div.border-t', has_text='Qa Second').get_by_role('button', name='Remove from this account').click()
        form = page.get_by_role('dialog', name='Resolve Duplicate')
        form.locator('textarea').fill('Owner confirmed by phone (test)')
        form.locator('input[type=password]').fill('wrong-password')
        form.get_by_role('button', name='Confirm Removal').click()
        expect(form.get_by_role('alert')).to_contain_text('admin password')
        form.locator('input[type=password]').fill(st.PASSWORD)
        form.get_by_role('button', name='Confirm Removal').click()
        expect(page.get_by_role('dialog', name='Duplicate Accounts').get_by_text('No duplicate mobile numbers')).to_be_visible()

    step('Super Admin resolves the duplicate (wrong password refused first)', resolve)
    shot(page, 'admin-duplicates-resolved')
    check('both accounts still exist and the kept one holds the number',
          db.users.find_one({'_id': OTHER}) is not None and db.users.find_one({'_id': KEEP}).get('mobile_key') == '+919800000001')
    browser.close()

# public/index.html loads Bootstrap's script without jQuery on every page (older than this feature)
unexpected = [m for m in CONSOLE if m.startswith('pageerror') and 'requires jQuery' not in m]
check('no uncaught browser errors', not unexpected, unexpected)
print('console errors seen:', sorted({m[:160] for m in CONSOLE}))
print(f'\n{sum(RESULTS)}/{len(RESULTS)} passed')
sys.exit(0 if all(RESULTS) else 1)
