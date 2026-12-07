"""End-to-end API checks for Enquiries & Leads on the isolated stack (run `enquiry_stack.py up` first)."""
import hashlib
import json
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from bson import ObjectId, json_util

from enquiry_stack import CONTAINERS, CUSTOMER, DB, LEADS, MONO, PROJECT, PROPERTY, SOURCE, accounts, docker, mongo, wait

db, real = mongo[DB], mongo[SOURCE]
results = []


def fingerprint(database, ids=None):
    out = {}
    for coll in ('property_enquiry', 'project_enquiry'):
        docs = database[coll].find({'_id': {'$in': ids}} if ids is not None else {}).sort('_id', 1)
        out[coll] = hashlib.sha256(json_util.dumps(list(docs)).encode()).hexdigest()
    return out


REAL_BEFORE = fingerprint(real)
EXISTING = [d['_id'] for d in db.property_enquiry.find()]
COPY_BEFORE = fingerprint(db, EXISTING)


def check(name, ok, detail=''):
    results.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:500]}'), flush=True)


tokens = accounts()
SUPER, STAFF = tokens['super'][0], tokens['staff'][0]


def call(path, body=None, token=SUPER, base=MONO, method='post'):
    headers = {'Authorization': f'Token {token}'} if token else {}
    r = requests.request(method, f'{base}/{path}', json=body or {} if method == 'post' else None, headers=headers, timeout=90)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {'raw': r.text[:300]}


def api(path, body=None, token=SUPER):
    return call(f'cust_api/admin_enquiries/{path}', body, token)


def listing(**body):
    return api('list', {'page_size': 100, **body})[1]


def act(e, action, token=SUPER, **body):
    return api('action', {'kind': e['kind'], 'enquiry_id': e['_id'], 'action': action, **body}, token)


def ist(delta):
    return (datetime.now(timezone.utc) + delta + timedelta(hours=5, minutes=30)).strftime('%Y-%m-%dT%H:%M')


# -------- access control
for path in ('list', 'detail', 'create', 'action', 'analytics', 'settings'):
    code, _ = api(path, token=None)
    check(f'admin_enquiries/{path} refuses anonymous callers', code in (401, 403), code)
check('a made-up token is refused', api('list', token='0' * 40)[0] in (401, 403))
for base in (MONO, LEADS):
    code, body = call('cust_api/get_property_enquiry', {}, token=None, base=base)
    check(f'anonymous "all enquiries" listing is closed ({"monolith" if base == MONO else "leads"})', code == 401 and 'results' not in body and 'data' not in body, (code, body))
code, body = call('api/get_property_enquiry', token=None, base=LEADS, method='get')
check('anonymous GET api/get_property_enquiry is closed', code == 401, (code, body))
check('an administrator can still read it', call('api/get_property_enquiry', base=LEADS, method='get')[0] in (200, 204))

# -------- existing records
first = listing()
rows = first['enquiries']
check('every existing enquiry is listed', {str(i) for i in EXISTING} <= {r['_id'] for r in rows} and first['stats']['total'] == len(EXISTING), first.get('stats'))
check('existing enquiries start as New / Medium with no invented follow-up', all(r['status'] == 'new' and r['priority'] == 'medium' and r['followup'] is None for r in rows))
if EXISTING:
    old = api('detail', {'kind': 'property', 'enquiry_id': str(EXISTING[0])})[1]['enquiry']
    check('existing enquiry shows only the real "received" event', [a['action'] for a in old['activity']] == ['Enquiry received'] and not old['notes'], old['activity'])
    check('existing enquiry resolves its property', old['listing_title'] and old['listing_id'], old)
check('reading changed nothing in the records', fingerprint(db, EXISTING) == COPY_BEFORE)

# -------- customer submission (website API, leads service)
submission = {'user_id': str(CUSTOMER), 'customer_id': str(CUSTOMER), 'property_id': str(PROPERTY), 'name': 'DEMO ENQUIRY QA <b>x</b>',
              'user_type': 'Owner', 'contact_number': '9000000099', 'message': 'DEMO: is this flat available? <script>alert(1)</script>'}
