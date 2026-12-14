"""API end-to-end tests for Contact / WhatsApp / Call access (POST /cust_api/contact_access/reveal and the phone redaction).
Run against a FRESH isolated stack:

    python tests/contact/contact_stack.py up
    python tests/contact/e2e_contact_api.py
    python tests/contact/contact_stack.py down

Never run it against the live stack: it spends contact views of the seeded test customers.
"""
import concurrent.futures as cf
import json
import os
import sys
from pathlib import Path

import requests
from bson import ObjectId
from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
S = json.loads((HERE / os.environ.get('CONTACT_STATE', '.stack.json')).read_text(encoding='utf-8'))
LIVE = bool(S.get('live'))       # the running stack with QA fixtures (live_fixtures.py): only QA customers spend views
assert S['db'] != 'ApnaGhar' or (LIVE and all(v.startswith('6f00000000') for t in S['ids'].values() for v in t.values())), \
    'refusing to run against the real database without the QA fixtures'
MONO, SVC, SITE = S['mono'], S['property'], S['site']
db = MongoClient('mongodb://localhost:27017/')[S['db']]
U, P, PR, BUY = S['ids']['users'], S['ids']['properties'], S['ids']['projects'], S['ids']['purchases']
NUMS = S['numbers']
REVEAL = '/cust_api/contact_access/reveal'
results = []


def check(name, ok, detail=''):
    results.append({'test': name, 'ok': bool(ok), 'detail': '' if ok else str(detail)[:600]})
    print(('PASS  ' if ok else 'FAIL  ') + name + ('' if ok else f'\n      -> {str(detail)[:600]}'))


def target_id(kind, target):
    table = {'property': P, 'project': PR, 'profile': U}.get(kind, {})
    return table.get(target, target)


def reveal(user=None, target='p1', action='contact', kind='property', token=None, extra=None, base=MONO):
    tok = token if token is not None else (S['sessions'][user] if user else '')
    headers = {'X-Customer-Session': tok} if tok else {}
    r = requests.post(base + REVEAL, json={'kind': kind, 'id': target_id(kind, target), 'action': action, **(extra or {})}, headers=headers, timeout=90)
    try:
        body = r.json()
    except ValueError:
        body = {}
    return r.status_code, body, r.text


def counts(user):
    d = db.counts.find_one({'user_id': U[user]}) or {}
    return d.get('free_view_count', 0), d.get('paid_view_count', 0)


def unlocked(user):
    return db.contact_unlocks.count_documents({'user_id': U[user], 'state': 'unlocked'})


REAL = S.get('real_numbers') or []          # live run: numbers of the real listings / owners (reported masked)


def leaks(text, allow=()):
    return [n for n in NUMS if n in text and n not in allow] + ['real ...' + n[-2:] for n in REAL if n in text and n not in allow]


def refused(name, user, code_expected, status_expected, **kw):
    code, body, text = reveal(user, **kw)
    check(f'{name}: {status_expected} {code_expected}', code == status_expected and body.get('code') == code_expected and body.get('status') == 0,
          f'{code} {text[:300]}')
    check(f'{name}: no number in the refusal', not leaks(text), text[:300])
    return body


def allowed(name, user, charged, **kw):
    code, body, text = reveal(user, **kw)
    ok = code == 200 and body.get('status') == 1 and body.get('tel') and (bool(body.get('charged')) == bool(charged))
    if charged and ok:
        ok = body.get('charged') == charged
    check(f'{name}: allowed, ' + (f'charged ({charged})' if charged else 'not charged'), ok, f'{code} {text[:300]}')
    return body


# ================================================================================================ 1 guest
code, body, text = reveal(None)
check('1 guest: 401 login_required', code == 401 and body.get('code') == 'login_required', f'{code} {text}')
check('1 guest: asks to log in', body.get('message') == 'Please log in to view contact details.', body)
check('1 guest: no number', not leaks(text), text)
for action in ('whatsapp', 'call'):
    code, body, text = reveal(None, action=action)
    check(f'1 guest [{action}]: 401, no number', code == 401 and not leaks(text), f'{code} {text}')

# ================================================================================================ 2 no subscription
before = counts('nosub')
for action in ('contact', 'whatsapp', 'call'):
    b = refused(f'2 no subscription [{action}]', 'nosub', 'no_subscription', 403, action=action)
