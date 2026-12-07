"""End-to-end API test for Legal Management. Run ONLY against an isolated test stack (it refuses the real database name).

    LEGAL_API=http://localhost:18000 LEGAL_DB=ApnaGhar_legaltest LEGAL_BACKEND=legal-test LEGAL_SMTP=legal-smtp python tests/legal/e2e_legal_api.py
"""
import email as email_lib
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta

import requests
from bson import ObjectId
from pymongo import MongoClient

API = os.environ.get('LEGAL_API', 'http://localhost:18000')
DB = os.environ.get('LEGAL_DB', 'ApnaGhar_legaltest')
BACKEND = os.environ.get('LEGAL_BACKEND', 'legal-test')
SMTP = os.environ.get('LEGAL_SMTP', 'legal-smtp')
assert DB != 'ApnaGhar' and 'test' in DB.lower(), 'refusing to run against a non-test database'
db = MongoClient(os.environ.get('LEGAL_MONGO', 'mongodb://localhost:27017/'))[DB]
results = []


def check(name, cond, info=''):
    results.append((name, bool(cond)))
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else f'  -> {str(info)[:400]}'), flush=True)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', **kw)


def manage(*args):
    p = run(['docker', 'exec', BACKEND, 'python', 'manage.py', *args, '--settings=docker_settings'])
    assert p.returncode == 0, p.stderr[-2000:]
    return p.stdout


def shell(code):
    p = run(['docker', 'exec', '-i', BACKEND, 'python', 'manage.py', 'shell', '--settings=docker_settings'], input=code)
    assert p.returncode == 0, p.stderr[-2000:]
    return p.stdout


out = shell('''
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
U = get_user_model(); r = []
for name, sup in (('lt_super', True), ('lt_staff', False)):
    u = U.objects.filter(username=name).first() or U.objects.create_user(name, name + '@example.invalid', 'LegalTest#' + name, is_staff=True, is_superuser=sup)
    t = Token.objects.filter(user=u).first() or Token.objects.create(user=u)
    r.append(f'{u.pk}:{t.key}')
print('ADMINS ' + ' '.join(r))
''')
(sid, SUPER), (tid, STAFF) = [x.split(':') for x in re.search(r'ADMINS (.+)', out).group(1).split()]


def body_of(r):
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {'raw': r.text[:300]}


def admin(path, body=None, token=SUPER):
    h = {'Authorization': f'Token {token}'} if token else {}
    return body_of(requests.post(f'{API}/cust_api/admin_legal/{path}', json=body or {}, headers=h, timeout=60))


def pub(path, **params):
    return body_of(requests.get(f'{API}/cust_api/{path}', params=params, timeout=60))


def post(path, body):
    return body_of(requests.post(f'{API}/cust_api/{path}', json=body, timeout=60))


def reset():
    for c in ('legal_documents', 'legal_document_versions', 'legal_acceptances', 'legal_audit_logs', 'legal_settings', 'faq_items',
              'term_conditions', 'privacy_policy', 'faqs', 'about_us'):
        db[c].delete_many({})
    db.users.delete_many({})
    db.pending_signups.delete_many({})
    db.auth_throttle.delete_many({})


# ---------------------------------------------------------------- empty state + the original fetch error
reset()
for route in ('get-term-conditions', 'get-privacy-policy', 'get-faqs', 'get-about-us'):
    c, j = pub(route)
    check(f'{route}: empty database answers 200 + JSON (was 204 with no body)', c == 200 and j == {'status': 0, 'msg': 'No data found', 'data': []}, (c, j))

# ---------------------------------------------------------------- 1-3 existing content loads, migration is safe and idempotent
old = datetime(2026, 1, 5, 10, 0, 0)
legacy = {'term_conditions': '<h2>Old terms</h2><p>Existing terms text</p><script>alert(1)</script>', 'privacy_policy': '<p>Existing privacy text</p>',
          'faqs': '<p>Existing FAQ text</p>', 'about_us': '<p>Existing about text</p>'}