code, body = call('cust_api/add_property_enquiry', submission, token=None, base=LEADS)
check('website enquiry is still accepted', code == 201 and body['status'] == 1, (code, body))
code, body = call('cust_api/add_property_enquiry', submission, token=None, base=LEADS)
check('sending it again does not store a second copy', code == 201 and body.get('duplicate') and db.property_enquiry.count_documents({'property_id': str(PROPERTY)}) == 1, (code, body))
stored = db.property_enquiry.find_one({'property_id': str(PROPERTY)})
check('markup is stripped from the stored message and name', '<' not in stored['message'] + stored['name'], (stored['name'], stored['message']))
demo = next(r for r in listing(search='DEMO ENQUIRY')['enquiries'])
check('website enquiry appears with e-mail resolved from the linked customer', demo['email'] == 'qa.customer@example.invalid' and demo['mobile'] == '9000000099', demo)
check('listing, city, category and price are mapped', demo['listing_title'] == 'QA Demo Residency' and demo['city'] == 'Qa City' and demo['category'] == 'buy' and demo['price'] == 5500000, demo)
full = api('detail', {'kind': 'property', 'enquiry_id': demo['_id']})[1]['enquiry']
check('details include customer account and owner', full['customer']['user_type'] == 'Owner' and full['owner']['name'] == 'QA Demo Customer', full.get('customer'))
check('no password, hash or token in the details', not any(w in json.dumps(full).lower() for w in ('password', '"token"', 'fcm', 'otp')))

# -------- manual enquiry
code, body = api('create', {'kind': 'property', 'listing_id': str(PROPERTY), 'name': 'A', 'mobile': '12', 'message': '', 'email': 'bad'})
check('Add Enquiry validates every field', code == 400 and {'name', 'mobile', 'message'} <= set(body['errors']) and len(body['errors']) >= 4, body)
manual_body = {'kind': 'property', 'listing_id': str(PROPERTY), 'name': 'DEMO MANUAL QA', 'mobile': '9000000077', 'email': 'manual@example.invalid',
               'message': 'DEMO phone enquiry', 'priority': 'low', 'source': 'Walk-in'}
code, body = api('create', manual_body)
check('Add Enquiry stores a lead', code == 200 and body['enquiry']['source'] == 'Walk-in' and body['enquiry']['priority'] == 'low', body)
manual = body['enquiry']
check('the same manual enquiry cannot be added twice', api('create', manual_body)[0] == 409)
check('listing search finds the property', any(x['id'] == str(PROPERTY) for x in api('listings', {'kind': 'property', 'search': 'qa demo'})[1]['listings']))

# -------- lifecycle on the demo enquiry
code, body = act(demo, 'edit', name='DEMO ENQUIRY QA edited', message='DEMO edited message', source='Website')
check('edit enquiry', code == 200 and body['enquiry']['name'] == 'DEMO ENQUIRY QA edited', body)
check('the originally submitted text is retained', db.property_enquiry.find_one({'_id': stored['_id']})['crm']['original']['message'] == stored['message'])
check('invalid edit is refused', act(demo, 'edit', mobile='abc')[0] == 400)
check('change priority', act(demo, 'priority', priority='high')[1]['enquiry']['priority'] == 'high')
check('unknown priority is refused', act(demo, 'priority', priority='urgent')[0] == 400)
check('status Contacted', act(demo, 'status', status='contacted')[1]['enquiry']['status'] == 'contacted')
check('repeating the same status is not recorded twice', act(demo, 'status', status='contacted')[0] == 409)
check('past follow-up is refused', act(demo, 'schedule', at=ist(timedelta(days=-1)))[0] == 400)
staff_id = tokens['staff'][1]
code, body = act(demo, 'schedule', at=ist(timedelta(days=2)), note='DEMO follow-up <img src=x onerror=1>', assigned_admin_id=staff_id)
e = body.get('enquiry') or {}
check('schedule follow-up with note and assignee', code == 200 and e['followup'] and e['status'] == 'follow_up' and e['assigned_admin'] == 'qastaff', body)
check('note markup is stripped', e and '<' not in e['notes'][0]['text'], e.get('notes'))
first_followup = e['followup']['id']
code, body = act(demo, 'schedule', at=ist(timedelta(days=3)), followup_id=first_followup)
e = body['enquiry']
check('reschedule keeps history', code == 200 and sorted(f['state'] for f in e['followups']) == ['rescheduled', 'scheduled'], e['followups'])
db.property_enquiry.update_one({'_id': stored['_id'], 'crm.followups.id': e['followup']['id']}, {'$set': {'crm.followups.$.at': datetime.now(timezone.utc) - timedelta(hours=3)}})
over = listing(followup='overdue')
check('overdue follow-up is identified and filterable', over['stats']['overdue'] == 1 and [r['_id'] for r in over['enquiries']] == [demo['_id']] and over['enquiries'][0]['overdue'], over['stats'])
check('mark follow-up completed', act(demo, 'complete_followup', followup_id=e['followup']['id'])[1]['enquiry']['followup'] is None)
check('a completed follow-up cannot be completed again', act(demo, 'complete_followup', followup_id=e['followup']['id'])[0] == 409)
check('internal note', act(demo, 'note', note='DEMO internal note')[1]['enquiry']['notes'][0]['text'] == 'DEMO internal note')
check('double submitted note is refused', act(demo, 'note', note='DEMO internal note')[0] == 409)
code, body = act(demo, 'status', status='converted')
check('mark converted', code == 200 and body['enquiry']['status'] == 'converted', body)
actions = [a['action'] for a in body['enquiry']['activity']]
check('timeline records the real steps with admin and time', all(a in actions for a in ('Enquiry received', 'Enquiry edited', 'Customer contacted', 'Follow-up scheduled', 'Follow-up rescheduled',
                                                                                         'Follow-up completed', 'Note added', 'Lead converted', 'Administrator assigned'))
      and all(a['at'] and (a['by'] == 'qaadmin' or a['action'] == 'Enquiry received') for a in body['enquiry']['activity']), body['enquiry']['activity'])