check('2 no subscription: message', b.get('message') == 'Please purchase a subscription to access contact details.', b)
check('2 no subscription: nothing charged, nothing unlocked', counts('nosub') == before and unlocked('nosub') == 0, (counts('nosub'), unlocked('nosub')))

# ================================================================================================ 3 active plan: the task's Rs 49 / 5 views example
check('3 starter plan starts with 5 views', counts('active') == (0, 5), counts('active'))
b = allowed('3 active, new contact p1 [contact]', 'active', 'paid', target='p1', action='contact')
check('3 answer carries the authorised number', b.get('tel') == '+919876543210' and b.get('whatsapp') == '919876543210'
      and b.get('display') == '+91 98765 43210' and b.get('phone') == '9876543210', b)
check('3 answer reports what is left (4)', b.get('remaining') == {'free': 0, 'paid': 4}, b.get('remaining'))
check('3 5 -> 4 after the first new contact', counts('active') == (0, 4), counts('active'))
allowed('10 same contact p1 [whatsapp]', 'active', None, target='p1', action='whatsapp')
allowed('10 same contact p1 [call]', 'active', None, target='p1', action='call')
allowed('10 same contact p1 [contact again]', 'active', None, target='p1', action='contact')
check('10 same contact stays 4 (no duplicate deduction across Contact / WhatsApp / Call)', counts('active') == (0, 4), counts('active'))
allowed('3 new contact p2 [whatsapp]', 'active', 'paid', target='p2', action='whatsapp')
check('3 a new contact makes it 3', counts('active') == (0, 3), counts('active'))
allowed('3 new contact p3 [call]', 'active', 'paid', target='p3', action='call')
allowed('3 new contact p4 [contact]', 'active', 'paid', target='p4', action='contact')
allowed('3 new contact p5 [contact]', 'active', 'paid', target='p5', action='contact')
check('3 five contacts used: 0 left', counts('active') == (0, 0), counts('active'))
row = db.contact_unlocks.find_one({'user_id': U['active'], 'target_id': P['p1']})
check('3 usage history kept per action', row and row.get('actions') == {'contact': 2, 'whatsapp': 1, 'call': 1} and row.get('source') == 'paid'
      and row.get('purchase_id') == BUY['active'], row)
check('3 "Contacted properties" list mirrored', db.contact_property.count_documents({'user_id': U['active']}) == 5,
      db.contact_property.count_documents({'user_id': U['active']}))
for action in ('contact', 'whatsapp', 'call'):
    b = refused(f'5 6th new contact p6 blocked [{action}]', 'active', 'limit_exhausted', 403, target='p6', action=action)
check('5 limit message', b.get('message') == 'Your contact viewing limit has been reached.', b)
check('5 count never below 0', counts('active') == (0, 0), counts('active'))
plan = db.purchase_plan_orders.find_one({'_id': __import__('bson').ObjectId(BUY['active'])})
check('5 existing rule ended the exhausted plan (plan_status Expired)', plan and plan.get('plan_status') == 'Expired', plan and plan.get('plan_status'))
allowed('6 previously unlocked p1 still opens after exhaustion [call]', 'active', None, target='p1', action='call')
allowed('6 previously unlocked p3 still opens after exhaustion [whatsapp]', 'active', None, target='p3', action='whatsapp')

# ================================================================================================ 4 expired
before = counts('expired')
for action in ('contact', 'whatsapp', 'call'):
    b = refused(f'4 expired plan, new contact [{action}]', 'expired', 'subscription_expired', 403, target='p2', action=action)
check('4 expired message', b.get('message', '').startswith('Your subscription has expired.'), b)
check('4 expired: left-over views neither used nor reset', counts('expired') == before == (0, 3), (before, counts('expired')))
allowed('6 expired plan, previously unlocked p1 [contact]', 'expired', None, target='p1')
allowed('6 expired plan, previously unlocked p1 [whatsapp]', 'expired', None, target='p1', action='whatsapp')

# ================================================================================================ 5 exhausted (plan ended by its views)
for action in ('contact', 'whatsapp', 'call'):
    refused(f'5 exhausted plan, new contact [{action}]', 'exhausted', 'limit_exhausted', 403, target='p2', action=action)