for coll, html in legacy.items():
    db[coll].insert_one({'content': html, 'created_at': old, 'updated_at': old})
before = {c: list(db[c].find()) for c in legacy}
for route, needle in (('get-term-conditions', 'Existing terms text'), ('get-privacy-policy', 'Existing privacy text'), ('get-faqs', 'Existing FAQ text'), ('get-about-us', 'Existing about text')):
    c, j = pub(route)
    check(f'1-3 {route}: existing content loads before migration, script removed', c == 200 and j['status'] == 1 and needle in j['data'][0]['content'] and '<script' not in j['data'][0]['content'], j)
manage('legal_setup', '--backup-dir', '/tmp/lb')


def counts():
    return db.legal_documents.count_documents({}), db.legal_document_versions.count_documents({}), db.faq_items.count_documents({})


first = counts()
manage('legal_setup', '--backup-dir', '/tmp/lb')
check('migration is idempotent', first == counts(), (first, counts()))
check('original collections unchanged by migration', {c: list(db[c].find()) for c in legacy} == before)
c, j = pub('get-term-conditions')
check('1 migrated Terms still live', 'Existing terms text' in j['data'][0]['content'], j)
c, j = admin('detail', {'document_type': 'terms', 'language': 'en'})
check('1 migrated Terms opens in the admin editor', c == 200 and 'Existing terms text' in j['document']['content'] and j['document']['status'] == 'published', j)
c, j = admin('detail', {'document_type': 'privacy', 'language': 'en'})
check('2 migrated Privacy opens in the admin editor', c == 200 and 'Existing privacy text' in j['document']['content'], j)
c, j = admin('detail', {'document_type': 'about', 'language': 'en'})
c2, j2 = admin('detail', {'document_type': 'custom_faq-legacy', 'language': 'en'})
check('3 About Us and old FAQ text preserved in admin', 'Existing about text' in j['document']['content'] and 'Existing FAQ text' in j2['document']['content'], (j, j2))

# ---------------------------------------------------------------- seeded drafts stay private
reset()
manage('legal_setup', '--backup-dir', '/tmp/lb')
check('11 policy drafts seeded, all draft + unreviewed', db.legal_documents.count_documents({'status': 'draft', 'review_status': 'not_reviewed'}) == 11 and db.legal_documents.count_documents({}) == 11)
check('FAQ drafts are inactive', db.faq_items.count_documents({'status': 'inactive'}) == 13 and db.faq_items.count_documents({'status': 'active'}) == 0)
check('seeded drafts invisible publicly', pub('legal/documents')[1]['documents'] == [] and pub('legal/document', type='terms')[0] == 404 and pub('legal/faqs')[1]['faqs'] == [])
c, j = admin('detail', {'document_type': 'terms', 'language': 'en'})
terms = j['document']
c, j = admin('review', {'id': terms['id'], 'revision': terms['revision'], 'action': 'approve', 'reviewer_name': 'Test Reviewer', 'confirmed': True})
check('draft with missing business inputs cannot be approved', c == 409 and j['code'] == 'missing_inputs', j)

# ---------------------------------------------------------------- 4-9 create, draft, persist, edit, preview
c, j = admin('create', {'document_type': 'custom', 'title': 'Demo Policy', 'language': 'en'})
check('4 create demo document', c == 200 and j['document']['status'] == 'draft' and j['document']['slug'] == 'demo-policy', j)
demo = j['document']


def save(doc, content, token=SUPER, **extra):
    body = {'id': doc['id'], 'revision': doc['revision'], 'title': doc['title'], 'description': 'demo', 'content': content, 'effective_date': '2026-12-03', 'review_date': '2027-12-03', **extra}
    return admin('save', body, token)


def act(path, doc, token=SUPER, **extra):
    return admin(path, {'id': doc['id'], 'revision': doc['revision'], **extra}, token)


