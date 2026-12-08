"""Isolated stack for the Mobile OTP tests: the real monolith, auth-user and admin-ops images against a TEMPORARY database and a
FAKE Twilio / 2Factor server on this computer (no SMS can be sent), plus the built admin / customer sites pointed back at that stack.

    python tests/otp/otp_stack.py up       # database ApnaGhar_otptest + containers
    python tests/otp/otp_stack.py serve    # fake Twilio + 2Factor :18239, admin site :18240, customer site :18241
    python tests/otp/otp_stack.py down     # remove containers and the temporary database

The real database is only read (schema metadata, indexes and the general settings row)."""
import base64
import json
import mimetypes
import random
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote

import requests
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]
SOURCE, DB = 'ApnaGhar', 'ApnaGhar_otptest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'otp-test-mono': ('apnaghar-backend:latest', 18231), 'otp-test-auth': ('apnaghar/auth-user:dev', 18232),
              'otp-test-ops': ('apnaghar/admin-ops:dev', 18233)}
PROD = ('otp-test-prod', 'apnaghar-backend:latest', 18234)
MONO, AUTH, OPS = 'http://127.0.0.1:18231', 'http://127.0.0.1:18232', 'http://127.0.0.1:18233'
MOCK, ADMIN_SITE, CUSTOMER_SITE = 'http://127.0.0.1:18239', 'http://localhost:18240', 'http://localhost:18241'
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'
ACCOUNT_SID, AUTH_TOKEN, SERVICE_SID = 'AC' + 'a1' * 16, 'fake-twilio-token-for-tests-only', 'VA' + 'b2' * 16
ENCRYPTION_KEY = base64.urlsafe_b64encode(b'otp-test-key-not-a-real-secret!!').decode()
PASSWORD = 'Qa!otp-only-1'
TWOFACTOR_KEY, TEMPLATE = 'fake2f-0000-1111-2222-333344445555', 'ApnaGharOTP'
AUTH_ROUTES = ('cust_api/register_user', 'cust_api/generate-otp', 'cust_api/generate-login-otp', 'cust_api/verify-otp', 'cust_api/user_login',
               'cust_api/auth/', 'cust_api/get_profile')


def seed():
    mongo.drop_database(DB)
    src, db = mongo[SOURCE], mongo[DB]
    for coll in ('__schema__', 'django_content_type', 'auth_permission', 'django_migrations', 'settings'):
        docs = list(src[coll].find())
        if docs:
            db[coll].insert_many(docs)
    for coll in src.list_collection_names():
        for name, ix in src[coll].index_information().items():
            if name != '_id_' and not coll.startswith('system.'):
                try:
                    db[coll].create_index(ix['key'], name=name, unique=ix.get('unique', False), sparse=ix.get('sparse', False),
                                    **{k: ix[k] for k in ('partialFilterExpression',) if k in ix})
                except Exception:     # noqa: BLE001
                    pass


def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, p.stderr[-2000:]
    return p


def environment(app_env):
    return {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false', 'MEDIA_ROOT': '/app/media',
            'DJANGO_SECRET_KEY': 'otp-test-only', 'ALLOWED_HOSTS': '*', 'CORS_ALLOWED_ORIGINS': f'{ADMIN_SITE},{CUSTOMER_SITE}', 'DEBUG': 'false',
            'GUNICORN_WORKERS': '1', 'GUNICORN_THREADS': '8', 'APP_ENV': app_env, 'CONFIG_ENCRYPTION_KEY': ENCRYPTION_KEY,
            'CONFIG_CACHE_TTL_SECONDS': '0.01', 'OTP_IP_HOURLY_LIMIT': '200', 'MSG91_AUTH_KEY': '',
            'TWILIO_VERIFY_API_BASE': 'http://host.docker.internal:18239/v2', 'TWILIO_API_BASE': 'http://host.docker.internal:18239/2010-04-01',
            'ENABLE_2FACTOR_TEST_SMS': 'true', 'TWOFACTOR_API_BASE': 'http://host.docker.internal:18239/API/V1', 'TWOFACTOR_API_KEY': ''}