allowed('6 exhausted plan, previously unlocked p1 [call]', 'exhausted', None, target='p1', action='call')
check('5/6 exhausted: no unlock added', unlocked('exhausted') == 1, unlocked('exhausted'))

# ================================================================================================ 7 / 8 / 9 plan benefits
before = counts('posting')
refused('7 property posting plan only (legacy paid views 4)', 'posting', 'no_subscription', 403)
check('7 posting only: nothing charged', counts('posting') == before, counts('posting'))
before = counts('featured')
refused('8 featured plan only (legacy paid views 2)', 'featured', 'no_subscription', 403, action='whatsapp')
check('8 featured only: nothing charged', counts('featured') == before, counts('featured'))
allowed('9 bundle (posting plan with 2 contact views) p1', 'bundle', 'paid', target='p1')
allowed('9 bundle p2 [call]', 'bundle', 'paid', target='p2', action='call')
refused('9 bundle views used up', 'bundle', 'limit_exhausted', 403, target='p3')
plan = db.purchase_plan_orders.find_one({'_id': __import__('bson').ObjectId(BUY['bundle'])})
check('9 bundle: the posting plan itself stays active', plan.get('plan_status') == 'Active', plan.get('plan_status'))

# ================================================================================================ free views (the existing first step)
allowed('free views: p1 uses a free view', 'free', 'free', target='p1')
allowed('free views: p2 uses the last free view', 'free', 'free', target='p2', action='whatsapp')
refused('free views used, no plan', 'free', 'no_subscription', 403, target='p3')
check('free views: 2 -> 0, nothing else touched', counts('free') == (0, 0), counts('free'))

# ================================================================================================ projects, profiles, number formats, 14 unavailable
start = counts('multi')
b = allowed('project pr1 [contact]', 'multi', 'paid', kind='project', target='pr1')
check('project number', b.get('tel') == '+919876543230', b)
allowed('project pr1 [whatsapp], same contact', 'multi', None, kind='project', target='pr1', action='whatsapp')
refused('project pending approval', 'multi', 'not_found', 404, kind='project', target='pr_pending')
b = allowed('agent profile [contact]', 'multi', 'paid', kind='profile', target='agent')
check('agent profile gives the account number', b.get('tel') == '+919822233344', b)
allowed('agent profile [call], same contact', 'multi', None, kind='profile', target='agent', action='call')
refused('profile without public listings', 'multi', 'not_found', 404, kind='profile', target='nosub')
for name, tel, wa in (('p_lead0', '+919876543216', '919876543216'), ('p_cc', '+919876543217', '919876543217'),
                      ('p_intl', '+442079460958', '442079460958'), ('p_fallback', '+919811122233', '919811122233')):
    b = allowed(f'number format {name}', 'multi', 'paid', target=name, action='whatsapp')
    check(f'number format {name} -> tel {tel}, wa.me/{wa}', b.get('tel') == tel and b.get('whatsapp') == wa, b)
allowed('pending listing (public on its details page) p_pending', 'multi', 'paid', target='p_pending')
before = counts('multi')
refused('rejected listing', 'multi', 'not_found', 404, target='p_rejected')
refused('deleted listing', 'multi', 'not_found', 404, target='p_deleted')
b = refused('14 no number at all', 'multi', 'contact_unavailable', 422, target='p_nonum', action='whatsapp')
check('14 unavailable message', b.get('message') == 'Contact number is currently unavailable.', b)
refused('14 invalid number (12345)', 'multi', 'contact_unavailable', 422, target='p_bad', action='call')
refused('unknown kind', 'multi', 'not_found', 404, kind='person', target=P['p1'])
refused('unknown action', 'multi', 'not_found', 404, action='sms')
refused('malformed id', 'multi', 'not_found', 404, target='not-an-id')
check('refusals charge nothing', counts('multi') == before, (before, counts('multi')))
check('multi: 7 new contacts charged in all', start[1] - counts('multi')[1] == 7, (start, counts('multi')))
check('no unlock rows for refused contacts', db.contact_unlocks.count_documents({'user_id': U['multi'], 'target_id': {'$in': [P['p_nonum'], P['p_bad'], P['p_rejected'], P['p_deleted']]}}) == 0)
code, body, text = reveal('owner', target='p1')
check('owner sees their own listing number free', code == 200 and body.get('tel') == '+919876543210' and body.get('charged') is None
      and unlocked('owner') == 0, f'{code} {text[:200]}')