# -------- customer side must not see internal data
code, body = call('cust_api/get_property_enquiry', {'customer_id': str(CUSTOMER)}, token=None, base=LEADS)
blob = json.dumps(body)
check('customer lead list still works', code == 200 and 'DEMO edited message' in blob, (code, blob[:300]))
check('customer lead list never contains notes or CRM data', 'internal note' not in blob and 'crm' not in blob and 'followups' not in blob)

# -------- project enquiry
if db.project.find_one({'_id': PROJECT}):
    code, body = call('cust_api/add_project_enquiry', {'user_id': str(CUSTOMER), 'customer_id': str(CUSTOMER), 'project_id': str(PROJECT), 'name': 'DEMO PROJECT QA',
                                                        'contact_number': '9000000099', 'message': 'DEMO project question'}, token=None, base=LEADS)
    check('website project enquiry is still accepted', code == 201, (code, body))
    found = listing(kind='project')['enquiries']
    check('project enquiry appears under the Project type', any(r['name'] == 'DEMO PROJECT QA' and r['listing_title'] == 'QA Demo Towers' for r in found), found)
    pr = next(r for r in found if r['name'] == 'DEMO PROJECT QA')
    check('project lead can be closed', act(pr, 'status', status='closed')[1]['enquiry']['status'] == 'closed')
else:
    pr = None
    print('NOTE no project exists to copy; project enquiry checks skipped')

# -------- statistics, filters, export, analytics
s = listing()
all_rows = s['enquiries']
check('cards match the records', s['stats']['total'] == len(all_rows) and s['stats']['converted'] == 1 and s['stats']['closed'] == (1 if pr else 0)
      and s['stats']['new'] == sum(r['status'] == 'new' for r in all_rows), s['stats'])
for label, query, want in (('name', {'search': 'manual qa'}, manual['_id']), ('e-mail', {'search': 'manual@example'}, manual['_id']), ('mobile', {'search': '90000 00077'}, manual['_id']),
                           ('property name', {'listing': 'qa demo residency'}, demo['_id']), ('property ID', {'listing': str(PROPERTY)}, demo['_id']),
                           ('city', {'city': 'Qa City'}, demo['_id']), ('category', {'category': 'buy'}, demo['_id']), ('priority', {'priority': 'high'}, demo['_id']),
                           ('status tab', {'status': 'converted'}, demo['_id'])):
    got = [r['_id'] for r in listing(**query)['enquiries']]
    check(f'filter by {label}', want in got and len(got) < len(all_rows), (query, len(got)))
combo = listing(search='demo', category='buy', city='Qa City', priority='low', status='new')
check('filters combine', [r['_id'] for r in combo['enquiries']] == [manual['_id']], combo['enquiries'])
today = ist(timedelta())[:10]
check('date range', {demo['_id'], manual['_id']} <= {r['_id'] for r in listing(date_from=today, date_to=today)['enquiries']} and not listing(date_from='2099-01-01')['enquiries'])
asc = [r['created_at'] for r in listing(sort='oldest')['enquiries']]
check('sort oldest / newest', asc == sorted(asc) and [r['created_at'] for r in all_rows] == sorted(asc, reverse=True))
check('rows per page', len(api('list', {'page_size': 10, 'page': 1})[1]['enquiries']) == min(10, len(all_rows)))
exported = api('list', {'export': True, 'search': 'demo'})[1]
check('export returns the filtered rows', exported['total'] == len(exported['enquiries']) >= 2, exported.get('total'))
for body_ in ({'days': 7}, {'days': 30}, {'days': 90}, {'date_from': today, 'date_to': today}):
    code, a = api('analytics', body_)
    check(f'analytics {body_}', code == 200 and sum(x['count'] for x in a['over_time']) == a['total'] == sum(x['count'] for x in a['statuses']) and a['converted'] == 1, a)