def start(name, image, port, app_env='development', extra=None):
    docker('rm', '-f', name, check=False)
    docker('run', '-d', '--name', name, '--memory', '300m', '--add-host', 'host.docker.internal:host-gateway', '-p', f'127.0.0.1:{port}:8000',
           '-v', f'{ROOT / "ApnaGhar-Customer-Backend" / KEY}:/app/{KEY}:ro',
           *[x for k, v in {**environment(app_env), **(extra or {})}.items() for x in ('-e', f'{k}={v}')], image)


def wait(port):
    for _ in range(150):
        try:
            requests.get(f'http://127.0.0.1:{port}/', timeout=3)
            return
        except requests.RequestException:
            time.sleep(2)
    raise SystemExit(f'service on {port} did not start')


def shell(code, container='otp-test-mono'):
    return docker('exec', '-w', '/app', container, 'python', '-c',
                  f"import os,django\nos.environ['DJANGO_SETTINGS_MODULE']='docker_settings'\ndjango.setup()\n{code}").stdout


def accounts():
    """Tokens of a throw-away Super Admin and a staff-only admin in the temporary database."""
    code = ("from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
            "for name, sup in (('qaadmin', True), ('qastaff', False)):\n"
            "    u = User.objects.filter(username=name).first()\n"
            "    if u is None:\n"
            f"        u = User.objects.create_user(name, name + '@example.invalid', '{PASSWORD}')\n"
            "        u.is_staff = True; u.is_superuser = sup; u.save()\n"
            "    print(name + '=' + Token.objects.get_or_create(user=u)[0].key)\n")
    found = dict(line.split('=', 1) for line in shell(code).split() if line.startswith('qa'))
    return {'super': found['qaadmin'], 'staff': found['qastaff']}


def up():
    seed()
    for name, (image, port) in CONTAINERS.items():
        start(name, image, port)
    for _, port in CONTAINERS.values():
        wait(port)
    print('test stack ready')


# ------------------------------------------------------------------------------------------------ fake Twilio Verify
PENDING, SENT = {}, []
SESSIONS, TEXTS = {}, []
UNVERIFIED = '+919812300009'          # behaves like a number that is not a Verified Caller ID on a trial account