# ================================================================================================ 11 repeated clicks / many tabs
start = counts('race')
with cf.ThreadPoolExecutor(12) as pool:
    answers = list(pool.map(lambda i: reveal('race', target='r0', action=('contact', 'whatsapp', 'call')[i % 3]), range(12)))
oks = [b for c, b, _ in answers if c == 200 and b.get('status') == 1]
check('11 12 simultaneous clicks on one new contact: all answered', len(oks) == 12, [(c, b.get('code')) for c, b, _ in answers])
check('11 ... charged exactly once', sum(1 for b in oks if b.get('charged')) == 1 and counts('race')[1] == start[1] - 1,
      (sum(1 for b in oks if b.get('charged')), counts('race')))
with cf.ThreadPoolExecutor(9) as pool:
    answers = list(pool.map(lambda i: reveal('race', target=f'r{i}'), range(1, 10)))
charged = [b for c, b, _ in answers if c == 200 and b.get('charged')]
blocked = [b for c, b, _ in answers if c == 403 and b.get('code') == 'limit_exhausted']
check('11 9 simultaneous new contacts with 2 views left: exactly 2 allowed', len(charged) == 2 and len(blocked) == 7,
      [(c, b.get('code'), b.get('charged')) for c, b, _ in answers])
check('11 ... balance ends at 0, never negative', counts('race') == (0, 0), counts('race'))
check('11 ... unlock rows match the charges (3)', unlocked('race') == 3, unlocked('race'))
check('11 no claim left half-done', db.contact_unlocks.count_documents({'state': 'charging'}) == 0)

# ================================================================================================ 12 authorization failures / spoofing
for label, tok in (('forged session', S['forged']), ('expired session', S['expired']), ('random text', 'abc.def.ghi')):
    code, body, text = reveal(token=tok)
    check(f'12 {label}: 401 asks to log in again', code == 401 and body.get('code') == 'login_required'
          and body.get('message') == 'For your security, please log out and log in again to continue.' and not leaks(text), f'{code} {text}')
for user in ('blocked', 'deleted'):
    code, body, text = reveal(user)
    check(f'12 {user} account: 401', code == 401 and not leaks(text), f'{code} {text}')
before = counts('active'), counts('nosub')
refused('12 user_id of a subscriber in the body is ignored', 'nosub', 'no_subscription', 403, extra={'user_id': U['multi'], 'customer_id': U['multi']})
refused('12 balance / status typed into the body are ignored', 'nosub', 'no_subscription', 403,
        extra={'paid_view_count': 99, 'free_view_count': 99, 'subscription_status': 'Active', 'remaining': 99})
code, body, text = reveal(token='', extra={'session_token': S['sessions']['nosub']})
check('12 session in the body (payment-style) still names the real customer', code == 403 and body.get('code') == 'no_subscription', f'{code} {text}')
r = requests.post(MONO + REVEAL, json={'kind': 'property', 'id': P['p1'], 'action': 'contact', 'session_token': S['sessions']['multi']},
                  headers={'X-Customer-Session': S['sessions']['nosub']}, timeout=60)
check('12 header session wins over a body session', r.status_code == 403 and r.json().get('code') == 'no_subscription', r.text[:200])
r = requests.post(MONO + '/cust_api/add_count', data={'user_id': U['nosub'], 'free_view_count': 50, 'paid_view_count': 50}, timeout=60)
check('13 add_count cannot raise a balance without an admin token', counts('nosub') == (0, 0), (r.status_code, counts('nosub')))
refused('13 ... so contact stays refused', 'nosub', 'no_subscription', 403, target='p3')
r = requests.get(MONO + REVEAL, timeout=30)
check('13 GET on the reveal endpoint is not allowed', r.status_code == 405 and not leaks(r.text), r.status_code)

