"""End-to-end test of the homepage property search: API results against the temporary database, then a real browser (Edge)
against the freshly built customer app. Start the stack first (tests/search/search_stack.py up).

    SHOTS=<folder> python tests/search/e2e_search.py

localhost:4000 is answered from ApnaGhar-Customer/build and localhost:8000 is redirected to the test containers.
"""
import mimetypes
import os
import re
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / 'ApnaGhar-Customer' / 'build'
SHOTS = Path(os.environ.get('SHOTS') or ROOT / 'tests' / 'search' / 'shots')
SHOTS.mkdir(parents=True, exist_ok=True)
SEARCH, PROJECT, MONO = 'http://localhost:18001', 'http://localhost:18002', 'http://localhost:18000'
L, CR = 100000, 10000000
results = []


def check(name, cond, info=''):
    results.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  -> {str(info)[:500]}'), flush=True)


# ------------------------------------------------------------------------------------------------------------------------ API
def props(**form):
    r = requests.post(f'{SEARCH}/cust_api/filter_property', files={k: (None, str(v)) for k, v in {'page': 1, 'page_size': 100, **form}.items()}, timeout=90)
    if r.status_code == 204:
        return set()
    assert r.status_code == 200, (r.status_code, r.text[:300])
    return {p['property_name'] for p in r.json()['data']}


def projects(**form):
    r = requests.post(f'{PROJECT}/cust_api/all_project_list', files={k: (None, str(v)) for k, v in {'page': 1, 'page_size': 100, **form}.items()}, timeout=90)
    if r.status_code == 204:
        return set()
    assert r.status_code == 200, (r.status_code, r.text[:300])
    return {p['project_name'] for p in r.json()['data']}


def q(*names):
    return {'QA ' + n for n in names}


def expect(name, got, want):
    check(name, got == want, f'got {sorted(got)} want {sorted(want)}')


def tf(*types, bhk=()):
    import json
    return json.dumps({'types': list(types), 'bhk': list(bhk)})


RES_BUY = dict(property_category_type='Buy', building_type='Residential')
BUY_PUNE = q('Buy Flat Baner', 'Buy Villa Kharadi', 'Pending Flat Baner', 'Plot Residential')
expect('API buy: sale homes in Pune (any city casing), deleted + rejected hidden', props(city_name='Pune', **RES_BUY), BUY_PUNE)
expect('API buy: apartment + 2 BHK', props(city_name='Pune', type_filter=tf('flat', bhk=['2']), **RES_BUY), q('Buy Flat Baner', 'Pending Flat Baner'))
expect('API buy: budget 1-2 Cr', props(city_name='Pune', min_price=CR, max_price=2 * CR, **RES_BUY), q('Buy Villa Kharadi'))
expect('API buy: builder floor in Mumbai', props(city_name='Mumbai', type_filter=tf('builder_floor'), **RES_BUY), q('Buy Floor Andheri'))
RENT = dict(property_category_type='Rent', building_type='Residential', city_name='Pune')
expect('API rent: homes to rent only', props(**RENT), q('Rent Furnished Baner', 'Rent Bare Wakad'))
expect('API rent: furnished', props(furnished_type='Furnished', **RENT), q('Rent Furnished Baner'))
expect('API rent: monthly budget', props(min_price=20000, max_price=35000, **RENT), q('Rent Bare Wakad'))
PG = dict(property_category_type='PG/Co-living', building_type='Residential', city_name='Pune')
expect('API pg: all accommodation', props(**PG), q('PG Girls Double', 'PG Men Private', 'PG Boys Triple'))
expect('API pg: single sharing finds the "Private" room', props(occupancy='1', **PG), q('PG Men Private'))
expect('API pg: double sharing', props(occupancy='2', **PG), q('PG Girls Double'))
expect('API pg: boys includes "Single Men"', props(available_for='Boys,Single Men', **PG), q('PG Men Private', 'PG Boys Triple'))
expect('API pg: girls', props(available_for='Girls,Single women', **PG), q('PG Girls Double'))
expect('API pg: charges under 5,000', props(max_price=5000, **PG), q('PG Boys Triple'))
LAND = dict(property_category_type='Buy,Commercial Buy', city_name='Pune')
expect('API plots: all land, legacy category included', props(type_filter=tf('land'), **LAND), q('Plot Residential', 'Plot Commercial', 'Plot Farm', 'Plot Industrial Legacy'))
for key, name in (('plot', 'Plot Residential'), ('commercial_plot', 'Plot Commercial'), ('agricultural_land', 'Plot Farm'), ('industrial_land', 'Plot Industrial Legacy')):
    expect(f'API plots: {key}', props(type_filter=tf(key), **LAND), q(name))