class Twilio(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def authorised(self):
        return self.headers.get('Authorization') == 'Basic ' + base64.b64encode(f'{ACCOUNT_SID}:{AUTH_TOKEN}'.encode()).decode()

    def do_GET(self):
        path = self.path.split('?')[0]
        if path == '/__control/state':
            return self.reply(200, {'pending': PENDING, 'sent': SENT, 'sessions': SESSIONS, 'texts': TEXTS})
        if path == '/__control/reset':
            for box in (PENDING, SENT, SESSIONS, TEXTS):
                box.clear()
            return self.reply(200, {})
        if path.startswith('/__control/expire/'):
            SESSIONS.get(path.rsplit('/', 1)[1], {})['expired'] = True
            return self.reply(200, {})
        if path.startswith('/API/V1/'):
            return self.two_factor([unquote(x) for x in path[len('/API/V1/'):].split('/')])
        if not self.authorised():
            return self.reply(401, {'code': 20003, 'message': 'Authenticate'})
        if path == f'/v2/Services/{SERVICE_SID}':
            return self.reply(200, {'sid': SERVICE_SID, 'friendly_name': 'ApnaGhar Test', 'code_length': 6})
        if path == f'/2010-04-01/Accounts/{ACCOUNT_SID}.json':
            return self.reply(200, {'type': 'Trial', 'status': 'active'})
        return self.reply(404, {'code': 20404})

    def two_factor(self, parts):
        """The three calls the adapter makes, answering like 2Factor's published examples."""
        def error(details):
            return self.reply(400, {'Status': 'Error', 'Details': details})

        if parts[0] != TWOFACTOR_KEY:
            return error('Invalid API Key')
        tail = parts[1:]
        if tail == ['BAL', 'SMS']:
            return self.reply(200, {'Status': 'Success', 'Details': '42'})
        if len(tail) == 4 and tail[0] == 'SMS' and tail[1] == 'VERIFY':
            row = SESSIONS.get(tail[2])
            if row is None or row.get('used'):
                return error('Invalid API / SessionId Combination - No Entry Exists')
            if row.get('expired'):
                return error('OTP Expired')
            if tail[3] != row['code']:
                return error('OTP Mismatch')
            row['used'] = True
            return self.reply(200, {'Status': 'Success', 'Details': 'OTP Matched'})
        if len(tail) == 4 and tail[0] == 'SMS' and tail[2] in ('AUTOGEN', 'AUTOGEN3'):
            if tail[1] == UNVERIFIED:
                return error('Insufficient SMS Balance')
            if tail[3] != TEMPLATE:
                return error('Invalid Template Name')
            digits = 4 if tail[2] == 'AUTOGEN3' else 6
            sid = str(uuid.uuid4())
            SESSIONS[sid] = {'phone': tail[1], 'code': f'{random.SystemRandom().randrange(10 ** digits):0{digits}d}'}
            TEXTS.append({'phone': tail[1], 'mode': tail[2], 'template': tail[3], 'session': sid})
            return self.reply(200, {'Status': 'Success', 'Details': sid})
        return error('Unknown request')

    def do_POST(self):
        body = {k: v[0] for k, v in parse_qs(self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode()).items()}
        if not self.authorised():
            return self.reply(401, {'code': 20003})
        to = body.get('To', '')
        if self.path == f'/v2/Services/{SERVICE_SID}/Verifications':
            if to == UNVERIFIED:
                return self.reply(403, {'code': 21608, 'message': 'The number is unverified'})
            PENDING.setdefault(to, {'code': f'{random.SystemRandom().randrange(10 ** 6):06d}', 'checks': 0, 'sid': 'VE' + uuid.uuid4().hex})
            SENT.append(to)
            return self.reply(201, {'sid': PENDING[to]['sid'], 'status': 'pending'})
        if self.path == f'/v2/Services/{SERVICE_SID}/VerificationCheck':
            row = PENDING.get(to)
            if row is None:
                return self.reply(404, {'code': 20404})
            row['checks'] += 1
            if body.get('Code') == row['code']:
                del PENDING[to]
                return self.reply(200, {'sid': row['sid'], 'status': 'approved'})
            if row['checks'] > 5:
                return self.reply(429, {'code': 60202})
            return self.reply(200, {'sid': row['sid'], 'status': 'pending'})
        return self.reply(404, {'code': 20404})


# ------------------------------------------------------------------------------------------------ websites
def site(build, base, port):
    class Site(BaseHTTPRequestHandler):
        """Static build plus a small reverse proxy, so the real bundle talks to the temporary stack."""

        def log_message(self, *args):
            pass

        def _proxy(self):
            path = self.path.split('?')[0].lstrip('/')
            target = OPS if path.startswith('cust_api/admin_config/otp') else AUTH if path.startswith(AUTH_ROUTES) else MONO
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            headers = {k: v for k, v in self.headers.items() if k.lower() in ('content-type', 'authorization', 'accept')}
            r = requests.request(self.command, target + self.path, data=body, headers=headers, timeout=120)
            self.send_response(r.status_code)
            if r.headers.get('Content-Type'):
                self.send_header('Content-Type', r.headers['Content-Type'])
            self.send_header('Content-Length', str(len(r.content)))
            self.end_headers()
            self.wfile.write(r.content)

        def do_GET(self):
            path = self.path.split('?')[0]
            if path.startswith(('/cust_api', '/api/')):
                return self._proxy()
            file = build / (unquote(path).removeprefix(base).lstrip('/') or 'index.html')
            if not file.is_file():
                file = build / 'index.html'
            data = file.read_bytes()
            if file.suffix == '.js':
                data = data.replace(b'http://localhost:8000', f'http://localhost:{port}'.encode())
            self.send_response(200)
            self.send_header('Content-Type', mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_POST = do_DELETE = do_PUT = do_PATCH = _proxy

    return ThreadingHTTPServer(('localhost', port), Site)


def serve():
    mock = ThreadingHTTPServer(('127.0.0.1', 18239), Twilio)
    for s in (site(ROOT / 'admin' / 'build', '/admin', 18240), site(ROOT / 'ApnaGhar-Customer' / 'build', '', 18241)):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print('fake services ready', flush=True)
    mock.serve_forever()


def down():
    for name in [*CONTAINERS, PROD[0]]:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    print('test stack removed;', 'DATABASE STILL PRESENT' if DB in mongo.list_database_names() else 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down, 'serve': serve}[sys.argv[1]]()
