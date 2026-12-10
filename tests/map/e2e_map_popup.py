"""Browser test of the shared property map (components/map/PropertyMap*.js) on every listing map page.

    BUILD=<customer build dir> SHOTS=<folder> python tests/map/e2e_map_popup.py
    (Git Bash: prefix MSYS_NO_PATHCONV=1)

localhost:4000 is answered from BUILD; listings come from the running API on localhost:8000 (read-only).
Favourite calls are intercepted and never reach the API; the favourite state is patched into the listing
responses so a page's reload after a toggle sees it, as it would with the real server. Failed, slow and empty
responses are simulated with request interception.
"""
import json
import mimetypes
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
BUILD = Path(os.environ.get('BUILD') or ROOT / 'docker' / 'customer' / 'prebuilt')
SHOTS = Path(os.environ.get('SHOTS') or ROOT / 'tests' / 'map' / 'shots')
SHOTS.mkdir(parents=True, exist_ok=True)
APP = 'http://localhost:4000'
LISTING = re.compile(r'.*/cust_api/(filter_property|search_properties|search_location|get_featured_property|'
                     r'get_recommended[a-z_]*|recommended[a-z_]*)\b.*')
results, notes = [], []
favs, api_props = set(), {}
mode = {'fail': False, 'hold': False, 'empty': False}
held = []


def check(name, cond, info=''):
    results.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  -> {str(info)[:400]}'), flush=True)


def fmt(price):
    def num(n):
        return str(int(n)) if n == int(n) else f'{n:.2f}'.rstrip('0').rstrip('.')
    for div, unit in ((1e7, 'Cr'), (1e5, 'L'), (1e3, 'K')):
        if price >= div:
            return f'₹ {num(price / div)} {unit}'
    return f'₹ {num(price)}'


def pos(v):
    try:
        n = float(str(v).replace(',', ''))
        return n if n > 0 else None
    except (TypeError, ValueError):
        return None


def rent_like(p):
    return re.search(r'rent|lease|pg|co-?\s?living', p.get('property_category_type') or '', re.I)


def expected_price(p):
    rent, sale = pos(p.get('rent')), pos(p.get('property_price'))
    v = (rent if rent is not None else sale) if rent_like(p) else (sale if sale is not None else rent)
    return fmt(v) if v is not None else ''


# ------------------------------------------------------------------------------------------------ routing
def safe(fn):
    """Route handlers may still fire while a page/context is closing; ignore that."""
    def wrapper(route, *a):
        try:
            return fn(route)
        except Exception as e:
            if 'closed' not in str(e).lower() and 'disposed' not in str(e).lower():
                print('route handler error:', str(e)[:200], flush=True)
    return wrapper


@safe
def serve_build(route):
    path = urlsplit(route.request.url).path
    f = BUILD / path.lstrip('/')
    if not path.startswith('/static/') and (path == '/' or not f.is_file()):
        f = BUILD / 'index.html'
    route.fulfill(status=200, body=f.read_bytes(),
                  headers={'Content-Type': mimetypes.guess_type(str(f))[0] or 'application/octet-stream'})


@safe
def listing(route):
    if mode['fail']:
        return route.fulfill(status=500, content_type='application/json', body='{"status":0,"message":"boom"}')
    if mode['empty']:
        return route.fulfill(status=204, body='')
    if mode['hold']:
        held.append(route)  # answered later by release(): a request that is still pending
        return
    answer(route)


def answer(route):
    resp = route.fetch()
    try:
        body = resp.json()
    except Exception:
        return route.fulfill(response=resp)
    for p in (body.get('data') if isinstance(body, dict) else None) or []:
        if isinstance(p, dict) and p.get('_id'):
            api_props[p['_id']] = p
            on = p['_id'] in favs
            p['is_favorite'], p['favorite_id'] = on, ('fav-' + p['_id']) if on else None
    route.fulfill(response=resp, body=json.dumps(body), headers={**resp.headers, 'content-type': 'application/json'})


def release():
    while held:
        r = held.pop(0)
        try:
            answer(r)
        except Exception:
            pass


@safe
def fav_add(route):
    try:
        pid = (route.request.post_data_json or {}).get('property_id')
    except Exception:
        pid = (re.search(r'[0-9a-f]{24}', route.request.post_data or '') or [None])[0]
    favs.add(pid)
    route.fulfill(status=200, content_type='application/json',
                  body=json.dumps({'status': 1, 'data': {'favorite_id': 'fav-' + str(pid)}}))


