"""API end-to-end tests for Staff Admin accounts and role-based access. Run against the temporary stack only:

    python tests/rbac/rbac_stack.py up && python tests/rbac/e2e_rbac_api.py
"""
import sys

import requests

from rbac_stack import AUTH, CUSTOMER, DB, MONO, PENDING_PROPERTY, PROJECT, PROP, PROPERTY, SUPER_PASSWORD, docker, mongo, wait

RESULTS = []
db = mongo[DB]


def check(group, name, ok, detail=''):
    RESULTS.append((group, name, bool(ok)))
    print(('PASS ' if ok else 'FAIL ') + f'[{group}] {name}' + ('' if ok else f'  -> {detail}'))


def call(path, body=None, token=None, base=MONO, method='POST', **kw):
    headers = {'Authorization': f'Token {token}'} if token else {}
    if 'data' not in kw and 'json' not in kw and method != 'GET':
        kw['json'] = body or {}
    r = requests.request(method, f'{base}/{path}', headers=headers, timeout=60, **kw)
    try:
        data = r.json()
    except ValueError:
        data = {}
    return r.status_code, data


def expect(group, name, status, response):
    check(group, f'{name} -> {status}', response[0] == status, f'{response[0]} {str(response[1])[:200]}')
    return response[1]


def login(username, password, base=AUTH):
    return call('api/login/', {'username': username, 'password': password}, base=base)


def new_staff(root, username, permissions=(), **extra):
    body = {'first_name': 'Qa', 'last_name': username.title(), 'username': username, 'email': f'{username}@example.invalid', 'mobile': '9876543210',
            'department': 'Operations', 'designation': 'Executive', 'password': 'Zx9!temporary-pass', 'confirm_password': 'Zx9!temporary-pass',
            'status': 'active', 'permissions': list(permissions), 'must_change_password': False, **extra}
    return call('cust_api/admin_staff/create', body, root)


