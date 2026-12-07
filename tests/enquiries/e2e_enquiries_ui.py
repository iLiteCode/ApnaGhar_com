"""Browser checks for Enquiries & Leads on the isolated stack: one clearly marked demo enquiry through its whole lifecycle.
    python tests/enquiries/enquiry_stack.py up ; python tests/enquiries/enquiry_stack.py serve ; python tests/enquiries/e2e_enquiries_ui.py <folder for screenshots>
Call / e-mail / WhatsApp are only inspected (link targets), never opened."""
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

from enquiry_stack import DB, SITE, accounts, mongo, seed

SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.gettempdir()) / 'enquiry_ui'
SHOTS.mkdir(parents=True, exist_ok=True)
seed()                      # fresh copy of the existing enquiries
db = mongo[DB]
tokens = accounts()
EXISTING = list(db.property_enquiry.find().sort('_id', 1))
NAME = 'DEMO ENQUIRY - QA TEST'
results, errors = [], []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:400]}'), flush=True)


def session(browser, who='super', width=1366, height=860):
    ctx = browser.new_context(viewport={'width': width, 'height': height}, accept_downloads=True)
    ctx.add_init_script(f"sessionStorage.setItem('token', '{tokens[who][0]}'); window.__opened = []; window.open = (u) => {{ window.__opened.push(u); return null; }};")
    page = ctx.new_page()
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and errors.append(f"{m.text} {m.location.get('url', '')}"))
    return ctx, page


def goto(page):
    page.goto(f'{SITE}/admin/inquiry')
    page.get_by_role('heading', name='Enquiries & Leads').wait_for(timeout=60000)
    page.get_by_test_id('stat-value-total').filter(has_text=re.compile(r'^\d+$')).wait_for(timeout=60000)


def stat(page, key):
    return int(page.get_by_test_id(f'stat-value-{key}').inner_text())


def settle(page):
    page.wait_for_timeout(900)
    page.locator('[aria-busy="true"]').wait_for(state='detached', timeout=30000)


def rows(page):
    return page.get_by_test_id('enquiry-row')


def field(box, label):
    return box.locator('label', has_text=label).locator('input, select, textarea').first


def menu(page, name, item=None):
    page.get_by_role('button', name=f'Actions for {name}').first.click()
    page.get_by_role('menu').wait_for()
    if item:
        page.get_by_role('menuitem', name=item, exact=True).click()
    else:
        return page.get_by_role('menuitem').all_inner_texts()


def confirm(page, title, button=None):
    box = page.get_by_role('dialog', name=title)
    box.get_by_role('button', name=button or title, exact=True).click()
    box.wait_for(state='detached', timeout=30000)
    settle(page)


def doc():
    return db.property_enquiry.find_one({'name': {'$regex': '^DEMO ENQUIRY'}})


def step(name, run):
    try:
        run()
    except Exception as e:     # noqa: BLE001
        page.screenshot(path=str(SHOTS / f'fail_{len(results)}.png'))
        check(name, False, e)
        page.keyboard.press('Escape')
        goto(page)


