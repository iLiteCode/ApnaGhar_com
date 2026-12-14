"""End-to-end check of the public web server (:80 with no customer data, or :443 once a certificate exists).

    python tests/public_site/e2e_public_site.py --ip 203.0.113.10                     # HTTP mode, tested on this PC
    python tests/public_site/e2e_public_site.py --ip 203.0.113.10 --https --insecure  # HTTPS mode with a test certificate
    python tests/public_site/e2e_public_site.py --ip 203.0.113.10 --from-outside      # run from another network

(203.0.113.10 is a documentation address: use the PUBLIC_IP from .env.)

The browser is told the public IP is this PC (unless --from-outside), so nothing has to be exposed to test it.
Only reads and requests the server refuses are sent: nothing is written to the database. Needs Python + Playwright.

Real Chrome and Edge try HTTPS first and show a warning page before loading a plain-HTTP public address.
The test browser has that switched off so that HTTP mode can be checked page by page.
"""
import argparse
import http.client
import json
import os
import socket
import ssl
import sys
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument('--ip', required=True, help='public IPv4 address the site is served on')
ap.add_argument('--connect', default='127.0.0.1', help='address to connect to when testing on this PC')
ap.add_argument('--https', action='store_true', help='test HTTPS mode (full website)')
ap.add_argument('--insecure', action='store_true', help='accept an untrusted (test) certificate')
ap.add_argument('--from-outside', action='store_true', help='connect to the real public IP')
ap.add_argument('--shots', default='', help='folder for screenshots')
ap.add_argument('--channel', default='msedge')
args = ap.parse_args()

scheme = 'https' if args.https else 'http'
BASE = f'{scheme}://{args.ip}'
target = args.ip if args.from_outside else args.connect
failures, notes = [], []


def check(ok, label, detail=''):
    print(('PASS ' if ok else 'FAIL ') + label + (f'  [{detail}]' if detail else ''))
    if not ok:
        failures.append(label)


class PublicHTTPSConnection(http.client.HTTPSConnection):
    """Connects to `target` but presents and verifies the certificate for the public IP."""

    def __init__(self):
        context = ssl._create_unverified_context() if args.insecure else ssl.create_default_context()
        super().__init__(args.ip, 443, timeout=60, context=context)
        self.tls = context

    def connect(self):
        self.sock = self.tls.wrap_socket(socket.create_connection((target, 443), self.timeout), server_hostname=args.ip)


def call(method, path, body=None, host=None, headers=None, use_https=None):
    """One request with the public IP as Host, sent to `target`."""
    secure = args.https if use_https is None else use_https
    conn = PublicHTTPSConnection() if secure else http.client.HTTPConnection(target, 80, timeout=60)
    head = {'Host': host or args.ip, **(headers or {})}
    data = json.dumps(body).encode() if body is not None else None
    if data is not None:
        head['Content-Type'] = 'application/json'
    try:
        conn.request(method, path, body=data, headers=head)
        r = conn.getresponse()
        return r.status, r.read().decode('utf-8', 'replace'), dict(r.getheaders())
    except (ConnectionError, http.client.RemoteDisconnected, ssl.SSLError) as e:
        return 0, type(e).__name__, {}
    finally:
        conn.close()


print(f'== server rules ({BASE} via {target})')
s, b, _ = call('GET', '/gateway/health')
check(s == 200 and '"ok"' in b, 'health answers', str(s))
s, _, h = call('GET', '/')
check(s == 200 and 'text/html' in h.get('Content-Type', ''), 'website served at /', str(s))
s, b, _ = call('GET', '/cust_api/site_config')
check(s == 200, 'public read API answers', str(s))

for method, path in [('POST', '/cust_api/delete_user'), ('GET', '/api/get_users'), ('POST', '/cust_api/admin_users/list'),
                     ('GET', '/admin/'), ('GET', '/Customer/'), ('GET', '/api/properties/'), ('GET', '/geo/list/'),
                     ('GET', '/internal/anything'), ('POST', '/cust_api/admin_config/razorpay'), ('GET', '/nginx-health')]:
    s, _, _ = call(method, path, body={} if method == 'POST' else None)
    check(s == 404, f'private route refused: {method} {path}', str(s))
for path in ['/cust_api/site_config/../delete_user', '/cust_api/delete_user%2F..%2Fsite_config', '/cust_api//delete_user']:
    s, _, _ = call('POST', path, body={})
    check(s in (400, 404), f'path trick refused: {path}', str(s))
for path in ['/media/feedback_private/x.pdf', '/media/Feedback_Private/x.pdf', '/media/FEEDBA~1/x.pdf', '/media/anything_else/x']:
    s, _, _ = call('GET', path)
    check(s == 404, f'private media refused: {path}', str(s))
s, _, _ = call('GET', '/', host='evil.example.com')
check(s == 0, 'unknown Host header dropped', str(s))

