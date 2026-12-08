"""Browser checks for Staff Admin accounts and role-based access, on the isolated stack only.

    python tests/rbac/rbac_stack.py up
    python tests/rbac/rbac_stack.py serve          # leave running (needs a fresh `npm run build` in admin/)
    python tests/rbac/e2e_rbac_ui.py <folder for screenshots>

Every account made here is a temporary one inside the temporary database."""
import re
import sys
import tempfile
from pathlib import Path

import requests
from playwright.sync_api import sync_playwright

from rbac_stack import DB, PENDING_PROPERTY, PROPERTY, SITE, SUPER_PASSWORD, mongo

SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.gettempdir()) / 'rbac_ui'
SHOTS.mkdir(parents=True, exist_ok=True)
db = mongo[DB]
PASSWORD = 'Qa!staff-Pass-2026'
results, errors, refused = [], [], []


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:500]}'), flush=True)


def session(browser, who, width=1440, height=900):
    ctx = browser.new_context(viewport={'width': width, 'height': height})
    page = ctx.new_page()
    page.set_default_navigation_timeout(120000)          # a small shared machine can be slow
    page.on('pageerror', lambda e: errors.append(f'[{who}] {e}'))
    # the browser logs every refused request as a console error; those are collected (with their URL) from the responses instead
    page.on('console', lambda m: m.type == 'error' and 'Failed to load resource' not in m.text and errors.append(f'[{who}] {m.text[:300]}'))
    page.on('response', lambda r: r.status >= 400 and r.url.startswith(SITE) and '/media/' not in r.url and refused.append((who, r.status, r.url[len(SITE):], page.url[len(SITE):])))
    return ctx, page


def login(page, username, password):
    page.goto(f'{SITE}/admin/')
    page.locator('#username').fill(username)
    page.locator('#password').fill(password)
    page.locator('button[type=submit]').click()


def ready(page, path):
    page.goto(f'{SITE}/admin{path}')
    page.wait_for_load_state('networkidle')
    page.get_by_text('Checking permissions…').wait_for(state='detached', timeout=30000)
    page.wait_for_timeout(300)


def sidebar(page):
    page.locator('aside nav .ags-link').first.wait_for()
    return page.locator('aside nav').inner_text()


def denied(page):
    return page.get_by_role('heading', name='Access Denied').count() == 1


def modal(page, title):
    return page.get_by_role('dialog', name=title)


def row_action(page, username, action):
    page.get_by_role('button', name=f'Actions for {username}').click()
    page.get_by_role('menuitem', name=action).click()


def button(page, name):
    return page.get_by_role('button', name=name, exact=True)