@safe
def fav_remove(route):
    m = re.search(r'fav-([0-9a-f]{24})', route.request.post_data or '')
    if m:
        favs.discard(m.group(1))
    route.fulfill(status=200, content_type='application/json', body=json.dumps({'status': 1}))


# ------------------------------------------------------------------------------------------------ page probes
def map_state(page):
    return page.evaluate("""() => {
      const m = document.querySelector('.agm-map');
      const pill = m && m.querySelector('.agm-status-pill');
      return {wrapper: !!m, leaflet: !!(m && m.querySelector('.leaflet-container')),
        tiles: m ? m.querySelectorAll('.leaflet-tile-loaded').length : 0,
        markers: m ? m.querySelectorAll('.agm-marker-icon').length : 0,
        oldMarkers: document.querySelectorAll('.price-tooltip, .custom-marker').length,
        oldLoadingP: [...document.querySelectorAll('p')].some(p => p.textContent.trim() === 'Loading properties...' && !p.closest('[role=status]') && p.parentElement && p.parentElement.className.includes('h-screen')),
        busy: m ? m.getAttribute('aria-busy') === 'true' : null,
        pill: pill ? pill.textContent.trim() : '', pillClass: pill ? pill.className : ''};
    }""")


def popup_state(page):
    return page.evaluate("""() => {
      const pops = [...document.querySelectorAll('.leaflet-popup.agm-popup')];
      const p = pops[0]; if (!p) return {count: 0};
      const q = (s) => p.querySelector(s);
      const map = p.closest('.leaflet-container').getBoundingClientRect();
      const r = q('.agm-card').getBoundingClientRect();
      const card = q('.agm-card');
      return {count: pops.length,
        href: q('a.agm-cta')?.getAttribute('href'), info: q('a.agm-info')?.getAttribute('href'),
        price: q('.agm-price')?.textContent || '', period: q('.agm-period')?.textContent || '',
        deposit: q('.agm-deposit')?.textContent || '',
        name: q('.agm-name')?.textContent || '', type: q('.agm-type')?.textContent || '', loc: q('.agm-loc')?.textContent || '',
        features: [...p.querySelectorAll('.agm-feature')].map(e => e.textContent),
        featured: !!q('.agm-badge-featured'), verified: !!q('.agm-badge-verified'), fav: !!q('.agm-icon-btn.is-fav'),
        img: q('img.agm-img')?.getAttribute('src') || '', count_label: q('.agm-count')?.textContent || '',
        text: p.innerText, width: r.width, geo: [Math.round(r.left), Math.round(r.top), Math.round(r.right), Math.round(r.bottom), '|map', Math.round(map.left), Math.round(map.top), Math.round(map.right), Math.round(map.bottom), '|vh', innerHeight], hscroll: card.scrollWidth > card.clientWidth + 1,
        inside: r.left >= map.left - 1 && r.right <= map.right + 1 && r.top >= map.top - 1 && r.bottom <= map.bottom + 1};
    }""")


def pins(page):
    return page.locator('.agm-map .leaflet-marker-icon.agm-marker-icon')


def open_pin(page, i):
    try:
        pins(page).nth(i).locator('.agm-pin').click(timeout=4000)
    except Exception:
        # another marker at (almost) the same spot covers this one at this zoom
        pins(page).nth(i).dispatch_event('click')
    page.wait_for_selector('.leaflet-popup.agm-popup .agm-card', timeout=8000)
    page.wait_for_timeout(700)  # fade-in + autopan
    return popup_state(page)


def close_popup(page):
    if page.locator('.agm-popup button[aria-label="Close"]').count():
        page.locator('.agm-popup button[aria-label="Close"]').click()
        page.wait_for_timeout(300)


def card_heart_filled(page, pid):
    return page.evaluate("""(pid) => {
      const a = [...document.querySelectorAll(`a[href="/propertydetails/${pid}"]`)].find(a => !a.closest('.leaflet-container'));
      const card = a && (a.closest('.adb-card') || a.closest('[class*="rounded-2xl"]'));
      const svg = card && card.querySelector('button svg.lucide-heart');
      return svg ? svg.getAttribute('fill') : null;
    }""", pid)