secure_calls = [('/cust_api/generate-otp', {}), ('/cust_api/generate-login-otp', {}), ('/cust_api/user_login', {}),
                ('/cust_api/get_profile', {}), ('/cust_api/create_razorpay_order', {}), ('/cust_api/verify_payment', {}),
                ('/cust_api/contact_access/reveal', {}), ('/api/get_property_enquiries', {})]
for path, body in secure_calls:
    s, b, _ = call('POST', path, body=body)
    if args.https:
        # reaches Django and is refused there for missing data / session: proves routing without writing anything
        check(s not in (0, 403, 404, 502) and s < 500, f'HTTPS reaches the backend: {path}', str(s))
    else:
        check(s == 403 and 'https_required' in b, f'refused over plain HTTP: {path}', str(s))
if not args.https:
    # nothing that carries customer data may travel unencrypted: listings have the owner's name and e-mail address
    for name in ['filter_property', 'get_home_data', 'search_location', 'search_options', 'search_suggestions',
                 'all_project_list', 'get_property_details', 'agent_property_list', 'get_offer']:
        s, b, _ = call('POST', f'/cust_api/{name}', body={})
        check(s == 403 and 'https_required' in b, f'no listings over plain HTTP: /cust_api/{name}', str(s))
    for folder in ['property_images', 'profile_photos', 'project_docs']:
        s, _, _ = call('GET', f'/media/{folder}/x.jpg')
        check(s == 403, f'no uploaded files over plain HTTP: /media/{folder}/', str(s))
    for method, name in [('GET', 'site_config'), ('GET', 'get_setting'), ('POST', 'amenity_catalog'),
                         ('GET', 'get_citywise_property_count'), ('GET', 'app_download')]:
        s, b, _ = call(method, f'/cust_api/{name}', body={} if method == 'POST' else None)
        check(s == 200 and 'connect_to_email' not in b and 'user_details' not in b, f'content without customer data: {name}', str(s))
if args.https:
    s, _, h = call('GET', '/allproperties', use_https=False)
    check(s == 301 and h.get('Location') == f'https://{args.ip}/allproperties', 'HTTP redirects to HTTPS', str(s))
    s, b, _ = call('POST', '/cust_api/create_razorpay_order', body={}, headers={'Origin': BASE})
    check(s == 401, 'same-origin POST with Origin passes CSRF', str(s))

# ids of published listings, from the same public API the pages use (HTTPS only, so none over plain HTTP)
s, b, _ = call('POST', '/cust_api/filter_property', body={})
listing_ids = []
try:
    payload = json.loads(b)
    rows = payload.get('data') if isinstance(payload, dict) else payload
    listing_ids = [str(r.get('_id')) for r in (rows or []) if isinstance(r, dict) and r.get('_id')][:2]
except ValueError:
    pass
if not args.https:
    s, b, _ = call('GET', '/cust_api/site_config')
check(s == 200 and 'localhost' not in b and '127.0.0.1' not in b, 'API answers contain no localhost links', str(s))
# A legal page nobody has published yet answers 404 "not_published". That is the backend speaking, so the route works.
s, b, _ = call('GET', '/cust_api/legal/document?type=privacy&language=en')
legal_routed = s == 200 or (s == 404 and 'not_published' in b)
check(legal_routed, 'legal pages reach the backend', str(s))
s, b, _ = call('POST', '/cust_api/all_project_list', body={})
project_ids = []
try:
    rows = json.loads(b).get('data')
    project_ids = [str(r.get('_id')) for r in (rows or []) if isinstance(r, dict) and r.get('_id')][:1]
except (ValueError, AttributeError):
    pass
if args.https:
    check(f'http://{args.ip}/media/' not in b, 'media links are https')

pages = ['/', '/allproperties', '/projectlist', '/all-offers', '/about-us', '/faq', '/privacy-policy', '/login', '/contact']
pages += [f'/propertydetails/{i}' for i in listing_ids] + [f'/projectdetail/{i}' for i in project_ids]
viewports = {'mobile': {'viewport': {'width': 390, 'height': 844}, 'is_mobile': True, 'has_touch': True},
             'tablet': {'viewport': {'width': 820, 'height': 1180}, 'has_touch': True},
             'desktop': {'viewport': {'width': 1440, 'height': 900}}}

# Only the last --disable-features switch counts, so this replaces Playwright's own list: name the HTTPS upgrade here too.
launch = ['--disable-features=LocalNetworkAccessChecks,PrivateNetworkAccessRespectPreflightResults,'
          'HttpsUpgrades,HttpsFirstBalancedMode,HttpsFirstModeV2']
# Older than the public server: public/index.html loads Bootstrap's JavaScript without jQuery.
KNOWN_JS_ERRORS = ("Bootstrap's JavaScript requires jQuery",)
known_errors = set()
if not args.from_outside:
    launch.append(f'--host-resolver-rules=MAP {args.ip} {args.connect}')