c, j = save(demo, '<h2>One</h2><p>first draft</p>')
check('5 save draft', c == 200, j)
demo = j['document']
row = db.legal_documents.find_one({'_id': ObjectId(demo['id'])})
check('6 draft persisted in MongoDB', row and 'first draft' in row['draft_content'] and row['status'] == 'draft', row)
stale = dict(demo)
c, j = save(demo, '<h2>One</h2><p>edited draft</p><table><tbody><tr><td colspan="2">cell</td></tr></tbody></table><p style="text-align: center; color: red">mid</p>')
demo = j['document']
check('7 edit draft', c == 200 and 'edited draft' in demo['content'], j)
c, j = save(stale, '<p>overwrite attempt</p>')
check('stale revision cannot overwrite', c == 409 and j['code'] == 'stale', j)
c, j = save(demo, '')
check('empty content cannot silently wipe a draft', c == 409 and j['code'] == 'confirm_empty', j)
c, j = admin('detail', {'id': demo['id']})
kept = j['document']['content']
check('8 reload keeps changes, formatting kept, unsafe style dropped', 'edited draft' in kept and 'colspan="2"' in kept and 'text-align: center' in kept and 'color' not in kept, j)
c, j = admin('preview', {'content': '<p onclick="x()">Hi <a href="javascript:alert(1)">bad</a> <a href="https://example.com">ok</a></p><script>alert(1)</script><img src="x" onerror="y()"><iframe src="//e"></iframe><svg><script>1</script></svg><a href=" JaVaScRiPt:alert(1)">z</a><a href="//evil.example">p</a>'})
h = j['preview']['content']
check('9/21 preview sanitises malicious HTML', c == 200 and not re.search(r'onclick|onerror|javascript|<script|<iframe|<svg|//evil', h, re.I) and 'href="https://example.com"' in h, h)
c, j = save(demo, '<p>safe</p><script>steal()</script><a href="data:text/html;base64,x">d</a>')
demo = j['document']
check('21 stored draft is sanitised', demo['content'] == '<p>safe</p><a>d</a>', demo['content'])
demo = save(demo, '<h2>Version one</h2><p>alpha text</p>')[1]['document']

