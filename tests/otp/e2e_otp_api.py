"""Mobile OTP end to end over HTTP against the isolated stack (`otp_stack.py up` + `serve` in another terminal).
Twilio is FAKE: this proves ApnaGhar's behaviour, not SMS delivery."""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import requests

import otp_stack as st

db = st.mongo[st.DB]
RESULTS = []
A, B, C, D = '9812300001', '9812300002', '9812300003', '9812300009'
OUTSIDER = '9812300077'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:400]}'), flush=True)


def call(base, method, path, token=None, **kw):
    headers = {'Authorization': f'Token {token}'} if token else {}
    headers.update(kw.pop('headers', {}))
    r = requests.request(method, f'{base}/cust_api/{path}', headers=headers, timeout=60, **kw)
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


def twilio_state():
    return requests.get(st.MOCK + '/__control/state', timeout=10).json()


def code_for(number):
    return twilio_state()['pending']['+91' + number]['code']


def wrong(code):
    return ('1' if code[0] != '1' else '2') + code[1:]


def rewind(number):
    """Pretend the resend cooldown has passed."""
    db.sms_otp_challenges.update_many({'_id': {'$regex': number + '$'}}, {'$set': {'last_sent_at': datetime.utcnow() - timedelta(seconds=700)}})


def who(number):
    return db.users.find_one({'mobile_number': number}) or {}


def mob(number):
    return {'country_code': '+91', 'mobile_number': number}


tokens = st.accounts()
requests.get(st.MOCK + '/__control/reset', timeout=10)
SUPER, STAFF = tokens['super'], tokens['staff']
TWILIO = {'provider': 'twilio', 'environment': 'sandbox', 'account_sid': st.ACCOUNT_SID, 'auth_token': st.AUTH_TOKEN, 'verify_service_sid': st.SERVICE_SID,
          'test_numbers': ', '.join((A, B, C, D)), 'country_code': '+91', 'expiry_seconds': 600, 'max_attempts': 5, 'resend_cooldown_seconds': 30, 'daily_limit': 10}

# ---------------------------------------------------------------- before any configuration
s, j = customer('verify-otp', **mob('9812300050'), otp='0001')
check('no universal 0001 code without the explicit test switch', j.get('status') != 1, (s, j))

# ---------------------------------------------------------------- permissions and saving
s, j = admin('otp', STAFF, 'get')
check('staff may view the settings, read only', s == 200 and j['permissions']['can_edit'] is False, (s, j))
for path in ('otp/save', 'otp/test', 'otp/send_test', 'otp/state', 'otp/verify_config', 'otp/verify_test'):
    s, j = admin(path, STAFF, **TWILIO)
    check(f'staff (not Super Admin) is refused: {path}', s == 403, (s, j))
check('anonymous access is refused', admin('otp', None, 'get')[0] == 401)
names = {p['name']: p['available'] for p in admin('otp', SUPER, 'get')[1]['providers']}
check('provider list: MSG91, Twilio, 2Factor, Mock usable in local testing; Fast2SMS not available',
      names == {'msg91': True, 'twilio': True, 'mock': True, 'fast2sms': False, '2factor': True}, names)
check('an unimplemented provider cannot be saved', admin('otp/save', SUPER, provider='fast2sms')[0] == 400)
s, j = admin('otp/save', SUPER, **{**TWILIO, 'auth_token': 'wrong-token-wrong-token'})
check('wrong Twilio credentials are rejected and nothing is stored', s == 400 and not db.api_configurations.find_one({'config_key': 'otp:main'}), (s, j))
check('trial / sandbox without authorised numbers is refused', admin('otp/save', SUPER, **{**TWILIO, 'test_numbers': ''})[0] == 400)

s, j = admin('otp/save', SUPER, provider='msg91', api_key='msg91-test-key-1234', template_id='tmpl123', environment='production')
check('MSG91 configuration still saves', s == 200, (s, j))
s, j = admin('otp/save', SUPER, **TWILIO)
blob = json.dumps(j)
check('Twilio configuration saves; length and account type come from Twilio',
      s == 200 and j['config']['otp_length'] == 6 and j['config']['account_type'] == 'Trial', (s, j))