with sync_playwright() as p:
    browser = p.chromium.launch(channel=args.channel, args=launch)
    for device, opts in viewports.items():
        ctx = browser.new_context(ignore_https_errors=args.insecure, **opts)
        local_calls, not_found, refused, server_errors, broken, crashed = set(), set(), set(), set(), set(), set()
        images_ok = 0

        def on_response(r):
            u = urlsplit(r.url)
            if u.hostname in ('localhost', '127.0.0.1'):
                local_calls.add(r.url)
            if u.hostname != args.ip:
                return
            if u.path.startswith(('/cust_api/', '/api/', '/media/', '/static/')):
                if r.status == 404:
                    if not (legal_routed and u.path == '/cust_api/legal/document'):
                        not_found.add(u.path)
                elif r.status == 403:
                    refused.add(u.path)
                elif r.status >= 500:
                    server_errors.add(f'{r.status} {u.path}')

        ctx.on('response', on_response)
        ctx.on('requestfailed', lambda r: local_calls.add(r.url) if urlsplit(r.url).hostname in ('localhost', '127.0.0.1') else None)
        page = ctx.new_page()
        page.on('pageerror', lambda e: (known_errors if any(k in str(e) for k in KNOWN_JS_ERRORS) else crashed).add(str(e)[:160]))
        for path in pages:
            try:
                page.goto(BASE + path, wait_until='domcontentloaded', timeout=90000)
                page.wait_for_load_state('networkidle', timeout=45000)
            except Exception as e:     # noqa: BLE001 - third-party scripts may keep the network busy
                notes.append(f'{device} {path}: {type(e).__name__}')
            for y in (0.33, 0.66, 1.0):          # lazy images
                page.evaluate(f'window.scrollTo(0, document.body.scrollHeight*{y})')
                page.wait_for_timeout(350)
            page.wait_for_timeout(800)
            state = page.evaluate('''(ip) => {
                const ours = [...document.images].filter(i => i.currentSrc && new URL(i.currentSrc).hostname === ip && i.complete);
                return { ok: ours.filter(i => i.naturalWidth > 0 || i.currentSrc.endsWith('.svg')).length,
                         bad: ours.filter(i => i.naturalWidth === 0 && !i.currentSrc.endsWith('.svg')).map(i => new URL(i.currentSrc).pathname),
                         empty: document.body.innerText.trim().length < 40,
                         overflow: document.documentElement.scrollWidth - window.innerWidth }
            }''', args.ip)
            images_ok += state['ok']
            broken.update(state['bad'])
            if state['empty']:
                failures.append(f'{device} {path}: page is blank')
                print(f'FAIL {device} {path}: page is blank')
            if args.shots:
                os.makedirs(args.shots, exist_ok=True)
                name = (path.strip('/').replace('/', '_') or 'home')[:60]
                page.evaluate('window.scrollTo(0, 0)')
                page.screenshot(path=os.path.join(args.shots, f'{scheme}_{device}_{name}.png'))
        print(f'== {device}: {len(pages)} pages, {images_ok} images from this server loaded')
        check(not local_calls, f'{device}: nothing calls localhost', ', '.join(sorted(local_calls))[:200])
        check(not not_found, f'{device}: no 404 for API, media or static files', ', '.join(sorted(not_found))[:300])
        check(not broken, f'{device}: no broken images', ', '.join(sorted(broken))[:300])
        check(not server_errors, f'{device}: no server errors', ', '.join(sorted(server_errors))[:300])
        check(not crashed, f'{device}: no JavaScript crashes', ' | '.join(sorted(crashed))[:300])
        if refused:
            print(f'     {device}: refused (403) calls: {", ".join(sorted(refused))}')
        ctx.close()

    # the signed session header must travel on same-origin API calls (it did with the absolute localhost URL before)
    ctx = browser.new_context(ignore_https_errors=args.insecure)
    ctx.add_init_script("sessionStorage.setItem('sessionToken', 'e2e-not-a-real-token')")
    seen = []
    # site_config is left out: src/site/siteConfig.js fetches it with the unwrapped fetch on purpose.
    ctx.on('request', lambda r: seen.append((urlsplit(r.url).path, r.headers.get('x-customer-session')))
           if '/cust_api/' in r.url and not r.url.endswith('/cust_api/site_config') else None)
    page = ctx.new_page()
    page.goto(BASE + '/allproperties', wait_until='domcontentloaded', timeout=90000)
    page.wait_for_timeout(6000)
    check(bool(seen) and all(v == 'e2e-not-a-real-token' for _, v in seen), 'session header sent on API calls', f'{sum(1 for _, v in seen if v)}/{len(seen)}')
    browser.close()

for n in notes:
    print('note:', n)
for e in sorted(known_errors):
    print('note: known error, not caused by the public server:', e)
print(f'\n{len(failures)} failure(s)')
sys.exit(1 if failures else 0)