expect('API plots: land price 10-25 lakh', props(type_filter=tf('land'), min_price=10 * L, max_price=25 * L, **LAND), q('Plot Residential'))
CBUY = dict(property_category_type='Buy,Commercial Buy', building_type='Commercial', city_name='Pune')
CRENT = dict(property_category_type='Rent,Commercial Lease', building_type='Commercial', city_name='Pune')
expect('API commercial buy', props(**CBUY), q('Plot Commercial', 'Plot Farm', 'Plot Industrial Legacy', 'Office Sale', 'Showroom Sale', 'Factory Sale'))
expect('API commercial rent incl. legacy lease', props(**CRENT), q('Shop Rent', 'Warehouse Lease Legacy'))
expect('API commercial: office', props(type_filter=tf('office_space'), **CBUY), q('Office Sale'))
expect('API commercial: showroom', props(type_filter=tf('showroom'), **CBUY), q('Showroom Sale'))
expect('API commercial: industrial', props(type_filter=tf('industrial'), **CBUY), q('Factory Sale'))
expect('API commercial: shop to rent', props(type_filter=tf('shop'), **CRENT), q('Shop Rent'))
expect('API commercial: warehouse rent over 1 lakh', props(type_filter=tf('warehouse_godown'), min_price=L, **CRENT), q('Warehouse Lease Legacy'))
expect('API keyword: locality', props(search_keyword='Wakad', **RENT), q('Rent Bare Wakad'))
expect('API empty result', props(city_name='Nowhere', **RES_BUY), set())
ALL = q('Skyline Heights', 'Trade Square', 'Future Greens')
expect('API projects: only approved, not deleted', projects(), ALL)
expect('API projects: no property records mixed in', projects(search_keyword='Buy Flat'), set())
expect('API projects: city', projects(city_name='pune'), q('Skyline Heights', 'Future Greens'))
expect('API projects: locality', projects(search_keyword='Kharadi'), q('Future Greens'))
expect('API projects: name', projects(search_keyword='skyline'), q('Skyline Heights'))
expect('API projects: developer column', projects(search_keyword='Skyline Developers'), q('Skyline Heights'))
expect('API projects: builder account name', projects(search_keyword='Zenith'), q('Trade Square'))
expect('API projects: under construction', projects(project_status='under_construction'), q('Skyline Heights'))
expect('API projects: ready to move', projects(project_status='ready_to_move'), q('Trade Square'))
expect('API projects: upcoming', projects(project_status='upcoming'), q('Future Greens'))
expect('API projects: commercial', projects(building_type='Commercial'), q('Trade Square'))
expect('API projects: residential', projects(building_type='Residential'), q('Skyline Heights', 'Future Greens'))
expect('API projects: unit-price range', projects(min_price=50 * L, max_price=60 * L), q('Skyline Heights'))
expect('API projects: above 2 Cr', projects(min_price=2 * CR), q('Trade Square'))
for name, url, form in (('property min > max', f'{SEARCH}/cust_api/filter_property', {'min_price': 10, 'max_price': 5}),
                        ('property non-numeric budget', f'{SEARCH}/cust_api/filter_property', {'min_price': 'abc'}),
                        ('property unknown type', f'{SEARCH}/cust_api/filter_property', {'type_filter': tf('castle')}),
                        ('project min > max', f'{PROJECT}/cust_api/all_project_list', {'min_price': 10, 'max_price': 5}),
                        ('project unknown status', f'{PROJECT}/cust_api/all_project_list', {'project_status': 'x'})):
    r = requests.post(url, files={k: (None, str(v)) for k, v in form.items()}, timeout=60)
    check(f'API rejects {name} with 400', r.status_code == 400, (r.status_code, r.text[:200]))


def options(category, city='', query=''):
    r = requests.post(f'{SEARCH}/cust_api/search_options', json={'category': category, 'city': city, 'query': query}, timeout=60)
    assert r.status_code == 200, r.text[:300]
    return r.json()


o = options('Buy', 'Pune')
check('API options: cities from real records', [c['name'] for c in o['cities']] in (['Mumbai', 'Pune'], ['Mumbai', 'PUNE']) or {c['name'].lower() for c in o['cities']} == {'mumbai', 'pune'}, o['cities'])
check('API options: localities of the chosen city', {'Baner', 'Kharadi'} <= set(o['localities']) and 'Andheri' not in o['localities'], o['localities'])
o = options('Rent', '', 'WAK')
check('API options: case-insensitive suggestion', any(s['text'] == 'Wakad' for s in o['suggestions']), o)
o = options('Projects', '', 'zen')
check('API options: builder suggestion', any(s['type'] == 'builder' and s['text'] == 'Zenith Buildcon' for s in o['suggestions']), o)
o = options('Projects', '', 'hidden')
check('API options: hidden records never suggested', not o['suggestions'], o)