check('reversed analytics range is refused', api('analytics', {'date_from': today, 'date_to': '2000-01-01'})[0] == 400)

# -------- roles
check('staff may update by default', act(manual, 'priority', token=STAFF, priority='medium')[0] == 200)
check('staff may not delete by default', act(manual, 'delete', token=STAFF)[0] == 403)
check('staff may not change permissions', api('settings/save', {'staff_can_delete': True}, token=STAFF)[0] == 403)
check('super admin turns staff editing off', api('settings/save', {'staff_can_manage': False})[0] == 200)
denied = [act(manual, 'priority', token=STAFF, priority='high')[0], act(manual, 'status', token=STAFF, status='closed')[0], api('create', manual_body, token=STAFF)[0]]
check('backend then refuses staff edits and adds', denied == [403, 403, 403], denied)
view = api('list', token=STAFF)[1]
check('staff can still view', view['status'] and view['viewer'] == {**view['viewer'], 'can_manage': False, 'can_delete': False}, view.get('viewer'))
api('settings/save', {'staff_can_manage': True})
audit_actions = {d.get('action') for d in db.configuration_audit_log.find()}
check('changes are written to the existing audit log', {'enquiry_create', 'enquiry_edit', 'enquiry_status', 'enquiry_priority', 'enquiry_schedule', 'enquiry_note', 'enquiry_settings', 'enquiry_export'} <= audit_actions, audit_actions)

# -------- persistence across a restart
before = api('detail', {'kind': 'property', 'enquiry_id': demo['_id']})[1]['enquiry']
for name, (_, port) in CONTAINERS.items():
    docker('restart', name)
for _, port in CONTAINERS.values():
    wait(port)
time.sleep(2)
after = api('detail', {'kind': 'property', 'enquiry_id': demo['_id']})[1]['enquiry']
check('status, follow-ups, notes and timeline survive a restart', all(before[k] == after[k] for k in ('status', 'priority', 'followups', 'notes', 'activity', 'name', 'message')))

# -------- delete only the demo records
counts_before = call('cust_api/admin_nav/counts')[1]['counts']['new_enquiries']
code, body = act(demo, 'delete', reason='QA demo clean-up')
check('super admin deletes the demo enquiry', code == 200, body)
check('it leaves the admin list and cannot be opened', demo['_id'] not in [r['_id'] for r in listing()['enquiries']] and api('detail', {'kind': 'property', 'enquiry_id': demo['_id']})[0] == 404)
check('record is kept (soft delete)', db.property_enquiry.find_one({'_id': stored['_id']})['crm']['deleted_at'] is not None)
code, body = call('cust_api/get_property_enquiry', {'customer_id': str(CUSTOMER)}, token=None, base=LEADS)
check('customer lead list hides it and keeps the other', code == 200 and 'DEMO edited message' not in json.dumps(body) and 'DEMO phone enquiry' not in json.dumps(body.get('crm', '')), (code, str(body)[:300]))
code, counted = call('cust_api/admin_nav/counts')
check('sidebar count drops by one', code == 200 and counted['counts']['new_enquiries'] == counts_before - 1, (counts_before, counted))
code, body = call('cust_api/admin_properties/enquiries', {'property_id': str(PROPERTY)})
check('property management no longer shows the deleted enquiry', code == 200 and 'DEMO edited message' not in json.dumps(body), (code, str(body)[:300]))
if pr:
    act(pr, 'delete')
    code, body = call('cust_api/get_project_enquiry', {'customer_id': str(CUSTOMER)}, token=None, base=LEADS)
    check('deleted project enquiry is hidden from the customer list', 'DEMO project question' not in json.dumps(body), (code, str(body)[:300]))
act(manual, 'delete', reason='QA demo clean-up')
check('only the pre-existing enquiries remain visible', {r['_id'] for r in listing()['enquiries']} == {str(i) for i in EXISTING})
check('the pre-existing enquiries are byte-for-byte unchanged', fingerprint(db, EXISTING) == COPY_BEFORE)
check('the real database was not touched', fingerprint(real) == REAL_BEFORE)

print(f'\n{sum(results)}/{len(results)} checks passed')
sys.exit(0 if all(results) else 1)