# ================================================================================================ 13 direct API calls: no number anywhere else
ENDPOINTS = [
    ('POST', '/cust_api/get_property_details', {'property_id': P['p1']}, P['p1']),
    ('POST', '/cust_api/get_property_details', {'property_id': P['p_agent']}, P['p_agent']),
    ('POST', '/cust_api/get_property_details', {'property_id': P['p_fallback']}, P['p_fallback']),
    ('POST', '/cust_api/get_property_list', {'page': 1, 'page_size': 100}, P['p1']),
    ('POST', '/cust_api/get-properties-by-category-type', {'property_category_type': 'Buy'}, P['p1']),
    ('POST', '/cust_api/get-listing-properties', {'property_category_type': 'Buy', 'page': 1, 'page_size': 100}, None),
    ('POST', '/cust_api/get_featured_property', {'city_name': 'QA City', 'page': 1, 'page_size': 100}, None),
    ('POST', '/cust_api/get_recommended_properties', {'city_name': 'QA City', 'page': 1, 'page_size': 100}, None),
    ('POST', '/cust_api/filter_property', {'city_name': 'QA City'}, None),
    ('POST', '/cust_api/search_properties', {'city_name': 'QA City', 'search_query': 'QA', 'page': 1, 'page_size': 100}, None),
    ('POST', '/cust_api/property_search_filter', {'city_name': 'QA City'}, None),
    ('POST', '/cust_api/agent_property_list', {'user_id': U['agent'], 'page': 1, 'page_size': 100}, P['p_agent']),
    ('POST', '/cust_api/agent_property_list', {'user_id': U['owner'], 'page': 1, 'page_size': 100}, P['p1']),
    ('POST', '/cust_api/agent_project_list', {'user_id': U['owner'], 'page': 1, 'page_size': 100}, PR['pr1']),
    ('POST', '/cust_api/get_project_details', {'project_id': PR['pr1']}, PR['pr1']),
    ('POST', '/cust_api/get_project_list', {'page': 1, 'page_size': 100}, None),
    ('POST', '/cust_api/all_project_list', {'page': 1, 'page_size': 100}, None),
    ('POST', '/cust_api/get_profile', {'user_id': U['owner']}, U['owner']),
    ('POST', '/cust_api/get_profile', {'user_id': U['agent']}, U['agent']),
    ('POST', '/cust_api/get_favorite_properties', {'user_id': U['nosub'], 'page': 1, 'page_size': 100}, P['p1']),
    ('POST', '/cust_api/get_contact', {'user_id': U['active']}, None),
    ('GET', '/api/properties/', None, None),
    ('GET', '/api/topproperty/', None, None),
    ('GET', '/api/productsold/', None, None),
    ('GET', '/geo/list/', None, None),
    ('GET', '/api/map/', None, None),
]


def call(method, path, data, headers, base=MONO):
    if method == 'GET':
        return requests.get(base + path, headers=headers, timeout=90)
    return requests.post(base + path, json=data, headers=headers, timeout=90)


staff = {'Authorization': f"Token {S['staff_token']}"}
seen = 0
for method, path, data, must_contain in ENDPOINTS:
    for who, headers in (('guest', {}), ('other customer', {'X-Customer-Session': S['sessions']['nosub']})):
        r = call(method, path, data, headers)
        label = f'13 {who} {method} {path}' + (f" ({list(data.values())[0][-4:]})" if data and isinstance(list(data.values())[0], str) else '')
        if r.status_code >= 500:
            check(label + ': answered', False, f'{r.status_code} {r.text[:200]}')
            continue
        if must_contain and r.status_code == 200:
            check(label + ': answer contains the listing', must_contain in r.text, r.text[:200])
        seen += must_contain in r.text if must_contain else 0
        check(label + f': no protected number (HTTP {r.status_code})', not leaks(r.text), leaks(r.text))
check('13 the scan saw real listing answers', seen >= 10, seen)

