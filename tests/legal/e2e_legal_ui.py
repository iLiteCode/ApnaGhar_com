"""Browser test of Legal Management against the fresh production builds and an ISOLATED backend.

localhost:3000 / :4000 are answered from admin/build and ApnaGhar-Customer/build, and localhost:8000 is redirected to the test
backend, so the running site and its data are never touched. Run e2e_legal_api.py's stack first.
    SHOTS=<folder> python tests/legal/e2e_legal_ui.py
"""
import email as email_lib
import mimetypes
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from pymongo import MongoClient
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
API = os.environ.get('LEGAL_API', 'http://localhost:18000')
DB = os.environ.get('LEGAL_DB', 'ApnaGhar_legaltest')
BACKEND = os.environ.get('LEGAL_BACKEND', 'legal-test')
SMTP = os.environ.get('LEGAL_SMTP', 'legal-smtp')
SHOTS = Path(os.environ.get('SHOTS', '.'))
SHOTS.mkdir(parents=True, exist_ok=True)
assert DB != 'ApnaGhar' and 'test' in DB.lower()
db = MongoClient('mongodb://localhost:27017/')[DB]
results, problems = [], []


def check(name, cond, info=''):
    results.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  -> {str(info)[:500]}'), flush=True)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', **kw)


# fresh test data
for c in ('legal_documents', 'legal_document_versions', 'legal_acceptances', 'legal_audit_logs', 'legal_settings', 'faq_items', 'term_conditions', 'privacy_policy', 'faqs', 'about_us', 'users', 'pending_signups', 'auth_throttle'):
    db[c].delete_many({})
assert run(['docker', 'exec', BACKEND, 'python', 'manage.py', 'legal_setup', '--backup-dir', '/tmp/lb', '--settings=docker_settings']).returncode == 0
out = run(['docker', 'exec', '-i', BACKEND, 'python', 'manage.py', 'shell', '--settings=docker_settings'], input='''
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
U = get_user_model(); r = []
for name, sup in (('lt_super', True), ('lt_staff', False)):
    u = U.objects.filter(username=name).first() or U.objects.create_user(name, name + '@example.invalid', 'LegalTest#' + name, is_staff=True, is_superuser=sup)
    t = Token.objects.filter(user=u).first() or Token.objects.create(user=u)
    r.append(t.key)
print('ADMINS ' + ' '.join(r))
''').stdout
SUPER, STAFF = re.search(r'ADMINS (\S+) (\S+)', out).groups()


def admin(path, body=None):
    r = requests.post(f'{API}/cust_api/admin_legal/{path}', json=body or {}, headers={'Authorization': f'Token {SUPER}'}, timeout=60)
    assert r.status_code == 200, (path, r.text[:400])
    return r.json()


def publish_type(t, language='en', content=None, **extra):
    doc = admin('detail', {'document_type': t, 'language': language})['document'] or admin('create', {'document_type': t, 'language': language})['document']
    doc = admin('save', {'id': doc['id'], 'revision': doc['revision'], 'title': doc['title'], 'description': f'Test {t}', 'content': content or doc['content'], 'effective_date': '2026-12-03'})['document']
    doc = admin('review', {'id': doc['id'], 'revision': doc['revision'], 'action': 'approve', 'reviewer_name': 'Test Reviewer', 'confirmed': True})['document']
    return admin('publish', {'id': doc['id'], 'revision': doc['revision'], 'change_summary': 'test', **extra})['document']


def static(build, url_path):
    rel = url_path.split('?')[0].lstrip('/')
    if build.name == 'build' and build.parent.name == 'admin':
        rel = re.sub(r'^admin/?', '', rel)
    f = build / rel
    if not rel or not f.is_file():
        f = build / 'index.html'
    return f.read_bytes(), mimetypes.guess_type(f.name)[0] or ('application/javascript' if f.suffix == '.js' else 'application/octet-stream')


SITES = {'http://localhost:3000': ROOT / 'admin' / 'build', 'http://localhost:4000': ROOT / 'ApnaGhar-Customer' / 'build'}


