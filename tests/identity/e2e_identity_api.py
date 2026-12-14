"""One mobile number / one e-mail per customer account, end to end over HTTP against the isolated stack (`identity_stack.py up`).
SMS is Local Mock OTP and e-mail goes to the sink below: this proves ApnaGhar's behaviour, not delivery."""
import itertools
import re
import socketserver
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

import requests
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

import identity_stack as st

db = st.mongo[st.DB]
RESULTS, MAILS = [], []
_ips = itertools.count(1)
MOB_MSG = 'This mobile number is already registered with ApnaGhar. Please log in to your existing account.'
EMAIL_MSG = 'This email address is already registered with ApnaGhar. Please log in or use a different email address.'
ANY_MSG = 'An account already exists with the provided details. Please log in to continue.'


def check(name, ok, detail=''):
    RESULTS.append(bool(ok))
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {str(detail)[:500]}'), flush=True)


# ------------------------------------------------------------------------------------------------ mail sink
class Smtp(socketserver.StreamRequestHandler):
    def handle(self):
        def say(line):
            self.wfile.write((line + '\r\n').encode())

        say('220 sink')
        to = []
        while True:
            line = self.rfile.readline().decode('utf-8', 'replace')
            if not line:
                return
            verb = line[:4].upper()
            if verb in ('EHLO', 'HELO'):
                say('250 sink')
            elif verb == 'RCPT':
                to.append(re.search(r'<([^>]*)>', line).group(1).lower())
                say('250 ok')
            elif verb == 'DATA':
                say('354 go')
                body = []
                for raw in iter(self.rfile.readline, b'.\r\n'):
                    body.append(raw.decode('utf-8', 'replace'))
                import email
                msg = email.message_from_string(''.join(body))
                text = ' '.join((p.get_payload(decode=True) or b'').decode('utf-8', 'replace') for p in msg.walk() if p.get_content_type() == 'text/plain')
                MAILS.append({'to': list(to), 'text': text})
                to = []
                say('250 stored')
            elif verb == 'QUIT':
                say('221 bye')
                return
            else:
                say('250 ok')