# ------------------------------------------------------------------------------------------------------------------------ browser
SEARCH_PATHS = re.compile(r'/cust_api/(search_location|filter_property|search_properties|search_options|search_suggestions|property_search_filter|get_citywise_property_count)\b')
PROJECT_PATHS = re.compile(r'/cust_api/(all_project_list|get_project_details)\b')
fail = {}                     # path fragment -> 'abort' | 500
calls = []                    # (path, request body)
console = []


def handle(route):
    req = route.request
    url = req.url
    if url.startswith('http://localhost:4000'):
        rel = urlsplit(url).path.lstrip('/')
        f = BUILD / rel
        if not rel or not f.is_file():
            f = BUILD / 'index.html'
        return route.fulfill(status=200, body=f.read_bytes(), content_type=mimetypes.guess_type(f.name)[0] or 'application/octet-stream')
    if url.startswith('http://localhost:8000'):
        path = url[len('http://localhost:8000'):]
        calls.append((path, req.post_data or ''))
        for frag, mode in fail.items():
            if frag in path:
                if mode == 'abort':
                    return route.abort()
                return route.fulfill(status=mode, body='{"status":0}', content_type='application/json', headers={'Access-Control-Allow-Origin': '*'})
        base = SEARCH if SEARCH_PATHS.search(path) else PROJECT if PROJECT_PATHS.search(path) else MONO
        try:
            return route.continue_(url=base + path)
        except Exception:     # noqa: BLE001 - page closed meanwhile
            return None
    if url.startswith('https://maps.googleapis.com/maps/api/geocode'):
        return route.fulfill(status=200, content_type='application/json', headers={'Access-Control-Allow-Origin': '*'},
                             body='{"status":"OK","results":[{"address_components":[{"long_name":"Mumbai","types":["locality"]}]}]}')
    return route.abort()


VOICE = """
window.__voice = 'ok';
class R { start(){ setTimeout(()=>{ this.onstart && this.onstart(); const m = window.__voice;
  if (m === 'ok') this.onresult({results:[[{transcript:'Wakad.'}]]}); else this.onerror({error:m});
  this.onend && this.onend(); }, 50); } stop(){} }
window.SpeechRecognition = R; window.webkitSpeechRecognition = R;
"""


def new_page(browser, width=1366, height=850, scripts=(), **ctx_args):
    ctx = browser.new_context(viewport={'width': width, 'height': height}, **ctx_args)
    ctx.route('**/*', handle)
    for s in scripts:
        ctx.add_init_script(s)
    page = ctx.new_page()
    page.set_default_timeout(45000)
    page.on('pageerror', lambda e: console.append(f'pageerror {e}'))
    page.on('console', lambda m: m.type == 'error' and console.append(m.text))
    return page


def home(page):
    page.goto('http://localhost:4000/', wait_until='domcontentloaded')
    page.locator('[data-tab="Buy"]').wait_for()
    page.wait_for_timeout(900)


RESULTS = re.compile(r'/(searchdashboard|projectlist)\?')


def tab(page, key):
    """A category button opens that listing at once; come back to the home bar with the tab still chosen."""
    page.locator(f'[data-tab="{key}"]').click()
    page.wait_for_url(RESULTS)
    page.go_back()
    page.locator(f'[data-tab="{key}"][aria-selected="true"]').wait_for()
    page.wait_for_timeout(900)


def pick_city(page, name):
    page.locator('label:text-is("City")').locator('..').locator('button[aria-haspopup="listbox"]').click()
    for _ in range(3):         # the single-worker test containers can be slow: use the page's own Retry, as a visitor would
        opt = page.locator('.hero-dd button[role="option"]').filter(has_text=re.compile(name, re.I)).first
        try:
            opt.wait_for(timeout=30000)
            break
        except Exception:      # noqa: BLE001
            retry = page.locator('.hero-dd .hs-dd-note button', has_text='Retry')
            if retry.count():
                retry.click()
    opt.click()


def field(page, label):
    return page.locator('.search-field-label').filter(has_text=re.compile(f'^{label}$')).locator('..')


def type_button(page):
    return page.locator('.hero-field button[aria-haspopup="dialog"]')


def budget_button(page):
    return page.locator('.search-field-label').filter(has_text=re.compile('^Budget')).locator('..').locator('button[aria-haspopup="listbox"]')


def pick_types(page, *labels):
    type_button(page).click()
    for text in labels:
        page.locator('.pt-pop .pt-chip').filter(has_text=re.compile(f'^{re.escape(text)}$')).click()
    page.locator('.pt-pop .pt-apply').click()


