"""Browser end-to-end tests for Contact / WhatsApp / Call on the real customer build (Edge via Playwright).

Isolated stack (temporary database, build served on :18270):
    python tests/contact/contact_stack.py up
    CONTACT_BUILD=<customer build dir> python tests/contact/e2e_contact_ui.py
    python tests/contact/contact_stack.py down

Running stack (the deployed site on :4000 and API on :8000, QA customers / listings in the live database):
    python tests/contact/live_fixtures.py seed
    CONTACT_STATE=.live.json python tests/contact/e2e_contact_ui.py
    python tests/contact/live_fixtures.py clean

Only the site and its API are reachable from the browser (every other request is blocked); wa.me is answered by a local stub page.
Only QA customers act, and only cards that show a QA listing ("QA Listing <name>") are ever clicked: on the live site every other
card is a real listing and is only looked at (no number in the page, the storage or any tel: / wa.me link).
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

S = json.loads((HERE / os.environ.get('CONTACT_STATE', '.stack.json')).read_text(encoding='utf-8'))
LIVE = bool(S.get('live'))
QA = '6f00000000'
assert S['db'] != 'ApnaGhar' or (LIVE and all(v.startswith(QA) for t in S['ids'].values() for v in t.values())), \
    'refusing to run against the real database without the QA fixtures (live_fixtures.py seed)'
db = MongoClient('mongodb://localhost:27017/')[S['db']]
U, P, PR = S['ids']['users'], S['ids']['properties'], S['ids']['projects']
NAME_OF = {v: k for k, v in P.items()}
SITE = S['site']
API = S.get('api') or SITE
ORIGINS = tuple({SITE + '/', API + '/'})
NUMBER_OF = S.get('listing_numbers') or {v: stack.PROPS[k][2] for k, v in P.items()}
REAL = S.get('real_numbers') or []
CITY = 'QA City'
ORDINARY = re.compile(r'^(p[1-6]|r\d|c_[a-z]+|p_agent|p_lead0|p_cc)$')   # QA listings whose number is an ordinary Indian mobile
results, CONSOLE = [], []
SHOTS = HERE / 'out'
SHOTS.mkdir(exist_ok=True)
TAG = 'live' if LIVE else 'isolated'


def check(name, ok, detail=''):
    results.append({'test': name, 'ok': bool(ok), 'detail': '' if ok else str(detail)[:500]})
    print(('PASS  ' if ok else 'FAIL  ') + name + ('' if ok else f'\n      -> {str(detail)[:500]}'), flush=True)


def skip(name, why):
    results.append({'test': name, 'ok': None, 'detail': why})
    print(f'SKIP  {name}  ({why})', flush=True)


def digits(s):
    return re.sub(r'\D', '', s or '')


def counts(user):
    d = db.counts.find_one({'user_id': U[user]}) or {}
    return d.get('free_view_count', 0) + d.get('paid_view_count', 0)


def unlocked(user):
    return {r['target_id'] for r in db.contact_unlocks.find({'user_id': U[user], 'state': 'unlocked'})}


def own_of(user):
    n = (S.get('own') or {}).get(user) or (stack.USERS[user][1] if user in stack.USERS else '')
    return {n} if n else set()


def leaks(page, own=()):
    """Protected numbers (QA ones, and on the live site the real ones, reported masked) anywhere in the markup or browser storage."""
    html = page.content()
    store = page.evaluate("() => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)])")
    qa = {n for n in S['numbers'] if n not in own and (n in html or n in store)}
    real = {'real ...' + n[-2:] for n in REAL if n not in own and (n in html or n in store)}
    return sorted(qa | real)


def guard(route):
    url = route.request.url
    if '/cust_api/get_nearby_places' in url:
        return route.abort()      # public map servers: unrelated to contact access and slow
    if url.startswith(ORIGINS) or url.startswith(('data:', 'blob:')):
        return route.continue_()
    if url.startswith(('https://wa.me/', 'https://api.whatsapp.com/')):
        return route.fulfill(status=200, content_type='text/html', body='<html><body>wa.me stub</body></html>')
    return route.abort()          # CDNs, maps, analytics, anything else: never contacted


def watch(page):
    def failed(r):
        if r.url.startswith(ORIGINS) and 'get_nearby_places' not in r.url:     # the site's own requests only (others are blocked on purpose)
            CONSOLE.append({'page': page.url, 'type': 'requestfailed', 'text': f'{r.failure} {r.method} {r.url[:200]}'})
    page.on('console', lambda m: CONSOLE.append({'page': page.url, 'type': 'console', 'text': m.text[:300]}) if m.type == 'error' else None)
    page.on('pageerror', lambda e: CONSOLE.append({'page': page.url, 'type': 'pageerror', 'text': str(e)[:300]}))
    page.on('requestfailed', failed)


def context(browser, user=None, mobile=None):
    kw = dict(mobile) if mobile else {'viewport': {'width': 1440, 'height': 900}}
    ctx = browser.new_context(**kw)
    ctx.route('**/*', guard)
    ctx.on('page', watch)
    script = f"sessionStorage.setItem('cityName', {json.dumps(CITY)});"
    if user:
        script += (f"sessionStorage.setItem('accessToken', {json.dumps(U[user])});"
                   f"sessionStorage.setItem('sessionToken', {json.dumps(S['sessions'][user])});")
    ctx.add_init_script(script)
    return ctx


class Reveals:
    """The reveal answers a page received."""
    def __init__(self, page):
        self.items, self.page = [], page
        page.on('response', lambda r: self.items.append(r) if '/contact_access/reveal' in r.url else None)

    def wait(self, n, timeout=30):
        end = time.time() + timeout
        while len(self.items) < n and time.time() < end:
            self.page.wait_for_timeout(200)       # not time.sleep: sync Playwright only delivers events inside its own calls
        return self.items[n - 1] if len(self.items) >= n else None


def body_of(r):
    try:
        return r.json()
    except Exception:     # noqa: BLE001
        return {}


def target_of(r):
    return json.loads(r.request.post_data or '{}').get('id') if r is not None else None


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


def new_tab_url(ctx, action, timeout=20000):
    """URL of the tab a click opens (None when no tab opens)."""
    try:
        with ctx.expect_page(timeout=timeout) as pop:
            action()
        tab = pop.value
        try:
            tab.wait_for_load_state('commit', timeout=10000)
        except Exception:     # noqa: BLE001
            pass
        url = tab.url
        tab.close()
        return url
    except Exception:     # noqa: BLE001
        return None


def to_dashboard(page, timeout=15000):
    try:
        page.wait_for_url('**/dashboard', timeout=timeout)
        return True
    except Exception:     # noqa: BLE001
        return False


def goto_state(page, path, state):
    """A page as the site's own links open it: React Router state travels with the navigation (a direct visit has none)."""
    page.goto(SITE + '/about', wait_until='domcontentloaded')
    page.evaluate("""([path, state]) => { window.history.pushState({key: 'qa' + Date.now(), state}, '', path);
                     window.dispatchEvent(new PopStateEvent('popstate', {state: window.history.state})); }""", [path, state])