check('no credential appears in the response', all(x not in blob for x in (st.AUTH_TOKEN, st.ACCOUNT_SID, 'msg91-test-key-1234')), blob[:300])
row = db.api_configurations.find_one({'config_key': 'otp:main'})
check('credentials are encrypted in the database', all(x not in json.dumps(row, default=str) for x in (st.AUTH_TOKEN, st.ACCOUNT_SID, 'msg91-test-key-1234')))
out = st.shell("from RealEstateApp_Api import config_manager as cm\nc=cm.get_otp_config()\nprint(c['api_key'], c['provider'])")
check('the MSG91 key is kept apart, so other SMS features never receive Twilio credentials', 'msg91-test-key-1234 twilio' in out, out)

s, j = admin('otp/test', SUPER)
check('Test SMS Connection succeeds without sending', s == 200 and not twilio_state()['sent'], (s, j))
s, j = admin('otp/verify_config', SUPER)
check('Verify Configuration passes every check', s == 200 and j['all_ok'], (s, j))
s, j = admin('otp/send_test', SUPER, mobile_number=OUTSIDER)
check('test SMS to a number that is not authorised is refused', s == 403 and not twilio_state()['sent'], (s, j))
s, j = admin('otp/send_test', SUPER, mobile_number=A)
check('Send Test OTP reaches the provider', s == 200 and twilio_state()['sent'] == ['+91' + A], (s, j))
code = code_for(A)
check('wrong test code is rejected', admin('otp/verify_test', SUPER, mobile_number=A, otp=wrong(code))[0] == 400)
check('correct test code verifies', admin('otp/verify_test', SUPER, mobile_number=A, otp=code)[0] == 200)

# ---------------------------------------------------------------- enable / disable
admin('otp/state', SUPER, enabled=False)
s, j = customer('generate-otp', **mob(A))
check('disabled service refuses customers', s == 403 and not who(A), (s, j))
admin('otp/state', SUPER, enabled=True)

# ---------------------------------------------------------------- sign up
s, j = customer('generate-otp', **mob('1234567890'))
check('an invalid Indian number is refused before an account is created', s == 400 and not who('1234567890'), (s, j))
s, j = customer('generate-otp', **mob(OUTSIDER))
check('a non-authorised number is refused on a trial account', s == 403 and not who(OUTSIDER), (s, j))
s, j = customer('generate-otp', **mob(A))
check('sign up sends a 6-digit OTP in E.164 format and returns no code',
      s == 200 and j['otp_length'] == 6 and 'otp' not in j and twilio_state()['sent'][-1] == '+91' + A, (s, j))
code = code_for(A)
check('the code is not stored on the customer record', who(A).get('otp') in ('', None), who(A).get('otp'))
s, j = customer('generate-otp', **mob(A))
check('resend cooldown is enforced', s == 429 and 'wait' in j['message'], (s, j))
s, j = customer('verify-otp', **mob(A), otp=wrong(code))
check('incorrect OTP is rejected and the number stays unverified', s == 400 and not who(A).get('mobile_verified'), (s, j))
s, j = customer('verify-otp', **mob(A), otp=code)
u = who(A)
check('correct OTP verifies the number in the database', s == 200 and u['status'] == 'Verified' and u['mobile_verified'] and u['mobile_verified_at'], (s, j))
check('the same OTP cannot be used again', customer('verify-otp', **mob(A), otp=code)[0] == 400)
s, j = customer('register_user', **mob(A), full_name='OTP Demo Customer', user_type='Owner', city='Pune', email='otp.demo@example.invalid')
check('existing registration completes', s == 200 and 'otp' not in j.get('data', {}), (s, j))
s, j = customer('auth/password-set', **mob(A), otp=code, password='123', registration=True)
check('a weak password is refused without losing the verification', s == 400 and j['code'] == 'weak_password', (s, j))
s, j = customer('auth/password-set', **mob(A), otp=code, password='Zr9!vq-Otp-demo-77', registration=True)
check('sign up can still save the password after the code was verified', s == 200, (s, j))
check('and only once', customer('auth/password-set', **mob(A), otp=code, password='Zr9!vq-Otp-demo-88')[0] != 200)