def handle(route):
    req = route.request
    url = req.url
    for origin, build in SITES.items():
        if url.startswith(origin):
            body, ctype = static(build, url[len(origin):])
            return route.fulfill(status=200, body=body, content_type=ctype)
    if url.startswith('http://localhost:8000'):
        try:          # handed back to the browser, so slow requests never queue behind each other in this script
            return route.continue_(url=API + url[len('http://localhost:8000'):])
        except Exception:     # noqa: BLE001 - page closed meanwhile
            return None
    return route.abort()          # nothing leaves the machine


def new_page(browser, width=1366, height=850, token=None, storage=None):
    ctx = browser.new_context(viewport={'width': width, 'height': height})
    ctx.route('**/*', handle)
    init = ''
    if token:
        init += f"if (!sessionStorage.getItem('seeded')) {{ sessionStorage.setItem('token', '{token}'); sessionStorage.setItem('seeded','1'); }}"
    for k, v in (storage or {}).items():
        init += f"localStorage.setItem('{k}', '{v}');"
    if init:
        ctx.add_init_script(init)
    page = ctx.new_page()
    page.set_default_timeout(20000)
    page.on('pageerror', lambda e: problems.append(f'pageerror {page.url}: {e}'))
    page.on('console', lambda m: problems.append(f'console {page.url}: {m.text}') if m.type == 'error' and not re.search(r'Failed to load resource|requires jQuery|net::ERR|maps|Razorpay|ERR_FAILED|Network Error|AxiosError|Geolocation', m.text, re.I) else None)
    return ctx, page


def no_overflow(page):
    return page.evaluate('() => document.documentElement.scrollWidth <= window.innerWidth + 1')


def shot(page, name):
    page.screenshot(path=str(SHOTS / f'{name}.png'))


def step(name, fn):
    try:
        fn()
    except Exception as e:     # noqa: BLE001
        for i, pg in enumerate(pg for c in BROWSERS for ctx in c.contexts for pg in ctx.pages):
            try:
                pg.screenshot(path=str(SHOTS / f'crash-{name.split()[0]}-{i}.png'))
                print('   open page', i, pg.url, pg.inner_text('body')[:200].replace(chr(10), ' | '))
            except Exception:     # noqa: BLE001
                pass
        check(name + ' (step crashed)', False, repr(e))