def goto_listings(page, ptype='Buy'):
    goto_state(page, '/property', {'propertyType': ptype, 'cityName': CITY})


def listing_cards(page, ptype='Buy'):
    """named_cards() of the /property page; opened once more when no QA card shows (a cold first search on the live site is slow)."""
    goto_listings(page, ptype)
    found = named_cards(page, 45000)
    if not found:
        goto_listings(page, ptype)
        found = named_cards(page, 45000)
    return found


def cards(page, timeout=30000, selector='a.bg-green-500'):
    """WhatsApp anchors of the listing cards (dashboards / profiles / wishlist share the green WhatsApp icon)."""
    wa = page.locator(selector)
    try:
        wa.first.wait_for(state='visible', timeout=timeout)
    except Exception:     # noqa: BLE001
        return None
    return wa


# The QA listing a card shows: walk up from its WhatsApp anchor until the listing name ("QA Listing <name>", a text node of the card)
# appears; stop as soon as the block holds a second WhatsApp anchor (that is the list, not the card: no QA name in this card).
NAME_JS = """([a, sel]) => {
  for (let el = a.parentElement; el; el = el.parentElement) {
    if (el.querySelectorAll(sel).length > 1) return null;
    const w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let t = w.nextNode(); t; t = w.nextNode()) {
      const m = t.nodeValue.match(/QA Listing ([A-Za-z0-9_]+)/);
      if (m) return m[1];
    }
  }
  return null;
}"""


def named_cards(page, timeout=30000, selector='a.bg-green-500'):
    """{QA listing name: WhatsApp anchor of its card}, in page order. Cards of other (real) listings are left out."""
    wa = cards(page, timeout, selector)
    out = {}
    if wa is None:
        return out
    for i in range(min(wa.count(), 60)):
        try:
            if wa.nth(i).evaluate("e => !!e.closest('.slick-cloned, [aria-hidden=\"true\"]')"):
                continue        # a carousel's hidden copy of a card: the visible original follows
            name = page.evaluate(NAME_JS, [wa.nth(i).element_handle(timeout=5000), selector])
        except Exception:     # noqa: BLE001
            name = None
        if name and name not in out:
            out[name] = wa.nth(i)
    return out


def ordinary(found, skip_names=()):
    """(name, WhatsApp anchor) of the QA cards whose listing number is an ordinary Indian mobile (what the number checks expect)."""
    return [(n, a) for n, a in found.items() if ORDINARY.match(n) and n not in skip_names]


def card_parts(wa):
    card = wa.locator('xpath=ancestor::div[.//a[contains(@class,"bg-blue-500")]][1]')
    contact = card.locator('xpath=.//*[self::div or self::button][normalize-space()="Contact"]').first
    return card, contact, card.locator('a.bg-blue-500').first


