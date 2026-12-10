"""Browser end-to-end tests for Contact / WhatsApp / Call on the real customer build (Edge via Playwright).

    python tests/contact/contact_stack.py up
    CONTACT_BUILD=<customer build dir> python tests/contact/e2e_contact_ui.py
    python tests/contact/contact_stack.py down

The build is served on http://localhost:18270 with its API pointed at the temporary stack (same origin). Every other request is
blocked (the live site on :4000 / :8000 can never be reached); wa.me is answered by a local stub page.
Uses the seeded customers `ui` (Contact plan, 5 views), `uinosub` (no plan) and a guest.
"""
import json
import os
import re
import sys
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import contact_stack as stack  # noqa: E402

S = json.loads((HERE / '.stack.json').read_text(encoding='utf-8'))
assert S['db'] != 'ApnaGhar', 'refusing to run against the real database'
db = MongoClient('mongodb://localhost:27017/')[S['db']]
U, P, PR = S['ids']['users'], S['ids']['properties'], S['ids']['projects']
SITE = S['site']
NUMBER_OF = {pid: n for n, pid in ((stack.PROPS[k][2], v) for k, v in P.items())}
results = []
SHOTS = HERE / 'out'
SHOTS.mkdir(exist_ok=True)


def check(name, ok, detail=''):
    results.append({'test': name, 'ok': bool(ok), 'detail': '' if ok else str(detail)[:500]})
    print(('PASS  ' if ok else 'FAIL  ') + name + ('' if ok else f'\n      -> {str(detail)[:500]}'))


def skip(name, why):
    results.append({'test': name, 'ok': None, 'detail': why})
    print(f'SKIP  {name}  ({why})')


def digits(s):
    return re.sub(r'\D', '', s or '')


def counts(user):
    d = db.counts.find_one({'user_id': U[user]}) or {}
    return d.get('free_view_count', 0) + d.get('paid_view_count', 0)


def unlocked(user):
    return {r['target_id'] for r in db.contact_unlocks.find({'user_id': U[user], 'state': 'unlocked'})}


def leaks(page, own=()):
    """Protected numbers anywhere in the page markup / attributes or in browser storage."""
    html = page.content()
    store = page.evaluate("() => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)])")
    return sorted({n for n in S['numbers'] if n not in own and (n in html or n in store)})


def guard(route):
    url = route.request.url
    if url.startswith(SITE + '/') or url.startswith(('data:', 'blob:')):
        return route.continue_()
    if url.startswith('https://wa.me/') or url.startswith('https://api.whatsapp.com/'):
        return route.fulfill(status=200, content_type='text/html', body='<html><body>wa.me stub</body></html>')
    return route.abort()          # live stack, CDNs, maps, analytics: never contacted


def context(browser, user=None, mobile=None):
    kw = dict(mobile) if mobile else {'viewport': {'width': 1440, 'height': 900}}
    ctx = browser.new_context(**kw)
    ctx.route('**/*', guard)
    if user:
        ctx.add_init_script(f"sessionStorage.setItem('accessToken', {json.dumps(U[user])});"
                            f"sessionStorage.setItem('sessionToken', {json.dumps(S['sessions'][user])});")
    return ctx


class Reveals:
    """The reveal answers a page received."""
    def __init__(self, page):
        self.items = []
        page.on('response', lambda r: self.items.append(r) if '/contact_access/reveal' in r.url else None)

    def wait(self, n, timeout=25):
        end = time.time() + timeout
        while len(self.items) < n and time.time() < end:
            time.sleep(0.2)
        return self.items[n - 1] if len(self.items) >= n else None


def login_visible(page):
    try:
        return page.get_by_role('tablist', name='Login method').is_visible()
    except Exception:     # noqa: BLE001
        return False


def toast(page, text, timeout=15000):
    loc = page.locator('.Toastify__toast', has_text=text).first
    try:
        loc.wait_for(state='visible', timeout=timeout)
        return loc
    except Exception:     # noqa: BLE001
        return None