# ---------------------------------------------------------------- 10-16 review, publish, versions, restore, archive
c, j = act('publish', demo, change_summary='first')
check('publish refused without legal review', c == 409 and j['code'] == 'review_required', j)
demo = act('review', demo, action='submit')[1]['document']
c, j = act('review', demo, action='approve')
check('approval requires named reviewer + confirmation', c == 400 and 'reviewer_name' in j['errors'], j)
demo = act('review', demo, action='approve', reviewer_name='Test Reviewer', confirmed=True)[1]['document']
demo = save(demo, '<h2>Version one</h2><p>alpha text changed after approval</p>')[1]['document']
check('editing after approval cancels the approval', demo['review_status'] == 'not_reviewed', demo)
demo = act('review', demo, action='approve', reviewer_name='Test Reviewer', confirmed=True)[1]['document']
c, j = act('publish', demo, change_summary='first publication')
check('10 publish version 1', c == 200 and j['document']['version'] == 1 and j['document']['status'] == 'published', j)
demo = j['document']
c, j = pub('legal/document', slug='demo-policy')
check('11 published demo visible through the public API', c == 200 and 'alpha text changed' in j['document']['content'] and j['document']['version'] == 1, j)
check('public payload exposes no administrator data', not ({'updated_by', 'created_by', 'published_by', 'review', 'change_summary'} & set(j['document'])), list(j['document']))
demo = save(demo, '<h2>Version two</h2><p>beta text</p>')[1]['document']
check('12 unpublished changes stay private', demo['has_unpublished_changes'] and 'beta' not in pub('legal/document', slug='demo-policy')[1]['document']['content'])
demo = act('review', demo, action='approve', reviewer_name='Test Reviewer', confirmed=True)[1]['document']
v1 = db.legal_document_versions.find_one({'document_id': ObjectId(demo['id']), 'version': 1})
c, j = act('publish', demo, change_summary='second', material_change=True)
demo = j['document']
check('13 publish version 2', c == 200 and demo['version'] == 2 and 'beta' in pub('legal/document', slug='demo-policy')[1]['document']['content'], j)
c, j = admin('versions', {'id': demo['id']})
check('14 version history', [v['version'] for v in j['versions']] == [2, 1] and j['versions'][0]['is_live'] and not j['versions'][1]['is_live'], j)
check('version 1 record is unchanged', db.legal_document_versions.find_one({'_id': v1['_id']}) == v1)
c, j = act('restore', demo, version_id=str(v1['_id']))
demo = j['document']
check('15 restore v1 only changes the draft', c == 200 and 'alpha' in demo['content'] and demo['version'] == 2 and 'beta' in pub('legal/document', slug='demo-policy')[1]['document']['content'] and demo['review_status'] == 'not_reviewed', j)
check('published document cannot be archived directly', act('archive', demo)[0] == 409)
demo = act('unpublish', demo)[1]['document']
check('unpublish removes it publicly and keeps history', pub('legal/document', slug='demo-policy')[0] == 404 and db.legal_document_versions.count_documents({'document_id': ObjectId(demo['id'])}) == 2)
c, j = act('archive', demo)
demo = j['document']
check('16 archive', c == 200 and demo['status'] == 'archived', j)
check('archived document cannot be edited', save(demo, '<p>x</p>')[0] == 409)
c, j = act('unarchive', demo)
demo = j['document']
check('16 restore from archive as draft', c == 200 and demo['status'] == 'draft', j)
s = admin('dashboard')[1]['stats']
check('dashboard counts come from the database', s['total'] == db.legal_documents.count_documents({}) == 12 and s['draft'] == 12 and s['published'] == 0 and s['versions'] == 2, s)
c, j = admin('list', {'search': 'demo policy', 'status': 'draft'})
check('search and filter', [d['slug'] for d in j['documents']] == ['demo-policy'], j)

# ---------------------------------------------------------------- 17 FAQ


def mk(q):
    return admin('faq/save', {'question': q, 'answer': '<p>Answer</p><script>x</script>', 'category': 'Customer Support', 'language': 'en'})[1]['faq']


a, b = mk('Demo question A?'), mk('Demo question B?')
check('17 FAQ add (inactive, sanitised)', a['status'] == 'inactive' and '<script' not in a['answer'], a)
check('inactive FAQ is private', pub('legal/faqs')[1]['faqs'] == [])
check('activation needs review confirmation', admin('faq/status', {'id': a['id'], 'status': 'active'})[0] == 409)
for x in (a, b):
    admin('faq/status', {'id': x['id'], 'status': 'active', 'confirmed': True})
c, j = admin('faq/save', {'id': a['id'], 'question': 'Demo question A edited?', 'answer': '<p>New</p>', 'category': 'Customer Support', 'language': 'en'})
check('17 FAQ edit visible publicly', c == 200 and 'Demo question A edited?' in [f['question'] for f in pub('legal/faqs')[1]['faqs']], j)
ids = [r['id'] for r in admin('faq/list', {'category': 'Customer Support', 'language': 'en'})[1]['faqs'] if r['status'] == 'active']
c, j = admin('faq/reorder', {'ids': ids[::-1]})
check('17 FAQ reorder', c == 200 and [f['id'] for f in pub('legal/faqs')[1]['faqs']] == ids[::-1], (j, ids))
check('active FAQ cannot be hard deleted', admin('faq/delete', {'id': a['id']})[0] == 409)
admin('faq/status', {'id': a['id'], 'status': 'archived'})
check('17 FAQ archive then delete', admin('faq/delete', {'id': a['id']})[0] == 200 and db.faq_items.count_documents({'_id': ObjectId(a['id'])}) == 0)
c, j = pub('get-faqs')
check('legacy get-faqs serves active questions', j['status'] == 1 and 'Demo question B?' in j['data'][0]['content'], j)