def anchors_safe(page, label):
    bad = page.evaluate("""() => [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href'))
                             .filter(h => /^(tel:|https?:\\/\\/(wa\\.me|api\\.whatsapp\\.com)\\/)/i.test(h))""")
    hit = [h for h in bad if any(n in digits(h) for n in list(S['numbers']) + list(REAL))]
    check(f'{label}: no tel: / wa.me link carries a protected number', not hit, ['...' + digits(h)[-2:] for h in hit])


def expect_reveal(reveals, n, label, action):
    """The n-th reveal answer of this page: allowed by the server."""
    r = reveals.wait(n)
    if r is None:
        check(f'{label}: reveal answered', False, 'no request')
        return None
    body = body_of(r)
    check(f'{label}: reveal allowed ({action})', r.status == 200 and body.get('status') == 1, (r.status, body))
    return body, target_of(r)


def wants(tid):
    return '91' + digits(NUMBER_OF.get(tid, ''))[-10:]


def pending(page):
    return json.loads(page.evaluate("() => sessionStorage.getItem('contactAccess.pending') || 'null'") or 'null')


def run():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', args=['--disable-features=LocalNetworkAccessChecks'])
        phone = pw.devices['Pixel 7']
        try:
            # ------------------------------------------------------------------------ A guest: log in first, then the click resumes
            ctx = context(browser)
            page = ctx.new_page()
            picks = ordinary(listing_cards(page))
            if not picks:
                check('A guest /property: QA listing cards rendered', False, 'no cards')
            else:
                check('A guest /property: QA listing cards rendered', True)
                check('A guest /property: no protected number in page or storage', not leaks(page), leaks(page))
                anchors_safe(page, 'A guest /property')
                name0, wa0 = picks[0]
                reveals = Reveals(page)
                pages_before = len(ctx.pages)          # no expect_page(): it raises when, as expected here, no tab opens
                try:
                    wa0.click()
                except Exception:     # noqa: BLE001
                    pass
                page.wait_for_timeout(2500)
                opened = len(ctx.pages) > pages_before
                check('A guest WhatsApp: login opens, nothing else', login_visible(page) and not opened and not reveals.items, (login_visible(page), opened))
                check('A guest WhatsApp: "Please log in" message', toast(page, 'Please log in to view contact details.') is not None)
                pend = pending(page)
                check('A guest WhatsApp: the click is kept for after login', pend and pend.get('action') == 'whatsapp' and pend.get('path') == '/property', pend)
                for name in ('contact', 'call'):
                    page.reload(wait_until='domcontentloaded')          # closes the login window
                    again = named_cards(page).get(name0)
                    check(f'A guest {name}: login window closed after reload', not login_visible(page))
                    if again is None:
                        check(f'A guest {name.title()}: card {name0} shown again', False)
                        continue
                    _, contact, call = card_parts(again)
                    (contact if name == 'contact' else call).click(timeout=10000)
                    page.wait_for_timeout(1000)
                    pend = pending(page)
                    check(f'A guest {name.title()}: login asked, no reveal, click kept', login_visible(page) and not reveals.items
                          and pend and pend.get('action') == name, (login_visible(page), len(reveals.items), pend))
                # the login itself (OTP / password) reloads the page; simulate its result and reload
                before, had = counts('ui'), unlocked('ui')
                page.evaluate("""([id, tok]) => { sessionStorage.setItem('accessToken', id); sessionStorage.setItem('sessionToken', tok);
                                  sessionStorage.setItem('contactAccess.pending', JSON.stringify({...JSON.parse(sessionStorage.getItem('contactAccess.pending')), action: 'whatsapp'})); }""",
                              [U['ui'], S['sessions']['ui']])
                reveals = Reveals(page)
                page.reload(wait_until='domcontentloaded')
                got = expect_reveal(reveals, 1, 'A after login: the WhatsApp click resumes', 'whatsapp')
                t = toast(page, 'Tap here to open the WhatsApp chat.')
                check('A after login: a tap opens the chat (no popup without a click)', t is not None)
                if got:
                    body, tid = got
                    check('A after login: the resumed click is for the card clicked as a guest', NAME_OF.get(tid) == name0, (NAME_OF.get(tid), name0))
                    if t is not None:
                        url = new_tab_url(ctx, t.click) or ''
                        check('A after login: wa.me opens with the authorised number and the greeting',
                              url.startswith('https://wa.me/' + wants(tid)) and 'text=Hello' in url, url)
                    check('A after login: one view charged (new contact)', counts('ui') == before - (0 if tid in had else 1), (before, counts('ui')))
                check('A after login: pending click cleared', page.evaluate("() => sessionStorage.getItem('contactAccess.pending')") is None)
            ctx.close()

            # ------------------------------------------------------------------------ B no plan: goes to the plans page
            ctx = context(browser, 'uinosub')
            page = ctx.new_page()
            goto_listings(page)
            picks = ordinary(named_cards(page))
            own = own_of('uinosub')
            if picks:
                check('B no plan /property: no protected number in page or storage', not leaks(page, own), leaks(page, own))
                _, contact, call = card_parts(picks[0][1])
                reveals = Reveals(page)
                contact.click()
                r = reveals.wait(1)
                check('B no plan Contact: refused by the server (403 no_subscription)', r is not None and r.status == 403 and body_of(r).get('code') == 'no_subscription',
                      r and (r.status, r.text()[:200]))
                check('B no plan Contact: message shown', toast(page, 'Please purchase a subscription to access contact details.') is not None)
                moved = to_dashboard(page)
                check('B no plan Contact: redirected to the subscription plans page', moved, page.url)
                try:
                    page.get_by_text('All Plans', exact=False).first.wait_for(state='visible', timeout=20000)
                    plans_shown = True
                except Exception:     # noqa: BLE001
                    plans_shown = False
                check('B no plan: the Subscriptions section (plans list) is what opens', plans_shown, page.url)
                ret = json.loads(page.evaluate("() => sessionStorage.getItem('contactAccess.returnTo') || 'null'") or 'null')
                check('B no plan: the listing page is remembered for after the purchase', ret and ret.get('path') == '/property', ret)
                check('B no plan: still no number anywhere', not leaks(page, own), leaks(page, own))
                for name in ('WhatsApp', 'Call'):
                    goto_listings(page)
                    picks = ordinary(named_cards(page))
                    if not picks:
                        check(f'B no plan {name}: QA cards rendered', False)
                        continue
                    wa0 = picks[0][1]
                    _, contact, call = card_parts(wa0)
                    reveals = Reveals(page)
                    pages_before = len(ctx.pages)
                    (wa0 if name == 'WhatsApp' else call).click()
                    moved = to_dashboard(page)
                    page.wait_for_timeout(1000)
                    opened = len(ctx.pages) > pages_before
                    r = reveals.items[0] if reveals.items else None
                    check(f'B no plan {name}: refused by the server, no chat / dialler, redirected to plans',
                          moved and not opened and r is not None and r.status == 403, (moved, opened, r and r.status, page.url))
            else:
                check('B no plan /property: QA cards rendered', False)
            ctx.close()

            # ------------------------------------------------------------------------ C plan holder on the listing cards
            ctx = context(browser, 'ui')
            page = ctx.new_page()
            goto_listings(page)
            picks = ordinary(named_cards(page))
            own = own_of('ui')
            if len(picks) >= 2:
                check('C plan /property: no number before any click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, 'C plan /property')
                reveals = Reveals(page)
                wa1 = picks[0][1]
                card, contact, call = card_parts(wa1)
                before, had = counts('ui'), unlocked('ui')
                contact.click()
                got = expect_reveal(reveals, 1, 'C Contact', 'contact')
                num, box = popup_number(page)
                if got:
                    body, tid = got
                    check('C Contact: the Contact Details popup shows the number', num and digits(num).endswith(digits(NUMBER_OF[tid])[-10:]), num)
                    check('C Contact: charged once for a new contact', counts('ui') == before - (0 if tid in had else 1), (before, counts('ui')))
                    check('C Contact: "contact views left" message', (tid in had) or toast(page, 'contact view') is not None)
                    if box:
                        close_popup(box)
                    after_first = counts('ui')
                    url = new_tab_url(ctx, wa1.click) or ''
                    check('C WhatsApp same card: wa.me with the same number', url.startswith('https://wa.me/' + wants(tid)), url)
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
                target = picks[1][1]
                page.evaluate("(el) => { for (let i = 0; i < 6; i++) el.click(); }", target.element_handle())
                page.wait_for_timeout(4000)
                sent = len(reveals.items) - n0
                check('11 six rapid clicks on WhatsApp: one request', sent == 1, sent)
                if sent:
                    tid = target_of(reveals.items[n0])
                    check('11 six rapid clicks: charged at most once', before - counts('ui') == (0 if tid in had else 1), (before, counts('ui')))
                check('11 six rapid clicks: at most one chat opened', len(ctx.pages) - pages_before <= 1, len(ctx.pages) - pages_before)
                for p in ctx.pages[1:]:
                    p.close()
                page.screenshot(path=str(SHOTS / f'ui_property_cards_{TAG}.png'))

                # map popup on the same page: a preview without any contact entry point or number
                marker = page.locator('.leaflet-marker-icon[title^="QA Listing"]').first
                try:
                    marker.wait_for(state='attached', timeout=20000)
                    marker.dispatch_event('click')      # the QA markers have a zero-size box, which Playwright counts as off-screen
                    pop = page.locator('.agm-popup').first
                    pop.wait_for(state='visible', timeout=15000)
                    html = pop.inner_html()
                    hit = [n for n in list(S['numbers']) + list(REAL) if n in html]
                    check('Map popup: opens with the listing preview', 'View Property Details' in pop.inner_text(), pop.inner_text()[:120])
                    check('Map popup: no number, no tel: / wa.me link in the popup', not hit and 'tel:' not in html and 'wa.me' not in html, len(hit))
                except Exception as e:     # noqa: BLE001
                    check('Map popup: a QA marker can be opened', False, str(e)[:200])
            else:
                check('C plan /property: at least 2 QA cards rendered', False, len(picks))

            # the same rule on every page that shows the buttons
            def details(path, label, button, kind_number):
                page.goto(SITE + path, wait_until='domcontentloaded')
                try:
                    page.get_by_text(button, exact=False).filter(visible=True).first.wait_for(state='visible', timeout=30000)
                except Exception:     # noqa: BLE001
                    check(f'{label}: "{button}" shown', False, page.url)
                    return
                check(f'{label}: no protected number before the click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, label)
                reveals = Reveals(page)
                page.get_by_text(button, exact=False).filter(visible=True).first.click()
                r = reveals.wait(1)
                num, box = popup_number(page)
                check(f'{label}: "{button}" reveals the authorised number', r is not None and r.status == 200 and num and digits(num).endswith(kind_number),
                      (r and r.status, num))
                if box:
                    close_popup(box)
                check(f'{label}: no number left in storage', not page.evaluate(
                    "(n) => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage)]).includes(n)", kind_number))

            details(f"/propertydetails/{P['p4']}", 'Property details', 'Contact Details', '9876543213')
            details(f"/projectdetail/{PR['pr1']}", 'Project details', 'Contact Details', '9876543230')
            details(f"/agentdetail/{U['agent']}", 'Agent profile', 'Contact Agent', '9822233344')
            details(f"/projectbuilder/{U['owner']}", 'Builder profile', 'Contact Builder', '9811122233')

            # similar / recommended listings under a property's details (WhatsApp + Call of other listings): QA ones only
            page.goto(SITE + f"/propertydetails/{P['p2']}", wait_until='domcontentloaded')
            sim = ordinary(named_cards(page, 30000, 'a[aria-label="WhatsApp"]'))
            if sim:
                anchors_safe(page, 'Similar properties')
                reveals = Reveals(page)
                url = new_tab_url(ctx, sim[0][1].click) or ''
                r = reveals.wait(1)
                check('Similar properties WhatsApp: authorised by the server, then wa.me with that listing number',
                      r is not None and r.status == 200 and url.startswith('https://wa.me/' + wants(target_of(r))), (r and r.status, url))
            else:
                check('Similar properties: no protected number in the page', not leaks(page, own), leaks(page, own))
                skip('Similar properties WhatsApp', 'no QA listing among the similar cards')

            # agent profile listing cards
            page.goto(SITE + f"/agentdetail/{U['agent']}", wait_until='domcontentloaded')
            found = named_cards(page, 20000)
            if 'p_agent' in found:
                url = new_tab_url(ctx, found['p_agent'].click) or ''
                check('Agent profile card WhatsApp: wa.me with the listing number', url.startswith('https://wa.me/919876543221'), url)
            else:
                skip('Agent profile card WhatsApp', f'listing card not rendered ({list(found)})')

            # wishlist (Dashboard > My Favourites): only QA favourites belong to the QA customer
            page.goto(SITE + '/dashboard', wait_until='domcontentloaded')
            try:
                page.get_by_text('My Favourites', exact=True).first.click(timeout=30000)
                wa = page.locator('a[aria-label="WhatsApp owner"]')
                wa.first.wait_for(state='visible', timeout=30000)
                check('Wishlist: no protected number before a click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, 'Wishlist')
                url = new_tab_url(ctx, wa.first.click) or ''
                check('Wishlist WhatsApp: wa.me with a wishlist listing number', url.startswith('https://wa.me/9198765432'), url)
                page.locator('a[aria-label="Call owner"]').first.click()
                num, box = popup_number(page)
                check('Wishlist Call on a computer: number in the popup', num is not None and num.startswith('+91 98765'), num)
                if box:
                    close_popup(box)
            except Exception as e:     # noqa: BLE001
                check('Wishlist: WhatsApp / Call shown', False, e)

            # every listing page the site links to: categories, Owner / Builder / Buy / Rent / Commercial / PG, verified, featured
            def card_page(label, opener):
                opener()
                found = named_cards(page)
                check(f'{label}: no protected number in page or storage', not leaks(page, own), leaks(page, own))
                anchors_safe(page, label)
                picks = ordinary(found)
                if not picks:
                    n = page.locator('a.bg-green-500').count()
                    skip(f'{label} WhatsApp', f'{n} card(s) on the page, none of them a QA listing' if n else 'no listing card on the page')
                    return
                reveals = Reveals(page)
                url = new_tab_url(ctx, picks[0][1].click) or ''
                r = reveals.wait(1)
                check(f'{label} WhatsApp ({picks[0][0]}): authorised by the server, then wa.me with that listing number',
                      r is not None and r.status == 200 and url.startswith('https://wa.me/' + wants(target_of(r))), (r and r.status, url))

            for ptype, label in (('Rent', 'Rent (residential)'), ('PG/Co-living', 'PG / Co-living'), ('Commercial', 'Commercial'),
                                 ('Residential', 'Residential'), ('Buy', 'Buy')):
                card_page(f'/property {label}', lambda p=ptype: goto_listings(page, p))
            for lab in ('Owner', 'Builder', 'Buy', 'Rent', 'Commercial Buy', 'Commercial Lease', 'PG/Co-living'):
                card_page(f'/advisordashboard {lab}', lambda x=lab: goto_state(page, f'/advisordashboard?label={x}', {'cityName': CITY}))
            card_page('/searchdashboard verified listings', lambda: goto_state(page, '/searchdashboard', {'verifiedOnly': True, 'cityName': CITY}))
            for path in ('/searchdashboard', '/featuredDashboard', '/recommendedpropertiesDashboard', '/citywiseproperties/QA%20City'):
                card_page(path, lambda x=path: page.goto(SITE + x, wait_until='domcontentloaded'))

            # Dashboard > My Virtual Tour > Sent: the owner of a toured listing is a protected contact like any other
            page.goto(SITE + '/dashboard', wait_until='domcontentloaded')
            try:
                page.get_by_text('My Virtual Tour', exact=True).first.click(timeout=30000)
                page.get_by_text('QA Listing p6', exact=False).first.wait_for(state='visible', timeout=30000)
                check('Virtual Tours sent: no owner / listing number before a click', not leaks(page, own), leaks(page, own))
                anchors_safe(page, 'Virtual Tours sent')
                reveals = Reveals(page)
                before = counts('ui')
                page.get_by_role('button', name='Contact', exact=True).first.click()
                r = reveals.wait(1)
                sent = json.loads(r.request.post_data or '{}') if r is not None else {}
                check('Virtual Tours sent Contact: asks the server for the toured listing', sent.get('kind') == 'property' and sent.get('id') == P['p6'], sent)
                ok = r is not None and r.status == 200
                try:
                    page.get_by_text('+91 98765 43215', exact=True).first.wait_for(state='visible', timeout=10000)
                except Exception:     # noqa: BLE001
                    ok = False
                check('Virtual Tours sent Contact: shows the authorised listing number', ok, r and r.status)
                check('Virtual Tours sent Contact: at most one view charged', 0 <= before - counts('ui') <= 1, (before, counts('ui')))
                check('Virtual Tours sent: the owner account number never appears', '9811122233' not in page.content())
            except Exception as e:     # noqa: BLE001
                check('Virtual Tours sent: Contact shown', False, e)

            # Home page: no owner contact entry point carries a number
            page.goto(SITE + '/', wait_until='domcontentloaded')
            page.wait_for_timeout(8000)
            check('Home page: no protected number in page or storage', not leaks(page, own), leaks(page, own))
            anchors_safe(page, 'Home page')
            page.screenshot(path=str(SHOTS / f'ui_home_{TAG}.png'))
            ctx.close()

            # ------------------------------------------------------------------------ E plan states, in the browser
            def plan_state(user, label, expect_code=None, expect_allowed=False):
                """A contact unlocked while the plan ran is served again (free); a NEW contact is refused (or allowed and charged once)."""
                c = context(browser, user)
                pg = c.new_page()
                found = listing_cards(pg)
                own_u = own_of(user)
                if not found:
                    check(f'E {label}: QA cards rendered', False)
                    c.close()
                    return
                check(f'E {label}: no protected number before a click', not leaks(pg, own_u), leaks(pg, own_u))
                reveals, n = Reveals(pg), 0
                earlier = [t for u, kind, t in stack.PRE_UNLOCKED if u == user and kind == 'property']
                for name in earlier:
                    if name not in found:
                        # the live listing shows the newest QA cards first; the older contact is checked on its details page instead
                        before = counts(user)
                        dp = c.new_page()
                        dp.goto(SITE + f"/propertydetails/{P[name]}", wait_until='domcontentloaded')
                        d_reveals = Reveals(dp)
                        try:
                            btn = dp.get_by_text('Contact Details', exact=False).filter(visible=True).first
                            btn.wait_for(state='visible', timeout=30000)
                            btn.click()
                            r = d_reveals.wait(1)
                            num, box = popup_number(dp)
                        except Exception as e:     # noqa: BLE001
                            r, num = None, str(e)[:120]
                        check(f'E {label}: the contact unlocked while the plan ran ({name}) is served again on its details page, no charge',
                              r is not None and r.status == 200 and body_of(r).get('already_unlocked') and num and counts(user) == before,
                              (r and r.status, num, before, counts(user)))
                        dp.close()
                        continue
                    before = counts(user)
                    card_parts(found[name])[1].click()
                    n += 1
                    r = reveals.wait(n)
                    num, box = popup_number(pg)
                    check(f'E {label}: the contact unlocked while the plan ran ({name}) is served again, no charge',
                          r is not None and r.status == 200 and body_of(r).get('already_unlocked') and num and counts(user) == before,
                          (r and r.status, num, before, counts(user)))
                    if box:
                        close_popup(box)
                had = unlocked(user)
                fresh = [(nm, a) for nm, a in ordinary(found, earlier) if P[nm] not in had]
                if not fresh:
                    check(f'E {label}: a QA card not unlocked yet', False, list(found))
                    c.close()
                    return
                name, wa = fresh[0]
                before, pages_before = counts(user), len(c.pages)
                card_parts(wa)[1].click()
                n += 1
                r = reveals.wait(n)
                b = body_of(r) if r is not None else {}
                if expect_allowed:
                    num, box = popup_number(pg)
                    check(f'E {label}: new contact ({name}) allowed and charged once', r is not None and r.status == 200 and b.get('charged')
                          and num and counts(user) == before - 1, (r and r.status, b.get('code'), before, counts(user)))
                    if box:
                        close_popup(box)
                else:
                    moved = to_dashboard(pg)
                    check(f'E {label}: new contact ({name}) refused ({expect_code}), no number, redirected to plans',
                          r is not None and r.status == 403 and b.get('code') == expect_code and moved and len(c.pages) == pages_before
                          and not leaks(pg, own_u) and counts(user) == before, (r and r.status, b.get('code'), moved, pg.url, before, counts(user)))
                c.close()

            plan_state('uinosub', 'no plan at all', 'no_subscription')
            plan_state('expired', 'expired plan', 'subscription_expired')
            plan_state('exhausted', 'contact limit used up', 'limit_exhausted')
            plan_state('posting', 'posting plan only (left-over views)', 'no_subscription')
            plan_state('featured', 'featured plan without contact views', 'no_subscription')
            if LIVE:
                rp = S.get('real_plans', {})
                plan_state('realpost', f"real '{rp.get('realpost', {}).get('name')}' (no contact benefit)", 'no_subscription')
                plan_state('premium', f"real '{rp.get('premium', {}).get('name')}' (bundles {(rp.get('premium', {}).get('extras') or {}).get('Contact Details')} contact views)",
                           expect_allowed=True)
                # the real Starter plan as configured (its units read from the plan): every unit unlocks one new contact, then the next is refused
                st = rp.get('starter', {})
                units = int(str(st.get('units') or 0).strip() or 0)
                label = f"real '{st.get('name')}' ({units} contact view(s), Rs {st.get('price')})"
                c = context(browser, 'starter')
                pg = c.new_page()
                goto_listings(pg)
                picks = ordinary(named_cards(pg))
                check(f'E {label}: starts with {units} contact view(s)', counts('starter') == units, counts('starter'))
                if units and len(picks) > units:
                    reveals = Reveals(pg)
                    for i in range(units):
                        card_parts(picks[i][1])[1].click()
                        r = reveals.wait(i + 1)
                        num, box = popup_number(pg)
                        check(f'E {label}: new contact {i + 1} of {units} allowed', r is not None and r.status == 200 and body_of(r).get('charged') and num,
                              r and (r.status, body_of(r).get('code')))
                        if box:
                            close_popup(box)
                    check(f'E {label}: balance 0 after {units} new contact(s)', counts('starter') == 0, counts('starter'))
                    url = new_tab_url(c, picks[0][1].click) or ''
                    r = reveals.wait(units + 1)
                    check(f'E {label}: WhatsApp on the contact already unlocked still works, no charge',
                          r is not None and r.status == 200 and body_of(r).get('already_unlocked') and url.startswith('https://wa.me/')
                          and counts('starter') == 0, (r and r.status, url, counts('starter')))
                    pages_before = len(c.pages)
                    card_parts(picks[units][1])[1].click()
                    r = reveals.wait(units + 2)
                    moved = to_dashboard(pg)
                    check(f'E {label}: the next new contact is refused (limit_exhausted), no chat, goes to plans',
                          r is not None and r.status == 403 and body_of(r).get('code') == 'limit_exhausted' and moved and len(c.pages) == pages_before,
                          (r and r.status, body_of(r).get('code'), moved))
                else:
                    check(f'E {label}: enough QA cards rendered', False, len(picks))
                c.close()

            # ------------------------------------------------------------------------ H a 5-view plan: balance in the backend and on My Plans
            if 'dash' in U:
                c = context(browser, 'dash')
                pg = c.new_page()
                goto_listings(pg)
                picks = ordinary(named_cards(pg))
                if len(picks) >= 2:
                    reveals = Reveals(pg)
                    start = counts('dash')
                    check('H 5-view plan: starts with 5 contact views', start == 5, start)
                    _, contact0, call0 = card_parts(picks[0][1])
                    contact0.click()
                    r1 = reveals.wait(1)
                    num, box = popup_number(pg)
                    if box:
                        close_popup(box)
                    check('H new contact (Contact): 5 -> 4, and the answer reports 4 left', counts('dash') == 4 and body_of(r1).get('remaining', {}).get('paid') == 4,
                          (counts('dash'), body_of(r1).get('remaining')))
                    url = new_tab_url(c, picks[0][1].click) or ''
                    check('H same contact (WhatsApp): still 4', counts('dash') == 4 and url.startswith('https://wa.me/'), (counts('dash'), url))
                    call0.click()
                    num, box = popup_number(pg)
                    if box:
                        close_popup(box)
                    check('H same contact (Call): still 4', counts('dash') == 4, counts('dash'))
                    card_parts(picks[1][1])[1].click()
                    reveals.wait(4)
                    num, box = popup_number(pg)
                    if box:
                        close_popup(box)
                    check('H another new contact: 4 -> 3', counts('dash') == 3, counts('dash'))
                    pg.goto(SITE + '/dashboard?section=myplans', wait_until='domcontentloaded')
                    try:
                        pg.get_by_text(re.compile(r'Total 5\W+Used 2\W+Remaining 3')).first.wait_for(state='visible', timeout=30000)
                        check('H My Plans shows "Total 5 · Used 2 · Remaining 3"', True)
                    except Exception:     # noqa: BLE001
                        check('H My Plans shows "Total 5 · Used 2 · Remaining 3"', False, pg.get_by_text(re.compile('Remaining')).all_inner_texts()[:4])
                    pg.screenshot(path=str(SHOTS / f'ui_myplans_{TAG}.png'))
                else:
                    check('H 5-view plan: QA cards rendered', False, len(picks))
                c.close()
            else:
                skip('H 5-view plan and My Plans balance', "no 'dash' customer in this stack (live fixtures only)")

            # ------------------------------------------------------------------------ D phone: Call opens the dialler
            ctx = context(browser, 'ui', phone)
            page = ctx.new_page()
            navs = []
            cdp = ctx.new_cdp_session(page)
            cdp.send('Page.enable')
            for ev in ('Page.frameRequestedNavigation', 'Page.frameStartedNavigating', 'Page.frameScheduledNavigation'):
                cdp.on(ev, lambda e: navs.append(e.get('url')))
            goto_listings(page)
            picks = ordinary(named_cards(page))
            if picks:
                _, contact, call = card_parts(picks[0][1])
                reveals = Reveals(page)
                call.scroll_into_view_if_needed()
                call.tap()
                r = reveals.wait(1)
                page.wait_for_timeout(2000)
                tel = [u for u in navs if str(u).startswith('tel:')]
                num, box = popup_number(page, 2000)
                check('D phone Call: server authorises, then the dialler path (no popup)', r is not None and r.status == 200 and box is None
                      and (not tel or tel[0] == 'tel:' + body_of(r).get('tel', '')) and str(body_of(r).get('tel', '')).startswith('+91'), (r and r.status, tel, num))
                if not tel:
                    skip('D phone Call: tel: navigation observed', 'headless Edge does not report external-protocol navigations')
                else:
                    check('D phone Call: tel: navigation with the authorised number', True)
            else:
                check('D phone: QA cards rendered', False)
            ctx.close()
        finally:
            browser.close()


def console_report():
    """Browser console errors and failed site requests, by kind: the test's own network sandbox, expected refusals, everything else."""
    sandbox = re.compile(r'net::ERR_FAILED|ERR_BLOCKED|Failed to load Google Maps|maps\.googleapis|Failed to fetch', re.I)
    refusal = re.compile(r'status of (401|403)\b', re.I)
    navigation = re.compile(r'net::ERR_ABORTED', re.I)
    keys = ('sandbox (external requests blocked by the test)', 'expected refusals (401/403 from the contact checks)',
            'navigation aborted by the next navigation', 'other')
    groups = {k: {} for k in keys}
    for e in CONSOLE:
        if e['type'] == 'requestfailed':
            key = keys[2] if navigation.search(e['text']) else keys[3]
        elif refusal.search(e['text']):
            key = keys[1]
        elif sandbox.search(e['text']):
            key = keys[0]
        else:
            key = keys[3]
        groups[key][e['text']] = groups[key].get(e['text'], 0) + 1
    (SHOTS / f'console_{TAG}.json').write_text(json.dumps({'all': CONSOLE, 'groups': groups}, indent=1), encoding='utf-8')
    print('\nconsole errors and failed site requests:')
    for k, v in groups.items():
        print(f'  {k}: {sum(v.values())}')
        if k == keys[3]:
            for text, n in sorted(v.items(), key=lambda x: -x[1])[:30]:
                print(f'     {n:3}x {text[:220]}')


if __name__ == '__main__':
    server = None
    if not LIVE:
        stack.Site.build = Path(os.environ['CONTACT_BUILD'])
        server = ThreadingHTTPServer(('localhost', 18270), stack.Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        run()
    finally:
        if server:
            server.shutdown()
    console_report()
    failed = [x for x in results if x['ok'] is False]
    skipped = [x for x in results if x['ok'] is None]
    (SHOTS / f'ui_results_{TAG}.json').write_text(json.dumps(results, indent=1), encoding='utf-8')
    print(f'\n{sum(1 for x in results if x["ok"])} passed, {len(failed)} failed, {len(skipped)} skipped')
    sys.exit(1 if failed else 0)