def wait_settled(page, timeout=45):
    """Map mounted and no longer loading (the pill is gone or says empty/failed)."""
    end = time.time() + timeout
    st = map_state(page)
    while time.time() < end:
        st = map_state(page)
        if st['leaflet'] and not st['busy']:
            return st
        page.wait_for_timeout(500)
    return st


def check_popup_data(tag, st):
    pid = (st.get('href') or '').rsplit('/', 1)[-1]
    p = api_props.get(pid)
    check(f'{tag}: popup links to a listed property', p is not None, st.get('href'))
    if not p:
        return None
    exp = expected_price(p)
    check(f'{tag}: price {exp or "(none)"} matches API', st['price'] == exp, (st['price'], exp))
    check(f'{tag}: currency symbol at most once', st['text'].count('₹') <= 1 + bool(st['deposit']), st['text'])
    check(f'{tag}: rent period only for rent-like', bool(st['period']) == bool(rent_like(p) and exp), (st['period'], p.get('property_category_type')))
    dep = pos(p.get('custom_deposit_amount'))
    want_dep = bool(rent_like(p) and dep)
    check(f'{tag}: deposit shown iff rent-like with deposit', bool(st['deposit']) == want_dep, (st['deposit'], dep))
    if want_dep:
        check(f'{tag}: deposit value', f"{int(dep):,}" in st['deposit'].replace(',', ',') or f"{dep:,.0f}" in st['deposit']
              or format(int(dep), ',') in st['deposit'] or str(int(dep)) in st['deposit'].replace(',', ''), st['deposit'])
    if p.get('property_name'):
        check(f'{tag}: name', st['name'] == p['property_name'].strip(), (st['name'], p['property_name']))
    if pos(p.get('area')):
        unit = (p.get('area_in') or '').strip()
        num = f"{pos(p['area']):,.0f}"
        has = [f for f in st['features'] if (not unit or f.endswith(unit))]
        check(f'{tag}: area with unit "{unit}"', bool(has), st['features'])
    else:
        check(f'{tag}: no area chip without an area', not any(re.search(r'sq|acre|yard', f) for f in st['features']), st['features'])
    commercial = re.search('commercial', p.get('building_type') or '', re.I)
    if p.get('bhk_type'):
        check(f'{tag}: configuration {"hidden (commercial)" if commercial else p["bhk_type"]}',
              (p['bhk_type'] in st['features']) != bool(commercial), st['features'])
    if p.get('furnished_type'):
        check(f'{tag}: furnishing', p['furnished_type'] in st['features'], st['features'])
    if pos(p.get('bathroom')):
        check(f'{tag}: bathrooms', any('Bath' in f for f in st['features']), st['features'])
    if p.get('property_type'):
        check(f'{tag}: property type', p['property_type'] in st['type'], st['type'])
    if p.get('address'):
        check(f'{tag}: address', st['loc'].strip() == p['address'].strip(), (st['loc'], p['address']))
    featured = str(p.get('mark_as_featured') or '').strip().lower() == 'yes'
    check(f'{tag}: Featured badge iff featured', st['featured'] == featured, (st['featured'], featured))
    check(f'{tag}: Verified badge iff approved', st['verified'] == (p.get('admin_approval') == 'Approved'), (st['verified'], p.get('admin_approval')))
    check(f'{tag}: info icon opens this property', st['info'] == f'/propertydetails/{pid}', st['info'])
    bad = [w for w in ('undefined', 'null', 'NaN', 'sq ft') if w in st['text']]
    check(f'{tag}: no undefined/null/"sq ft" text', not bad, bad)
    check(f'{tag}: no empty currency symbol', not re.search(r'₹\s*($|\n)', st['text']), st['text'])
    for k in ('connect_to_no', 'connect_to_email', 'connect_to_name'):
        v = str(p.get(k) or '').strip()
        if len(v) > 4:
            check(f'{tag}: owner {k} not shown', v not in st['text'])
    check(f'{tag}: popup inside map, no horizontal scroll', st['inside'] and not st['hscroll'], (st['geo'], st['hscroll']))
    return p