r = call('POST', '/cust_api/get_property_details', {'property_id': P['p1']}, {'X-Customer-Session': S['sessions']['owner']})
check('owner: own listing keeps its number', '9876543210' in r.text, r.text[:200])
r = call('POST', '/cust_api/get_profile', {'user_id': U['owner']}, {'X-Customer-Session': S['sessions']['owner']})
check('owner: own profile keeps the account number', '9811122233' in r.text, r.text[:200])
r = call('POST', '/cust_api/get_profile', {'user_id': U['nosub']}, {'X-Customer-Session': S['sessions']['nosub']})
check('customer: own profile keeps the account number', '9700000010' in r.text, r.text[:200])
r = call('POST', '/cust_api/agent_property_list', {'user_id': U['owner'], 'page': 1, 'page_size': 100}, {'X-Customer-Session': S['sessions']['owner']})
check('owner: own listings list keeps the numbers', '9876543210' in r.text, r.text[:200])
r = call('POST', '/cust_api/get_property_details', {'property_id': P['p1']}, staff)
check('staff (admin token): numbers kept', '9876543210' in r.text, r.text[:200])
r = call('POST', '/cust_api/get_property_details', {'property_id': P['p1']}, {'Authorization': 'Token not-a-real-token'})
check('a fake admin token gets nothing', '9876543210' not in r.text, r.text[:200])

# a booked virtual tour is not a way round the plan: the visitor's tour list carries no owner number; the owner keeps the visitor's (a lead)
r = call('POST', '/cust_api/get_virtual_tour_schedule', {'user_id': U['nosub']}, {})
check('13 virtual tours (guest): refused, a tour list needs its own sign-in', r.status_code == 401 and P['p1'] not in r.text and not leaks(r.text),
      f'{r.status_code} {r.text[:200]}')
for who, headers in (('the visitor', {'X-Customer-Session': S['sessions']['nosub']}),):
    r = call('POST', '/cust_api/get_virtual_tour_schedule', {'user_id': U['nosub']}, headers)
    check(f'13 virtual tours ({who}): answered with the tour', r.status_code == 200 and P['p1'] in r.text, f'{r.status_code} {r.text[:200]}')
    check(f'13 virtual tours ({who}): no owner or listing number', '9811122233' not in r.text and not leaks(r.text, allow=('9700000010',)),
          leaks(r.text, allow=('9700000010',)))       # 9700000010 is the visitor's own account number
r = call('POST', '/cust_api/get_virtual_tour_schedule', {'property_owner_id': U['owner']}, {'X-Customer-Session': S['sessions']['owner']})
check('owner: received tours keep the visitor number (their lead)', r.status_code == 200 and '9700000010' in r.text, r.text[:200])
r = call('POST', '/cust_api/get_virtual_tour_schedule', {'user_id': U['nosub']}, staff)
check('staff: tour list keeps the owner number', '9811122233' in r.text, r.text[:200])

# the same middleware on a microservice image (property service)
for path, data in (('/cust_api/get_property_details', {'property_id': P['p1']}), ('/cust_api/get_property_list', {'page': 1, 'page_size': 100}),
                   ('/cust_api/agent_property_list', {'user_id': U['owner'], 'page': 1, 'page_size': 100})):
    r = call('POST', path, data, {}, base=SVC)
    check(f'13 property service {path}: answered, no protected number', r.status_code == 200 and P['p1'] in r.text and not leaks(r.text),
          f'{r.status_code} {leaks(r.text)} {r.text[:150]}')
r = call('POST', '/cust_api/get_property_details', {'property_id': P['p1']}, {'X-Customer-Session': S['sessions']['owner']}, base=SVC)
check('property service: owner keeps own number', '9876543210' in r.text, r.text[:200])

# browsers may send the session header to every service: the CORS preflight must allow it
for name, base in (('monolith', MONO), ('property service', SVC)):
    r = requests.options(base + '/cust_api/get_property_list', headers={'Origin': SITE, 'Access-Control-Request-Method': 'POST',
                                                                        'Access-Control-Request-Headers': 'content-type,x-customer-session'}, timeout=30)
    allow = r.headers.get('Access-Control-Allow-Headers', '').lower()
    check(f'CORS preflight on the {name} allows X-Customer-Session', r.status_code == 200 and 'x-customer-session' in allow, (r.status_code, allow))