def clear_types(page):
    btn = page.locator('.pt-pop .pt-clear')
    for _ in range(3):         # a late page scroll closes the popup by design: open it again
        if not page.locator('.pt-pop').count():
            type_button(page).click()
        try:
            btn.wait_for(timeout=8000)
            break
        except Exception:      # noqa: BLE001
            pass
    if btn.is_enabled():
        btn.click()
    page.keyboard.press('Escape')
    page.locator('.pt-pop').wait_for(state='detached')


def pick_budget(page, label):
    budget_button(page).click()
    page.locator('.hero-dd button').filter(has_text=re.compile(f'^{re.escape(label)}$')).click()


def search(page, press_enter=False):
    api = re.compile(r'/(filter_property|all_project_list)$')
    with page.expect_response(lambda r: bool(api.search(urlsplit(r.url).path)) and r.request.method == 'POST'
                              and ('/searchdashboard?' in page.url or '/projectlist?' in page.url), timeout=90000):
        if press_enter:
            page.locator('#search').press('Enter')
        else:
            page.locator('.hero-search-btn').click()
    page.wait_for_timeout(900)


def shown(page, want, label):
    page.get_by_text('Loading properties...').first.wait_for(state='detached', timeout=120000) if '/searchdashboard' in page.url else None
    """The names on the results page are exactly the expected records (every other seeded record is absent)."""
    try:
        for n in want:
            page.get_by_text(n, exact=False).first.wait_for(timeout=30000)
    except Exception:         # noqa: BLE001 - reported below with the names actually present
        pass
    text = page.inner_text('body')
    found = {m for m in ALL_NAMES if m in text}
    check(label, found == want, f'got {sorted(found)} want {sorted(want)} url {page.url}')


ALL_NAMES = {'QA ' + n for n in (
    'Buy Flat Baner', 'Buy Villa Kharadi', 'Buy Floor Andheri', 'Pending Flat Baner', 'HIDDEN Deleted', 'HIDDEN Rejected', 'Rent Furnished Baner',
    'Rent Bare Wakad', 'PG Girls Double', 'PG Men Private', 'PG Boys Triple', 'Plot Residential', 'Plot Commercial', 'Plot Farm',
    'Plot Industrial Legacy', 'Office Sale', 'Showroom Sale', 'Factory Sale', 'Shop Rent', 'Warehouse Lease Legacy', 'Skyline Heights',
    'Trade Square', 'Future Greens', 'HIDDEN Pending Project', 'HIDDEN Rejected Project', 'HIDDEN Deleted Project')}