BROWSERS = []
ADMIN = 'http://localhost:3000/admin'
SITE = 'http://localhost:4000'
ROUTES = [('/legal', 'Legal Overview'), ('/terms', 'Terms & Conditions'), ('/privacy', 'Privacy Policy'), ('/legal/refund-policy', 'Refund Policy'), ('/legal/cancellation-policy', 'Cancellation Policy'),
          ('/legal/cookie-policy', 'Cookie Policy'), ('/legal/disclaimer', 'Disclaimer'), ('/legal/listing-guidelines', 'Property Listing Guidelines'), ('/legal/builder-policy', 'Builder & Developer Policy'),
          ('/legal/safety-guidelines', 'Safety & Security Guidelines'), ('/legal/grievance-redressal', 'Grievance Redressal Policy'), ('/faq', 'FAQ'), ('/about-us', 'About Us'),
          ('/legal/versions', 'Policy Version History'), ('/legal/acceptance', 'User Policy Acceptance'), ('/legal/settings', 'Legal Settings')]

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True,
                                args=['--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessRespectPreflightResults'])
    BROWSERS.append(browser)
    ctx, page = new_page(browser, token=SUPER)

    def admin_routes():
        page.goto(ADMIN + '/legal')
        page.get_by_text('Total Legal Documents').wait_for()
        page.get_by_text('Recent policy updates').wait_for()
        shot(page, 'admin-overview')
        links = page.locator('aside a[href^="/admin/"]')
        hrefs = links.evaluate_all('els => els.map(e => e.getAttribute("href"))')
        check('sidebar lists all 16 legal routes once', all(hrefs.count('/admin' + r) == 1 for r, _ in ROUTES), hrefs)
        for path, title in ROUTES:
            page.locator(f'aside a[href="/admin{path}"]').click()
            page.locator('main h1', has_text=title).wait_for()
            page.wait_for_load_state('networkidle')
            bad = page.locator('main [role="alert"]').all_inner_texts()
            active = page.locator(f'aside a[href="/admin{path}"]').get_attribute('aria-current')
            check(f'admin route {path} works, highlighted, no error', not bad and active == 'page' and page.get_by_text('Access restricted').count() == 0, (bad, active))
        page.goto(ADMIN + '/terms')
        page.locator('.ProseMirror', has_text='Introduction and acceptance of terms').wait_for()
        check('1 Terms page loads the stored draft into a working editor (original fetch error gone)', page.locator('.ProseMirror').get_attribute('contenteditable') == 'true' and page.get_by_text('Failed to fetch').count() == 0)
        check('missing business inputs are listed and publishing blocked', page.get_by_test_id('missing-inputs').is_visible() and page.get_by_role('button', name='Publish', exact=True).is_disabled())
        shot(page, 'admin-terms')

    step('admin routes', admin_routes)

    def admin_editor():
        page.goto(ADMIN + '/legal')
        page.get_by_role('button', name='Create Policy').click()
        dialog = page.get_by_role('dialog')
        dialog.get_by_role('textbox', name=re.compile(r'^Title')).fill('UI Demo Policy')
        dialog.get_by_role('button', name='Create draft').click()
        page.locator('main h1', has_text='UI Demo Policy').wait_for()
        editor = page.locator('.ProseMirror')
        editor.click()
        page.get_by_label('Text style').select_option('2')
        page.keyboard.type('Demo heading')
        page.keyboard.press('Enter')
        page.keyboard.type('Plain then ')
        page.get_by_role('button', name='Bold').click()
        page.keyboard.type('boldword')
        page.get_by_role('button', name='Bold').click()
        page.keyboard.press('Enter')
        page.get_by_role('button', name='Insert table').click()
        page.keyboard.type('cellvalue')
        check('word count updates', re.search(r'[1-9]\d* words', page.get_by_test_id('word-count').inner_text()))
        page.get_by_label('Search within document').fill('boldword')
        check('search within document', '1' in page.get_by_text(re.compile(r'\d+ / 1')).inner_text())
        page.get_by_role('button', name='Full screen').click()
        check('fullscreen editing', page.locator('.legal-editor-full').count() == 1)
        page.get_by_role('button', name='Exit full screen').click()
        # unsaved changes protection
        page.once('dialog', lambda d: d.dismiss())
        page.locator('aside a[href="/admin/privacy"]').click()
        check('unsaved changes are protected on navigation', page.locator('main h1', has_text='UI Demo Policy').count() == 1)
        page.get_by_label('Effective date').fill('2026-12-03')
        page.get_by_role('button', name='Save Draft').click()
        page.get_by_text('Draft saved.').first.wait_for()
        page.reload()
        page.locator('.ProseMirror', has_text='boldword').wait_for()
        html = page.locator('.ProseMirror').inner_html()
        check('5-8 save draft, reload, formatting persists', '<strong>boldword</strong>' in html and '<table' in html and '<h2' in html and page.get_by_label('Effective date').input_value() == '2026-12-03', html[:300])
        page.get_by_role('button', name='Preview').click()
        page.get_by_role('dialog').locator('strong', has_text='boldword').wait_for()
        check('9 preview', True)
        page.keyboard.press('Escape')
        page.get_by_role('button', name='Submit for Review').click()
        page.get_by_text('In legal review').first.wait_for()
        page.get_by_role('button', name='Record Legal Approval').click()
        d = page.get_by_role('dialog')
        d.get_by_label('Qualified legal reviewer (name)').fill('Test Reviewer')
        d.get_by_text('I confirm that this exact text').click()
        d.get_by_role('button', name='Record approval').click()
        page.get_by_text('Legal review approved').first.wait_for()
        page.get_by_role('button', name='Publish', exact=True).click()
        page.get_by_role('dialog').get_by_role('button', name='Publish now').click()
        page.get_by_text('Published version 1').wait_for()
        check('10 publish from the admin UI', True)
        shot(page, 'admin-published')
        c2, site = new_page(browser)
        site.goto(SITE + '/legal/ui-demo-policy')
        site.locator('.lg-doc', has_text='boldword').wait_for()
        check('11 published policy appears on the customer website', site.get_by_test_id('legal-version').inner_text() == '1')
        # second version, then restore the first
        page.locator('.ProseMirror h2').click()
        page.keyboard.press('End')
        page.keyboard.type(' secondrevision')
        page.get_by_role('button', name='Save Draft').click()
        page.get_by_text('Unpublished changes').first.wait_for()
        site.reload()
        site.locator('.lg-doc', has_text='boldword').wait_for()
        check('12 unpublished edit stays private', 'secondrevision' not in site.locator('.lg-doc').inner_text())
        page.get_by_role('button', name='Record Legal Approval').click()
        d = page.get_by_role('dialog')
        d.get_by_label('Qualified legal reviewer (name)').fill('Test Reviewer')
        d.get_by_text('I confirm that this exact text').click()
        d.get_by_role('button', name='Record approval').click()
        page.get_by_text('Legal review approved').first.wait_for()
        page.get_by_role('button', name='Publish', exact=True).click()
        d = page.get_by_role('dialog')
        d.get_by_label('Change summary').fill('Second revision')
        d.get_by_role('button', name='Publish now').click()
        page.get_by_text('Published version 2').wait_for()
        site.reload()
        site.locator('.lg-doc', has_text='secondrevision').wait_for()
        check('13 new version shows on the website on the next load', site.get_by_test_id('legal-version').inner_text() == '2')
        page.get_by_role('button', name='Restore Previous Version').click()
        d = page.get_by_role('dialog')
        d.get_by_label('Select version 1 for comparison').check()
        d.get_by_label('Select version 2 for comparison').check()
        d.get_by_role('button', name='Compare selected').click()
        page.locator('.legal-diff-add', has_text='secondrevision').wait_for()
        check('14 version comparison', True)
        page.keyboard.press('Escape')          # comparison -> version list
        page.get_by_role('dialog', name='Version history').wait_for()
        page.keyboard.press('Escape')          # version list -> editor
        page.get_by_role('dialog').wait_for(state='detached')
        page.get_by_role('button', name='Restore Previous Version').click()
        page.get_by_role('dialog').locator('li', has_text='Version 1').get_by_role('button', name='Restore').click()
        page.get_by_role('button', name='Restore as draft').click()
        page.get_by_text('Version 1 restored as a new draft.').first.wait_for()
        page.locator('.ProseMirror', has_text='boldword').wait_for()
        site.reload()
        site.locator('.lg-doc', has_text='secondrevision').wait_for()
        check('15 restore creates a draft, live page unchanged', 'secondrevision' not in page.locator('.ProseMirror').inner_text())
        c2.close()

    step('admin editor', admin_editor)

    def load_failure():
        c2, pg = new_page(browser, token=SUPER)
        c2.route('**/cust_api/admin_legal/detail', lambda r: r.abort())
        pg.goto(ADMIN + '/terms')
        pg.get_by_role('button', name='Retry').wait_for()
        check('a failed load shows an error + Retry and no editor to overwrite with', pg.locator('.ProseMirror').count() == 0 and pg.get_by_role('button', name='Save Draft').count() == 0)
        c2.unroute('**/cust_api/admin_legal/detail')
        pg.get_by_role('button', name='Retry').click()
        pg.locator('.ProseMirror').wait_for()
        pg.goto(ADMIN + '/privacy?lang=mr')
        pg.get_by_role('button', name='Create Document').wait_for()
        check('missing document shows an empty state with Create Document', True)
        shot(pg, 'admin-empty')
        c2.close()

    step('load failure', load_failure)

    def admin_faq():
        page.goto(ADMIN + '/faq')
        page.get_by_role('button', name='Add question').first.click()
        d = page.get_by_role('dialog')
        d.get_by_label('Question').fill('Is this a UI test question?')
        d.get_by_label('Category').select_option('General Information')
        d.locator('.ProseMirror').click()
        page.keyboard.type('Yes, it is a UI test answer.')
        d.get_by_role('button', name='Save question').click()
        page.get_by_text('Question saved.').first.wait_for()
        row = page.locator('li', has_text='Is this a UI test question?').last
        row.get_by_role('button', name='Activate').click()
        page.get_by_role('button', name='Reviewed — activate').click()
        page.locator('li', has_text='Is this a UI test question?').last.get_by_role('button', name='Deactivate').wait_for()
        page.get_by_role('button', name='Move up: Is this a UI test question?').click()
        page.get_by_text('Order saved.').first.wait_for()
        check('17 FAQ add, activate and reorder in the UI', True)
        shot(page, 'admin-faq')

    step('admin faq', admin_faq)

    def admin_layout():
        page.goto(ADMIN + '/legal')
        page.get_by_text('Total Legal Documents').wait_for()
        page.get_by_role('button', name='Collapse sidebar').click()
        page.locator('aside button[title="Legal Management"]').click()
        fly = page.get_by_role('menu', name='Legal Management')
        fly.wait_for()
        box = fly.bounding_box()
        check('collapsed sidebar flyout fits the screen', box['y'] >= 0 and box['y'] + box['height'] <= 851, box)
        page.get_by_role('button', name='Expand sidebar').click()
        c2, m = new_page(browser, 390, 844, token=SUPER)
        for path in ('/legal', '/terms', '/faq', '/legal/settings'):
            m.goto(ADMIN + path)
            m.wait_for_load_state('networkidle')
            m.locator('main h1').wait_for()
            check(f'25 admin {path} on a phone without horizontal scrolling', no_overflow(m), m.evaluate('() => document.documentElement.scrollWidth'))
        m.goto(ADMIN + '/terms')
        m.locator('.ProseMirror').wait_for()
        shot(m, 'admin-mobile')
        c2.close()

    step('admin layout', admin_layout)

    def admin_security():
        c2, s = new_page(browser, token=STAFF)
        s.goto(ADMIN + '/legal')
        s.get_by_text('Access restricted').wait_for()
        check('19 unassigned staff: no menu entry, page refused', s.locator('aside', has_text='Legal Management').count() == 0)
        c2.close()
        c3, e = new_page(browser, token='0' * 40)
        e.goto(ADMIN + '/legal')
        e.wait_for_url(re.compile(r'/admin/?$'))
        check('20 expired session returns to the login page', e.evaluate("() => sessionStorage.getItem('token')") is None)
        c3.close()

    step('admin security', admin_security)

    # ------------------------------------------------------------ customer website
    long = ''.join(f'<h2>Section {i} heading</h2><p>' + 'Readable test paragraph with the word zebra. ' * 8 + '</p>' for i in range(1, 7)) + \
        '<table><tbody><tr><th><p>A</p></th><th><p>B</p></th></tr><tr><td><p>1</p></td><td><p>2</p></td></tr></tbody></table><p>https://example.com/' + 'x' * 120 + '</p>'
    publish_type('terms', content=long)
    publish_type('privacy', content='<h2>Privacy test</h2><p>privacy body</p>')

    def customer_pages():
        c, s = new_page(browser)
        s.goto(SITE + '/terms-conditions')
        s.locator('.lg-doc', has_text='Section 6 heading').wait_for()
        side, main = s.locator('.lg-side').bounding_box(), s.locator('.lg-main').bounding_box()
        check('customer layout: left table of contents beside the document', side['x'] + side['width'] <= main['x'] + 1 and s.locator('.lg-toc li').count() == 6)
        s.get_by_role('link', name='Section 5 heading').click()
        s.wait_for_timeout(900)
        check('section navigation', 40 < s.locator('.lg-doc h2', has_text='Section 5').bounding_box()['y'] < 300)
        check('back to top button', s.get_by_role('button', name='Back to top').is_visible())
        s.get_by_label('Search within this page').fill('zebra')
        check('search within policy highlights', s.locator('.lg-doc mark').count() == 48, s.locator('.lg-doc mark').count())
        check('effective date, version, print, related, support', all(s.get_by_text(t, exact=False).count() for t in ('3 December 2026', 'Print / Save as PDF', 'Related policies', 'Contact support')))
        footer = s.locator('footer a').evaluate_all('els => els.map(e => e.getAttribute("href"))')
        check('footer links to all legal pages', {'/privacy-policy', '/terms-conditions', '/refund-policy', '/cancellation-policy', '/cookies-policy', '/disclaimer', '/listing-guidelines', '/builder-policy', '/safety-guidelines', '/grievance-redressal'} <= set(footer), footer)
        s.get_by_label('Search within this page').fill('')
        s.evaluate('window.scrollTo(0,0)')
        shot(s, 'customer-terms')
        s.goto(SITE + '/refund-policy')
        s.get_by_text('This document has not been published yet').wait_for()
        check('12 seeded drafts are not visible on the website', 'ADMIN INPUT' not in s.content())
        s.goto(SITE + '/about-us')
        s.get_by_text('About ApnaGhar').first.wait_for()
        check('About Us keeps its existing content until published', 'ADMIN INPUT' not in s.content())
        s.goto(SITE + '/faq')
        s.get_by_role('button', name='Is this a UI test question?').click()
        s.get_by_text('Yes, it is a UI test answer.').wait_for()
        check('FAQ accordion shows only active questions', s.locator('.lg-qa').count() == 1)
        shot(s, 'customer-faq')
        s.goto(SITE + '/legal')
        s.locator('.lg-index a', has_text='Privacy Policy').wait_for()
        for path, link in (('/contact', 'Grievance Redressal'), ('/plan', 'Refund Policy')):
            s.goto(SITE + path)
            s.locator('.lg-strip a', has_text=link).wait_for()
            check(f'contextual legal links on {path}', True)
        c.close()

    step('customer pages', customer_pages)

    def customer_mobile_dark_lang():
        c, m = new_page(browser, 375, 780)
        m.goto(SITE + '/terms-conditions')
        m.locator('.lg-doc').wait_for()
        m.wait_for_timeout(500)
        check('25 customer legal page on a phone: single column', m.locator('.lg-side').bounding_box()['y'] < m.locator('.lg-main').bounding_box()['y'])
        check('25 no horizontal scrolling on a phone', m.locator('.lg-root').evaluate('e => e.scrollWidth <= window.innerWidth + 1') and m.locator('.lg-doc').bounding_box()['width'] <= 375, m.locator('.lg-root').evaluate('e => e.scrollWidth'))
        check('table of contents is collapsed on a phone', not m.locator('.lg-toc ol').is_visible())
        m.get_by_role('button', name='Table of contents').click()
        check('table of contents expands', m.locator('.lg-toc ol').is_visible())
        shot(m, 'customer-mobile')
        c.close()
        c, d = new_page(browser, storage={'apnaghar_theme': 'dark'})
        d.goto(SITE + '/terms-conditions')
        d.locator('.lg-doc').wait_for()
        bg = d.locator('.lg-doc').evaluate('e => getComputedStyle(e).backgroundColor')
        fg = d.locator('.lg-doc p').first.evaluate('e => getComputedStyle(e).color')
        check('26 dark mode', bg == 'rgb(30, 41, 59)' and fg != 'rgb(51, 65, 85)', (bg, fg))
        shot(d, 'customer-dark')
        c.close()
        c, l = new_page(browser, storage={'apnaghar_theme': 'light'})
        l.goto(SITE + '/terms-conditions')
        l.locator('.lg-doc').wait_for()
        check('26 light mode', l.locator('.lg-doc').evaluate('e => getComputedStyle(e).backgroundColor') == 'rgb(255, 255, 255)')
        c.close()
        c, mr = new_page(browser, storage={'apnaghar_lang': 'mr'})
        mr.goto(SITE + '/terms-conditions')
        mr.get_by_text('मंजूर भाषांतर अद्याप उपलब्ध नाही').wait_for()
        check('24 Marathi: translated interface and clearly marked English fallback', mr.get_by_text('अनुक्रमणिका').count() > 0 and 'Section 1 heading' in mr.locator('.lg-doc').inner_text())
        publish_type('terms', 'mr', '<h2>मराठी विभाग</h2><p>मराठी चाचणी मजकूर</p>')
        publish_type('terms', 'hi', '<h2>हिंदी खंड</h2><p>हिंदी परीक्षण पाठ</p>')
        mr.reload()
        mr.locator('.lg-doc', has_text='मराठी चाचणी मजकूर').wait_for()
        check('24 Marathi publication shown', mr.get_by_text('मंजूर भाषांतर अद्याप उपलब्ध नाही').count() == 0)
        shot(mr, 'customer-marathi')
        c.close()
        c, hi = new_page(browser, storage={'apnaghar_lang': 'hi'})
        hi.goto(SITE + '/terms-conditions')
        hi.locator('.lg-doc', has_text='हिंदी परीक्षण पाठ').wait_for()
        check('24 Hindi publication shown with Hindi interface', hi.get_by_text('विषय सूची').count() > 0)
        c.close()

    step('customer mobile / dark / languages', customer_mobile_dark_lang)

    def open_signup(s):
        s.goto(SITE + '/')
        s.get_by_role('button', name=re.compile(r'^\s*Login\s*$')).first.click()
        dialog = s.get_by_role('dialog')
        dialog.wait_for()
        dialog.get_by_role('button', name='Sign Up', exact=True).click()
        s.get_by_text('Create Your Account').first.wait_for()

    def fill_signup(s, email, mobile, tab):
        s.get_by_role('tab', name=tab).click()
        s.locator('#au-su-name').fill('Browser Tester')
        s.locator('#au-su-email').fill(email)
        if not s.locator('#au-su-city').get_attribute('readonly') is not None:
            s.locator('#au-su-city').fill('Pune')
        s.locator('#au-su-mobile').fill(mobile)
        if s.locator('#au-su-pw').count():
            s.locator('#au-su-pw').fill('Zr9!vq-Legal-77')
            s.locator('#au-su-pw2').fill('Zr9!vq-Legal-77')

    def otp_for(address):
        for _ in range(40):
            mails = [m for m in run(['docker', 'logs', '--since', '3m', SMTP]).stdout.split('=====MAIL=====') if address in m]
            if mails:
                msg = email_lib.message_from_string(mails[-1].strip())
                body = ' '.join((x.get_payload(decode=True) or b'').decode('utf-8', 'replace') for x in msg.walk() if not x.is_multipart())
                body = re.sub(r'<style.*?</style>|<[^>]+>|#[0-9a-fA-F]{6}', ' ', body, flags=re.S)
                found = re.findall(r'(?<!\d)(\d{4}|\d{6})(?!\d)', body)
                if found:
                    return found[0]
            time.sleep(1)
        return ''

    def email_signup():
        c, s = new_page(browser)
        open_signup(s)
        address = f'ui{int(time.time())}@legaltest.invalid'
        fill_signup(s, address, f'90002{int(time.time()) % 100000:05d}', 'Email Sign Up')
        box = s.locator('.au-consent input')
        s.locator('.lg-versions').wait_for()
        check('22 checkbox is not preselected and shows the policy versions', not box.is_checked() and 'version' in s.locator('.lg-versions').inner_text())
        s.get_by_role('button', name='Create Account').click()
        s.get_by_text('Please accept the Terms & Conditions and Privacy Policy to continue').wait_for()
        with c.expect_page() as popup:
            s.locator('.au-consent a', has_text='Terms & Conditions').click()
        tab = popup.value
        tab.wait_for_load_state()
        check('policy opens in a new tab and typed data is kept', '/terms-conditions' in tab.url and s.locator('#au-su-name').input_value() == 'Browser Tester' and not box.is_checked())
        tab.close()
        shot(s, 'customer-signup')
        box.check()
        s.get_by_role('button', name='Create Account').click()
        s.get_by_text('OTP sent to your email address.').wait_for()
        code = otp_for(address)
        s.locator('input[autocomplete="one-time-code"]').first.click()
        s.keyboard.type(code)
        verify = s.get_by_role('button', name=re.compile('^Verify'))
        if verify.count() and verify.first.is_enabled():
            verify.first.click()
        user = None
        for _ in range(30):
            user = db.users.find_one({'email': address})
            if user and db.legal_acceptances.count_documents({'user_id': str(user['_id'])}) == 2:
                break
            s.wait_for_timeout(1000)          # (time.sleep would stall the intercepted requests)
        check('22 e-mail sign up in the browser creates the account and both acceptances', user and db.legal_acceptances.count_documents({'user_id': str(user['_id']), 'acceptance_method': 'email_signup'}) == 2, (code, bool(user)))
        c.close()
        return user

    def mobile_signup():
        c, s = new_page(browser)
        number = f'90003{int(time.time()) % 100000:05d}'
        sent = {}

        def fake_sms(route):          # no SMS provider in the test stack: store the code the way the real route would
            sent['body'] = route.request.post_data_json
            db.users.insert_one({'mobile_number': number, 'country_code': '+91', 'otp': '1234', 'status': 'Unverified', 'full_name': None, 'deleted_at': None, 'created_at': datetime.now(), 'updated_at': datetime.now()})
            route.fulfill(status=200, content_type='application/json', body='{"status":1,"message":"OTP sent successfully"}', headers={'Access-Control-Allow-Origin': SITE})

        c.route('http://localhost:8000/cust_api/generate-otp', fake_sms)
        open_signup(s)
        fill_signup(s, f'm{number}@legaltest.invalid', number, 'Mobile Sign Up')
        s.locator('.lg-versions').wait_for()
        s.locator('.au-consent input').check()
        s.get_by_role('button', name='Create Account').click()
        s.get_by_text('Verify Your Account').wait_for()
        s.locator('input[autocomplete="one-time-code"]').first.click()
        s.keyboard.type('1234')
        s.get_by_role('button', name='Verify', exact=True).click()
        user = None
        for _ in range(30):
            user = db.users.find_one({'mobile_number': number})
            if user and db.legal_acceptances.count_documents({'user_id': str(user['_id'])}) == 2:
                break
            s.wait_for_timeout(1000)          # (time.sleep would stall the intercepted requests)
        check('23 mobile sign up in the browser sends and records the acceptance', sent.get('body', {}).get('legal_acceptance', {}).get('accepted') is True and user and db.legal_acceptances.count_documents({'user_id': str(user['_id']), 'acceptance_method': 'mobile_signup'}) == 2, (sent, bool(user)))
        c.close()
        return user

    users = {}
    step('email signup', lambda: users.update(e=email_signup()))
    step('mobile signup', lambda: users.update(m=mobile_signup()))

    def reacceptance():
        uid = str(users['e']['_id'])
        publish_type('privacy', content='<h2>Privacy test two</h2><p>changed</p>', material_change=True, require_reacceptance=True)
        c, s = new_page(browser)
        c.add_init_script(f"sessionStorage.setItem('accessToken', '{uid}');")
        s.goto(SITE + '/')
        d = s.get_by_role('dialog', name='Our policies have been updated')
        d.wait_for()
        check('re-acceptance prompt appears, box unticked', not d.locator('input[type=checkbox]').is_checked())
        d.get_by_role('button', name='Accept').click()
        d.get_by_text('Please tick the box').wait_for()
        d.locator('input[type=checkbox]').check()
        shot(s, 'customer-reaccept')
        d.get_by_role('button', name='Accept').click()
        d.wait_for(state='detached')
        check('re-acceptance recorded from the browser', db.legal_acceptances.count_documents({'user_id': uid, 'acceptance_method': 'reacceptance_prompt'}) == 1)
        c.close()

    step('reacceptance', reacceptance)

    def admin_acceptance():
        page.goto(ADMIN + '/legal/acceptance')
        page.get_by_text('Browser Tester').first.wait_for()
        check('admin sees the acceptance evidence', page.locator('tbody tr').count() >= 5)
        shot(page, 'admin-acceptance')
        page.goto(ADMIN + '/legal/settings')
        page.get_by_text('Staff permissions').wait_for()
        page.get_by_label(re.compile(r'lt_staff: View$')).check()
        page.locator('tr', has_text='lt_staff').get_by_role('button', name='Save').click()
        page.get_by_text('Permissions saved.').first.wait_for()
        c2, s = new_page(browser, token=STAFF)
        s.goto(ADMIN + '/terms')
        s.locator('.ProseMirror').wait_for()
        check('18/19 view-only staff can read but not change', s.locator('.ProseMirror').get_attribute('contenteditable') == 'false' and s.get_by_role('button', name='Save Draft').count() == 0 and s.get_by_role('button', name='Publish', exact=True).count() == 0)
        c2.close()
        shot(page, 'admin-settings')

    step('admin acceptance + settings', admin_acceptance)
    browser.close()

# the plans page already logs this when the plan list is empty (reproduced on the build deployed before Legal Management)
problems = [x for x in problems if not ('/plan:' in x and "reading 'length'" in x)]
check('no new JavaScript errors in the browser console', not problems, problems[:6])
failed = [n for n, ok in results if not ok]
print(f'\n{len(results) - len(failed)}/{len(results)} passed')
if failed:
    print('FAILED:', *failed, sep='\n  ')
sys.exit(1 if failed else 0)
