"""2Factor SMS OTP end to end over HTTP against the isolated stack (`otp_stack.py up` + `serve` in another terminal).
2Factor is FAKE: this proves ApnaGhar's behaviour, not SMS delivery, the approved SMS wording or a real verification."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import requests

import otp_stack as st

db = st.mongo[st.DB]
RESULTS = []
A, B, C, NOBAL = '9812300001', '9812300002', '9812300003', '9812300009'
OUTSIDER = '9812300077'
KEY = st.TWOFACTOR_KEY


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:400]}'), flush=True)


SEEN = []       # every API response body, searched at the end for the key and codes


def call(base, method, path, token=None, **kw):
    headers = {'Authorization': f'Token {token}'} if token else {}
    headers.update(kw.pop('headers', {}))
    r = requests.request(method, f'{base}/cust_api/{path}', headers=headers, timeout=60, **kw)
    SEEN.append(r.text)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, {'raw': r.text[:300]}


SESSIONS = {}      # mobile number -> session token, kept the way the website keeps it after a sign-in (auth/customerSession.js)


def customer(path, **body):
    headers = dict(body.pop('headers', {}))
    number = str(body.get('mobile_number') or '')[-10:]
    if number in SESSIONS:
        headers.setdefault('X-Customer-Session', SESSIONS[number])
    s, j = call(st.AUTH, 'post', path, json=body, headers=headers)
    if number and isinstance(j, dict) and j.get('session_token'):
        SESSIONS[number] = j['session_token']
    return s, j


def admin(path, token, method='post', base=None, **body):
    return call(base or st.OPS, method, f'admin_config/{path}', token, json=body or None)


def fake():
    return requests.get(st.MOCK + '/__control/state', timeout=10).json()


def texts():
    return fake()['texts']


def session_for(number):
    return [t for t in texts() if t['phone'] == '+91' + number][-1]['session']


def code_for(number):
    return fake()['sessions'][session_for(number)]['code']


def wrong(code):
    return ('1' if code[0] != '1' else '2') + code[1:]


def rewind(number):
    db.sms_otp_challenges.update_many({'_id': {'$regex': number + '$'}}, {'$set': {'last_sent_at': datetime.utcnow() - timedelta(seconds=700)}})


def who(number):
    return db.users.find_one({'mobile_number': number}) or {}


def mob(number):
    return {'country_code': '+91', 'mobile_number': number}


tokens = st.accounts()
requests.get(st.MOCK + '/__control/reset', timeout=10)
SUPER, STAFF = tokens['super'], tokens['staff']
CFG = {'provider': '2factor', 'twofactor_api_key': KEY, 'template_name': st.TEMPLATE, 'sender_id': 'APNGHR', 'country_code': '+91', 'otp_length': 6,
       'expiry_seconds': 300, 'max_attempts': 5, 'resend_cooldown_seconds': 60, 'daily_limit': 5, 'test_numbers': ', '.join((A, B, C, NOBAL))}

# ---------------------------------------------------------------- configure and activate
for path in ('otp/save', 'otp/state', 'otp/balance', 'otp/send_test', 'otp/verify_test'):
    s, j = admin(path, STAFF, **CFG)
    check(f'staff (not Super Admin) is refused: {path}', s == 403, (s, j))
check('anonymous balance read is refused', admin('otp/balance', None)[0] == 401)
s, j = admin('otp/save', SUPER, **{**CFG, 'twofactor_api_key': 'wrong-key-wrong-key-wrong-key'})
check('an invalid API key is rejected and nothing is stored', s == 400 and 'API key' in j['message']
      and not db.api_configurations.find_one({'config_key': 'otp:main'}), (s, j))
check('at least one authorised test number is required', admin('otp/save', SUPER, **{**CFG, 'test_numbers': ''})[0] == 400)
check('only +91 is accepted', admin('otp/save', SUPER, **{**CFG, 'country_code': '+1'})[0] == 400)

s, j = admin('otp/save', SUPER, **CFG, enabled=True)
check('configuration saves but is NOT active until activated', s == 200 and j['config']['enabled'] is False, (s, j))
check('settings are the requested ones', s == 200 and all(j['config'][k] == v for k, v in (
    ('template_name', st.TEMPLATE), ('sender_id', 'APNGHR'), ('expiry_seconds', 300), ('max_attempts', 5), ('resend_cooldown_seconds', 60),
    ('daily_limit', 5), ('environment', 'sandbox'), ('otp_length', 6))), j.get('config'))
check('the saved key is only shown masked', s == 200 and KEY not in json.dumps(j) and j['secrets']['twofactor_api_key'], j.get('secrets'))
check('the key is encrypted in the database', KEY not in json.dumps(db.api_configurations.find_one({'config_key': 'otp:main'}), default=str))
s, j = customer('generate-otp', **mob(A))
check('not activated yet: customers get no SMS and no account row', s == 403 and not texts() and not who(A), (s, j))
s, j = admin('otp/verify_config', SUPER)
check('Verify Configuration passes everything except "enabled"', s == 200 and [c['name'] for c in j['checks'] if not c['ok']] == ['OTP service enabled'], j)
s, j = admin('otp/test', SUPER)
check('Test Connection accepts the key and sends nothing', s == 200 and not texts(), (s, j))
s, j = admin('otp/balance', SUPER)
check('Refresh Balance reads the provider value', s == 200 and j['balance']['value'] == '42', (s, j))
s, j = admin('otp/state', SUPER, enabled=True)
check('Activate 2Factor enables the service', s == 200 and j['config']['enabled'] is True, (s, j))

# ---------------------------------------------------------------- admin live test
s, j = admin('otp/send_test', SUPER, mobile_number=OUTSIDER)
check('test SMS to an unauthorised number is refused', s == 403 and not texts(), (s, j))
s, j = admin('otp/send_test', SUPER, mobile_number=A)
last = texts()[-1] if texts() else {}
check('Send Test OTP uses AUTOGEN with the approved template and +91 number',
      s == 200 and last.get('mode') == 'AUTOGEN' and last.get('template') == st.TEMPLATE and last.get('phone') == '+91' + A, (s, j, last))
code = code_for(A)
check('wrong test code is rejected', admin('otp/verify_test', SUPER, mobile_number=A, otp=wrong(code))[0] == 400)
check('correct test code verifies through the provider', admin('otp/verify_test', SUPER, mobile_number=A, otp=code)[0] == 200)

# ---------------------------------------------------------------- registration
s, j = customer('generate-otp', **mob(OUTSIDER))
check('customer with an unauthorised number is refused, no account row', s == 403 and not who(OUTSIDER), (s, j))
before = len(texts())
with ThreadPoolExecutor(4) as pool:
    answers = list(pool.map(lambda _: customer('generate-otp', **mob(A))[0], range(4)))
check('four simultaneous requests send exactly one SMS', len(texts()) == before + 1 and answers.count(200) == 1, answers)
code = code_for(A)
challenge = db.sms_otp_challenges.find_one({'_id': '+91' + A})
check('the provider session is stored against this number and purpose',
      challenge['session_id'] == session_for(A) and challenge['purpose'] == 'register' and not challenge['code_hash'], challenge)
check('no code is stored on the customer record', who(A).get('otp') in ('', None))
s, j = customer('generate-otp', **mob(A))
check('resend cooldown (60 s) is enforced', s == 429 and 'wait' in j['message'], (s, j))
s, j = customer('verify-otp', **mob(A), otp=wrong(code))
check('invalid OTP is rejected, number stays unverified', s == 400 and not who(A).get('mobile_verified'), (s, j))
s, j = customer('user_login', **mob(A), otp=code)
check('a registration OTP cannot be used for login', s != 200, (s, j))
customer('generate-otp', **mob(B))
s, j = customer('verify-otp', **mob(B), otp=code if code != code_for(B) else wrong(code))
check('an OTP of one number does not verify another', s == 400 and not who(B).get('mobile_verified'), (s, j))
s, j = customer('verify-otp', **mob(A), otp=code)
u = who(A)
check('correct OTP verifies the number in the database', s == 200 and u['status'] == 'Verified' and u['mobile_verified'] and u['mobile_verified_at'], (s, j))
check('the same OTP cannot be reused', customer('verify-otp', **mob(A), otp=code)[0] == 400)
customer('register_user', **mob(A), full_name='OTP Demo Customer', user_type='Owner', city='Pune', email='otp.demo@example.invalid')
s, j = customer('auth/password-set', **mob(A), otp=code, password='Zr9!vq-Otp-demo-77', registration=True)
check('registration can set the password after verifying', s == 200, (s, j))

# ---------------------------------------------------------------- mobile login and password rules
rewind(A)
s, j = customer('generate-login-otp', **mob(A))
check('login OTP is sent', s == 200 and j['status'] == 1, (s, j))
code = code_for(A)
check('wrong login OTP is rejected', customer('user_login', **mob(A), otp=wrong(code))[0] == 400)
s, j = customer('user_login', **mob(A), otp=code)
check('correct login OTP logs the customer in', s == 200 and j['user']['mobile_number'] == A, (s, j))
rewind(A)
customer('generate-login-otp', **mob(A))
s, j = customer('auth/password-set', **mob(A), otp=code_for(A), password='Zr9!vq-Otp-demo-99')
check('a mobile OTP cannot overwrite an existing password (unchanged rule: use e-mail Forgot Password)',
      s == 409 and j['code'] == 'password_exists', (s, j))

# ---------------------------------------------------------------- expiry, attempts, daily limit, provider errors
rewind(A)
customer('generate-login-otp', **mob(A))
code = code_for(A)
db.sms_otp_challenges.update_one({'_id': '+91' + A}, {'$set': {'expires_at': datetime.utcnow() - timedelta(seconds=1)}})
s, j = customer('user_login', **mob(A), otp=code)
check('an OTP past the 300 s expiry is refused', s == 400 and 'expired' in j['message'], (s, j))
rewind(A)
db.sms_otp_challenges.update_one({'_id': '+91' + A}, {'$set': {'day_count': 0}})
customer('generate-login-otp', **mob(A))
code = code_for(A)
requests.get(f'{st.MOCK}/__control/expire/{session_for(A)}', timeout=10)
s, j = customer('user_login', **mob(A), otp=code)
check('"OTP Expired" from 2Factor is reported as expired', s == 400 and 'expired' in j['message'], (s, j))
rewind(A)
customer('generate-login-otp', **mob(A))
code = code_for(A)
answers = [customer('user_login', **mob(A), otp=wrong(code))[1]['message'] for _ in range(5)]
check('the fifth wrong attempt locks the code', 'Too many incorrect attempts' in answers[-1], answers)
check('after the lock even the correct code is refused', customer('user_login', **mob(A), otp=code)[0] == 400)
rewind(A)
db.sms_otp_challenges.update_one({'_id': '+91' + A}, {'$set': {'day_count': 5}})
s, j = customer('generate-login-otp', **mob(A))
check('daily limit of 5 per number is enforced', s == 429 and 'Daily' in j['message'], (s, j))
db.sms_otp_ip.insert_one({'_id': f"203.0.113.9|{datetime.utcnow().strftime('%Y%m%d%H')}", 'n': 200, 'expires_at': datetime.utcnow() + timedelta(hours=1)})
s, j = customer('generate-otp', **mob(B), headers={'X-Real-IP': '203.0.113.9'})
check('hourly limit per IP is enforced', s == 429, (s, j))
s, j = customer('generate-otp', **mob(NOBAL))
check('no SMS balance is explained and nothing else is tried', s == 424 and 'balance' in j['message'] and not fake()['sent'], (s, j))
admin('otp/save', SUPER, template_name='NotApproved')
s, j = admin('otp/send_test', SUPER, mobile_number=B)
check('a wrong template name is explained to the admin', s == 424 and 'template' in j['message'], (s, j))
admin('otp/save', SUPER, template_name=st.TEMPLATE)

# ---------------------------------------------------------------- nothing secret leaves the server
codes = [r['code'] for r in fake()['sessions'].values()]
blob = '\n'.join(SEEN)
check('no response contains the API key', KEY not in blob)
check('no response contains a generated OTP', not [c for c in codes if f'"{c}"' in blob])
logs = ''.join((p := st.docker('logs', name)).stdout + p.stderr for name in st.CONTAINERS)
check('container logs contain neither the key, a session id nor a code in a URL',
      KEY not in logs and not [x for x in fake()['sessions'] if x in logs], [line for line in logs.splitlines() if KEY in line][:2])
rows = json.dumps(list(db.sms_otp_logs.find()), default=str) + json.dumps(list(db.api_audit_logs.find()) if 'api_audit_logs' in db.list_collection_names() else [], default=str)
check('delivery and audit rows hold no key, code or full session id', KEY not in rows and not [x for x in fake()['sessions'] if x in rows])
audited = [name for name in db.list_collection_names() if 'audit' in name and db[name].count_documents({'action': {'$regex': '^OTP_'}})]
check('admin configuration changes are in the audit log', audited, db.list_collection_names())

# ---------------------------------------------------------------- other authentication untouched
s, j = call(st.AUTH, 'post', 'auth/email-login', json={'email': 'otp.demo@example.invalid', 'password': 'not-the-password-1'})
check('e-mail login still rejects a wrong password', s == 401 and j['code'] == 'invalid_credentials', (s, j))
s, j = call(st.AUTH, 'post', 'auth/email-login', json={'email': 'otp.demo@example.invalid', 'password': 'Zr9!vq-Otp-demo-77'})
check('e-mail login still accepts the right password and still asks for e-mail verification', j.get('code') == 'email_not_verified', (s, j))
check('universal code 0001 does not work', customer('user_login', **mob(A), otp='0001')[0] == 400)

# ---------------------------------------------------------------- restart
for name in st.CONTAINERS:
    st.docker('restart', name)
for _, port in st.CONTAINERS.values():
    st.wait(port)
s, j = admin('otp', SUPER, 'get')
check('settings and key persist after a Docker restart', s == 200 and j['config']['provider'] == '2factor' and j['config']['enabled']
      and j['secrets']['twofactor_api_key'], (s, j))
s, j = customer('generate-otp', **mob(C))
check('OTP still works after the restart', s == 200 and customer('verify-otp', **mob(C), otp=code_for(C))[0] == 200, (s, j))

# ---------------------------------------------------------------- disable
admin('otp/state', SUPER, enabled=False)
before = len(texts())
s, j = customer('generate-login-otp', **mob(A))
check('Disable OTP Service stops SMS', j.get('status') != 1 and len(texts()) == before, (s, j))
admin('otp/state', SUPER, enabled=True)

# ---------------------------------------------------------------- production, staging and switch off: all blocked
name, image, port = st.PROD
for label, app_env, extra in (('production', 'production', None), ('staging', 'staging', None),
                              ('local without ENABLE_2FACTOR_TEST_SMS', 'local', {'ENABLE_2FACTOR_TEST_SMS': 'false'})):
    st.start(name, image, port, app_env=app_env, extra=extra)
    st.wait(port)
    other = f'http://127.0.0.1:{port}'
    rewind(A)
    before = len(texts())
    s, j = call(other, 'post', 'generate-login-otp', json=mob(A))
    a_s, a_j = admin('otp/send_test', SUPER, base=other, mobile_number=A)
    check(f'{label}: no SMS for customers or admin', j.get('status') != 1 and a_s != 200 and len(texts()) == before, (j, a_j))
    check(f'{label}: 2Factor cannot be saved, activated or read',
          admin('otp/save', SUPER, base=other, **CFG)[0] == 400 and admin('otp/balance', SUPER, base=other)[0] == 400
          and admin('otp/state', SUPER, base=other, enabled=True)[0] == 400)
    check(f'{label}: customer app hides mobile OTP login', call(other, 'get', 'auth/config')[1].get('mobile_otp_login_enabled') is False)
st.docker('rm', '-f', name, check=False)

print(f'\n{sum(RESULTS)}/{len(RESULTS)} passed')
sys.exit(0 if all(RESULTS) else 1)