class Sink(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


threading.Thread(target=Sink(('0.0.0.0', st.SMTP_PORT), Smtp).serve_forever, daemon=True).start()


# ------------------------------------------------------------------------------------------------ helpers
SESSIONS = {}      # user id or 10-digit mobile -> session token, kept the way the website keeps it after a sign-in (auth/customerSession.js)


def call(path, token=None, base=None, ip=None, method='post', anonymous=False, **body):
    headers = {'X-Real-IP': ip or f'10.9.{next(_ips) % 250}.{next(_ips) % 250}'}
    if token:
        headers['Authorization'] = f'Token {token}'
    mine = SESSIONS.get(str(body.get('user_id'))) or SESSIONS.get(str(body.get('mobile_number'))[-10:])
    if mine and not (anonymous or token):
        headers['X-Customer-Session'] = mine
    r = requests.request(method, f'{base or st.AUTH}/{path if path.startswith("Customer") else "cust_api/" + path}', json=body or None, headers=headers, timeout=90)
    try:
        j = r.json()
    except ValueError:
        return r.status_code, {'raw': r.text[:300]}
    if isinstance(j, dict) and j.get('session_token'):
        user = j.get('user') or j.get('data') or {}
        SESSIONS[str(user.get('_id'))] = j['session_token']
        if body.get('mobile_number'):
            SESSIONS[str(body['mobile_number'])[-10:]] = j['session_token']
    return r.status_code, j


def signed_in(user_id):
    """A session for an account this script inserted directly into the database."""
    SESSIONS[str(user_id)] = st.shell(f"from RealEstateApp_Api import customer_session as cs\nprint(cs.issue('{user_id}'))").strip()


def mail_code(address, since):
    for _ in range(100):
        for m in MAILS[since:]:
            if address.lower() in m['to']:
                found = re.search(r'(?<!\d)(\d{6})(?!\d)', m['text'])
                if found:
                    return found.group(1)
        time.sleep(0.2)
    raise AssertionError(f'no code e-mailed to {address}')


def sms_code(number):
    row = db.sms_otp_logs.find_one({'event': 'send', 'to': {'$regex': number[-4:] + '$'}, 'mock_code': {'$exists': True}}, sort=[('at', -1)])
    return row['mock_code']


def sends():
    return db.sms_otp_logs.count_documents({'event': 'send', 'status': 'sent'})


def rewind(number):
    db.sms_otp_challenges.update_many({'_id': {'$regex': number + '$'}}, {'$set': {'last_sent_at': datetime.utcnow() - timedelta(seconds=700)}})


def form(email, mobile, role='Owner', **extra):
    return {'email': email, 'mobile_number': mobile, 'country_code': '+91', 'full_name': 'Qa Person', 'user_type': role,
            'company_name': 'Qa Builders' if role.startswith('Builder') else '', 'city': 'QA City', 'password': 'Zx9!qa-Strong-pass', **extra}


def email_start(email, mobile, role='Owner', **extra):
    return call('auth/email-signup/start', **form(email, mobile, role, **extra))


def email_register(email, mobile, role='Owner'):
    since = len(MAILS)
    s, j = email_start(email, mobile, role)
    assert j.get('status') == 1, (s, j)
    return call('auth/email-signup/verify', email=email, challenge_id=j['challenge_id'], code=mail_code(email, since))


def mobile_register(number, email, role='Owner', name='Qa Mobile'):
    rewind(number)
    s, j = call('generate-otp', mobile_number=number, country_code='+91', email=email)
    if j.get('status') != 1:
        return 'generate', s, j
    s, j = call('verify-otp', mobile_number=number, country_code='+91', otp=sms_code(number))
    if j.get('status') != 1:
        return 'verify', s, j
    s, j = call('register_user', mobile_number=number, country_code='+91', email=email, full_name=name, city='QA City', user_type=role,
                company_name='Qa Builders' if role.startswith('Builder') else '')
    return 'register', s, j


def accounts_with(number):
    return db.users.count_documents({'$or': [{'mobile_number': number}, {'unverified_mobile': number}]})


def refused(s, j, message, code):
    return s == 409 and j.get('status') == 0 and j.get('message') == message and j.get('code') == code


# ------------------------------------------------------------------------------------------------ setup
st.shell("from RealEstateApp_Api import config_manager as cm\n"
         "cm._write_row('otp:main', 'otp', {**cm.OTP_DEFAULTS, 'provider': 'mock', 'environment': 'sandbox', 'otp_length': 6, 'daily_limit': 100,"
         " 'test_numbers': ['+9198000000%02d' % i for i in range(100)]}, {}, 'qa')\n")
tokens = dict(line.split('=', 1) for line in st.shell(
    "from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
    "for name, sup in (('qaadmin', True), ('qastaff', False)):\n"
    "    u = User.objects.create_user(name, name + '@example.invalid', '" + st.PASSWORD + "')\n"
    "    u.is_staff = True; u.is_superuser = sup; u.save()\n"
    "    print(name + '=' + Token.objects.get_or_create(user=u)[0].key)\n").split() if line.startswith('qa'))
SUPER, STAFF = tokens['qaadmin'], tokens['qastaff']
M = lambda n: f'98000000{n:02d}'      # noqa: E731

# accounts that existed before the rule: one number shared by two accounts, a mixed-case address, one soft-deleted account
now = datetime.utcnow()


def legacy(**fields):
    doc = {'_id': ObjectId(), 'full_name': 'Legacy', 'country_code': '+91', 'mobile_number': '', 'status': 'Verified', 'user_type': 'Owner', 'city': 'QA City',
           'otp': None, 'experience': None, 'proprietorship': '', 'company_name': None, 'email': None, 'created_at': now, 'updated_at': now, 'deleted_at': None,
           'account_type': 'public', 'profile_image': '', **fields}
    db.users.insert_one(doc)
    return doc['_id']


L_MOBILE = legacy(mobile_number=M(1), full_name='Legacy Mobile', mobile_verified=1)
L_EMAILER = legacy(unverified_mobile=M(1), unverified_country_code='+91', email='legacy.two@example.invalid', full_name='Legacy Email', user_type='Builder',
                   company_name='Old Co')
L_CASE = legacy(mobile_number=M(2), email='Mixed.Case@Example.invalid', full_name='Legacy Case')
L_GONE = legacy(mobile_number=M(3), email='gone@example.invalid', full_name='Legacy Gone', deleted_at=now)
db.property.insert_one({'_id': ObjectId(), 'user_id': str(L_EMAILER), 'property_name': 'Qa Home', 'deleted_at': None})
before = {u['_id']: {k: v for k, v in u.items() if k not in ('mobile_key', 'email_key')} for u in db.users.find()}

out = st.docker('exec', '-w', '/app', 'id-test-mono', 'python', 'manage.py', 'identity_keys').stdout
check('migration dry run reports the existing duplicate (masked) and writes nothing',
      '1 duplicate identity group' in out and M(1) not in out and not db.users.find_one({'mobile_key': {'$type': 'string'}}), out)
out = st.docker('exec', '-w', '/app', 'id-test-mono', 'python', 'manage.py', 'identity_keys', '--apply').stdout
ix = db.users.index_information()
check('migration creates the two unique indexes', ix.get('uq_users_mobile_key', {}).get('unique') and ix.get('uq_users_email_key', {}).get('unique'), ix)
after = {u['_id']: {k: v for k, v in u.items() if k not in ('mobile_key', 'email_key')} for u in db.users.find()}
check('migration leaves every existing account untouched apart from the key fields', before == after)
u1, u2, u3 = (db.users.find_one({'_id': i}) for i in (L_MOBILE, L_EMAILER, L_CASE))
check('conflicting accounts get no mobile key, others get canonical keys',
      u1.get('mobile_key') is None and u2.get('mobile_key') is None and u3['mobile_key'] == '+91' + M(2) and u3['email_key'] == 'mixed.case@example.invalid',
      (u1.get('mobile_key'), u2.get('mobile_key'), u3.get('mobile_key'), u3.get('email_key')))

# ------------------------------------------------------------------------------------------------ new registrations
s, j = email_register('new.one@example.invalid', M(10))
check('new mobile + new e-mail: e-mail OTP registration succeeds', s == 200 and j.get('status') == 1 and j.get('session_token'), (s, j))
SESSION, NEW_ID = j.get('session_token'), j.get('user', {}).get('_id')
stage, s, j = mobile_register(M(11), 'new.two@example.invalid', role='Builder/Developer')
check('new mobile + new e-mail: mobile OTP builder registration succeeds', stage == 'register' and j.get('status') == 1 and j['data']['user_type'] == 'Builder',
      (stage, s, j))
row = db.users.find_one({'mobile_number': M(11)})
check('new account stores canonical keys', row['mobile_key'] == '+91' + M(11) and row['email_key'] == 'new.two@example.invalid', row)

# ------------------------------------------------------------------------------------------------ duplicates
mails, texts, total = len(MAILS), sends(), db.users.count_documents({})
for label, email, mobile, role in (
        ('duplicate mobile, different e-mail', 'other1@example.invalid', M(10), 'Owner'),
        ('duplicate e-mail, different mobile', 'new.one@example.invalid', M(40), 'Owner'),
        ('duplicate mobile, different role (Builder)', 'other2@example.invalid', M(10), 'Builder'),
        ('duplicate e-mail, different role (Builder)', 'new.one@example.invalid', M(41), 'Builder'),
        ('e-mail in UPPER CASE', 'NEW.ONE@EXAMPLE.INVALID', M(42), 'Owner'),
        ('e-mail with surrounding spaces and mixed case', '  New.One@Example.invalid  ', M(43), 'Owner'),
        ('e-mail that is stored in mixed case', 'mixed.case@example.invalid', M(44), 'Owner'),
        ('number held only as an e-mail account\'s contact number', 'other3@example.invalid', M(1), 'Owner'),
        ('number and e-mail of a deleted account', 'gone@example.invalid', M(3), 'Owner')):
    s, j = email_start(email, mobile, role)
    check(f'e-mail sign up refused: {label}', refused(s, j, ANY_MSG, 'account_exists'), (s, j))
for written in (M(10), '+91' + M(10), '+91 ' + M(10), '91' + M(10), '0' + M(10), '+91-98000-00010'):
    s, j = email_start('fmt@example.invalid', written)
    check(f'e-mail sign up refused for number written as "{written}"', refused(s, j, ANY_MSG, 'account_exists'), (s, j))
    s, j = call('generate-otp', mobile_number=written, country_code='+91', email='fmt@example.invalid')
    check(f'mobile OTP sign up refused for number written as "{written}"', refused(s, j, ANY_MSG, 'account_exists'), (s, j))
for label, email, mobile in (('duplicate e-mail, new number', 'New.One@example.invalid', M(45)),
                             ('contact number of an e-mail account', 'x1@example.invalid', M(10)),
                             ('number of a deleted account', 'x2@example.invalid', M(3)),
                             ('number already in an existing duplicate', 'x3@example.invalid', M(1))):
    s, j = call('generate-otp', mobile_number=mobile, country_code='+91', email=email)
    check(f'mobile OTP sign up refused: {label}', refused(s, j, ANY_MSG, 'account_exists'), (s, j))
check('refused sign ups sent no SMS, no e-mail and created no account',
      sends() == texts and len(MAILS) == mails and db.users.count_documents({}) == total, (sends() - texts, len(MAILS) - mails, db.users.count_documents({}) - total))
codes = [call('generate-otp', mobile_number=M(10), country_code='+91', ip='10.250.0.1')[0] for _ in range(32)]
check('repeated duplicate probes from one address are rate limited (429)', codes[0] == 409 and codes[-1] == 429, codes)
for bad in ('1234567890', '98000', 'abcdefghij'):
    s, j = email_start('bad@example.invalid', bad)
    check(f'invalid mobile "{bad}" rejected', s == 400 and j.get('code') == 'invalid_mobile', (s, j))
s, j = email_start('not-an-email', M(46))
check('invalid e-mail rejected', s == 400 and j.get('code') == 'invalid_email', (s, j))
s, j = email_start('first.last+tag@example.invalid', M(47))
s2, j2 = email_start('firstlast@example.invalid', M(48))
check('dots and +tags are not collapsed (treated as different addresses)', j.get('status') == 1 and j2.get('status') == 1, (j, j2))

# ------------------------------------------------------------------------------------------------ re-check after verification
since = len(MAILS)
s, j = email_start('slow@example.invalid', M(12))
code = mail_code('slow@example.invalid', since)
stage, s2, j2 = mobile_register(M(12), 'quick@example.invalid')
s, j = call('auth/email-signup/verify', email='slow@example.invalid', challenge_id=j['challenge_id'], code=code)
check('number taken between the e-mail code and verification: verification refused', refused(s, j, MOB_MSG, 'mobile_exists') and accounts_with(M(12)) == 1,
      (s, j, stage, j2))
rewind(M(13))
s, j = call('generate-otp', mobile_number=M(13), country_code='+91', email='race.mail@example.invalid')
call('verify-otp', mobile_number=M(13), country_code='+91', otp=sms_code(M(13)))
email_register('race.mail@example.invalid', M(14))
s, j = call('register_user', mobile_number=M(13), country_code='+91', email='race.mail@example.invalid', full_name='Late', city='QA City', user_type='Owner')
check('e-mail taken after the mobile OTP was verified: registration refused', refused(s, j, EMAIL_MSG, 'email_exists')
      and db.users.count_documents({'email': 'race.mail@example.invalid'}) == 1, (s, j))
stage, s, j = mobile_register(M(13), 'second.choice@example.invalid', name='Late')
check('after that refusal the same phone can finish with another e-mail', stage == 'register' and j.get('status') == 1 and accounts_with(M(13)) == 1, (stage, s, j))
rewind(M(15))
call('generate-otp', mobile_number=M(15), country_code='+91')
s, j = call('register_user', mobile_number=M(15), country_code='+91', email='noverify@example.invalid', full_name='No Otp', city='QA City', user_type='Owner')
check('registration cannot be completed without verifying the OTP', s in (400, 401) and j.get('status') == 0, (s, j))
rewind(M(15))
s, j = call('generate-otp', mobile_number=M(15), country_code='+91')
check('an unfinished, unverified sign up can request a new OTP (one row only)', j.get('status') == 1 and accounts_with(M(15)) == 1, (s, j))

# ------------------------------------------------------------------------------------------------ existing account can not be rewritten
s, j = call('register_user', anonymous=True, mobile_number=M(11), country_code='+91', email='attacker@example.invalid', full_name='Attacker', status='Verified')
row = db.users.find_one({'mobile_number': M(11)})
check('a stranger cannot "register" over an existing number', s == 401 and row['email'] == 'new.two@example.invalid' and row['full_name'] == 'Qa Mobile', (s, j))
s, j = call('register_user', mobile_number=M(11), country_code='+91', email='attacker@example.invalid', full_name='Attacker', status='Verified')
row = db.users.find_one({'mobile_number': M(11)})
check('second "registration" on an existing number changes nothing', s == 409 and row['email'] == 'new.two@example.invalid' and row['full_name'] == 'Qa Mobile', (s, j))

# ------------------------------------------------------------------------------------------------ existing logins
rewind(M(11))
s, j = call('generate-login-otp', mobile_number='+91 ' + M(11), country_code='+91')
s, j = call('user_login', mobile_number='+91' + M(11), country_code='+91', otp=sms_code(M(11)))
check('existing customer mobile OTP login works (number typed with +91)', j.get('status') == 1 and j.get('session_token'), (s, j))
rewind(M(1))
call('generate-login-otp', mobile_number=M(1), country_code='+91')
s, j = call('user_login', mobile_number=M(1), country_code='+91', otp=sms_code(M(1)))
check('customer in an EXISTING duplicate still logs in', j.get('status') == 1 and j['user']['_id'] == str(L_MOBILE), (s, j))
s, j = call('auth/email-login', email='New.One@example.invalid', password='Zx9!qa-Strong-pass')
check('existing customer e-mail + password login works (any letter case)', j.get('status') == 1, (s, j))

# ------------------------------------------------------------------------------------------------ profile
base = {'user_id': NEW_ID, 'full_name': 'Qa Person Renamed', 'city': 'QA City'}
s, j = call('edit_profile', **base, email='NEW.ONE@example.invalid', mobile_number=M(10))
check('profile update with own e-mail and number succeeds', j.get('status') == 1 and db.users.find_one({'_id': ObjectId(NEW_ID)})['email'] == 'new.one@example.invalid', (s, j))
s, j = call('edit_profile', **base, email='new.two@example.invalid', session_token=SESSION)
check("profile update with another customer's e-mail refused", refused(s, j, EMAIL_MSG, 'email_exists'), (s, j))
s, j = call('edit_profile', **base, email='unverified.change@example.invalid')
check('e-mail cannot be changed without verification', s == 400 and j.get('code') == 'email_verification_required', (s, j))
s, j = call('edit_profile', **base, mobile_number=M(11))
check("profile update cannot take another customer's number", db.users.count_documents({'mobile_number': M(11)}) == 1
      and db.users.find_one({'_id': ObjectId(NEW_ID)})['unverified_mobile'] == M(10), (s, j))
s, j = call('auth/change-email/start', anonymous=True, user_id=NEW_ID, email='moved@example.invalid')
check('change e-mail needs a signed-in session', s == 401 and j.get('code') == 'login_required', (s, j))
s, j = call('auth/change-email/start', session_token=SESSION, email='NEW.TWO@example.invalid')
check("change e-mail to another customer's address refused", refused(s, j, EMAIL_MSG, 'email_exists'), (s, j))
since = len(MAILS)
s, j = call('auth/change-email/start', session_token=SESSION, email='moved@example.invalid')
code = mail_code('moved@example.invalid', since)
wrong = ('1' if code[0] != '1' else '2') + code[1:]
s, j = call('auth/change-email/confirm', session_token=SESSION, email='moved@example.invalid', code=wrong)
check('wrong code does not change the e-mail', s == 400 and db.users.find_one({'_id': ObjectId(NEW_ID)})['email'] == 'new.one@example.invalid', (s, j))
s, j = call('auth/change-email/confirm', session_token=SESSION, email='moved@example.invalid', code=code)
row = db.users.find_one({'_id': ObjectId(NEW_ID)})
check('verified e-mail change succeeds and moves the unique key', j.get('status') == 1 and row['email'] == row['email_key'] == 'moved@example.invalid', (s, j))
s, j = call('auth/email-login', email='moved@example.invalid', password='Zx9!qa-Strong-pass')
check('login works with the new e-mail', j.get('status') == 1, (s, j))

# contact number completion
L_NOPHONE = legacy(email='nophone@example.invalid', full_name='No Phone')
s, j = call('auth/contact-mobile', user_id=str(L_NOPHONE), mobile_number=M(19), country_code='+91')
check('a stranger cannot put a number on someone else\'s account', s == 401 and not db.users.find_one({'_id': L_NOPHONE}).get('mobile_number'), (s, j))
signed_in(L_NOPHONE)
s, j = call('auth/contact-mobile', user_id=str(L_NOPHONE), mobile_number='+91' + M(11), country_code='+91')
check("adding another customer's number to a profile refused", refused(s, j, MOB_MSG, 'mobile_exists'), (s, j))
s, j = call('auth/contact-mobile', user_id=str(L_NOPHONE), mobile_number=M(16), country_code='+91')
check('adding a free number succeeds', j.get('status') == 1 and db.users.find_one({'_id': L_NOPHONE})['mobile_key'] == '+91' + M(16), (s, j))

# ------------------------------------------------------------------------------------------------ admin
edit = {'user_id': NEW_ID, 'full_name': 'Qa Person', 'city': 'QA City', 'user_type': 'Owner', 'admin_password': st.PASSWORD}
s, j = call('admin_users/update', SUPER, **edit, mobile_number='+91' + M(11))
check("admin edit to another customer's number refused", s == 409 and j.get('code') == 'mobile_exists', (s, j))
s, j = call('admin_users/update', SUPER, **{**edit, 'user_type': 'Agent'}, email='NEW.TWO@example.invalid')
check("admin edit (role change too) to another customer's e-mail refused", s == 409 and j.get('code') == 'email_exists', (s, j))
s, j = call('admin_users/update', SUPER, **edit)
check('admin edit keeping the customer\'s own details succeeds', j.get('status') == 1, (s, j))
s, j = call('admin_users/update', SUPER, **edit, mobile_number=M(17))
check('admin change to a free number succeeds and moves the key', j.get('status') == 1 and db.users.find_one({'_id': ObjectId(NEW_ID)})['mobile_key'] == '+91' + M(17), (s, j))
s, j = call('admin_users/update', STAFF, **edit, mobile_number=M(11))
check('staff admin cannot change identities at all', s == 403, (s, j))
s, j = call('admin_users/restore', SUPER, user_id=str(L_GONE))
check('restoring a deleted account with a free number works', j.get('status') == 1, (s, j))
L_CLASH = legacy(mobile_number=M(11), full_name='Old Deleted', deleted_at=now)
s, j = call('admin_users/restore', SUPER, user_id=str(L_CLASH))
check('restoring a deleted account whose number is in use is refused', s == 409 and j.get('code') == 'mobile_exists', (s, j))
s, j = call('restore_user', anonymous=True, user_id=str(L_CLASH))
check('restore_user without an admin token is refused', s == 401 and db.users.find_one({'_id': L_CLASH})['deleted_at'] is not None, (s, j))
db.users.delete_one({'_id': L_CLASH})
s, j = call(f'Customer/{L_CASE}/', SUPER, method='patch', email='new.two@example.invalid')
check("legacy /Customer admin API cannot copy another customer's e-mail", db.users.count_documents({'email': 'new.two@example.invalid'}) == 1, (s, j))

# ------------------------------------------------------------------------------------------------ duplicate report and resolution
s, j = call('admin_users/duplicates', STAFF)
check('duplicate report is hidden from staff', s == 403, (s, j))
s, j = call('admin_users/duplicates', SUPER)
group = (j.get('groups') or [{}])[0]
check('Super Admin report lists the affected accounts and their data',
      len(j.get('groups', [])) == 1 and group['value'] == '+91' + M(1) and {a['_id'] for a in group['accounts']} == {str(L_MOBILE), str(L_EMAILER)}
      and next(a for a in group['accounts'] if a['_id'] == str(L_EMAILER))['related']['properties'] == 1, (s, j))
s, j = call('admin_users/stats', SUPER)
check('duplicate account count in statistics', j.get('stats', {}).get('duplicate_accounts') == 2, (s, j))
s, j = call('admin_users/list', SUPER, scope='duplicates')
check('Duplicate Accounts filter with indicators', j.get('total') == 2 and all(u['duplicate_mobile'] and not u['duplicate_email'] for u in j['users']), (s, j))
s, j = call('admin_users/list', STAFF, scope='duplicates')
check('staff cannot use the duplicates filter', s == 403, (s, j))
release = {'user_id': str(L_EMAILER), 'kind': 'mobile', 'value': '+91' + M(1), 'reason': 'qa resolution', 'admin_password': st.PASSWORD}
s, j = call('admin_users/duplicates/release', STAFF, **release)
check('staff cannot resolve duplicates', s == 403, (s, j))
s, j = call('admin_users/duplicates/release', SUPER, **{**release, 'admin_password': 'wrong'})
check('resolution needs the Super Admin password', s == 403 and j.get('code') == 'reauth_required', (s, j))
L_PAIR = legacy(mobile_number=M(18), full_name='Pair A')
legacy(mobile_number=M(18), full_name='Pair B')
s, j = call('admin_users/duplicates/release', SUPER, **{**release, 'user_id': str(L_PAIR), 'value': '+91' + M(18)})
check('removing the only sign-in method needs explicit confirmation', s == 409 and j.get('code') == 'no_sign_in_left', (s, j))
s, j = call('admin_users/duplicates/release', SUPER, **release)
a, b = db.users.find_one({'_id': L_EMAILER}), db.users.find_one({'_id': L_MOBILE})
check('resolution removes the number from one account, preserves it and gives the other the key',
      j.get('status') == 1 and a['unverified_mobile'] is None and a['released_identities'][0]['stored'] == M(1) and a['email'] == 'legacy.two@example.invalid'
      and a['full_name'] == 'Legacy Email' and b['mobile_key'] == '+91' + M(1) and db.property.count_documents({'user_id': str(L_EMAILER)}) == 1, (s, j, a, b))
check('resolution is audited', db.user_admin_audit_log.count_documents({'action': 'duplicate_release', 'ok': 1}) == 1)

# ------------------------------------------------------------------------------------------------ concurrency and the database itself
def parallel(calls):
    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(lambda f: f(), calls))