# ---------------------------------------------------------------- login
rewind(A)
before = len(twilio_state()['sent'])
s, j = customer('generate-login-otp', **mob('9812300044'))
check('an unknown number gets no SMS', j.get('status') == 0 and len(twilio_state()['sent']) == before, (s, j))
s, j = customer('generate-login-otp', **mob(A))
check('login OTP is sent and not returned', s == 200 and j['status'] == 1 and 'otp' not in j, (s, j))
code = code_for(A)
check('wrong login OTP is rejected', customer('user_login', **mob(A), otp=wrong(code))[0] == 400)
s, j = customer('user_login', **mob(A), otp=code)
check('correct login OTP logs the customer in', s == 200 and j['user']['mobile_number'] == A and 'otp' not in j['user'], (s, j))
check('a login OTP cannot be replayed', customer('user_login', **mob(A), otp=code)[0] == 400)
s, j = call(st.AUTH, 'post', 'get_profile_by_number', json={'mobile_number': A})
check('a stranger cannot look a profile up by its number', s == 401, (s, j))
s, j = call(st.AUTH, 'post', 'get_profile', json={'user_id': str(who(A)['_id'])}, headers={'X-Customer-Session': SESSIONS[A]})
check('profile responses carry no OTP', s == 200 and j.get('data') and 'otp' not in j['data'], (s, j))

# ---------------------------------------------------------------- double submit
rewind(A)
customer('generate-login-otp', **mob(A))
code = code_for(A)
with ThreadPoolExecutor(4) as pool:
    answers = list(pool.map(lambda _: customer('user_login', **mob(A), otp=code)[0], range(4)))
check('four simultaneous submissions of one code: exactly one succeeds', answers.count(200) == 1, answers)

# ---------------------------------------------------------------- attempts, expiry, limits
rewind(A)
customer('generate-login-otp', **mob(A))
code = code_for(A)
answers = [customer('user_login', **mob(A), otp=wrong(code))[1]['message'] for _ in range(5)]
check('the fifth wrong attempt locks the code', 'Too many incorrect attempts' in answers[-1], answers)
s, j = customer('user_login', **mob(A), otp=code)
check('after the lock even the correct code is refused', s == 400, (s, j))

rewind(A)
customer('generate-login-otp', **mob(A))
code = code_for(A)
db.sms_otp_challenges.update_one({'_id': '+91' + A}, {'$set': {'expires_at': datetime.utcnow() - timedelta(seconds=1)}})
s, j = customer('user_login', **mob(A), otp=code)
check('an expired OTP is refused', s == 400 and 'expired' in j['message'], (s, j))

rewind(A)
db.sms_otp_challenges.update_one({'_id': '+91' + A}, {'$set': {'day_count': 10}})
s, j = customer('generate-login-otp', **mob(A))
check('daily limit per number is enforced', s == 429 and 'Daily' in j['message'], (s, j))

db.sms_otp_ip.insert_one({'_id': f"203.0.113.9|{datetime.utcnow().strftime('%Y%m%d%H')}", 'n': 200, 'expires_at': datetime.utcnow() + timedelta(hours=1)})
s, j = customer('generate-otp', **mob(B), headers={'X-Real-IP': '203.0.113.9'})
check('hourly limit per network is enforced', s == 429 and 'network' in j['message'], (s, j))

s, j = customer('generate-otp', **mob(D))
check('Twilio trial refusal (unverified caller ID) is explained, not retried', s == 424 and 'not authorised' in j['message'], (s, j))