def main():
    # ---------------------------------------------------------------- 1, 2: super admin login and counts
    s = login('qasuper', SUPER_PASSWORD)
    check('login', 'super admin signs in', s[0] == 200 and s[1].get('token'), s)
    root = s[1]['token']
    me = expect('identity', 'nav/me for super admin', 200, call('cust_api/admin_nav/me', token=root, base=AUTH))
    check('identity', 'role comes from the backend', me['admin']['role_code'] == 'SUPER_ADMIN' and 'settings' in me['modules'] and 'admin_accounts' in me['modules'], me['admin'])

    # ---------------------------------------------------------------- 3, 4: create accounts + validation
    bad = expect('validation', 'empty form refused', 400, call('cust_api/admin_staff/create', {}, root, base=AUTH))
    check('validation', 'field errors listed', {'first_name', 'username', 'email', 'mobile', 'department', 'password'} <= set(bad.get('errors', {})), bad)
    weak = expect('validation', 'weak password refused', 400, new_staff(root, 'weakling', password='password', confirm_password='password'))
    check('validation', 'password error', 'password' in weak.get('errors', {}), weak)
    mism = expect('validation', 'password confirmation', 400, new_staff(root, 'mismatch', confirm_password='Different9!pass'))
    check('validation', 'confirm error', 'confirm_password' in mism.get('errors', {}), mism)
    prop = expect('create', 'property staff', 200, new_staff(root, 'propstaff', ['dashboard.view', 'properties.view', 'properties.edit']))['staff']
    support = expect('create', 'support staff', 200, new_staff(root, 'supportstaff', ['enquiries.view', 'feedback.view', 'feedback.edit'], department='Customer Support'))['staff']
    approver = expect('create', 'approver', 200, new_staff(root, 'approver', ['property_approvals.view', 'property_approvals.approve']))['staff']
    plain = expect('create', 'no-permission staff', 200, new_staff(root, 'plainstaff', department='Custom Department', custom_department='Legal Ops'))['staff']
    check('create', 'default permissions are empty', plain['permissions'] == [], plain)
    check('create', 'created_by recorded', prop['created_by'] == 'qasuper', prop)
    expect('validation', 'duplicate username', 400, new_staff(root, 'PropStaff', email='other@example.invalid'))
    expect('validation', 'duplicate e-mail', 400, new_staff(root, 'otherone', email='PROPSTAFF@example.invalid'))
    user = db.auth_user.find_one({'username': 'propstaff'})
    check('security', 'password stored hashed', user['password'].startswith('pbkdf2_sha256$'), user['password'][:12])
    check('security', 'new account is staff, not superuser', user['is_staff'] and not user['is_superuser'], user)
    sneaky = expect('security', 'role flags in the payload are ignored', 200, new_staff(root, 'sneaky', is_superuser=True, is_staff=True, role='SUPER_ADMIN'))
    check('security', 'sneaky is not superuser', db.auth_user.find_one({'username': 'sneaky'})['is_superuser'] is False, sneaky)
    listing = expect('list', 'staff list', 200, call('cust_api/admin_staff/list', {}, root, base=AUTH))
    check('list', 'counts', listing['counts'] == {'total': 5, 'active': 5, 'blocked': 0}, listing['counts'])
    check('security', 'no password hash or token in list', 'pbkdf2' not in str(listing) and root not in str(listing))
    for role in ('all', 'super', 'staff'):
        acc = expect('counts', f'accounts tab {role}', 200, call('cust_api/admin_nav/accounts', {'role': role}, root, base=AUTH))
        check('counts', f'tab {role}: super=1 staff=5 all=6', acc['counts'] == {'all': 6, 'super': 1, 'staff': 5}, acc['counts'])
    found = expect('list', 'search + department filter', 200, call('cust_api/admin_staff/list', {'search': 'support', 'department': 'Customer Support'}, root))
    check('list', 'filter result', [r['username'] for r in found['staff']] == ['supportstaff'], found['staff'])

    # ---------------------------------------------------------------- 5, 6: individual logins and sidebar
    tokens = {}
    for name in ('propstaff', 'supportstaff', 'approver', 'plainstaff'):
        r = login(name, 'Zx9!temporary-pass')
        check('login', f'{name} signs in', r[0] == 200, r)
        tokens[name] = r[1].get('token')
    p, sp, ap, pl = (tokens[n] for n in ('propstaff', 'supportstaff', 'approver', 'plainstaff'))
    for name, token, want in (('propstaff', p, {'dashboard', 'properties'}), ('supportstaff', sp, {'enquiries', 'feedback'}), ('approver', ap, {'approvals'}), ('plainstaff', pl, set())):
        m = expect('sidebar', f'nav/me {name}', 200, call('cust_api/admin_nav/me', token=token, base=AUTH))
        check('sidebar', f'{name} modules {sorted(want)}', set(m['modules']) == want and m['admin']['role_code'] == 'STAFF_ADMIN', m['modules'])

    # ---------------------------------------------------------------- 7, 8, 9: authorised / unauthorised property access
    for base, label in ((MONO, 'monolith'), (PROP, 'property service')):
        rows = expect('access', f'{label}: property staff lists properties', 200, call('cust_api/admin_properties/list', {}, p, base=base))
        check('access', f'{label}: data returned', len(rows.get('properties', [])) == 2, rows.get('total'))
        expect('access', f'{label}: support staff cannot list properties', 403, call('cust_api/admin_properties/list', {}, sp, base=base))
        expect('access', f'{label}: no token', 401, call('cust_api/admin_properties/list', {}, base=base))
    expect('access', 'delete without Delete permission', 403, call('cust_api/admin_properties/delete', {'property_id': str(PROPERTY), 'reason': 'qa test'}, p))
    expect('access', 'approve without Approve permission', 403, call('cust_api/admin_properties/approve', {'property_id': str(PENDING_PROPERTY)}, p))
    expect('access', 'bulk delete without Delete', 403, call('cust_api/admin_properties/bulk', {'action': 'delete', 'ids': [str(PROPERTY)]}, p))
    expect('access', 'export without Export', 403, call('cust_api/admin_properties/list', {'export': True}, p))
    expect('access', 'legacy approval route without Approve', 403, call('api/update_property_status', {'property_id': str(PENDING_PROPERTY), 'admin_approval': 'Approved'}, p))
    expect('access', 'approval smuggled through edit_property', 403,
           call('cust_api/edit_property', token=p, data={'property_id': str(PENDING_PROPERTY), 'admin_approval': 'Approved'}))
    check('access', 'pending listing still pending', db.property.find_one({'_id': PENDING_PROPERTY})['admin_approval'] == 'Pending')
    expect('access', 'Edit permission: quick update', 200, call('cust_api/admin_properties/update', {'property_id': str(PROPERTY), 'property_name': 'QA Demo Residency (edited)'}, p))
    expect('access', 'view-only staff cannot edit', 403, call('cust_api/admin_properties/update', {'property_id': str(PROPERTY), 'property_name': 'x'}, ap))
    expect('access', 'approvals-only: pending scope allowed', 200, call('cust_api/admin_properties/list', {'scope': 'pending'}, ap))
    expect('access', 'approvals-only: full list refused', 403, call('cust_api/admin_properties/list', {'scope': 'all'}, ap))
    expect('access', 'approvals-only: reject refused', 403, call('cust_api/admin_properties/reject', {'property_id': str(PENDING_PROPERTY), 'reason': 'qa test'}, ap))
    expect('access', 'approvals-only: approve allowed', 200, call('cust_api/admin_properties/approve', {'property_id': str(PENDING_PROPERTY)}, ap))
    expect('access', 'projects not granted', 403, call('cust_api/admin_projects/list', {}, p))
    expect('access', 'project approval not granted', 403, call('cust_api/admin_projects/approve', {'project_id': str(PROJECT)}, p))
    expect('access', 'support staff: enquiries view', 200, call('cust_api/admin_enquiries/list', {}, sp))
    expect('access', 'support staff: enquiry create refused', 403, call('cust_api/admin_enquiries/create', {}, sp))
    expect('access', 'support staff: feedback view', 200, call('cust_api/admin_feedback/list', {}, sp))
    expect('access', 'support staff: feedback export refused', 403, call('cust_api/admin_feedback/list', {'page_size': 1000}, sp))
    expect('access', 'users not granted', 403, call('cust_api/admin_users/list', {}, sp, base=AUTH))
    expect('access', 'dashboard granted', 200, call('api/get_dashboard', token=p, data={}))
    expect('access', 'dashboard not granted', 403, call('api/get_dashboard', token=sp, data={}))
    expect('access', 'dashboard anonymous', 401, call('api/get_dashboard', data={}))
    expect('access', 'unknown route is denied by default', 403, call('cust_api/get_nri_leads', token=p, method='GET'))
    stats = call('api/get_dashboard', token=p, data={})[1]
    check('access', 'dashboard hides revenue without Plan History', stats.get('data', {}).get('revenue_percent') == {}, stats.get('data', {}).get('revenue_percent'))
    counts = call('cust_api/admin_nav/counts', token=sp, base=AUTH)[1]
    check('access', 'sidebar counts limited to granted modules', set(counts.get('counts', {})) == {'new_enquiries'}, counts)

    # ---------------------------------------------------------------- 13-16: escalation and sensitive settings
    for route, body in (('cust_api/admin_staff/permissions/save', {'id': prop['id'], 'permissions': ['users.delete']}),
                        ('cust_api/admin_staff/create', {'username': 'evil'}), ('cust_api/admin_staff/list', {}),
                        ('cust_api/admin_staff/block', {'id': support['id']}), ('cust_api/admin_staff/reset-password', {'id': support['id']}),
                        ('cust_api/admin_legal/permissions/save', {'admin_id': prop['id'], 'permissions': ['legal.view']}),
                        ('cust_api/admin_nav/accounts', {}), ('cust_api/admin_nav/audit', {})):
        expect('escalation', f'staff -> {route}', 403, call(route, body, p))
        expect('escalation', f'anonymous -> {route}', 401, call(route, body))
    r = call('api/profile/', token=p, method='PATCH', json={'is_superuser': True, 'is_staff': True, 'first_name': 'Qa'})
    check('escalation', 'profile update cannot set is_superuser', r[0] == 200 and db.auth_user.find_one({'username': 'propstaff'})['is_superuser'] is False, r)
    secret_routes = ('admin_config/razorpay', 'admin_config/razorpay/save', 'admin_config/otp', 'admin_config/otp/save', 'admin_config/email', 'admin_config/email/save',
                     'admin_config/ai', 'admin_config/ai/save', 'admin_config/audit', 'admin_general/get', 'admin_general/save', 'admin_plans/receipt-settings',
                     'admin_plans/receipt-settings/save', 'admin_plans/settings/save', 'admin_properties/settings/save', 'admin_projects/settings/save',
                     'admin_users/settings/save', 'admin_legal/me', 'admin_tours/settings', 'admin_offers/settings/save', 'add_setting', 'add_description')
    for route in secret_routes:
        for who, token, want in (('staff', p, 403), ('anonymous', None, 401)):
            got = call('cust_api/' + route, {}, token)[0]
            check('secrets', f'{who} {route} -> {want}', got == want, got)
    for route, method in (('api/get_dynamic_pricing_keys', 'GET'), ('api/add_dynamic_pricing_keys', 'POST'), ('Customer/', 'GET'), ('Customer.json', 'GET')):
        got_staff, got_anon = call(route, token=p, method=method)[0], call(route, method=method)[0]
        check('secrets', f'{method} {route}: staff 403, anonymous 401', (got_staff, got_anon) == (403, 401), (got_staff, got_anon))
    for route in ('cust_api/amenity_save', 'cust_api/amenity_delete', 'api/update_developer_status'):
        got = call(route, {})[0]
        check('secrets', f'anonymous write {route} -> 401', got == 401, got)

    # ---------------------------------------------------------------- 10: permission change while signed in
    expect('live', 'before revoke', 200, call('cust_api/admin_properties/list', {}, p, base=PROP))
    expect('live', 'super removes all property permissions', 200, call('cust_api/admin_staff/permissions/save', {'id': prop['id'], 'permissions': ['dashboard.view']}, root, base=AUTH))
    expect('live', 'same token is refused immediately (property service)', 403, call('cust_api/admin_properties/list', {}, p, base=PROP))
    expect('live', 'super grants enquiries', 200, call('cust_api/admin_staff/permissions/save', {'id': prop['id'], 'permissions': ['properties.edit', 'dashboard.view']}, root))
    d = call('cust_api/admin_staff/detail', {'id': prop['id']}, root)[1]
    check('live', 'an action implies View', 'properties.view' in d['staff']['permissions'], d['staff']['permissions'])
    expect('validation', 'unknown permission refused', 400, call('cust_api/admin_staff/permissions/save', {'id': prop['id'], 'permissions': ['settings.edit']}, root))
    check('independent', 'other accounts unchanged', call('cust_api/admin_staff/detail', {'id': support['id']}, root)[1]['staff']['permissions']
          == ['enquiries.view', 'feedback.view', 'feedback.edit'])
    root_id = db.auth_user.find_one({'username': 'qasuper'})['id']
    for route in ('block', 'delete', 'reset-password', 'permissions/save'):
        expect('superprotect', f'staff API cannot touch a super admin ({route})', 404, call('cust_api/admin_staff/' + route, {'id': root_id, 'permissions': [], 'confirm_username': 'qasuper'}, root))

    # ---------------------------------------------------------------- 17-20: block, revoke, reset, activate
    expect('block', 'block support staff', 200, call('cust_api/admin_staff/block', {'id': support['id']}, root, base=AUTH))
    expect('block', 'existing session rejected', 401, call('cust_api/admin_enquiries/list', {}, sp))
    expect('block', 'blocked account cannot sign in', 400, login('supportstaff', 'Zx9!temporary-pass'))
    expect('block', 'activate', 200, call('cust_api/admin_staff/activate', {'id': support['id']}, root, base=AUTH))
    r = login('supportstaff', 'Zx9!temporary-pass')
    expect('block', 'activated account signs in', 200, r)
    sp = r[1].get('token')
    expect('revoke', 'revoke sessions', 200, call('cust_api/admin_staff/revoke-sessions', {'id': support['id']}, root, base=AUTH))
    expect('revoke', 'revoked token rejected', 401, call('cust_api/admin_nav/me', token=sp, base=AUTH))
    sp = login('supportstaff', 'Zx9!temporary-pass')[1].get('token')
    reset = expect('reset', 'reset with generated password', 200, call('cust_api/admin_staff/reset-password', {'id': support['id'], 'generate_password': True}, root, base=AUTH))
    temp = reset.get('temporary_password', '')
    expect('reset', 'old session rejected', 401, call('cust_api/admin_nav/me', token=sp, base=AUTH))
    expect('reset', 'old password rejected', 400, login('supportstaff', 'Zx9!temporary-pass'))
    r = login('supportstaff', temp)
    expect('reset', 'temporary password works', 200, r)
    sp = r[1].get('token')
    d = expect('reset', 'modules refused until the password is changed', 403, call('cust_api/admin_enquiries/list', {}, sp))
    check('reset', 'code password_change_required', d.get('code') == 'password_change_required', d)
    expect('reset', 'weak new password refused', 400, call('api/change-password/', token=sp, method='PUT', json={'old_password': temp, 'new_password': '12345678'}))
    expect('reset', 'change password', 200, call('api/change-password/', token=sp, method='PUT', json={'old_password': temp, 'new_password': 'Nw7!brand-new-secret'}, base=AUTH))
    expect('reset', 'session ends after change', 401, call('cust_api/admin_nav/me', token=sp, base=AUTH))
    sp = login('supportstaff', 'Nw7!brand-new-secret')[1].get('token')
    expect('reset', 'access restored', 200, call('cust_api/admin_enquiries/list', {}, sp))

    # ---------------------------------------------------------------- rate limit
    for _ in range(5):
        login('plainstaff', 'wrong')
    expect('ratelimit', 'sixth attempt is locked out', 429, login('plainstaff', 'Zx9!temporary-pass'))

    # ---------------------------------------------------------------- delete (soft)
    expect('delete', 'delete needs the username typed', 400, call('cust_api/admin_staff/delete', {'id': plain['id']}, root))
    expect('delete', 'soft delete', 200, call('cust_api/admin_staff/delete', {'id': plain['id'], 'confirm_username': 'plainstaff'}, root))
    expect('delete', 'deleted token rejected', 401, call('cust_api/admin_nav/me', token=pl, base=AUTH))
    check('delete', 'row kept for history, inactive', db.auth_user.find_one({'username': 'plainstaff'})['is_active'] is False)

    # ---------------------------------------------------------------- 21: audit
    actions = {a['action'] for a in db.staff_audit_log.find()}
    for wanted in ('staff_create', 'permissions_change', 'login', 'login_failed', 'staff_block', 'staff_activate', 'password_reset', 'sessions_revoke', 'staff_delete',
                   'password_change', 'unauthorized_access', 'admin_properties/approve', 'admin_properties/update'):
        check('audit', f'recorded: {wanted}', wanted in actions, sorted(actions))
    dump = str(list(db.staff_audit_log.find()))
    check('audit', 'no passwords, hashes or tokens in the log', not any(s and s in dump for s in (temp, 'Zx9!temporary-pass', 'Nw7!brand-new-secret', root, sp, 'pbkdf2')))
    feed = expect('audit', 'super reads staff activity', 200, call('cust_api/admin_nav/audit', {'source': 'staff'}, root, base=AUTH))
    check('audit', 'feed has rows', feed.get('total', 0) > 20, feed.get('total'))

    # ---------------------------------------------------------------- 22, 23: super admin and customers unaffected
    for route in ('admin_config/razorpay', 'admin_config/otp', 'admin_config/email', 'admin_config/ai'):
        got = call('cust_api/' + route, token=root, method='GET')
        check('super', f'super admin {route} -> 200', got[0] == 200, f'{got[0]} {str(got[1])[:150]}')
    for route in ('admin_properties/list', 'admin_projects/list', 'admin_users/list', 'admin_enquiries/list', 'admin_tours/list', 'admin_feedback/list',
                  'admin_plans/list', 'admin_offers/list', 'admin_notifications/list', 'admin_general/get', 'admin_legal/me', 'admin_plans/receipt-settings', 'admin_users/settings'):
        got = call('cust_api/' + route, {}, root)
        check('super', f'super admin {route} -> 200', got[0] == 200, f'{got[0]} {str(got[1])[:150]}')
    for route, method in (('cust_api/site_config', 'GET'), ('cust_api/get-faqs', 'GET'), ('cust_api/get_subscription_plans', 'GET')):
        got = call(route, method=method)[0]
        check('customer', f'anonymous {route} unchanged', got in (200, 204), got)
    got = call('cust_api/get_profile', {'user_id': str(CUSTOMER)}, base=AUTH)
    check('customer', 'a profile is not readable without that customer\'s sign-in', got[0] == 401, got)
    session = docker('exec', '-w', '/app', 'rbac-test-auth', 'python', '-c',
                     "import os,django\nos.environ.setdefault('DJANGO_SETTINGS_MODULE','auth_user_service.settings')\ndjango.setup()\n"
                     f"from RealEstateApp_Api import customer_session as cs\nprint(cs.issue('{CUSTOMER}'))").stdout.strip()
    own = requests.post(f'{AUTH}/cust_api/get_profile', json={'user_id': str(CUSTOMER)}, headers={'X-Customer-Session': session}, timeout=60)
    check('customer', 'signed-in customer profile read unchanged', own.status_code == 200, (own.status_code, own.text[:200]))
    got = call('cust_api/auth/config', method='GET', base=AUTH)
    check('customer', 'customer auth config unchanged', got[0] == 200, got)
    got = call('cust_api/user_login', {'mobile_number': '9000000099'}, base=AUTH)
    check('customer', 'customer login endpoint is not gated by RBAC', got[0] not in (401, 403), got)

    # ---------------------------------------------------------------- 24: persistence across a restart
    docker('restart', 'rbac-test-mono', 'rbac-test-auth')
    wait(18211)
    wait(18212)
    again = expect('persist', 'staff list after container restart', 200, call('cust_api/admin_staff/detail', {'id': prop['id']}, root, base=AUTH))
    check('persist', 'permissions survived', again.get('staff', {}).get('permissions') == ['dashboard.view', 'properties.view', 'properties.edit'], again.get('staff', {}).get('permissions'))

    failed = [r for r in RESULTS if not r[2]]
    print(f'\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