def create_staff(page, username, permissions=(), generate=False):
    button(page, 'Add Staff Admin').first.click()
    box = modal(page, 'Add Staff Admin')
    for name, value in (('first_name', 'Qa'), ('last_name', username), ('username', username), ('email', f'{username}@example.invalid'),
                        ('mobile', '9876500000'), ('designation', 'QA Executive')):
        box.locator(f'input[name={name}]').fill(value)
    box.locator('select[name=department]').select_option('Property Management')
    if generate:
        box.get_by_label('Generate a temporary password for me').check()
    else:
        box.locator('input[name=password]').fill(PASSWORD)
        box.locator('input[name=confirm_password]').fill(PASSWORD)
        box.get_by_label('Require a new password at first sign-in').uncheck()
    for label in permissions:
        box.get_by_role('checkbox', name=label, exact=True).check()
    box.get_by_role('button', name='Create Staff Admin').click()
    confirm = modal(page, 'Grant sensitive permissions?')
    page.wait_for_timeout(300)
    if confirm.count():
        confirm.get_by_role('button', name='Yes, grant them').click()
    box.wait_for(state='detached', timeout=30000)


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel='msedge')

    # ------------------------------------------------------------------ Super Admin
    sup_ctx, sup = session(browser, 'super')
    login(sup, 'qasuper', SUPER_PASSWORD)
    sup.wait_for_url(re.compile(r'/admin/admin$'), timeout=60000)
    menu = sidebar(sup)
    check('01 super admin signs in and sees every section', all(x in menu for x in ('Dashboard', 'Property Management', 'Admin Roles & Permissions', 'Legal Management', 'Settings')), menu)
    sup.get_by_text('Super Admin').first.wait_for()
    ready(sup, '/admin-accounts')
    sup.get_by_role('button', name=re.compile('^Super Admins')).wait_for()
    ready(sup, '/admin-accounts?role=super')
    sup.get_by_role('cell', name='qasuper', exact=True).wait_for()
    check('02 super admin count is 1', sup.get_by_role('button', name='Super Admins (1)').count() == 1, sup.inner_text('body')[:300])

    ready(sup, '/admin-accounts?role=staff')
    sup.get_by_role('heading', name='Staff Accounts').wait_for()
    sup.get_by_text('No staff accounts yet').wait_for()
    sup.screenshot(path=SHOTS / '01_staff_empty.png')

    button(sup, 'Add Staff Admin').first.click()
    box = modal(sup, 'Add Staff Admin')
    box.get_by_text('Everything is off until you tick it.').wait_for()
    check('06 every permission is off by default', box.locator('input[type=checkbox]:checked').count() == 1, box.locator('input[type=checkbox]:checked').count())  # only "require new password"
    box.get_by_role('button', name='Create Staff Admin').click()
    text = box.inner_text()
    check('04 empty form is refused with field messages', all(x in text for x in ('First name is required.', 'Enter a valid e-mail address.', 'Choose a department.', 'At least 10 characters')), text[:600])
    box.locator('input[name=password]').fill(PASSWORD)
    box.locator('input[name=confirm_password]').fill('different')
    box.locator('input[name=mobile]').fill('123')
    box.get_by_role('button', name='Create Staff Admin').click()
    text = box.inner_text()
    check('04 mismatched password and bad mobile are refused', 'The passwords do not match.' in text and 'valid 10-digit mobile' in text, text[:600])
    sup.screenshot(path=SHOTS / '02_form_validation.png')
    box.get_by_role('button', name='Cancel').click()

    create_staff(sup, 'qa_viewer', permissions=('Property Management: View',))
    sup.get_by_test_id('staff-qa_viewer').wait_for()
    create_staff(sup, 'qa_editor', permissions=('Enquiries & Leads: Edit', 'Property Listing Approvals: Approve'))
    sup.get_by_test_id('staff-qa_editor').wait_for()
    create_staff(sup, 'qa_temp', generate=True)
    temp_password = sup.get_by_test_id('temporary-password').inner_text()
    check('03 three staff accounts created, temporary password shown once', len(temp_password) >= 12)
    button(sup, 'I have saved it').click()
    sup.get_by_test_id('staff-qa_temp').wait_for()
    row = sup.get_by_test_id('staff-qa_viewer').inner_text()
    check('03 table row shows the account details', all(x in row for x in ('STF-', 'qa_viewer@example.invalid', '9876500000', 'Property Management', 'Staff Admin', 'Active', 'qasuper')), row)
    headers = [h.strip().lower() for h in sup.locator('th').all_inner_texts()]
    check('03 table has the 14 columns', len(headers) == 14 and 'assigned permissions' in headers and 'created by' in headers, headers)
    sup.wait_for_timeout(500)
    sup.screenshot(path=SHOTS / '03_staff_table.png')

    button(sup, 'Add Staff Admin').first.click()
    box = modal(sup, 'Add Staff Admin')
    for name, value in (('first_name', 'Qa'), ('last_name', 'Dup'), ('username', 'qa_viewer'), ('email', 'qa_viewer@example.invalid'), ('mobile', '9876500001'), ('designation', 'Dup')):
        box.locator(f'input[name={name}]').fill(value)
    box.locator('select[name=department]').select_option('Operations')
    box.get_by_label('Generate a temporary password for me').check()
    box.get_by_role('button', name='Create Staff Admin').click()
    box.get_by_text('This username is already taken.').wait_for()
    check('04 duplicate username and e-mail are refused', 'already uses this e-mail' in box.inner_text(), box.inner_text()[:600])
    box.get_by_role('button', name='Cancel').click()

    sup.get_by_label('Search staff').fill('qa_editor')
    sup.get_by_test_id('staff-qa_viewer').wait_for(state='detached')
    check('03 search narrows the list', sup.get_by_test_id('staff-qa_editor').count() == 1)
    sup.get_by_label('Search staff').fill('')
    sup.get_by_test_id('staff-qa_viewer').wait_for()

    # ------------------------------------------------------------------ individual logins and dynamic sidebar
    view_ctx, view = session(browser, 'viewer')
    login(view, 'qa_viewer', PASSWORD)
    view.wait_for_url(re.compile(r'/admin/admin$'), timeout=60000)
    view.get_by_role('heading', name=re.compile('^Welcome')).wait_for()
    menu = sidebar(view)
    check('05/06 viewer sees only Property Management', 'Property Management' in menu and not any(x in menu for x in (
        'Project Management', 'Admin Roles', 'Legal Management', 'Settings', 'Activity & Audit', 'User Management', 'Enquiries', 'Listing Approvals', 'Subscription', 'Notifications')), menu)
    check('13 the role shown is Staff Admin', 'Staff Admin' in view.inner_text('aside'), view.inner_text('aside')[-200:])
    check('06 header bell is hidden without notification access', view.get_by_role('link', name='Notifications').count() == 0)
    view.screenshot(path=SHOTS / '04_viewer_home.png')

    ready(view, '/properties')
    view.get_by_role('heading', name='Property Management').wait_for()
    view.get_by_text('QA Demo Residency').first.wait_for()
    check('07 authorised: viewer sees the property list', True)
    check('08 no Add / Export / Settings buttons', all(view.get_by_text(x, exact=True).count() == 0 for x in ('Add Property', 'Export Properties', 'Property Settings')))
    view.get_by_role('button', name='Actions for QA Demo Residency').first.click()
    items = view.get_by_role('menuitem').all_inner_texts()
    check('08 row menu only offers viewing', any('View Property' in i for i in items) and not any(w in i for i in items for w in ('Edit', 'Delete', 'Approve', 'Reject', 'Block', 'Publish', 'Verify')), items)
    view.screenshot(path=SHOTS / '05_viewer_properties.png')
    view.keyboard.press('Escape')

    refused.clear()
    for path in ('/admin-settings/razorpay-setting', '/admin-settings/otp-setting', '/admin-settings/email-setting', '/admin-settings/receipt-setting',
                 '/admin-settings/ai-api-key-setting', '/admin-accounts?role=staff', '/audit-logs', '/legal', '/properties?settings=1', '/customers',
                 f'/update-property/{PROPERTY}', '/add-property'):
        ready(view, path)
        check(f'11 direct URL {path.split("/")[1][:30]} {path[-24:]} shows Access Denied', denied(view), view.inner_text('body')[-300:])
    leaked = [r for r in refused if any(x in r[2] for x in ('admin_config', 'admin_staff', 'admin_nav/audit', 'admin_legal', 'admin_users'))]
    check('12 denied pages request none of their data', not leaked, leaked)
    ready(view, '/admin-settings/razorpay-setting')
    view.screenshot(path=SHOTS / '06_access_denied.png')
    view.get_by_role('link', name='Return to Dashboard').click()
    view.wait_for_url(re.compile(r'/admin/admin$'))
    check('11 Return to Dashboard works', not denied(view))
    check('21 the denied attempt is recorded', db.staff_audit_log.count_documents({'actor': 'qa_viewer', 'ok': False}) > 0)
    token = view.evaluate("sessionStorage.getItem('token')")
    auth = {'Authorization': f'Token {token}'}
    check('15 Razorpay settings API refuses staff', requests.get(f'{SITE}/cust_api/admin_config/razorpay', headers=auth, timeout=60).status_code == 403)
    check('14 staff cannot create admins', requests.post(f'{SITE}/cust_api/admin_staff/create', json={'username': 'x'}, headers=auth, timeout=60).status_code == 403)

    # ------------------------------------------------------------------ independent permissions
    edit_ctx, edit = session(browser, 'editor')
    login(edit, 'qa_editor', PASSWORD)
    edit.wait_for_url(re.compile(r'/admin/admin$'), timeout=60000)
    menu = sidebar(edit)
    check('09 second staff account has its own menu', 'Enquiries' in menu and 'Listing Approvals' in menu and 'Property Management' not in menu, menu)
    ready(edit, '/properties?scope=pending')
    edit.get_by_text('QA Pending Villa').first.wait_for()
    edit.get_by_role('button', name='Actions for QA Pending Villa').first.click()
    items = edit.get_by_role('menuitem').all_inner_texts()
    check('09 approver may approve but not edit, reject or delete', any('Approve' in i for i in items) and not any(w in i for i in items for w in ('Edit', 'Delete', 'Reject', 'Block')), items)
    edit.get_by_role('menuitem', name='Approve Property').click()
    edit.get_by_role('dialog').get_by_role('button', name=re.compile('Approve')).click()
    edit.get_by_role('dialog').wait_for(state='detached', timeout=30000)
    check('07 approval by an authorised staff is stored', db.property.find_one({'_id': PENDING_PROPERTY})['admin_approval'] == 'Approved')
    check('21 the approval is audited', db.staff_audit_log.count_documents({'actor': 'qa_editor', 'ok': True, 'action': re.compile('approve')}) > 0,
          [a['action'] for a in db.staff_audit_log.find({'actor': 'qa_editor'})])

    # ------------------------------------------------------------------ permission change while signed in
    ready(view, '/properties')
    view.get_by_text('QA Demo Residency').first.wait_for()
    ready(sup, '/admin-accounts?role=staff')
    row_action(sup, 'qa_viewer', 'Manage Permissions')
    box = modal(sup, 'Manage Permissions')
    box.get_by_role('checkbox', name='Property Management: View', exact=True).wait_for()
    check('10 Save is disabled until something changes', box.get_by_role('button', name='Save Permissions').is_disabled())
    box.get_by_role('checkbox', name='Amenities Management: View', exact=True).check()
    box.get_by_role('button', name='Reset Unsaved Changes').click()
    check('10 Reset Unsaved Changes restores the stored set', not box.get_by_role('checkbox', name='Amenities Management: View', exact=True).is_checked())
    box.get_by_role('checkbox', name='Select all Amenities Management', exact=True).check()
    box.get_by_role('checkbox', name='Property Management: View', exact=True).uncheck()
    sup.screenshot(path=SHOTS / '07_permissions.png')
    box.get_by_role('button', name='Save Permissions').click()
    confirm = modal(sup, 'Grant sensitive permissions?')
    confirm.wait_for()
    confirm.get_by_role('button', name='Yes, grant them').click()
    box.wait_for(state='detached', timeout=30000)
    refused.clear()
    view.wait_for_timeout(2500)
    view.get_by_role('button', name='Refresh').first.click()          # the page that was already open
    view.get_by_role('heading', name='Access Denied').wait_for(timeout=40000)
    for _ in range(40):          # the list answer may arrive after the permission refresh has already closed the page
        if any(r[1] == 403 for r in refused):
            break
        view.wait_for_timeout(500)
    check('10 an open page is closed as soon as the server refuses it', any(r[1] == 403 for r in refused), refused)
    menu = sidebar(view)
    check('10 the sidebar follows without signing in again', 'Amenities' in menu and 'Property Management' not in menu, menu)
    ready(view, '/amenities')
    check('10 the newly granted module opens', view.get_by_role('button', name='Add Amenity').count() == 1 and not denied(view))

    # ------------------------------------------------------------------ block, activate, reset password, revoke, delete
    ready(sup, '/admin-accounts?role=staff')
    row_action(sup, 'qa_viewer', 'Block Account')
    modal(sup, 'Block Account').get_by_role('button', name='Block Account').click()
    sup.get_by_test_id('staff-qa_viewer').filter(has_text='Blocked').wait_for()
    view.goto(f'{SITE}/admin/amenities')
    view.locator('#username').wait_for(timeout=40000)
    check('17 blocking signs the staff member out', view.evaluate("sessionStorage.getItem('token')") is None)
    login(view, 'qa_viewer', PASSWORD)
    view.wait_for_timeout(2500)
    check('17 a blocked account cannot sign in', view.locator('#username').count() == 1 and view.evaluate("sessionStorage.getItem('token')") is None, view.url)

    row_action(sup, 'qa_viewer', 'Activate Account')
    modal(sup, 'Activate Account').get_by_role('button', name='Activate Account').click()
    sup.get_by_test_id('staff-qa_viewer').filter(has_text='Active').wait_for()
    login(view, 'qa_viewer', PASSWORD)
    view.wait_for_url(re.compile(r'/admin/admin$'), timeout=60000)
    check('20 an activated account signs in again', True)
    sidebar(view)

    row_action(sup, 'qa_viewer', 'Revoke Active Sessions')
    modal(sup, 'Revoke Active Sessions').get_by_role('button', name='Revoke Active Sessions').click()
    modal(sup, 'Revoke Active Sessions').wait_for(state='detached')
    view.goto(f'{SITE}/admin/admin')
    view.locator('#username').wait_for(timeout=40000)
    check('18 revoking sessions signs the staff member out', True)

    row_action(sup, 'qa_viewer', 'Reset Password')
    modal(sup, 'Reset Password').get_by_role('button', name='Reset Password').click()
    new_password = sup.get_by_test_id('temporary-password').inner_text()
    button(sup, 'I have saved it').click()
    login(view, 'qa_viewer', PASSWORD)
    view.wait_for_timeout(2500)
    check('19 the old password stops working', view.evaluate("sessionStorage.getItem('token')") is None)

    for who, username, temporary in (('19 after reset', 'qa_viewer', new_password), ('05 first sign-in', 'qa_temp', temp_password)):
        ctx, page = session(browser, username)
        login(page, username, temporary)
        page.wait_for_url(re.compile(r'/admin/change-password$'), timeout=60000)
        ready(page, '/amenities')
        check(f'{who}: the password must be changed before anything else', page.url.endswith('/change-password'), page.url)
        page.locator('#oldPassword').fill(temporary)
        page.locator('#newPassword').fill('Qa!chosen-Pass-77')
        page.get_by_role('button', name='Change Password').last.click()
        page.get_by_text('Password Changed Successfully').wait_for()
        page.get_by_role('button', name='OK').click()
        page.locator('#username').wait_for(timeout=40000)
        login(page, username, 'Qa!chosen-Pass-77')
        page.wait_for_url(re.compile(r'/admin/admin$'), timeout=60000)
        check(f'{who}: signs in with the chosen password', True)
        ctx.close()

    row_action(sup, 'qa_temp', 'Edit Staff')
    box = modal(sup, 'Edit Staff Admin')
    box.locator('input[name=designation]').fill('Senior QA Executive')
    box.get_by_role('button', name='Save Changes').click()
    box.wait_for(state='detached')
    sup.get_by_test_id('staff-qa_temp').filter(has_text='Senior QA Executive').wait_for()
    row_action(sup, 'qa_temp', 'View Staff Details')
    box = modal(sup, 'Staff Details')
    box.get_by_text('Recent activity').wait_for()
    check('21 staff details show the account history', 'password_changed' in box.inner_text() or 'password' in box.inner_text(), box.inner_text()[-500:])
    sup.screenshot(path=SHOTS / '08_details.png')
    box.get_by_role('button', name='Close').last.click()
    row_action(sup, 'qa_temp', 'Delete Staff Account')
    box = modal(sup, 'Delete Staff Account')
    check('delete needs the username typed', box.get_by_role('button', name='Delete Staff Account').is_disabled())
    box.locator('input[name=confirm_username]').fill('qa_temp')
    box.get_by_role('button', name='Delete Staff Account').click()
    sup.get_by_test_id('staff-qa_temp').wait_for(state='detached')
    check('delete removes the account from the list and keeps its history', db.staff_audit_log.count_documents({'action': 'staff_delete'}) == 1
          and db.auth_user.count_documents({'username': 'qa_temp'}) == 1)

    # ------------------------------------------------------------------ audit log and Super Admin pages
    ready(sup, '/audit-logs?source=staff')
    sup.locator('tbody tr').first.wait_for()
    check('21 audit log lists staff and access events', sup.locator('tbody tr').count() > 5)
    sup.screenshot(path=SHOTS / '09_audit.png')

    # mobile layout of the new screen
    token = sup.evaluate("sessionStorage.getItem('token')")
    small_ctx, small = session(browser, 'mobile', 390, 844)
    small_ctx.add_init_script(f"sessionStorage.setItem('token', '{token}')")
    ready(small, '/admin-accounts?role=staff')
    small.get_by_test_id('staff-qa_viewer').wait_for()
    width = small.evaluate('document.documentElement.scrollWidth')
    check('16 no sideways page scroll on a phone', width <= 392, width)
    small.screenshot(path=SHOTS / '10_mobile.png')
    button(small, 'Add Staff Admin').first.click()
    modal(small, 'Add Staff Admin').get_by_text('Everything is off').wait_for()
    small.screenshot(path=SHOTS / '11_mobile_form.png')

    # ------------------------------------------------------------------ every page, no unexpected refusal
    def links(page):
        page.locator('aside nav .ags-link').first.wait_for()
        closed = page.locator('aside nav button[aria-expanded="false"]')          # re-queried: opening one removes it from this set
        while closed.count():
            closed.first.click()
        return sorted({a.get_attribute('href') for a in page.locator('aside nav a').all()})

    def crawl(page, who, paths):
        refused.clear()
        bad = []
        for href in paths:
            ready(page, href.removeprefix('/admin') if href.startswith('/admin/') else href)
            if denied(page):
                bad.append(('denied', href))
        bad += [r for r in refused if r[0] == who]
        check(f'every menu page opens without a refused request for {who} ({len(paths)} pages)', paths and not bad, bad[:12])

    ready(sup, '/admin')
    crawl(sup, 'super', links(sup))

    api = requests.Session()
    api.headers['Authorization'] = f'Token {token}'
    catalog = api.post(f'{SITE}/cust_api/admin_staff/permissions', json={}, timeout=60).json()['catalog']
    every = [a['key'] for g in catalog for m in g['modules'] for a in m['actions']]
    for username, permissions in (('qa_all', every), ('qa_readonly', [p for p in every if p.endswith('.view')])):
        made = api.post(f'{SITE}/cust_api/admin_staff/create', timeout=60, json={
            'first_name': 'Qa', 'last_name': username, 'username': username, 'email': f'{username}@example.invalid', 'mobile': '9876500009',
            'department': 'Operations', 'designation': 'QA', 'password': PASSWORD, 'confirm_password': PASSWORD, 'must_change_password': False, 'permissions': permissions})
        assert made.json().get('status') == 1, made.text
        ctx, page = session(browser, username)
        login(page, username, PASSWORD)
        page.wait_for_url(re.compile(r'/admin/admin$'), timeout=60000)
        page.wait_for_load_state('networkidle')
        paths = links(page)
        check(f'11 {username} has no Super Admin entry in the menu', not any(w in p for p in paths for w in ('admin-settings', 'admin-accounts', 'audit-logs', 'legal', 'settings=1')), paths)
        crawl(page, username, paths + [f'/admin/property-details/{PROPERTY}'])
        page.screenshot(path=SHOTS / f'12_{username}.png')
        if username == 'qa_readonly':
            seen = []
            for path, words in (('/properties', ('Add Property', 'Export Properties')), ('/offers', ('Create Offer', 'Export Report')), ('/plans-purchase', ('Create New Plan',)),
                                ('/notificationsList', ('Send Notification',)), ('/inquiry', ('Add Enquiry', 'Export CSV')), ('/amenities', ('Add Amenity',)),
                                ('/feedbacks', ('Export Report', 'Feedback Settings')), ('/virtual-tour-all', ('Export Report', 'Virtual Tour Settings'))):
                ready(page, path)
                seen += [(path, w) for w in words if page.get_by_role('main').or_(page.locator('body')).first.get_by_role('button', name=w, exact=True).count()]
            check('11 read-only staff get no create / export / settings buttons', not seen, seen)
        ctx.close()

    # ------------------------------------------------------------------ sign out
    ready(sup, '/admin')
    sup.get_by_role('button', name='Profile menu').click()
    sup.get_by_role('menuitem', name='Logout').click()
    sup.locator('#username').wait_for()
    check('22 super admin signs out', db.staff_audit_log.count_documents({'actor': 'qasuper', 'action': 'logout'}) >= 1)
    browser.close()

# present before this feature: admin/public/index.html loads Bootstrap's script from a CDN without jQuery
other = sorted({e for e in errors if "requires jQuery" not in e})
(SHOTS / 'console_errors.txt').write_text('\n'.join(other), encoding='utf-8')
check('no script errors in any console (apart from the existing Bootstrap/jQuery message)', not other, other[:8])
print(f'\n{sum(results)}/{len(results)} passed; screenshots in {SHOTS}')