# ---------------------------------------------------------------- logs and statistics
s, j = admin('otp/logs', SUPER, 'get', base=st.OPS)
statuses = {(r['event'], r['status']) for r in db.sms_otp_logs.find()}
check('delivery log records sends, failures, verifications, wrong, locked and expired',
      {('send', 'sent'), ('send', 'failed'), ('verify', 'verified'), ('verify', 'rejected'), ('verify', 'locked'), ('verify', 'expired')} <= statuses, statuses)
check('numbers are masked and no code is logged for real providers',
      s == 200 and all('••' in r['to'] and 'mock_code' not in r for r in j['data']), j.get('data', [])[:2])
check('statistics equal the database counts',
      j['stats']['sms_sent']['total'] == db.sms_otp_logs.count_documents({'event': 'send', 'status': 'sent'})
      and j['stats']['verified']['total'] == db.sms_otp_logs.count_documents({'event': 'verify', 'status': 'verified'}), j['stats'])

# ---------------------------------------------------------------- restart
for name, (_, port) in st.CONTAINERS.items():
    st.docker('restart', name)
for _, port in st.CONTAINERS.values():
    st.wait(port)
s, j = admin('otp', SUPER, 'get')
check('settings persist after a restart', s == 200 and j['config']['provider'] == 'twilio' and j['secrets']['twilio_auth_token'], (s, j))
s, j = customer('generate-otp', **mob(C))
check('OTP still works after the restart', s == 200 and customer('verify-otp', **mob(C), otp=code_for(C))[0] == 200, (s, j))

# ---------------------------------------------------------------- Local Mock OTP
before = len(twilio_state()['sent'])
s, j = admin('otp/save', SUPER, provider='mock', test_numbers=B, otp_length=6)
check('Mock provider saves in development', s == 200, (s, j))
check('Mock refuses numbers that are not test accounts', customer('generate-otp', **mob(A))[0] == 403)
s, j = customer('generate-otp', **mob(B))
check('Mock creates a code without returning it', s == 200 and 'otp' not in j, (s, j))
rows = admin('otp/logs', SUPER, 'get')[1]['data']
mock_code = next(r['mock_code'] for r in rows if r.get('mock_code'))
check('only a Super Admin sees the mock code', len(mock_code) == 6 and not any(r.get('mock_code') for r in admin('otp/logs', STAFF, 'get')[1].get('data', [])))
check('mock code verifies', customer('verify-otp', **mob(B), otp=mock_code)[0] == 200)
check('Mock never contacted the SMS provider', len(twilio_state()['sent']) == before)

# ---------------------------------------------------------------- production
name, image, port = st.PROD
st.start(name, image, port, app_env='production')
st.wait(port)
prod = f'http://127.0.0.1:{port}'
s, j = admin('otp', SUPER, 'get', base=prod)
check('production does not offer Mock', s == 200 and 'mock' not in [p['name'] for p in j['providers']] and j['development'] is False, (s, j))
check('production refuses to save Mock', admin('otp/save', SUPER, base=prod, provider='mock', test_numbers=B)[0] == 400)
rewind(B)
s, j = call(prod, 'post', 'generate-login-otp', json=mob(B))
check('a leftover Mock configuration sends nothing in production', j.get('status') == 0, (s, j))
s, j = admin('otp/send_test', SUPER, base=prod, mobile_number=B)
check('production refuses a mock test send', s != 200, (s, j))
check('production verifies no mock code', call(prod, 'post', 'verify-otp', json={**mob(B), 'otp': mock_code})[0] == 400)
check('customer app hides mobile login for a Mock configuration in production',
      call(prod, 'get', 'auth/config')[1].get('mobile_otp_login_enabled') is False, call(prod, 'get', 'auth/config'))
s, j = call(st.AUTH, 'get', 'auth/config')
check('e-mail authentication settings still respond', s == 200 and 'email_password_login_enabled' in j, (s, j))
st.docker('rm', '-f', name, check=False)

print(f'\n{sum(RESULTS)}/{len(RESULTS)} passed')
sys.exit(0 if all(RESULTS) else 1)