def deep_checks(page, tag, n):
    # one popup at a time
    open_pin(page, 0)
    if n > 1:
        pins(page).nth(1).dispatch_event('click')
        page.wait_for_timeout(700)
        st = popup_state(page)
        check(f'{tag}: second marker closes the first popup', st['count'] == 1, st['count'])
    close_popup(page)
    check(f'{tag}: close button closes popup', popup_state(page)['count'] == 0)
    check(f'{tag}: no marker selected after close', page.locator('.agm-pin.is-selected').count() == 0)
    # carousel on the first marker with 2+ photos
    for i in range(min(n, 8)):
        close_popup(page)
        st = open_pin(page, i)
        p = api_props.get(st['href'].rsplit('/', 1)[-1]) or {}
        imgs = [x for x in [p.get('cover_image')] + [im.get('image') for im in (p.get('property_images') or [])] if x]
        if len(imgs) > 1:
            page.locator('.agm-popup .agm-nav-next').click()
            s2 = popup_state(page)
            check(f'{tag}: carousel next', s2['img'] == imgs[1] and s2['count_label'] == f'2/{len(imgs)}', (s2['img'], s2['count_label']))
            page.locator('.agm-popup .agm-nav-prev').click()
            page.locator('.agm-popup .agm-nav-prev').click()
            s3 = popup_state(page)
            check(f'{tag}: carousel wraps backwards, popup stays open', s3['img'] == imgs[-1] and s3['count'] == 1, s3['img'])
            break
        close_popup(page)
    else:
        notes.append(f'{tag}: no property with 2+ photos, carousel not exercised')
    close_popup(page)
    # card hover highlights its marker
    st = open_pin(page, 0)
    pid = st['href'].rsplit('/', 1)[-1]
    close_popup(page)
    card = page.locator(f'a[href="/propertydetails/{pid}"]').first
    if card.count() and card.is_visible():
        card.hover()
        page.wait_for_timeout(300)
        check(f'{tag}: hovering the listing card highlights its marker', page.locator('.agm-pin.is-hover').count() >= 1)
        page.mouse.move(2, 2)
    # zoom + drag
    before = pins(page).first.bounding_box()
    page.locator('.agm-map .leaflet-control-zoom-in').click()
    page.wait_for_timeout(700)
    after = pins(page).first.bounding_box()
    check(f'{tag}: zoom-in works', before and after and (round(before['x']), round(before['y'])) != (round(after['x']), round(after['y'])), (before, after))
    page.locator('.agm-map .leaflet-control-zoom-out').click()
    page.wait_for_timeout(700)
    mb = page.locator('.agm-map .leaflet-container').bounding_box()
    b1 = pins(page).first.bounding_box()
    page.mouse.move(mb['x'] + mb['width'] * 0.25, mb['y'] + mb['height'] * 0.85)
    page.mouse.down()
    page.mouse.move(mb['x'] + mb['width'] * 0.5, mb['y'] + mb['height'] * 0.7, steps=8)
    page.mouse.up()
    page.wait_for_timeout(500)
    b2 = pins(page).first.bounding_box()
    check(f'{tag}: drag works', b1 and b2 and abs(b1['x'] - b2['x']) > 20, (b1, b2))
    # wishlist: popup -> card, card -> popup
    st = open_pin(page, 0)
    pid, was = st['href'].rsplit('/', 1)[-1], st['fav']
    page.locator('.agm-popup .agm-icon-btn').first.click()
    page.wait_for_timeout(2500)
    if popup_state(page)['count'] == 0:
        wait_settled(page)
        open_pin(page, 0)
    st2 = popup_state(page)
    check(f'{tag}: popup heart toggles wishlist', st2['fav'] != was, (was, st2['fav']))
    filled = card_heart_filled(page, pid)
    if filled is not None:
        check(f'{tag}: card heart follows popup', (filled == '#D61F45') == st2['fav'], filled)
        close_popup(page)
        page.evaluate("""(pid) => {
          const a = [...document.querySelectorAll(`a[href="/propertydetails/${pid}"]`)].find(a => !a.closest('.leaflet-container'));
          (a.closest('.adb-card') || a.closest('[class*="rounded-2xl"]')).querySelector('button svg.lucide-heart').closest('button').click();
        }""", pid)
        page.wait_for_timeout(2500)
        wait_settled(page)
        st3 = open_pin(page, 0)
        check(f'{tag}: popup heart follows card', st3.get('fav') == was, (was, st3))
    else:
        notes.append(f'{tag}: listing card heart not found for {pid}; card->popup sync not exercised')
        page.locator('.agm-popup .agm-icon-btn').first.click()  # restore
        page.wait_for_timeout(2000)
        wait_settled(page)
        open_pin(page, 0)
    # info icon: SPA navigation to the right property
    page.evaluate('window.__noReload = 1')
    page.locator('.agm-popup a.agm-info').click()
    page.wait_for_url(re.compile(r'/propertydetails/'), timeout=10000)
    check(f'{tag}: info icon opens /propertydetails/{pid}', page.url.endswith('/propertydetails/' + pid), page.url)
    check(f'{tag}: no full page reload', page.evaluate('window.__noReload') == 1)
    page.wait_for_timeout(2000)
    page.screenshot(path=str(SHOTS / f'{tag}-details.png'))
    page.go_back()
    st = wait_settled(page)
    if st['markers']:
        open_pin(page, 0)
        page.evaluate('window.__noReload = 2')
        page.locator('.agm-popup a.agm-cta').click()
        page.wait_for_url(re.compile(r'/propertydetails/'), timeout=10000)
        check(f'{tag}: View Property Details opens /propertydetails/{pid}', page.url.endswith('/propertydetails/' + pid), page.url)
        check(f'{tag}: View Details without reload', page.evaluate('window.__noReload') == 2)