if LIVE:   # through the gateway, one route of every service a logged-in browser calls (each answers its own preflight)
    for svc, path in (('monolith', REVEAL), ('auth-user', '/cust_api/verify-otp'), ('property', '/api/properties/'),
                      ('search', '/cust_api/search_location'), ('project', '/cust_api/get_project_details'), ('offers', '/cust_api/get_offer'),
                      ('billing', '/cust_api/my_payments'), ('appointments', '/cust_api/admin_tours/list'), ('leads', '/cust_api/my_feedback'),
                      ('notification', '/cust_api/my_notifications'), ('media', '/cust_api/get_property_images'),
                      ('analytics', '/cust_api/add_view_property'), ('admin-ops', '/cust_api/site_config')):
        r = requests.options(MONO + path, headers={'Origin': SITE, 'Access-Control-Request-Method': 'POST',
                                                   'Access-Control-Request-Headers': 'content-type,x-customer-session'}, timeout=30)
        allow = r.headers.get('Access-Control-Allow-Headers', '').lower()
        check(f'LIVE CORS preflight via the gateway to {svc} ({path}) allows X-Customer-Session', r.status_code == 200 and 'x-customer-session' in allow,
              (r.status_code, allow))

# ================================================================================================ live only: the REAL listings
if LIVE:
    from pymongo import MongoClient as _MC
    real_db = _MC('mongodb://localhost:27017/')[S['db']]
    props = [str(x['_id']) for x in real_db.property.find({'deleted_at': None, 'admin_approval': {'$in': ['Approved', 'Pending']}}, {'_id': 1})
             if not str(x['_id']).startswith('6f00000000')]
    projs = [str(x['_id']) for x in real_db.project.find({'deleted_at': None, 'admin_approval': 'Approved'}, {'_id': 1})
             if not str(x['_id']).startswith('6f00000000')]
    owners = sorted({str(x.get('user_id')) for x in real_db.property.find({'_id': {'$in': [ObjectId(i) for i in props]}}, {'user_id': 1})} |
                    {str(x.get('user_id')) for x in real_db.project.find({'_id': {'$in': [ObjectId(i) for i in projs]}}, {'user_id': 1})})
    calls = [('POST', '/cust_api/get_property_details', {'property_id': i}, i) for i in props]
    calls += [('POST', '/cust_api/get_project_details', {'project_id': i}, i) for i in projs]
    calls += [('POST', '/cust_api/agent_property_list', {'user_id': o, 'page': 1, 'page_size': 100}, None) for o in owners if ObjectId.is_valid(o)]
    calls += [('POST', '/cust_api/agent_project_list', {'user_id': o, 'page': 1, 'page_size': 100}, None) for o in owners if ObjectId.is_valid(o)]
    calls += [('POST', '/cust_api/get_profile', {'user_id': o}, None) for o in owners if ObjectId.is_valid(o)]
    calls += [('POST', '/cust_api/get_property_list', {'page': 1, 'page_size': 100}, None), ('POST', '/cust_api/all_project_list', {'page': 1, 'page_size': 100}, None),
              ('POST', '/cust_api/search_location', {'page': 1, 'page_size': 100}, None), ('POST', '/cust_api/get_featured_property', {'page': 1, 'page_size': 100}, None),
              ('POST', '/cust_api/filter_property', {}, None), ('GET', '/api/properties/', None, None), ('GET', '/api/map/', None, None), ('GET', '/geo/list/', None, None)]
    seen_real = 0
    for method, path, data, must in calls:
        for who, headers in (('guest', {}), ('customer without a plan', {'X-Customer-Session': S['sessions']['nosub']})):
            r = call(method, path, data, headers)
            tag = f"LIVE real {who} {method} {path}" + (f" (...{list(data.values())[0][-4:]})" if data and isinstance(list(data.values())[0], str) else '')
            if r.status_code >= 500:
                check(tag + ': answered', False, f'{r.status_code} {r.text[:150]}')
                continue
            seen_real += bool(must and must in r.text)
            check(tag + f': no real owner / listing number (HTTP {r.status_code})', not leaks(r.text), leaks(r.text))
    check(f'LIVE real listings scanned ({len(props)} properties, {len(projs)} projects, {len(owners)} owners)', seen_real >= len(props) + len(projs), seen_real)

# ================================================================================================ report
failed = [x for x in results if not x['ok']]
(HERE / 'out').mkdir(exist_ok=True)
(HERE / 'out' / ('api_results_live.json' if LIVE else 'api_results.json')).write_text(json.dumps(results, indent=1), encoding='utf-8')
print(f'\n{len(results) - len(failed)} passed, {len(failed)} failed')
sys.exit(1 if failed else 0)