def params(page):
    return {k: v[0] for k, v in parse_qs(urlsplit(page.url).query).items()}


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge', args=['--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests'])

    # ---------------- the six tabs, their filters and switching
    page = new_page(browser, scripts=(VOICE,))
    home(page)
    labels = [t.strip() for t in page.locator('[role="tab"][data-tab]').all_inner_texts()]
    check('six tabs, New Projects after Commercial', labels == ['Buy', 'Rent', 'PG', 'Plots / Land', 'Commercial', 'New Projects'], labels)
    check('desktop: all six tabs fit without scrolling', page.locator('.hs-tabs').evaluate('e => e.scrollWidth <= e.clientWidth + 1'))
    # ---------------- each button on its own: one click, the right page, the right records, one request
    EVERY = {'Buy': BUY_PUNE | q('Buy Floor Andheri'), 'Rent': q('Rent Furnished Baner', 'Rent Bare Wakad'),
             'PG': q('PG Girls Double', 'PG Men Private', 'PG Boys Triple'), 'Plot': q('Plot Residential', 'Plot Commercial', 'Plot Farm', 'Plot Industrial Legacy'),
             'Commercial': q('Plot Commercial', 'Plot Farm', 'Plot Industrial Legacy', 'Office Sale', 'Showroom Sale', 'Factory Sale', 'Shop Rent', 'Warehouse Lease Legacy'),
             'Projects': ALL}
    for key, want in EVERY.items():
        one = new_page(browser)
        home(one)
        calls.clear()
        one.locator(f'[data-tab="{key}"]').click()
        one.wait_for_url(RESULTS)
        check(f'{key} button: navigates immediately to its results page', ('/projectlist?' if key == 'Projects' else '/searchdashboard?') in one.url and params(one).get('tab') == key, one.url)
        shown(one, want, f'{key} button: exactly the {key} records')
        one.wait_for_timeout(2000)
        sent = [p for p, _ in calls if re.search(r'/(filter_property|search_properties|all_project_list)$', p)]
        check(f'{key} button: one request to the right API', sent == ['/cust_api/all_project_list' if key == 'Projects' else '/cust_api/filter_property'], sent)
        one.screenshot(path=str(SHOTS / f'button-{key}.png'))
        one.reload(wait_until='domcontentloaded')
        shown(one, want, f'{key} button: same category after refresh')
        one.go_back()
        one.locator(f'[data-tab="{key}"][aria-selected="true"]').wait_for()
        check(f'{key} button: back returns home with the tab selected', urlsplit(one.url).path == '/', one.url)
        one.context.close()
    keyb = new_page(browser)
    home(keyb)
    keyb.locator('[data-tab="Rent"]').focus()
    keyb.keyboard.press('Enter')
    keyb.wait_for_url(RESULTS)
    check('keyboard: Enter on a category button navigates too', params(keyb).get('tab') == 'Rent', keyb.url)
    home(keyb)
    pick_city(keyb, '^mumbai')
    keyb.locator('[data-tab="Buy"]').click()
    keyb.wait_for_url(RESULTS)
    shown(keyb, q('Buy Floor Andheri'), 'category button keeps the chosen city')
    keyb.context.close()

    want_types = {'Buy': ['Apartment / Flat', 'Independent House / Villa', 'Builder Floor', 'Farm House'],
                  'Rent': ['Apartment / Flat', 'Independent House / Villa', 'Builder Floor', 'Farm House'],
                  'PG': ['Apartment / Flat', 'Independent House / Villa', 'Builder Floor'],
                  'Plot': ['Residential Plot', 'Commercial Plot', 'Industrial Land', 'Agricultural / Farm Land'],
                  'Commercial': ['Office Space', 'Shop', 'Showroom', 'Warehouse', 'Industrial Property', 'Hospitality'],
                  'Projects': ['Residential Projects', 'Commercial Projects']}
    extras = {'Rent': ['Furnished', 'Semi-Furnished', 'Unfurnished'], 'PG': ['Boys PG', 'Girls PG', 'Single Sharing', 'Double Sharing', 'Triple Sharing'],
              'Projects': ['Under Construction', 'Ready to Move', 'Upcoming Projects']}
    titles = {'Buy': 'Purchase price', 'Rent': 'Monthly rent', 'PG': 'Monthly charges', 'Plot': 'Total land price', 'Commercial': 'Purchase price', 'Projects': 'Project price'}
    for key in want_types:
        tab(page, key)
        selected = [t for t in want_types if page.locator(f'[data-tab="{t}"]').get_attribute('aria-selected') == 'true']
        style = page.locator(f'[data-tab="{key}"]').evaluate('e => getComputedStyle(e).backgroundImage')
        check(f'{key}: tab becomes active with the red gradient', selected == [key] and 'linear-gradient' in style, (selected, style))
        type_button(page).click()
        chips = [c.strip() for c in page.locator('.pt-pop .pt-chip').all_inner_texts()]
        chips = [c for c in chips if not re.match(r'^\d\+? BHK$', c)]
        check(f'{key}: property type list is category specific', chips == want_types[key] + extras.get(key, []), chips)
        top = page.locator('.pt-pop .pt-chip').first.evaluate('e => { const r = e.getBoundingClientRect(); const h = document.elementFromPoint(r.x + r.width/2, r.y + r.height/2); return e === h || e.contains(h) }')
        check(f'{key}: type dropdown is on top of the hero (clickable)', top)
        page.keyboard.press('Escape')
        budget_button(page).click()
        title = page.locator('.hero-dd .hs-dd-title').inner_text().strip()
        check(f'{key}: budget uses {titles[key]}', title.lower() == titles[key].lower(), title)
        page.keyboard.press('Escape')

    tab(page, 'Commercial')
    check('Commercial: no extra "I want to / Buy / Rent" row', page.locator('.hs-deal').count() == 0 and 'I want to' not in page.inner_text('body'))

    tab(page, 'Buy')
    pick_city(page, '^pune')
    pick_types(page, 'Apartment / Flat')
    pick_budget(page, '₹25 Lakh - ₹50 Lakh')
    tab(page, 'Rent')
    check('switching: budget of another price model is cleared', budget_button(page).inner_text().strip() == 'Any budget', budget_button(page).inner_text())
    check('switching: compatible type and the city are kept', 'Apartment / Flat' in type_button(page).inner_text() and 'une' in field(page, 'City').inner_text().lower())
    tab(page, 'Plot')
    check('switching: incompatible type is dropped', 'Any Property Type' in type_button(page).inner_text(), type_button(page).inner_text())

    # ---------------- search per category, checked against the seeded records
    tab(page, 'Buy')
    search(page)
    check('buy search URL is shareable', page.url.startswith('http://localhost:4000/searchdashboard?') and params(page).get('tab') == 'Buy', page.url)
    shown(page, BUY_PUNE, 'UI buy results')
    broken = page.locator('img[alt="Cover"]').evaluate_all('l => l.filter(i => !i.naturalWidth).length')
    check('missing property images show a placeholder', broken == 0 and page.locator('img[alt="Cover"]').count() > 0, broken)
    page.screenshot(path=str(SHOTS / 'results-buy.png'))
    page.reload(wait_until='domcontentloaded')
    shown(page, BUY_PUNE, 'browser refresh keeps filters and results')
    shared = page.url
    page.go_back()
    page.locator('[data-tab="Buy"]').wait_for()
    check('back navigation returns home with tab and city restored', page.locator('[data-tab="Buy"]').get_attribute('aria-selected') == 'true' and 'une' in field(page, 'City').inner_text().lower(), page.url)
    page.go_forward()
    shown(page, BUY_PUNE, 'forward navigation restores the results')
    other = new_page(browser)
    other.goto(shared, wait_until='domcontentloaded')
    shown(other, BUY_PUNE, 'shared URL works in a fresh browser without login')
    other.context.close()

    home(page)
    clear_types(page)
    pick_types(page, 'Apartment / Flat', '2 BHK')
    pick_budget(page, '₹25 Lakh - ₹50 Lakh')
    search(page)
    shown(page, q('Buy Flat Baner', 'Pending Flat Baner'), 'UI buy: type + BHK + budget combined')

    home(page)
    tab(page, 'Rent')
    clear_types(page)
    pick_types(page, 'Apartment / Flat', 'Furnished')
    pick_budget(page, '₹10,000 - ₹20,000 / month')
    search(page)
    shown(page, q('Rent Furnished Baner'), 'UI rent: furnished apartment within monthly budget')

    home(page)
    tab(page, 'PG')
    clear_types(page)
    pick_types(page, 'Boys PG', 'Single Sharing')
    search(page)
    shown(page, q('PG Men Private'), 'UI pg: boys + single sharing')
    home(page)
    tab(page, 'PG')
    check('last search selection is restored on the home page', 'Boys PG' in type_button(page).inner_text(), type_button(page).inner_text())
    clear_types(page)
    search(page)
    shown(page, q('PG Girls Double', 'PG Men Private', 'PG Boys Triple'), 'UI pg: all accommodation')

    home(page)
    tab(page, 'Plot')
    search(page)
    shown(page, q('Plot Residential', 'Plot Commercial', 'Plot Farm', 'Plot Industrial Legacy'), 'UI plots: all land')
    home(page)
    tab(page, 'Plot')
    clear_types(page)
    pick_types(page, 'Agricultural / Farm Land')
    search(page)
    shown(page, q('Plot Farm'), 'UI plots: agricultural / farm land')

    home(page)
    tab(page, 'Commercial')
    clear_types(page)
    pick_types(page, 'Office Space')
    search(page)
    shown(page, q('Office Sale'), 'UI commercial buy: office')
    home(page)
    tab(page, 'Commercial')
    clear_types(page)
    search(page)
    shown(page, q('Plot Commercial', 'Plot Farm', 'Plot Industrial Legacy', 'Office Sale', 'Showroom Sale', 'Factory Sale', 'Shop Rent', 'Warehouse Lease Legacy'),
          'UI commercial: Search shows sale and rental')
    home(page)
    tab(page, 'Commercial')
    pick_types(page, 'Shop')
    search(page)
    shown(page, q('Shop Rent'), 'UI commercial: property type finds a rental without any Buy/Rent choice')
    home(page)
    tab(page, 'Commercial')
    clear_types(page)
    pick_budget(page, '₹1 Crore - ₹3 Crore')
    search(page)
    shown(page, q('Plot Industrial Legacy', 'Showroom Sale'), 'UI commercial: purchase-price budget')

    home(page)
    tab(page, 'Projects')
    pick_city(page, 'all cities')
    search(page)
    check('projects search opens the project list', '/projectlist?' in page.url, page.url)
    shown(page, ALL, 'UI new projects: all approved projects')
    page.screenshot(path=str(SHOTS / 'results-projects.png'))
    for label, want in (('Under Construction', q('Skyline Heights')), ('Ready to Move', q('Trade Square')), ('Upcoming Projects', q('Future Greens')),
                        ('Commercial Projects', q('Trade Square')), ('Residential Projects', q('Skyline Heights', 'Future Greens'))):
        home(page)
        tab(page, 'Projects')
        clear_types(page)
        pick_types(page, label)
        search(page)
        shown(page, want, f'UI new projects: {label}')
    home(page)
    tab(page, 'Projects')
    clear_types(page)
    page.fill('#search', 'Zenith')
    page.keyboard.press('Escape')
    search(page, press_enter=True)
    shown(page, q('Trade Square'), 'UI new projects: builder name + Enter key')

    # ---------------- location field: autocomplete, keyboard, clear, voice, city, near me
    home(page)
    tab(page, 'Rent')
    pick_city(page, 'all cities')
    page.fill('#search', '')          # the previous search text is restored by design
    page.keyboard.press('Escape')
    page.wait_for_timeout(1500)
    calls.clear()
    page.locator('#search').click()
    page.locator('#search').press_sequentially('wak', delay=40)
    page.locator('#hs-suggestions [role="option"]', has_text='Wakad').first.wait_for()
    typed_calls = [c for c in calls if 'search_options' in c[0]]
    check('autocomplete is debounced', len(typed_calls) <= 2, len(typed_calls))
    page.screenshot(path=str(SHOTS / 'suggestions.png'))
    page.locator('#search').press('ArrowDown')
    check('keyboard: arrow highlights a suggestion', page.locator('#hs-option-0').get_attribute('aria-selected') == 'true')
    with page.expect_response(lambda r: 'filter_property' in r.url and '/searchdashboard?' in page.url, timeout=90000):
        page.locator('#search').press('Enter')
    check('keyboard: Enter picks it and runs the search', params(page).get('tab') == 'Rent' and 'une' in params(page).get('city', '').lower(), page.url)
    shown(page, q('Rent Bare Wakad'), 'UI picked suggestion searches that locality')
    home(page)
    page.locator('button[aria-label="Clear location"]').click()
    check('clear button empties the location', page.input_value('#search') == '')
    page.locator('#search').click()
    page.locator('#hs-suggestions .hs-dd-title').wait_for()
    check('city selected: its localities are offered', page.locator('#hs-suggestions [role="option"]').count() >= 1)
    page.keyboard.press('Escape')
    page.locator('button[aria-label="Voice Search"]').click()
    page.wait_for_function("document.querySelector('#search').value === 'Wakad'")
    check('voice search fills the location', True)
    for mode, words in (('not-allowed', 'allow microphone access'), ('no-speech', 'No speech detected'), ('network', 'Voice search failed')):
        page.evaluate(f"window.__voice = '{mode}'")
        page.locator('button[aria-label="Voice Search"]').click()
        page.get_by_role('alert').filter(has_text=words).wait_for(timeout=5000)
        check(f'voice: {mode} handled', True)
    nov = new_page(browser, scripts=('delete window.SpeechRecognition; delete window.webkitSpeechRecognition; Object.defineProperty(window,"webkitSpeechRecognition",{value:undefined}); Object.defineProperty(window,"SpeechRecognition",{value:undefined});',))
    home(nov)
    nov.locator('button[aria-label="Voice Search"]').click()
    nov.get_by_role('alert').filter(has_text='not supported').wait_for(timeout=5000)
    check('voice: unsupported browser handled', True)
    nov.context.close()

    near = new_page(browser, geolocation={'latitude': 19.07, 'longitude': 72.87}, permissions=['geolocation'])
    home(near)
    with near.expect_response(lambda r: 'filter_property' in r.url and '/searchdashboard?' in near.url, timeout=90000):
        near.locator('button[title="Search Near Me"]').click()
    check('near me: detected city is searched', params(near).get('city') == 'Mumbai', near.url)
    shown(near, q('Buy Floor Andheri'), 'near me results')
    near.context.close()
    denied = new_page(browser, scripts=('navigator.geolocation.getCurrentPosition = (ok, bad) => bad({code: 1});',))
    home(denied)
    denied.locator('button[title="Search Near Me"]').click()
    denied.get_by_role('alert').filter(has_text='allow location access').wait_for(timeout=5000)
    check('near me: permission denial handled', True)
    denied.context.close()

    # ---------------- validation, empty states, API failures
    home(page)
    tab(page, 'Buy')
    page.fill('#search', '')
    budget_button(page).click()
    page.fill('input[aria-label="Minimum budget"]', '900000')
    page.fill('input[aria-label="Maximum budget"]', '100000')
    check('budget: min above max shows an error', 'cannot be more than' in page.locator('.hs-dd-error').inner_text())
    page.locator('input[aria-label="Maximum budget"]').press('Enter')
    page.wait_for_timeout(500)
    check('budget: invalid range does not search', urlsplit(page.url).path == '/', page.url)
    page.fill('input[aria-label="Minimum budget"]', '4000000')
    page.fill('input[aria-label="Maximum budget"]', '4550000')
    with page.expect_response(lambda r: 'filter_property' in r.url and '/searchdashboard?' in page.url, timeout=90000):
        page.locator('input[aria-label="Maximum budget"]').press('Enter')
    check('custom budget is sent as numbers', params(page).get('min') == '4000000' and params(page).get('max') == '4550000', page.url)

    home(page)
    tab(page, 'Buy')
    page.fill('#search', 'zzzz-nothing')
    page.keyboard.press('Escape')
    search(page)
    page.get_by_text('No matching properties found. Try changing your location or filters.').wait_for()
    check('empty state: properties', True)
    home(page)
    tab(page, 'Projects')
    page.fill('#search', 'zzzz-nothing')
    page.keyboard.press('Escape')
    search(page)
    page.get_by_text('No matching projects found. Try another city or budget.').wait_for()
    check('empty state: projects', True)

    for mode in ('abort', 500):
        for path, url, words, empty in (('filter_property', 'searchdashboard?tab=Buy&city=Pune', 'Could not load properties', 'No matching properties'),
                                        ('all_project_list', 'projectlist?tab=Projects&city=Pune', 'Could not load projects', 'No matching projects')):
            fail[path] = mode
            page.goto('http://localhost:4000/' + url, wait_until='domcontentloaded')
            page.get_by_text(words).wait_for()
            check(f'API failure ({mode}) {path}: error, not an empty state', page.get_by_text(empty).count() == 0)
            fail.clear()
            page.get_by_role('button', name='Retry').click()
            page.get_by_text('QA ').first.wait_for()
            check(f'API failure ({mode}) {path}: Retry recovers', True)
    fail['search_options'] = 500
    home(page)
    tab(page, 'Rent')
    page.fill('#search', '')
    page.locator('#search').click()
    page.locator('#search').press_sequentially('ban')     # suggestions start at 3 characters
    page.get_by_text('Suggestions are unavailable').wait_for()
    check('suggestion failure is reported and search still possible', page.locator('.hero-search-btn').is_enabled())
    fail.clear()
    page.context.close()

    # ---------------- mobile and dark mode
    mob = new_page(browser, 390, 844, has_touch=True)
    home(mob)
    check('mobile: tabs scroll horizontally', mob.locator('.hs-tabs').evaluate('e => e.scrollWidth > e.clientWidth && getComputedStyle(e).overflowX === "auto"'))
    check('mobile: page itself does not scroll sideways', mob.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), mob.evaluate('document.documentElement.scrollWidth'))
    tab(mob, 'Projects')
    check('mobile: New Projects reachable', mob.locator('[data-tab="Projects"]').get_attribute('aria-selected') == 'true')
    mob.locator('[data-tab="Projects"]').scroll_into_view_if_needed()
    mob.screenshot(path=str(SHOTS / 'mobile-home.png'), full_page=True)
    type_button(mob).click()
    mob.wait_for_timeout(700)
    mob.screenshot(path=str(SHOTS / 'mobile-types.png'))
    mob.locator('.pt-pop .pt-apply').click()
    search(mob)
    shown(mob, ALL, 'mobile: project search')
    mob.screenshot(path=str(SHOTS / 'mobile-projects.png'))
    home(mob)
    tab(mob, 'Rent')
    search(mob)
    shown(mob, q('Rent Furnished Baner', 'Rent Bare Wakad'), 'mobile: rent search')
    mob.context.close()

    for theme in ('light', 'dark'):
        d = new_page(browser, scripts=(f"localStorage.setItem('apnaghar_theme','{theme}')",))
        home(d)
        check(f'{theme}: theme applied', (d.locator('html').get_attribute('data-theme') == 'dark') == (theme == 'dark'))
        d.screenshot(path=str(SHOTS / f'home-{theme}.png'))
        tab(d, 'PG')
        type_button(d).click()
        d.wait_for_timeout(400)
        d.screenshot(path=str(SHOTS / f'types-{theme}.png'))
        d.keyboard.press('Escape')
        budget_button(d).click()
        d.wait_for_timeout(700)
        if theme == 'dark':
            bg = d.locator('.hero-dd').evaluate('e => getComputedStyle(e).backgroundColor')
            well = d.locator('.hero-field:focus-within').evaluate('e => getComputedStyle(e).backgroundColor')
            check('dark: dropdown and focused field are dark', bg == 'rgb(30, 41, 59)' and well == 'rgb(15, 23, 42)', (bg, well))
        d.screenshot(path=str(SHOTS / f'budget-{theme}.png'))
        d.keyboard.press('Escape')
        search(d)
        shown(d, q('PG Girls Double', 'PG Men Private', 'PG Boys Triple'), f'{theme}: PG search')
        d.screenshot(path=str(SHOTS / f'results-pg-{theme}.png'))
        d.context.close()
    browser.close()

errors = [c for c in console if c.startswith('pageerror')]
check('no uncaught page errors', not errors, errors[:5])
seen = {}
for c in console:
    seen[c[:180]] = seen.get(c[:180], 0) + 1
print('\nconsole errors (message x count):')
for k, v in sorted(seen.items(), key=lambda x: -x[1])[:15]:
    print(f'  {v} x {k}')
bad = [n for n, ok in results if not ok]
print(f'\n{len(results) - len(bad)}/{len(results)} passed')
sys.exit(1 if bad else 0)