def run_page(ctx, path, tag, deep=False):
    page = ctx.new_page()
    errors = []
    page.on('console', lambda m: m.type == 'error' and errors.append(m.text))
    page.on('pageerror', lambda e: errors.append('PAGEERROR ' + str(e)))
    page.goto(APP + path, wait_until='commit')
    try:
        page.wait_for_selector('.agm-map .leaflet-container', timeout=45000)
    except Exception:
        check(f'{tag}: base map mounted', False, 'no .agm-map .leaflet-container')
        page.screenshot(path=str(SHOTS / f'{tag}-nomap.png'))
        page.close()
        return errors, None
    st = wait_settled(page)
    page.wait_for_timeout(1200)
    st = map_state(page)
    check(f'{tag}: base map + tiles render', st['leaflet'] and st['tiles'] > 0, st)
    check(f'{tag}: loading finished', st['busy'] is False and 'Loading' not in st['pill'], st)
    check(f'{tag}: old markers / loading paragraph gone', st['oldMarkers'] == 0 and not st['oldLoadingP'], st)
    n = st['markers']
    if n == 0:
        check(f'{tag}: zero results -> empty-state note on the map', 'No properties' in st['pill'], st)
        page.screenshot(path=str(SHOTS / f'{tag}-empty.png'))
        page.close()
        return errors, 0
    texts = pins(page).locator('.agm-pin').all_inner_texts()
    for i in range(min(n, 10)):
        close_popup(page)
        ps = open_pin(page, i)
        check(f'{tag}#{i}: one popup open', ps['count'] == 1, ps['count'])
        p = check_popup_data(f'{tag}#{i}', ps)
        if p:
            check(f'{tag}#{i}: marker label "{texts[i].strip()}"', texts[i].strip() == expected_price(p).replace(' ', ''), (texts[i], expected_price(p)))
        check(f'{tag}#{i}: exactly one selected marker', page.locator('.agm-pin.is-selected').count() == 1)
        if i == 0:
            page.screenshot(path=str(SHOTS / f'{tag}-popup.png'))
    close_popup(page)
    if deep:
        deep_checks(page, tag, n)
    page.close()
    return errors, n


def run_states(ctx, path, tag):
    """Failed, empty and slow responses on one page."""
    page = ctx.new_page()
    try:
        mode.update(fail=True)
        page.goto(APP + path, wait_until='commit')
        page.wait_for_selector('.agm-map .leaflet-container', timeout=45000)
        st = wait_settled(page)
        page.wait_for_timeout(800)
        st = map_state(page)
        check(f'{tag}: API 500 -> base map stays, loading stops', st['leaflet'] and st['busy'] is False and st['markers'] == 0, st)
        check(f'{tag}: API 500 -> error note on the map', 'Couldn' in st['pill'], st)
        page.screenshot(path=str(SHOTS / f'{tag}-failed.png'))
        mode.update(fail=False, empty=True)
        page.reload(wait_until='commit')
        page.wait_for_selector('.agm-map .leaflet-container', timeout=45000)
        st = wait_settled(page)
        page.wait_for_timeout(800)
        st = map_state(page)
        check(f'{tag}: 204 empty -> base map, no markers, empty note', st['leaflet'] and st['markers'] == 0 and 'No properties' in st['pill'] and not st['busy'], st)
        mode.update(empty=False, hold=True)
        page.reload(wait_until='commit')
        page.wait_for_selector('.agm-map .leaflet-container', timeout=45000)
        page.wait_for_timeout(3000)
        st = map_state(page)
        check(f'{tag}: pending API -> map + tiles visible while loading, with loading note',
              st['leaflet'] and st['tiles'] > 0 and st['busy'] and 'Loading' in st['pill'], st)
        page.screenshot(path=str(SHOTS / f'{tag}-loading.png'))
        mode.update(hold=False)
        release()
        st = wait_settled(page, 40)
        check(f'{tag}: slow API -> loading ends, markers arrive', not st['busy'] and st['markers'] > 0, st)
    finally:
        mode.update(fail=False, empty=False, hold=False)
        release()
        page.close()