# ---------------------------------------------------------------- 18-20 permissions and sessions
c, j = admin('me')
check('18 Super Admin has every permission', c == 200 and len(j['permissions']) == 8, j)
db.legal_settings.delete_many({'_id': f'perm:{tid}'})
c, j = admin('dashboard', token=STAFF)
check('19 staff without assignment is refused', c == 403, (c, j))


def nav_modules():
    return requests.post(f'{API}/cust_api/admin_nav/me', json={}, headers={'Authorization': f'Token {STAFF}'}).json()['modules']


check('19 sidebar module hidden for unassigned staff', 'legal' not in nav_modules())
c, j = admin('permissions/save', {'admin_id': tid, 'permissions': ['legal.view', 'legal.edit']}, STAFF)
check('19 staff cannot grant permissions', c == 403, j)
c, j = admin('permissions/save', {'admin_id': tid, 'permissions': ['legal.edit']})
check('18 super admin assigns permissions', c == 200 and j['permissions'] == ['legal.view', 'legal.edit'] and 'legal' in nav_modules(), j)
c, j = save(demo, '<p>staff edit</p>', STAFF)
check('19 staff with edit permission can edit', c == 200, j)
demo = j['document']
for path, extra in (('publish', {'change_summary': 'x'}), ('archive', {}), ('restore', {'version_id': str(v1['_id'])}), ('review', {'action': 'approve'})):
    c, j = act(path, demo, STAFF, **extra)
    check(f'19 staff without permission: {path} refused', c == 403, (c, j))
for path in ('create', 'acceptances', 'settings', 'audit', 'faq/delete', 'unpublish', 'settings/save'):
    c, j = admin(path, {'title': 'x', 'document_type': 'custom'}, STAFF)
    check(f'19 staff without permission: {path} refused', c == 403, (c, j))
check('anonymous admin call is refused', admin('dashboard', token=None)[0] == 401)
check('20 expired / invalid session is 401', admin('dashboard', token='0' * 40)[0] == 401)
for route in ('add_term', 'add_privacy', 'add_about', 'add_faq'):
    r = requests.post(f'{API}/api/{route}', json={'content': 'x'})
    r2 = requests.post(f'{API}/api/{route}', json={'content': 'x'}, headers={'Authorization': f'Token {SUPER}'})
    check(f'old unauthenticated write api/{route} closed', r.status_code == 401 and r2.status_code == 410, (r.status_code, r2.status_code))
need = {'create', 'save_draft', 'publish', 'unpublish', 'archive', 'unarchive', 'restore_version', 'permission_denied', 'permissions', 'faq_delete'}
check('sensitive actions audited', need <= set(db.legal_audit_logs.distinct('action')), db.legal_audit_logs.distinct('action'))


# ---------------------------------------------------------------- 22-23 sign-up acceptance
def publish_type(t, language='en', content=None, **extra):
    doc = admin('detail', {'document_type': t, 'language': language})[1]['document'] or admin('create', {'document_type': t, 'language': language})[1]['document']
    doc = save(doc, content or f'<h2>{t} {language}</h2><p>test text {time.time()}</p>')[1]['document']
    doc = act('review', doc, action='approve', reviewer_name='Test Reviewer', confirmed=True)[1]['document']
    c, j = act('publish', doc, change_summary='test publication', **extra)
    assert c == 200, j
    return j['document']


def mobile_signup(number, legal=None):
    db.users.delete_many({'mobile_number': number})
    db.users.insert_one({'mobile_number': number, 'country_code': '+91', 'otp': '1234', 'status': 'Unverified', 'full_name': None, 'deleted_at': None,
                         'created_at': datetime.utcnow(), 'updated_at': datetime.utcnow()})
    v = post('verify-otp', {'mobile_number': number, 'country_code': '+91', 'otp': '0001'})   # stack needs APP_ENV=development OTP_TEST_BYPASS=true
    body = {'full_name': 'Legal Tester', 'mobile_number': number, 'country_code': '+91', 'user_type': 'Owner', 'email': f'm{number}@legaltest.invalid', 'city': 'Pune'}
    if legal is not None:
        body['legal_acceptance'] = legal
    return v, post('register_user', body), db.users.find_one({'mobile_number': number})