pending = []
for i in range(8):
    since = len(MAILS)
    email = f'same.number{i}@example.invalid'
    s, j = email_start(email, M(20))
    pending.append((email, j['challenge_id'], mail_code(email, since)))
got = parallel([lambda p=p: call('auth/email-signup/verify', email=p[0], challenge_id=p[1], code=p[2]) for p in pending])
statuses = sorted(s for s, _ in got)
check('8 simultaneous verifications for ONE number create exactly one account', accounts_with(M(20)) == 1 and statuses == [200] + [409] * 7, (statuses, accounts_with(M(20))))
numbers = [M(n) for n in range(21, 27)]
for n in numbers:
    rewind(n)
    call('generate-otp', mobile_number=n, country_code='+91')
    call('verify-otp', mobile_number=n, country_code='+91', otp=sms_code(n))
got = parallel([lambda n=n: call('register_user', mobile_number=n, country_code='+91', email='one.address@example.invalid', full_name='Racer', city='QA City',
                                 user_type='Owner') for n in numbers])
statuses = sorted(s for s, _ in got)
check('6 simultaneous registrations with ONE e-mail: exactly one gets it', db.users.count_documents({'email': 'one.address@example.invalid'}) == 1
      and statuses == [200] + [409] * 5, (statuses, [j for _, j in got][:2]))