PAGES = [
    ('/property', 'property', True),
    ('/searchdashboard?tab=Buy', 'search-buy', False),
    ('/searchdashboard?tab=Rent', 'search-rent', True),
    ('/searchdashboard?tab=PG', 'search-pg', False),
    ('/advisordashboard?label=Owner', 'adv-owner', False),
    ('/advisordashboard?label=Builder', 'adv-builder', True),
    ('/advisordashboard?label=Agent', 'adv-agent', False),
    ('/advisordashboard?label=Channel%20Partner', 'adv-channel-partner', False),
    ('/advisordashboard?label=Buy', 'adv-buy', False),
    ('/advisordashboard?label=Commercial%20Buy', 'adv-commercial-buy', False),
    ('/advisordashboard?label=Commercial%20Lease', 'adv-commercial-lease', False),
    ('/featuredDashboard', 'featured', True),
    ('/recommendedpropertiesDashboard', 'recommended', True),
    ('/citywiseproperties/Pune', 'citywise-pune', True),
    ('/allproperties', 'allproperties', False),
]


def main():
    only = os.environ.get('ONLY')
    print('BUILD', BUILD)
    allerr, counts = {}, {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', args=['--disable-features=LocalNetworkAccessChecks'])
        for label, vp in (('desk', {'width': 1440, 'height': 900}), ('mob', {'width': 390, 'height': 844})):
            ctx = browser.new_context(viewport=vp, is_mobile=(label == 'mob'), has_touch=(label == 'mob'))
            ctx.route(re.compile(r'^http://localhost:4000/'), serve_build)
            ctx.route(LISTING, listing)
            ctx.route(re.compile(r'.*/cust_api/add_to_favorite.*'), fav_add)
            ctx.route(re.compile(r'.*/cust_api/remove_from_favorite.*'), fav_remove)
            ctx.add_init_script("sessionStorage.setItem('accessToken', 'e2e-map-test-token')")
            pages = PAGES if label == 'desk' else [p for p in PAGES if p[1] in ('property', 'featured', 'adv-builder')]
            for path, tag, deep in pages:
                if only and only not in tag:
                    continue
                t = f'{label}-{tag}'
                errs, n = run_page(ctx, path, t, deep=deep and label == 'desk')
                allerr[t], counts[t] = errs, n
                if label == 'mob' and n:
                    pg = ctx.new_page()
                    pg.goto(APP + path, wait_until='commit')
                    pg.wait_for_selector('.agm-marker-icon .agm-pin', timeout=45000)
                    pg.locator('.agm-map').scroll_into_view_if_needed()
                    st = open_pin(pg, 0)
                    check(f'{t}: mobile popup fits map ({st.get("width")}px)', st['inside'] and st['width'] <= 300 and not st['hscroll'], st)
                    pg.screenshot(path=str(SHOTS / f'{t}-popup-mobile.png'))
                    pg.close()
            if label == 'desk' and not only:
                run_states(ctx, '/advisordashboard?label=Builder', 'desk-states-advisor')
                run_states(ctx, '/featuredDashboard', 'desk-states-featured')
            ctx.close()
        browser.close()
    print('\nMarkers per page:')
    for t, n in counts.items():
        print(f'  {t}: {n}')
    print('\nConsole errors per page:')
    for t, errs in allerr.items():
        uniq = sorted(set(e[:170] for e in errs))
        print(f'  {t}: {len(errs)}', *(f'\n    - {e}' for e in uniq))
    if notes:
        print('\nNotes:', *(f'\n  - {x}' for x in notes))
    failed = [n for n, ok in results if not ok]
    print(f'\n{len(results) - len(failed)}/{len(results)} passed')
    for f in failed:
        print('  FAILED', f)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
