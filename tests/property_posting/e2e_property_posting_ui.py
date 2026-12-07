"""Browser test of the real posting form (Edge) against posting_stack.py (`up` + `serve`).

    python tests/property_posting/e2e_property_posting_ui.py [screenshot_dir]

Every dropdown the form shows gets its first real option and every empty box a value, so a dropdown value the backend rejects fails here.
"""
import io
import re
import sys
import tempfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

from posting_stack import DB, SITE, USERS, mongo

db = mongo[DB]
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.gettempdir()) / 'posting_ui'
SHOTS.mkdir(parents=True, exist_ok=True)
results, console = [], []


def check(name, ok, detail=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'), flush=True)


def picture(name, colour):
    path = SHOTS / name
    Image.new('RGB', (480, 320), colour).save(path)
    return str(path)


COVER = picture('cover.png', 'darkred')
PHOTOS = [picture(f'photo{i}.jpg', c) for i, c in enumerate(('navy', 'olive', 'teal'))]
BAD = SHOTS / 'notes.txt'
BAD.write_text('not an image')


def session(browser, user, width=1366):
    context = browser.new_context(viewport={'width': width, 'height': 900})
    values = {'accessToken': str(USERS[user]), 'user_type': 'N/A', 'user_name': 'N/A', 'Mobile_Number': 'N/A', 'user_email': 'N/A'}
    context.add_init_script(f'for (const [k, v] of Object.entries({values!r})) sessionStorage.setItem(k, v);')
    page = context.new_page()
    page.on('pageerror', lambda e: console.append(str(e)))
    return context, page


def next_step(page):
    page.locator('.pyp-footer button.pyp-btn-primary').click()
    page.wait_for_timeout(500)


def chip(page, label):
    page.locator('button.pyp-chip', has_text=re.compile(rf'^\s*{re.escape(label)}\s*$')).first.click()
    page.wait_for_timeout(250)


def fill_visible(page):
    for _ in range(2):      # some boxes only appear after another choice
        for select in page.locator('.pyp-page select:visible').all():
            if select.input_value() == '':
                options = select.locator('option').evaluate_all('o => o.map(x => x.value).filter(v => v && v !== "Later")')
                if options:
                    select.select_option(options[0])
        for box in page.locator('.pyp-page input:visible, .pyp-page textarea:visible').all():
            kind = box.get_attribute('type') or 'text'
            ident = box.get_attribute('id') or ''
            if kind in ('text', 'number', None) and not ident.startswith('react-select') and not box.input_value() and box.is_editable():
                box.fill('QA demo description' if box.evaluate('e => e.tagName') == 'TEXTAREA' else '500')
            elif kind == 'date' and not box.input_value():
                box.fill('2027-06-01')
        page.wait_for_timeout(200)


def to_photos(page, name, category, building, ptype):
    page.goto(f'{SITE}/add_new_property')
    page.get_by_placeholder('Enter Name').wait_for(timeout=60000)
    page.get_by_placeholder('Enter Name').fill(name)
    chip(page, category)
    if category != 'Paying Guest':
        chip(page, building)
    chip(page, ptype)
    next_step(page)
    page.locator('.pyp-page input[placeholder="Search your property address"], .pyp-page input[placeholder="Loading Google Maps..."]').first.fill('QA Street 5 Baner')
    page.keyboard.press('Escape')
    country = page.locator('.pyp-page select:visible').nth(0)
    country.select_option('IN')
    page.locator('.pyp-page select:visible').nth(1).select_option('Maharashtra')
    page.get_by_placeholder('Enter City').fill('QAville')
    page.get_by_placeholder('Zip Code').fill('411045')
    next_step(page)
    page.get_by_text('Area Details').first.wait_for(timeout=15000)
    fill_visible(page)
    next_step(page)
    try:
        page.locator('.pyp-amenity').first.wait_for(timeout=45000)
    except Exception:
        errors = page.locator('.text-red-500:visible').all_inner_texts()
        raise AssertionError(f'stuck on property details: {[e for e in errors if len(e) > 2]}')
    page.locator('.pyp-amenity').nth(0).click()
    page.locator('.pyp-amenity').nth(1).click()
    next_step(page)
    page.locator('input[name="cover_image"]').set_input_files(COVER)
    page.locator('input[type="file"][multiple]').set_input_files(PHOTOS)
    page.wait_for_timeout(300)
    page.get_by_role('button', name='Remove photo 2').click()
    page.wait_for_timeout(300)


def submit(page, clicks=1):
    sent, replies = [], []
    on_request = lambda r: r.url.endswith('/cust_api/post_property') and r.method == 'POST' and sent.append(r.headers.get('content-type', ''))
    on_response = lambda r: r.url.endswith('/cust_api/post_property') and replies.append(r)
    page.on('request', on_request)
    page.on('response', on_response)
    button = page.locator('.pyp-footer button.pyp-btn-primary')
    if clicks > 1:
        button.evaluate(f'b => {{ for (let i = 0; i < {clicks}; i++) b.click(); }}')
    else:
        button.click()
    for _ in range(120):
        if replies:
            break
        page.wait_for_timeout(500)
    page.wait_for_timeout(1500)
    page.remove_listener('request', on_request)
    page.remove_listener('response', on_response)
    return sent, replies


SCENARIOS = [
    ('mobile', 'Sell', 'Residential', 'Apartment', 'Buy'),
    ('email', 'Rent/Lease', 'Residential', 'Apartment', 'Rent'),
    ('email', 'Paying Guest', 'Residential', 'Apartment', 'PG'),
    ('mobile', 'Sell', 'Residential', 'Plot/Land', 'Residential plot'),
    ('email', 'Sell', 'Commercial', 'Office', 'Commercial sale'),
    ('mobile', 'Rent/Lease', 'Commercial', 'Office', 'Commercial rent'),
    ('mobile', 'Rent/Lease', 'Commercial', 'Storage', 'Commercial storage rent'),
    ('mobile', 'Sell', 'Commercial', 'Plot/Land', 'Commercial land'),
    ('email', 'Sell', 'Commercial', 'Retail', 'Retail sale'),
    ('mobile', 'Sell', 'Commercial', 'Industry', 'Industry sale'),
    ('mobile', 'Rent/Lease', 'Commercial', 'Hospitality', 'Hospitality rent'),
    ('mobile', 'Sell', 'Residential', 'Farmhouse', 'Farmhouse sale'),
    ('mobile', 'Sell', 'Residential', 'Other', 'Other residential sale'),
    ('email', 'Rent/Lease', 'Residential', 'Builder Floor', 'Builder floor rent'),
    ('email', 'Sell', 'Residential', '1RK/Studio Apartment', 'Studio sale'),
]

with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    db.counts.update_many({'free_post_count': {'$gt': 0}}, {'$set': {'free_post_count': 200}})

    for i, (user, category, building, ptype, label) in enumerate(SCENARIOS):
        context, page = session(browser, user)
        name = f'QA UI {i} {label}'
        try:
            to_photos(page, name, category, building, ptype)
            sent, replies = submit(page, clicks=3 if i == 0 else 1)
            body = replies[0].text()[:300] if replies else 'no response'
            saved = db.property.find_one({'property_name': name})
            check(f'{label} ({user} user): form submits and is saved', bool(replies) and replies[0].status == 201 and saved is not None, body)
            if saved:
                check(f'  {label}: owner, cover and the 2 photos kept after removing one',
                      saved['user_id'] == str(USERS[user]) and saved['cover_image'] and db.property_images.count_documents({'property_id': saved['_id']}) == 2,
                      db.property_images.count_documents({'property_id': saved['_id']}))
            if i == 0:
                check('3 rapid clicks send one request and create one property', len(sent) == 1 and db.property.count_documents({'property_name': name}) == 1, len(sent))
                check('multipart boundary set by the browser', bool(sent) and 'boundary=' in sent[0], sent)
                check('success message shown', page.get_by_text('Property posted successfully.').count() > 0)
                page.get_by_text(name).first.wait_for(timeout=30000)
                check('returns to My Properties with the new listing', page.url.endswith('/dashboard'), page.url)
                page.reload()
                page.get_by_role('heading', name='My Properties').or_(page.get_by_text('My Properties').first).first.wait_for(timeout=30000)
        except Exception as e:     # noqa: BLE001
            page.screenshot(path=str(SHOTS / f'fail_{i}.png'), full_page=True)
            check(f'{label} ({user} user)', False, str(e)[:400])
        context.close()

    # a refused submission keeps the form, shows the real reason and can be resubmitted
    context, page = session(browser, 'nophone')
    name = 'QA UI retry'
    try:
        to_photos(page, name, 'Sell', 'Residential', 'Apartment')
        _, replies = submit(page)
        page.wait_for_timeout(800)
        text = page.locator('body').inner_text()
        check('backend reason shown instead of "Failed to post property."', 'add a contact number' in text and 'Failed to post property' not in text and 'posted successfully' not in text,
              replies and replies[0].text()[:200])
        check('user stays on the form', page.url.endswith('/add_new_property'), page.url)
        page.screenshot(path=str(SHOTS / 'error.png'), full_page=True)
        db.users.update_one({'_id': USERS['nophone']}, {'$set': {'unverified_mobile': '9000000099'}})
        for _ in range(4):
            if page.locator('input[name="cover_image"]').count():
                break
            next_step(page)
        kept = page.get_by_role('button', name=re.compile('^Remove photo')).count()
        check('chosen photos are still there', kept == 2 and page.get_by_role('button', name='Remove cover photo').count() == 1, kept)
        page.locator('input[type="file"][multiple]').set_input_files(str(BAD))
        page.wait_for_timeout(500)
        check('unsupported file is refused in the browser', 'is not a supported image' in page.locator('body').inner_text())
        _, replies = submit(page)
        check('corrected form resubmits successfully, once', db.property.count_documents({'property_name': name}) == 1, replies and replies[0].text()[:200])
    except Exception as e:     # noqa: BLE001
        page.screenshot(path=str(SHOTS / 'fail_retry.png'), full_page=True)
        check('error and retry flow', False, str(e)[:400])
    context.close()

    # posting limit
    context, page = session(browser, 'exhausted')
    page.goto(f'{SITE}/add_new_property')
    try:
        page.get_by_text('Free Property Posting Limit Reached').wait_for(timeout=40000)
        check('exhausted quota shows the existing limit dialog', True)
    except Exception as e:     # noqa: BLE001
        check('exhausted quota shows the existing limit dialog', False, str(e)[:200])
    context.close()

    # My Properties layout at several widths
    for width in (1440, 1200, 1100, 1024, 900, 768, 390):
        context, page = session(browser, 'mobile', width)
        page.goto(f'{SITE}/dashboard')
        page.evaluate('() => history.replaceState({key: "x", state: {page: "myProperties"}}, "", "/dashboard")')
        page.reload()
        try:
            page.get_by_text('Posted on:').first.wait_for(timeout=40000)
            page.wait_for_timeout(800)
            facts = page.evaluate('''() => {
              const cards = [...document.querySelectorAll('div')].filter(d => d.className.includes && d.className.includes('flex-wrap items-center gap-4 p-4'));
              return {cards: cards.length,
                overflow: cards.filter(c => c.scrollWidth > c.clientWidth + 1).length,
                tall: cards.map(c => c.querySelector('h3 ~ p.whitespace-nowrap')).filter(Boolean).filter(p => p.getBoundingClientRect().height > 34).length,
                narrow: cards.map(c => c.querySelector('h3')).filter(h => h.getBoundingClientRect().width < 100).length,
                page: document.documentElement.scrollWidth - window.innerWidth}
            }''')
            check(f'My Properties layout at {width}px: no overflow, one-line price, readable title',
                  facts['cards'] > 0 and not facts['overflow'] and not facts['tall'] and not facts['narrow'] and facts['page'] <= 1, facts)
            page.screenshot(path=str(SHOTS / f'list_{width}.png'))
        except Exception as e:     # noqa: BLE001
            page.screenshot(path=str(SHOTS / f'fail_list_{width}.png'))
            check(f'My Properties layout at {width}px', False, str(e)[:300])
        context.close()

    # edit and delete from the dashboard
    context, page = session(browser, 'mobile')
    try:
        target = db.property.find_one({'property_name': {'$regex': '^QA UI 0 '}})
        page.goto(f'{SITE}/edit_property/{target["_id"]}')
        page.get_by_placeholder('Enter Name').wait_for(timeout=40000)
        page.wait_for_timeout(3000)
        page.get_by_placeholder('Enter Name').fill('QA UI edited listing')
        for _ in range(4):
            next_step(page)
            fill_visible(page)
        with page.expect_response(lambda r: r.url.endswith('/cust_api/edit_property'), timeout=60000) as reply:
            page.get_by_role('button', name=re.compile(r'^\s*(Submit|Update)')).last.click()
        page.wait_for_timeout(1500)
        check('edit property through the form', reply.value.status == 200 and db.property.find_one({'_id': target['_id']})['property_name'] == 'QA UI edited listing', reply.value.text()[:300])
    except Exception as e:     # noqa: BLE001
        page.screenshot(path=str(SHOTS / 'fail_edit.png'), full_page=True)
        check('edit property through the form', False, str(e)[:400])
    try:
        page.goto(f'{SITE}/dashboard')
        page.evaluate('() => history.replaceState({key: "x", state: {page: "myProperties"}}, "", "/dashboard")')
        page.reload()
        page.get_by_text('Posted on:').first.wait_for(timeout=40000)
        newest = db.property.find({'user_id': str(USERS['mobile']), 'deleted_at': None}).sort('_id', -1).limit(1)[0]
        page.get_by_role('button', name='Create Offer').first.click()
        page.get_by_text('Offer Details').wait_for(timeout=10000)
        check('Create Offer button opens the offer dialog', True)
        page.reload()
        page.get_by_text('Posted on:').first.wait_for(timeout=40000)
        page.get_by_role('button', name='Delete property').first.click()
        with page.expect_response(lambda r: 'delete_listing_property' in r.url, timeout=30000):
            page.get_by_role('button', name=re.compile(r'^\s*(Yes|Delete|Confirm)', re.I)).last.click()
        page.wait_for_timeout(1000)
        check('delete property from My Properties', db.property.find_one({'_id': newest['_id']})['deleted_at'] is not None)
    except Exception as e:     # noqa: BLE001
        page.screenshot(path=str(SHOTS / 'fail_delete.png'), full_page=True)
        check('create offer / delete from My Properties', False, str(e)[:400])
    context.close()
    browser.close()

unexpected = [c for c in console if 'jQuery' not in c]
check('no uncaught page errors', not unexpected, unexpected[:5])
print(f'\n{sum(results)}/{len(results)} checks passed; screenshots in {SHOTS}')
sys.exit(0 if all(results) else 1)