def popup_number(page, timeout=15000):
    box = page.locator('div.fixed.inset-0').filter(has=page.locator('h2', has_text='Contact Details')).last
    try:
        box.wait_for(state='visible', timeout=timeout)
    except Exception:     # noqa: BLE001
        return None, None
    return box.locator('input').nth(1).input_value(), box


def close_popup(box):
    box.locator('button').first.click()


def cards(page, timeout=30000):
    """WhatsApp anchors of the listing cards (dashboards / profiles / wishlist share the green WhatsApp icon)."""
    wa = page.locator('a.bg-green-500')
    try:
        wa.first.wait_for(state='visible', timeout=timeout)
    except Exception:     # noqa: BLE001
        return None
    return wa


def card_parts(wa):
    card = wa.locator('xpath=ancestor::div[.//a[contains(@class,"bg-blue-500")]][1]')
    contact = card.locator('xpath=.//*[self::div or self::button][normalize-space()="Contact"]').first
    return card, contact, card.locator('a.bg-blue-500').first


def anchors_safe(page, label):
    bad = page.evaluate("""() => [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'))
                             .filter(h => /^(tel:|https?:\\/\\/(wa\\.me|api\\.whatsapp\\.com)\\/)/i.test(h))""")
    hit = [h for h in bad if any(n in digits(h) for n in S['numbers'])]
    check(f'{label}: no tel: / wa.me link carries a protected number', not hit, hit)