v, r, u = mobile_signup('9000000001')
check('27 mobile signup unchanged while nothing is published', v[0] == 200 and r[0] == 200 and u['full_name'] == 'Legal Tester', (v, r))
publish_type('terms')
publish_type('privacy')
req = pub('legal/signup-requirements')[1]['required']
check('signup requirements list the live versions', [x['document_type'] for x in req] == ['terms', 'privacy'], req)
good = {'accepted': True, 'versions': [x['version_id'] for x in req]}
v, r, u = mobile_signup('9000000002')
check('23 mobile signup without acceptance is refused', r[0] == 400 and r[1]['code'] == 'legal_acceptance_required' and not u.get('full_name'), r)
v, r, u = mobile_signup('9000000003', {'accepted': False, 'versions': good['versions']})
check('23 unticked box is refused', r[0] == 400, r)
v, r, u = mobile_signup('9000000004', {'accepted': True, 'versions': [str(ObjectId()), str(v1['_id'])]})
check('23 made-up / wrong versions are refused', r[0] == 400 and r[1]['code'] == 'legal_version_changed', r)
v, r, u = mobile_signup('9000000005', good)
acc = list(db.legal_acceptances.find({'user_id': str(u['_id'])}))
check('23 mobile signup records the exact versions', r[0] == 200 and sorted(x['document_version_id'] for x in acc) == sorted(good['versions']) and {x['acceptance_method'] for x in acc} == {'mobile_signup'} and all(x['accepted_at'] for x in acc), (r, acc))
r = post('register_user', {'mobile_number': '9000000005', 'full_name': 'Legal Tester Renamed'})
check('profile update of an existing account needs no acceptance', r[0] == 200, r)
r = post('generate-otp', {'mobile_number': '9000000006', 'country_code': '+91', 'legal_acceptance': {'accepted': False}})
check('23 OTP request with unticked box refused before any SMS', r[0] == 400 and not db.users.find_one({'mobile_number': '9000000006'}), r)
check('existing users are never marked as having accepted', db.legal_acceptances.count_documents({'user_id': str(db.users.find_one({'mobile_number': '9000000001'})['_id'])}) == 0)


def otp_for(address):
    for _ in range(40):
        logs = run(['docker', 'logs', '--since', '3m', SMTP]).stdout
        mails = [m for m in logs.split('=====MAIL=====') if address in m]
        if mails:
            msg = email_lib.message_from_string(mails[-1].strip())
            body = ' '.join((p.get_payload(decode=True) or b'').decode('utf-8', 'replace') for p in msg.walk() if not p.is_multipart())
            body = re.sub(r'<style.*?</style>|<[^>]+>|#[0-9a-fA-F]{6}', ' ', body, flags=re.S)
            found = re.findall(r'(?<!\d)(\d{4}|\d{6})(?!\d)', body)
            if found:
                return found[0]
        time.sleep(1)
    return ''


address = f'e{int(time.time())}@legaltest.invalid'
form = {'email': address, 'full_name': 'Email Tester', 'user_type': 'Owner', 'city': 'Pune', 'password': 'Zr9!vq-Legal-77', 'mobile_number': f'90001{int(time.time()) % 100000:05d}', 'country_code': '+91'}
r = post('auth/email-signup/start', form)
check('22 email signup without acceptance refused', r[0] == 400 and r[1].get('code') == 'legal_acceptance_required', r)
r = post('auth/email-signup/start', {**form, 'legal_acceptance': good})
check('22 email signup start with acceptance', r[0] == 200, r)
uid = ''
if r[0] == 200:
    code = otp_for(address)
    r2 = post('auth/email-signup/verify', {'email': address, 'code': code, 'challenge_id': r[1]['challenge_id']})
    u = db.users.find_one({'email': address})
    uid = str(u['_id']) if u else ''
    acc = list(db.legal_acceptances.find({'user_id': uid}))
    check('22 email signup verified, acceptance stored with the new user id', r2[0] == 200 and len(acc) == 2 and {x['acceptance_method'] for x in acc} == {'email_signup'}, (r2, acc))
    login = post('auth/email-login', {'email': address, 'password': form['password']})
    check('27 e-mail + password login still works', login[0] == 200 and login[1].get('status') == 1, login)