with sync_playwright() as p:
    browser = p.chromium.launch(channel='msedge', headless=True)
    ctx, page = session(browser)

    def load():
        goto(page)
        check('page loads with the new title and the existing records', rows(page).count() == len(EXISTING) and stat(page, 'total') == len(EXISTING), (rows(page).count(), stat(page, 'total')))
        check('six statistic cards', all(page.get_by_test_id(f'stat-{k}').count() == 1 for k in ('total', 'new', 'followups', 'contacted', 'converted', 'closed')))
        check('seven status tabs with counts', page.get_by_role('tab').count() == 7)
        text = rows(page).first.inner_text()
        check('missing values are spelled out', 'not provided' in text.lower() or '@' in text, text)
        page.screenshot(path=str(SHOTS / '1_list.png'), full_page=True)
    step('load', load)

    def add():
        page.get_by_role('button', name='Add Enquiry').first.click()
        box = page.get_by_role('dialog', name='Add Enquiry')
        box.get_by_role('button', name='Add Enquiry').click()
        box.get_by_text('Choose a property or project from the list.').wait_for()
        check('Add Enquiry shows validation messages', True)
        field(box, 'Find property').fill('QA Demo')
        box.get_by_role('option', name=re.compile('QA Demo Residency')).click()
        field(box, 'Customer name').fill(NAME)
        field(box, 'Mobile number').fill('9000000055')
        field(box, 'E-mail').fill('demo.enquiry@example.invalid')
        field(box, 'Message').fill('DEMO: please share the site visit timing.')
        box.get_by_role('button', name='Add Enquiry').evaluate('b => { b.click(); b.click(); b.click(); }')
        box.wait_for(state='detached', timeout=30000)
        settle(page)
        check('demo enquiry created once, even with a triple click', db.property_enquiry.count_documents({'name': NAME}) == 1)
        check('it appears in the table and the counters', rows(page).count() == len(EXISTING) + 1 and stat(page, 'total') == len(EXISTING) + 1 and stat(page, 'new') == len(EXISTING) + 1)
    step('add enquiry', add)

    def details():
        rows(page).filter(has_text=NAME).get_by_role('button', name=re.compile('^ENQ-')).click()
        drawer = page.get_by_role('dialog', name='Enquiry details')
        drawer.get_by_text('Activity timeline').wait_for(timeout=30000)
        text = drawer.inner_text()
        check('drawer shows customer, property and enquiry details', all(x in text for x in (NAME, 'QA Demo Residency', 'please share the site visit timing', 'demo.enquiry@example.invalid', 'Enquiry created')), text[:600])
        check('call and e-mail links point at the enquiry contact', drawer.locator('a[href="tel:9000000055"]').count() == 1 and drawer.locator('a[href^="mailto:demo.enquiry@example.invalid"]').count() == 1)
        drawer.get_by_role('button', name='WhatsApp').click()
        check('WhatsApp opens a chat link for the number', page.evaluate('() => window.__opened') == ['https://wa.me/919000000055'], page.evaluate('() => window.__opened'))
        drawer.get_by_role('textbox', name='Internal note').fill('DEMO internal note')
        drawer.get_by_role('button', name='Add', exact=True).click()
        drawer.get_by_text('Note added').first.wait_for(timeout=30000)
        check('internal note saved', doc()['crm']['notes'][0]['text'] == 'DEMO internal note')
        drawer.get_by_role('button', name='Schedule Follow-up').click()
        box = page.get_by_role('dialog', name='Schedule Follow-up')
        field(box, 'Follow-up date and time').fill((datetime.now() + timedelta(days=2)).strftime('%Y-%m-%dT11:30'))
        field(box, 'Assigned admin').select_option(label='qastaff')
        field(box, 'Internal note').fill('DEMO call back')
        confirm(page, 'Schedule Follow-up')
        drawer.get_by_test_id('followup').first.wait_for()
        check('follow-up stored and shown', doc()['crm']['followups'][0]['state'] == 'scheduled' and doc()['crm']['status'] == 'follow_up')
        page.screenshot(path=str(SHOTS / '2_drawer.png'))
        drawer.get_by_role('button', name='Reschedule').click()
        box = page.get_by_role('dialog', name='Reschedule Follow-up')
        field(box, 'Follow-up date and time').fill((datetime.now() + timedelta(days=4)).strftime('%Y-%m-%dT16:00'))
        confirm(page, 'Reschedule Follow-up')
        drawer.get_by_text('Follow-up rescheduled').first.wait_for()
        drawer.get_by_role('button', name='Mark Completed').click()
        drawer.get_by_text('Follow-up completed').first.wait_for(timeout=30000)
        check('reschedule and complete keep history', sorted(f['state'] for f in doc()['crm']['followups']) == ['completed', 'rescheduled'])
        drawer.get_by_role('button', name='View Property').click()
        page.wait_for_url(re.compile('/property-details/6e00000000000000000000(02)'), timeout=20000)
        check('View Property opens the linked property', True)
        goto(page)
    step('drawer', details)

    def row_actions():
        items = menu(page, NAME)
        wanted = ['View Details', 'View Property', 'Edit Enquiry', 'Call Customer', 'Send Email', 'Contact via WhatsApp', 'Mark as Contacted', 'Schedule Follow-up', 'Change Priority', 'Mark as Converted', 'Close Enquiry', 'Delete Enquiry']
        check('row menu offers all actions', [i.strip() for i in items] == wanted, items)
        page.keyboard.press('Escape')
        menu(page, NAME, 'Edit Enquiry')
        box = page.get_by_role('dialog', name='Edit Enquiry')
        field(box, 'Message').fill('DEMO edited message')
        confirm(page, 'Edit Enquiry', 'Save Changes')
        check('edit saved', doc()['message'] == 'DEMO edited message')
        menu(page, NAME, 'Change Priority')
        field(page.get_by_role('dialog', name='Change Priority'), 'Priority').select_option('high')
        confirm(page, 'Change Priority')
        check('priority High saved and shown', doc()['crm']['priority'] == 'high' and 'High' in rows(page).filter(has_text=NAME).inner_text())
        before = stat(page, 'contacted')
        menu(page, NAME, 'Mark as Contacted')
        confirm(page, 'Mark as Contacted')
        check('status Contacted and card updates', doc()['crm']['status'] == 'contacted' and stat(page, 'contacted') == before + 1)
        menu(page, NAME, 'Schedule Follow-up')
        box = page.get_by_role('dialog', name='Schedule Follow-up')
        field(box, 'Follow-up date and time').fill((datetime.now() + timedelta(days=1)).strftime('%Y-%m-%dT10:00'))
        confirm(page, 'Schedule Follow-up')
        check('pending follow-ups card counts it', stat(page, 'followups') == 1)
        db.property_enquiry.update_one({'_id': doc()['_id'], 'crm.followups.state': 'scheduled'}, {'$set': {'crm.followups.$.at': datetime.now(timezone.utc) - timedelta(hours=2)}})
        page.get_by_role('button', name='Refresh').click()
        page.get_by_text('1 overdue').wait_for(timeout=30000)
        check('overdue follow-up is visibly marked', 'Overdue' in rows(page).filter(has_text=NAME).inner_text())
        page.screenshot(path=str(SHOTS / '3_overdue.png'))
        before = stat(page, 'converted')
        menu(page, NAME, 'Mark as Converted')
        confirm(page, 'Mark as Converted')
        check('converted and card updates', doc()['crm']['status'] == 'converted' and stat(page, 'converted') == before + 1)
        menu(page, NAME, 'Close Enquiry')
        page.get_by_role('dialog', name='Close Enquiry').get_by_role('button', name='Cancel').click()
        check('closing asks first; cancel changes nothing', doc()['crm']['status'] == 'converted')
    step('row actions', row_actions)

    def filtering():
        page.get_by_test_id('stat-converted').click()
        settle(page)
        check('card click filters the table', rows(page).count() == 1)
        page.get_by_role('tab', name=re.compile('^New')).click()
        settle(page)
        check('tab filters immediately', rows(page).count() == len(EXISTING))
        page.get_by_role('button', name='Clear Filters').first.click()
        settle(page)
        for label, value in (('Search customer', '9000000055'), ('Search property or project', 'QA Demo Residency')):
            page.get_by_role('textbox', name=label).fill(value)
            settle(page)
            check(f'{label} finds the demo', rows(page).count() == 1 and NAME in rows(page).inner_text())
            page.get_by_role('button', name='Clear Filters').first.click()
            settle(page)
        for label, value in (('Enquiry type', 'property'), ('Property category', 'buy'), ('City', 'Qa City'), ('Priority', 'high')):
            page.get_by_label(label, exact=True).select_option(value)
            settle(page)
        check('filters combine', rows(page).count() == 1 and NAME in rows(page).inner_text(), rows(page).count())
        page.get_by_label('From date').fill('2099-01-01')
        page.get_by_text('No enquiries match these filters').wait_for(timeout=20000)
        check('empty state', True)
        page.get_by_role('button', name='Clear Filters').first.click()
        settle(page)
        page.get_by_label('Sort').select_option('oldest')
        settle(page)
        check('oldest first puts the new demo last', NAME in rows(page).last.inner_text())
        page.get_by_label('Rows per page').select_option('25')
        settle(page)
        check('rows per page', page.get_by_label('Rows per page').input_value() == '25')
        page.get_by_role('textbox', name='Search customer').fill('DEMO ENQUIRY')
        settle(page)
        with page.expect_download() as d:
            page.get_by_role('button', name='Export CSV').click()
        text = Path(d.value.path()).read_text(encoding='utf-8-sig')
        check('CSV export contains the filtered rows only', NAME in text and 'DEMO edited message' in text and text.count('\n') == 1, text[:300])
    step('filters', filtering)

    def persistence():
        page.reload()
        goto(page)
        line = rows(page).filter(has_text=NAME).inner_text()
        check('changes persist after a browser refresh', all(x in line for x in ('Converted', 'High', 'DEMO edited message')), line)
        page.get_by_role('button', name='Analytics', exact=True).click()
        page.get_by_text('Lead conversion rate').wait_for(timeout=30000)
        page.wait_for_timeout(1200)
        check('analytics shows five panels', all(page.get_by_text(t).count() for t in ('Enquiries over time', 'By property category', 'By city (top 10)', 'Lead conversion rate', 'Status distribution')) and page.locator('canvas').count() == 4, page.locator('canvas').count())
        page.screenshot(path=str(SHOTS / '4_analytics.png'), full_page=True)
        for n in (7, 90):
            page.get_by_role('button', name=f'Last {n} days').click()
            page.wait_for_timeout(700)
        page.get_by_label('Analytics from').fill('2000-01-01')
        page.get_by_label('Analytics to').fill('2000-01-31')
        page.get_by_role('button', name='Apply custom range').click()
        page.get_by_text('No enquiries in this period').wait_for(timeout=20000)
        check('custom analytics range', True)
        page.get_by_role('button', name='Leads', exact=True).click()
    step('persistence and analytics', persistence)

    def error_state():
        page.route('**/admin_enquiries/list', lambda route: route.fulfill(status=500, content_type='application/json', body='{"status":0}'))
        page.reload()
        page.get_by_role('button', name='Retry').wait_for(timeout=40000)
        page.unroute('**/admin_enquiries/list')
        page.get_by_role('button', name='Retry').click()
        rows(page).first.wait_for(timeout=30000)
        check('error state with working Retry', True)
    errors_before = None
    step('error state', error_state)
    errors[:] = [e for e in errors if '500 (Internal Server Error)' not in e]

    for width in (1920, 1366, 1024, 768, 390):
        c, pg = session(browser, 'super', width)
        goto(pg)
        rows(pg).first.wait_for()
        spill = pg.evaluate('() => { const m = document.querySelector("h2").closest("div.min-h-screen"); return m.scrollWidth - m.clientWidth; }')
        check(f'layout at {width}px: no page overflow (table scrolls inside its card)', spill <= 1, spill)
        pg.screenshot(path=str(SHOTS / f'5_width_{width}.png'))
        rows(pg).first.get_by_role('button', name=re.compile('^(ENQ|PRJ)-')).click()
        box = pg.get_by_role('dialog', name='Enquiry details')
        box.get_by_text('Activity timeline').wait_for(timeout=30000)
        pg.wait_for_timeout(400)
        b = box.bounding_box()
        check(f'drawer fits at {width}px', b['x'] >= -1 and b['x'] + b['width'] <= width + 1, b)
        if width == 390:
            pg.screenshot(path=str(SHOTS / '6_drawer_390.png'))
        pg.keyboard.press('Escape')
        box.wait_for(state='detached')
        c.close()

    def staff():
        c, pg = session(browser, 'staff')
        goto(pg)
        pg.get_by_role('button', name=f'Actions for {NAME}').click()
        items = pg.get_by_role('menuitem').all_inner_texts()
        check('staff: may update but sees no Delete, no permission button', 'Edit Enquiry' in items and 'Delete Enquiry' not in items and pg.get_by_role('button', name='Staff permissions').count() == 0, items)
        c.close()
        page.get_by_role('button', name='Staff permissions').click()
        box = page.get_by_role('dialog', name='Enquiry Permissions')
        box.get_by_role('checkbox', name=re.compile('Staff may add and update')).uncheck()
        confirm(page, 'Enquiry Permissions', 'Save')
        c, pg = session(browser, 'staff')
        goto(pg)
        pg.get_by_role('button', name=f'Actions for {NAME}').click()
        items = [i.strip() for i in pg.get_by_role('menuitem').all_inner_texts()]
        check('view-only staff: no editing controls', pg.get_by_role('button', name='Add Enquiry').count() == 0 and not {'Edit Enquiry', 'Close Enquiry', 'Mark as Converted'} & set(items), items)
        c.close()
    step('permissions', staff)

    def remove():
        goto(page)
        menu(page, NAME, 'Delete Enquiry')
        box = page.get_by_role('dialog', name='Delete Enquiry')
        check('delete asks for confirmation', doc()['crm'].get('deleted_at') is None)
        field(box, 'Reason').fill('QA demo clean-up')
        confirm(page, 'Delete Enquiry')
        check('only the demo is removed', rows(page).count() == len(EXISTING) and stat(page, 'total') == len(EXISTING) and doc()['crm']['deleted_at'] is not None)
        check('existing records unchanged', list(db.property_enquiry.find({'_id': {'$in': [e['_id'] for e in EXISTING]}}).sort('_id', 1)) == EXISTING)
    step('delete', remove)

    ctx.close()
    browser.close()

# expected: the deliberate invalid submission (400) and error-state probe (500), thumbnails whose files the temporary media folder lacks,
# and the admin panel's long-standing Bootstrap-without-jQuery message
expected = ('requires jQuery', '400 (Bad Request)', '500 (Internal Server Error)', '/media/')
unexpected = [e for e in errors if not any(x in e for x in expected)]
check('no unexpected console or page errors', not unexpected, unexpected[:6])
print(f'\n{sum(results)}/{len(results)} checks passed; screenshots in {SHOTS}')
sys.exit(0 if all(results) else 1)