def expect_reveal(user, reveals, n, label, action):
    """The n-th reveal answer of this page: allowed, with the right number, charged only for a new contact."""
    r = reveals.wait(n)
    if r is None:
        check(f'{label}: reveal answered', False, 'no request')
        return None
    body = r.json()
    tid = json.loads(r.request.post_data or '{}').get('id')
    check(f'{label}: reveal allowed ({action})', r.status == 200 and body.get('status') == 1, (r.status, body))
    return body, tid


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', args=['--disable-features=LocalNetworkAccessChecks'])
        phone = pw.devices['Pixel 7']
        try:
            # ------------------------------------------------------------------------ A guest: log in first, then the click resumes
            ctx = context(browser)
            page = ctx.new_page()
            page.goto(SITE + '/property', wait_until='domcontentloaded')
            wa = cards(page)
            if wa is None:
                check('A guest /property: listing cards rendered', False, 'no cards')
            else:
                check('A guest /property: listing cards rendered', True)
                check('A guest /property: no protected number in page or storage', not leaks(page), leaks(page))
                anchors_safe(page, 'A guest /property')
                card, contact, call = card_parts(wa.first)
                reveals = Reveals(page)
                with ctx.expect_page(timeout=3000) as maybe:
                    try:
                        wa.first.click()
                    except Exception:     # noqa: BLE001
                        pass
                    page.wait_for_timeout(1500)
                    try:
                        maybe.value
                        opened = True
                    except Exception:     # noqa: BLE001
                        opened = False
                check('A guest WhatsApp: login opens, nothing else', login_visible(page) and not opened and not reveals.items, (login_visible(page), opened))
                check('A guest WhatsApp: "Please log in" message', toast(page, 'Please log in to view contact details.') is not None)
                pend = json.loads(page.evaluate("() => sessionStorage.getItem('contactAccess.pending') || 'null'") or 'null')
                check('A guest WhatsApp: the click is kept for after login', pend and pend.get('action') == 'whatsapp' and pend.get('path') == '/property', pend)
                for el, name in ((contact, 'contact'), (call, 'call')):
                    page.reload(wait_until='domcontentloaded')          # closes the login window
                    cards(page)
                    check(f'A guest {name}: login window closed after reload', not login_visible(page))
                    el.click(timeout=10000)
                    page.wait_for_timeout(1000)
                    pend = json.loads(page.evaluate("() => sessionStorage.getItem('contactAccess.pending') || 'null'") or 'null')
                    check(f'A guest {name.title()}: login asked, no reveal, click kept', login_visible(page) and not reveals.items
                          and pend and pend.get('action') == name, (login_visible(page), len(reveals.items), pend))
                # the login itself (OTP / password) reloads the page; simulate its result and reload
                before, had = counts('ui'), unlocked('ui')
                page.evaluate("""([id, tok]) => { sessionStorage.setItem('accessToken', id); sessionStorage.setItem('sessionToken', tok);
                                  sessionStorage.setItem('contactAccess.pending', JSON.stringify({...JSON.parse(sessionStorage.getItem('contactAccess.pending')), action: 'whatsapp'})); }""",
                              [U['ui'], S['sessions']['ui']])
                reveals = Reveals(page)
                page.reload(wait_until='domcontentloaded')
                got = expect_reveal('ui', reveals, 1, 'A after login: the WhatsApp click resumes', 'whatsapp')
                t = toast(page, 'Tap here to open the WhatsApp chat.')
                check('A after login: a tap opens the chat (no popup without a click)', t is not None)
                if got and t is not None:
                    body, tid = got
                    with ctx.expect_page() as pop:
                        t.click()
                    url = pop.value.url
                    want = digits(NUMBER_OF.get(tid, ''))[-10:]
                    check('A after login: wa.me opens with the authorised number and the greeting',
                          url.startswith('https://wa.me/91' + want) and 'text=Hello' in url, url)
                    check('A after login: one view charged (new contact)', counts('ui') == before - (0 if tid in had else 1), (before, counts('ui')))
                check('A after login: pending click cleared', page.evaluate("() => sessionStorage.getItem('contactAccess.pending')") is None)
            ctx.close()

            # ------------------------------------------------------------------------ B no plan: goes to the plans page
            ctx = context(browser, 'uinosub')
            page = ctx.new_page()
            page.goto(SITE + '/property', wait_until='domcontentloaded')
            wa = cards(page)
            if wa is not None:
                own = {stack.USERS['uinosub'][1]}
                check('B no plan /property: no protected number in page or storage', not leaks(page, own), leaks(page, own))
                card, contact, call = card_parts(wa.first)
                reveals = Reveals(page)
                contact.click()
                r = reveals.wait(1)
                check('B no plan Contact: refused by the server (403 no_subscription)', r is not None and r.status == 403 and r.json().get('code') == 'no_subscription',
                      r and (r.status, r.text()[:200]))
                check('B no plan Contact: message shown', toast(page, 'Please purchase a subscription to access contact details.') is not None)
                try:
                    page.wait_for_url('**/dashboard', timeout=15000)
                    moved = True
                except Exception:     # noqa: BLE001
                    moved = False
                check('B no plan Contact: redirected to the subscription plans page', moved, page.url)
                ret = json.loads(page.evaluate("() => sessionStorage.getItem('contactAccess.returnTo') || 'null'") or 'null')
                check('B no plan: the listing page is remembered for after the purchase', ret and ret.get('path') == '/property', ret)
                check('B no plan: still no number anywhere', not leaks(page, own), leaks(page, own))
                for idx, name in ((0, 'WhatsApp'), (1, 'Call')):
                    page.goto(SITE + '/property', wait_until='domcontentloaded')
                    wa = cards(page)
                    card, contact, call = card_parts(wa.first)
                    with ctx.expect_page(timeout=4000) as maybe:
                        (wa.first if name == 'WhatsApp' else call).click()
                        try:
                            page.wait_for_url('**/dashboard', timeout=12000)
                            moved = True
                        except Exception:     # noqa: BLE001
                            moved = False
                        try:
                            maybe.value
                            opened = True
                        except Exception:     # noqa: BLE001
                            opened = False
                    check(f'B no plan {name}: no chat / dialler, redirected to plans', moved and not opened, (moved, opened, page.url))
            else:
                check('B no plan /property: cards rendered', False)
            ctx.close()

            # ------------------------------------------------------------------------ C plan holder on the listing cards
            ctx = context(browser, 'ui')
            page = ctx.new_page()
            page.goto(SITE + '/property', wait_until='domcontentloaded')
            wa = cards(page)
            own = {stack.USERS['ui'][1]}
            if wa is not None and wa.count() >= 3:
                check('C plan /property: no number before any click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, 'C plan /property')
                reveals = Reveals(page)
                card, contact, call = card_parts(wa.nth(1))
                before, had = counts('ui'), unlocked('ui')
                contact.click()
                got = expect_reveal('ui', reveals, 1, 'C Contact', 'contact')
                num, box = popup_number(page)
                if got:
                    body, tid = got
                    check('C Contact: the Contact Details popup shows the number', num and digits(num).endswith(digits(NUMBER_OF[tid])[-10:]), num)
                    check('C Contact: charged once for a new contact', counts('ui') == before - (0 if tid in had else 1), (before, counts('ui')))
                    check('C Contact: "contact views left" message', toast(page, 'contact view') is not None)
                    if box:
                        close_popup(box)
                    after_first = counts('ui')
                    with ctx.expect_page() as pop:
                        wa.nth(1).click()
                    url = pop.value.url
                    pop.value.close()
                    check('C WhatsApp same card: wa.me with the same number', url.startswith('https://wa.me/91' + digits(NUMBER_OF[tid])[-10:]), url)
                    call.click()
                    num2, box2 = popup_number(page)
                    check('C Call on a computer: number shown in the popup (no dialler)', num2 == num, (num, num2))
                    if box2:
                        close_popup(box2)
                    check('C WhatsApp + Call on the same contact: no further charge', counts('ui') == after_first, (after_first, counts('ui')))
                    check('C after reveals: number not kept in browser storage', not page.evaluate(
                        "(n) => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)]).includes(n)", digits(NUMBER_OF[tid])[-10:]))
                # repeated clicks on a new contact
                n0, before, had = len(reveals.items), counts('ui'), unlocked('ui')
                pages_before = len(ctx.pages)
                target = wa.nth(2)
                page.evaluate("(el) => { for (let i = 0; i < 6; i++) el.click(); }", target.element_handle())
                page.wait_for_timeout(4000)
                sent = len(reveals.items) - n0
                check('11 six rapid clicks on WhatsApp: one request', sent == 1, sent)
                if sent:
                    tid = json.loads(reveals.items[n0].request.post_data).get('id')
                    check('11 six rapid clicks: charged at most once', before - counts('ui') == (0 if tid in had else 1), (before, counts('ui')))
                check('11 six rapid clicks: at most one chat opened', len(ctx.pages) - pages_before <= 1, len(ctx.pages) - pages_before)
                for p in ctx.pages[1:]:
                    p.close()
                page.screenshot(path=str(SHOTS / 'ui_property_cards.png'))
            else:
                check('C plan /property: at least 3 cards rendered', False, wa and wa.count())

            # the same rule on every page that shows the buttons
            def details(path, label, button, kind_number):
                page.goto(SITE + path, wait_until='domcontentloaded')
                try:
                    page.get_by_text(button, exact=False).first.wait_for(state='visible', timeout=30000)
                except Exception:     # noqa: BLE001
                    check(f'{label}: "{button}" shown', False, page.url)
                    return
                check(f'{label}: no protected number before the click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, label)
                reveals = Reveals(page)
                before = counts('ui')
                page.get_by_text(button, exact=False).first.click()
                r = reveals.wait(1)
                num, box = popup_number(page)
                check(f'{label}: "{button}" reveals the authorised number', r is not None and r.status == 200 and num and digits(num).endswith(kind_number),
                      (r and r.status, num))
                if box:
                    close_popup(box)
                check(f'{label}: no number left in storage', not page.evaluate(
                    "(n) => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)]).includes(n)", kind_number))
                return before

            details(f"/propertydetails/{P['p4']}", 'Property details', 'Contact Details', '9876543213')
            details(f"/projectdetail/{PR['pr1']}", 'Project details', 'Contact Details', '9876543230')
            details(f"/agentdetail/{U['agent']}", 'Agent profile', 'Contact Agent', '9822233344')
            details(f"/projectbuilder/{U['owner']}", 'Builder profile', 'Contact Builder', '9811122233')

            # agent profile listing cards
            page.goto(SITE + f"/agentdetail/{U['agent']}", wait_until='domcontentloaded')
            wa = cards(page, 20000)
            if wa is not None:
                reveals = Reveals(page)
                with ctx.expect_page() as pop:
                    wa.first.click()
                check('Agent profile card WhatsApp: wa.me with the listing number', pop.value.url.startswith('https://wa.me/919876543221'), pop.value.url)
                pop.value.close()
            else:
                skip('Agent profile card WhatsApp', 'no listing card rendered')

            # wishlist (Dashboard > My Favourites)
            page.goto(SITE + '/dashboard', wait_until='domcontentloaded')
            try:
                page.get_by_text('My Favourites', exact=True).first.click(timeout=30000)
                wa = page.locator('a[aria-label="WhatsApp owner"]')
                wa.first.wait_for(state='visible', timeout=30000)
                check('Wishlist: no protected number before a click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, 'Wishlist')
                with ctx.expect_page() as pop:
                    wa.first.click()
                url = pop.value.url
                pop.value.close()
                check('Wishlist WhatsApp: wa.me with a wishlist listing number', url.startswith('https://wa.me/9198765432'), url)
                page.locator('a[aria-label="Call owner"]').first.click()
                num, box = popup_number(page)
                check('Wishlist Call on a computer: number in the popup', num is not None and num.startswith('+91 98765'), num)
                if box:
                    close_popup(box)
            except Exception as e:     # noqa: BLE001
                check('Wishlist: WhatsApp / Call shown', False, e)

            # the other dashboards (search, advisor, featured, recommended, city-wise): same cards, same rule
            for path in ('/searchdashboard', '/advisordashboard', '/featuredDashboard', '/recommendedpropertiesDashboard', '/citywiseproperties/QA%20City'):
                page.goto(SITE + path, wait_until='domcontentloaded')
                wa = cards(page, 20000)
                if wa is None:
                    skip(f'{path} cards', 'no card rendered for this page with the test data')
                    continue
                check(f'{path}: no protected number before a click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, path)
                reveals = Reveals(page)
                with ctx.expect_page() as pop:
                    wa.first.click()
                url = pop.value.url
                pop.value.close()
                r = reveals.wait(1)
                check(f'{path} WhatsApp: authorised by the server, then wa.me', r is not None and r.status == 200 and url.startswith('https://wa.me/'), (r and r.status, url))
            ctx.close()

            # ------------------------------------------------------------------------ D phone: Call opens the dialler
            ctx = context(browser, 'ui', phone)
            page = ctx.new_page()
            navs = []
            cdp = ctx.new_cdp_session(page)
            cdp.send('Page.enable')
            cdp.on('Page.frameRequestedNavigation', lambda e: navs.append(e.get('url')))
            page.goto(SITE + '/property', wait_until='domcontentloaded')
            wa = cards(page)
            if wa is not None:
                card, contact, call = card_parts(wa.nth(1))
                reveals = Reveals(page)
                call.scroll_into_view_if_needed()
                call.tap()
                r = reveals.wait(1)
                page.wait_for_timeout(1500)
                tel = [u for u in navs if str(u).startswith('tel:')]
                num, box = popup_number(page, 2000)
                check('D phone Call: server authorises, then tel: (no popup)', r is not None and r.status == 200 and box is None
                      and (not tel or tel[0] == r.json().get('tel') and tel[0].startswith('tel:+91')), (r and r.status, tel, num))
                if not tel:
                    skip('D phone Call: tel: navigation observed', 'headless Edge does not report external-protocol navigations')
                else:
                    check('D phone Call: tel: navigation with the authorised number', True)
            ctx.close()
        finally:
            browser.close()


if __name__ == '__main__':
    stack.Site.build = Path(os.environ['CONTACT_BUILD'])
    server = ThreadingHTTPServer(('localhost', 18270), stack.Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        run()
    finally:
        server.shutdown()
    failed = [x for x in results if x['ok'] is False]
    skipped = [x for x in results if x['ok'] is None]
    (HERE / 'out' / 'ui_results.json').write_text(json.dumps(results, indent=1), encoding='utf-8')
    print(f'\n{sum(1 for x in results if x["ok"])} passed, {len(failed)} failed, {len(skipped)} skipped')
    sys.exit(1 if failed else 0)