if uid:
    check('no re-acceptance asked without a flag', post('legal/pending', {'user_id': uid})[1]['pending'] == [])
    publish_type('terms', require_reacceptance=True, material_change=True)
    r = post('legal/pending', {'user_id': uid})
    check('re-acceptance requested after a flagged material update', [p['document_type'] for p in r[1]['pending']] == ['terms'], r)
    p = r[1]['pending'][0]
    check('re-acceptance needs a tick', post('legal/accept', {'user_id': uid, 'legal_acceptance': {'accepted': False}})[0] == 400)
    r = post('legal/accept', {'user_id': uid, 'legal_acceptance': {'accepted': True, 'versions': [p['version_id']]}})
    check('re-acceptance recorded', r[0] == 200 and r[1]['recorded'] == 1 and r[1]['pending'] == [], r)
    j = admin('acceptances', {'search': uid})[1]
    check('acceptance history (contact masked)', j['meta']['total'] == 3 and '***' in j['acceptances'][0]['contact'], j)
v, r, u = mobile_signup('9000000007', good)
check('version replaced moments ago (shown during signup) is still accepted', r[0] == 200, r)
for row in db.legal_documents.find({'document_type': 'terms'}):
    history = [{**h, 'published_at': datetime.utcnow() - timedelta(hours=3)} for h in row['publish_history']]
    db.legal_documents.update_one({'_id': row['_id']}, {'$set': {'publish_history': history}})
v, r, u = mobile_signup('9000000008', good)
check('long-superseded version is refused', r[0] == 400 and r[1]['code'] == 'legal_version_changed', r)

# ---------------------------------------------------------------- 24 languages
d = pub('legal/document', type='terms', language='mr')[1]['document']
check('24 missing Marathi falls back to English and says so', d['language'] == 'en' and d['is_fallback'], d)
mr = admin('create', {'document_type': 'terms', 'language': 'mr', 'copy_english': True})[1]['document']
check('24 Marathi starts as a private untranslated draft', mr['status'] == 'draft' and mr['missing_inputs'] == 1 and pub('legal/document', type='terms', language='mr')[1]['document']['language'] == 'en', mr)
publish_type('terms', 'mr', '<h2>अटी</h2><p>मराठी चाचणी मजकूर</p>')
publish_type('terms', 'hi', '<h2>शर्तें</h2><p>हिंदी परीक्षण पाठ</p>')
for lang, needle in (('mr', 'मराठी'), ('hi', 'हिंदी'), ('en', 'test text')):
    d = pub('legal/document', type='terms', language=lang)[1]['document']
    check(f'24 {lang} publication served', d['language'] == lang and not d['is_fallback'] and needle in d['content'], d)
    check(f'24 slug lookup in {lang}', pub('legal/document', slug='terms-conditions', language=lang)[1]['document']['language'] == lang)

c, j = admin('settings/save', {'enforce_signup_acceptance': False, 'review_reminder_days': 30})
v, r, u = mobile_signup('9000000009')
check('enforcement can be switched off in Legal Settings', c == 200 and r[0] == 200, r)
admin('settings/save', {'enforce_signup_acceptance': True, 'review_reminder_days': 30})

failed = [n for n, passed in results if not passed]
print(f'\n{len(results) - len(failed)}/{len(results)} passed')
if failed:
    print('FAILED:', *failed, sep='\n  ')
sys.exit(1 if failed else 0)