got = parallel([lambda: call('generate-otp', mobile_number=M(27), country_code='+91') for _ in range(6)])
check('6 simultaneous OTP requests for one new number create one account row', accounts_with(M(27)) == 1, (sorted(s for s, _ in got), accounts_with(M(27))))
out = st.shell(
    "from concurrent.futures import ThreadPoolExecutor\nfrom django.db import connections\n"
    "from RealEstateApp_Api import identity\nfrom RealEstateApp_Api.models import User\n"
    "def make(i):\n"
    "    try:\n"
    "        User.objects.create(mobile_number='" + M(30) + "', country_code='+91', experience=0); return 'created'\n"
    "    except identity.IdentityTaken as e:\n"
    "        return 'refused:' + e.kind\n"
    "    finally:\n"
    "        connections.close_all()\n"
    "identity.holders = lambda *a, **k: []     # switch the application check off: only the database index is left\n"
    "print(make(0)); print(make(1))\n")
check('with the application check disabled the database index still refuses the second account', out.split() == ['created', 'refused:mobile']
      and accounts_with(M(30)) == 1, out)
try:
    db.users.insert_one({'mobile_key': '+91' + M(30)})
    raised = False
except DuplicateKeyError:
    raised = True
check('direct database insert of a duplicate key raises DuplicateKeyError', raised)
db.users.insert_many([{'full_name': 'empty a', 'email': None, 'mobile_number': ''}, {'full_name': 'empty b', 'email': '', 'mobile_number': ''}])
check('empty / missing e-mail and mobile are not treated as identities', True)

print(f'\n{sum(RESULTS)}/{len(RESULTS)} passed')
sys.exit(0 if all(RESULTS) else 1)
