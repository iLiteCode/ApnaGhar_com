"""Isolated stack for the payment and receipt tests: the real monolith and billing images against a TEMPORARY database, a MOCK Razorpay,
a LOCAL mail catcher (nothing leaves this computer) and the built admin / customer sites pointed back at that stack.

    python tests/receipts/receipt_stack.py up       # create database ApnaGhar_rcpttest, start the two containers
    python tests/receipts/receipt_stack.py serve    # mock Razorpay :18139, mail catcher :18125, admin site :18140, customer site :18141
    python tests/receipts/receipt_stack.py down     # remove containers, temporary database, media and caught mail

The real database is only read (schema metadata and the subscription plans)."""
import base64
import json
import mimetypes
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from bson import ObjectId
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]
SOURCE, DB = 'ApnaGhar', 'ApnaGhar_rcpttest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'rcpt-test-mono': ('apnaghar-backend:latest', 18131), 'rcpt-test-billing': ('apnaghar/billing:dev', 18132)}
MONO, BILLING = 'http://localhost:18131', 'http://localhost:18132'
ADMIN_SITE, CUSTOMER_SITE = 'http://localhost:18140', 'http://localhost:18141'
MOCK, SMTP_PORT = 'http://localhost:18139', 18125
WORK = Path(tempfile.gettempdir()) / 'apnaghar_rcpttest'
MEDIA, MAIL = WORK / 'media', WORK / 'mail'
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'
KEY_ID, KEY_SECRET, WEBHOOK_SECRET = 'rzp_test_mockOnlyKey', 'mockOnlySecretNotReal', 'mockOnlyWebhookSecret'
BUYER, OTHER = ObjectId('6e0000000000000000000011'), ObjectId('6e0000000000000000000012')
BUYER_EMAIL, OTHER_EMAIL = 'demo.buyer@example.invalid', 'other.buyer@example.invalid'
PASSWORD = 'Qa!receipts-only-1'
BILLING_ROUTES = ('cust_api/admin_plans/', 'cust_api/create_razorpay_order', 'cust_api/verify_payment', 'cust_api/razorpay_webhook', 'cust_api/my_payments',
                  'cust_api/payment_status', 'cust_api/payment_closed', 'cust_api/receipt/', 'cust_api/purchase_plan', 'cust_api/Plan_purchased_History',
                  'cust_api/get_subscription_plans', 'cust_api/coupon_quote')


def seed():
    mongo.drop_database(DB)
    src, db = mongo[SOURCE], mongo[DB]
    for coll in ('__schema__', 'django_content_type', 'auth_permission', 'django_migrations', 'subscription_plans'):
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
    template = src.users.find_one({'deleted_at': None})
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for uid, name, email, mobile in ((BUYER, 'QA Demo Buyer', BUYER_EMAIL, 9000000011), (OTHER, 'QA Other Buyer', OTHER_EMAIL, 9000000012)):
        user = {**{k: v for k, v in template.items() if k not in ('mobile_key', 'email_key')}, '_id': uid, 'full_name': name, 'email': email, 'mobile_number': str(mobile), 'unverified_mobile': None, 'user_type': 'Owner',
                'city': 'QA City', 'token': '', 'deleted_at': None, 'is_blocked': 0, 'status': 'Verified', 'profile_image': '', 'created_at': now}
        if isinstance(template.get('mobile_number'), int):
            user['mobile_number'] = mobile
        db.users.insert_one(user)


def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, p.stderr[-2000:]
    return p


def environment():
    return {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false', 'MEDIA_ROOT': '/app/media',
            'DJANGO_SECRET_KEY': 'receipt-test-only', 'ALLOWED_HOSTS': '*', 'CORS_ALLOWED_ORIGINS': f'{ADMIN_SITE},{CUSTOMER_SITE}', 'DEBUG': 'false',
            'GUNICORN_WORKERS': '1', 'GUNICORN_THREADS': '8', 'RAZORPAY_KEY_ID': KEY_ID, 'RAZORPAY_KEY_SECRET': KEY_SECRET, 'RAZORPAY_WEBHOOK_SECRET': WEBHOOK_SECRET,
            'APP_ENV': 'development', 'OTP_TEST_BYPASS': 'true', 'RAZORPAY_MODE': 'test', 'RAZORPAY_API_BASE': 'http://host.docker.internal:18139/v1', 'PUBLIC_SITE_URL': CUSTOMER_SITE, 'RECEIPT_RETRY_BASE_SECONDS': '4',
            'AUTH_EMAIL_HOST': 'host.docker.internal', 'AUTH_EMAIL_PORT': str(SMTP_PORT), 'AUTH_EMAIL_USE_TLS': 'false', 'AUTH_EMAIL_USE_SSL': 'false',
            'AUTH_EMAIL_USER': '', 'AUTH_EMAIL_PASSWORD': '', 'AUTH_EMAIL_FROM': 'ApnaGhar Test <no-reply@example.invalid>'}


def start(name):
    image, port = CONTAINERS[name]
    docker('rm', '-f', name, check=False)
    docker('run', '-d', '--name', name, '--memory', '300m', '--add-host', 'host.docker.internal:host-gateway', '-p', f'127.0.0.1:{port}:8000',
           '-v', f'{ROOT / "ApnaGhar-Customer-Backend" / KEY}:/app/{KEY}:ro', '-v', f'{MEDIA}:/app/media',
           *[x for k, v in environment().items() for x in ('-e', f'{k}={v}')], image)


def wait(port):
    for _ in range(150):
        try:
            requests.get(f'http://localhost:{port}/', timeout=3)
            return
        except requests.RequestException:
            time.sleep(2)
    raise SystemExit(f'service on {port} did not start')


def shell(code, container='rcpt-test-billing'):
    setup = "import django,os\n" if False else ''
    module = 'billing_service.settings' if container.endswith('billing') else 'docker_settings'
    return docker('exec', '-w', '/app', container, 'python', '-c',
                  f"import os,django\nos.environ['DJANGO_SETTINGS_MODULE']='{module}'\ndjango.setup()\n{setup}{code}").stdout


def accounts():
    """Tokens of two throw-away administrator accounts in the temporary database."""
    code = ("from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
            "for name, sup in (('qaadmin', True), ('qastaff', False)):\n"
            "    u = User.objects.filter(username=name).first()\n"
            "    if u is None:\n"
            f"        u = User.objects.create_user(name, name + '@example.invalid', '{PASSWORD}')\n"
            "        u.is_staff = True; u.is_superuser = sup; u.save()\n"
            "    print(name + '=' + Token.objects.get_or_create(user=u)[0].key)\n")
    out = shell(code, 'rcpt-test-mono')
    found = dict(line.split('=', 1) for line in out.split() if line.startswith('qa'))
    return {'super': found['qaadmin'], 'staff': found['qastaff']}


def up():
    seed()
    shutil.rmtree(MAIL, ignore_errors=True)
    for folder in (MEDIA, MAIL):
        folder.mkdir(parents=True, exist_ok=True)
    for name, (_, port) in CONTAINERS.items():
        start(name)
    for _, port in CONTAINERS.values():
        wait(port)
    print('test stack ready')


# ------------------------------------------------------------------------------------------------ mock Razorpay
ORDERS, PAYMENTS = {}, {}


class Razorpay(BaseHTTPRequestHandler):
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
        return self.headers.get('Authorization') == 'Basic ' + base64.b64encode(f'{KEY_ID}:{KEY_SECRET}'.encode()).decode()

    def do_GET(self):
        path = self.path.split('?')[0]
        if path.startswith('/__control/orders'):
            return self.reply(200, ORDERS)
        if not self.authorised():
            return self.reply(401, {'error': {'code': 'BAD_REQUEST_ERROR', 'description': 'Authentication failed'}})
        if path.startswith('/v1/payments/'):
            found = PAYMENTS.get(path.rsplit('/', 1)[-1])
            return self.reply(200, found) if found else self.reply(400, {'error': {'code': 'BAD_REQUEST_ERROR', 'description': 'The id provided does not exist'}})
        return self.reply(200, {'entity': 'collection', 'count': 0, 'items': []})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
        if self.path == '/__control/payment':
            PAYMENTS[body['id']] = body
            return self.reply(200, body)
        if not self.authorised():
            return self.reply(401, {'error': {'code': 'BAD_REQUEST_ERROR', 'description': 'Authentication failed'}})
        order = {'id': 'order_MOCK' + uuid.uuid4().hex[:14], 'entity': 'order', 'amount': body['amount'], 'currency': body['currency'], 'status': 'created'}
        ORDERS[order['id']] = order
        return self.reply(200, order)


# ------------------------------------------------------------------------------------------------ mail catcher
class Smtp(socketserver.StreamRequestHandler):
    """Accepts mail and writes each message to a file. While the file `fail` exists every message is refused (SMTP outage)."""

    def say(self, line):
        self.wfile.write((line + '\r\n').encode())

    def handle(self):
        self.say('220 catcher ready')
        recipients = []
        while True:
            line = self.rfile.readline()
            if not line:
                return
            verb = line.decode('latin1').strip()
            upper = verb.upper()
            if upper.startswith(('EHLO', 'HELO')):
                self.say('250 catcher')
            elif upper.startswith('MAIL'):
                if (MAIL / 'fail').exists():
                    self.say('451 4.3.0 temporarily unavailable')
                else:
                    recipients = []
                    self.say('250 ok')
            elif upper.startswith('RCPT'):
                recipients.append(verb.split(':', 1)[1].strip(' <>'))
                self.say('250 ok')
            elif upper == 'DATA':
                self.say('354 go on')
                chunks = []
                while True:
                    part = self.rfile.readline()
                    if part in (b'.\r\n', b''):
                        break
                    chunks.append(part[1:] if part.startswith(b'..') else part)
                (MAIL / f'{time.time_ns()}__{recipients[0] if recipients else "none"}.eml').write_bytes(b''.join(chunks))
                self.say('250 queued')
            elif upper.startswith('QUIT'):
                self.say('221 bye')
                return
            else:
                self.say('250 ok')


class Threaded(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


# ------------------------------------------------------------------------------------------------ websites
def site(build, base, port):
    class Site(BaseHTTPRequestHandler):
        """Static build plus a small reverse proxy, so the real bundle talks to the temporary stack."""

        def log_message(self, *args):
            pass

        def _proxy(self):
            path = self.path.split('?')[0].lstrip('/')
            target = (BILLING if path.startswith(BILLING_ROUTES) else MONO) + self.path
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            headers = {k: v for k, v in self.headers.items() if k.lower() in ('content-type', 'authorization', 'accept', 'x-razorpay-signature')}
            r = requests.request(self.command, target, data=body, headers=headers, timeout=120)
            self.send_response(r.status_code)
            for name in ('Content-Type', 'Content-Disposition'):
                if r.headers.get(name):
                    self.send_header(name, r.headers[name])
            self.send_header('Content-Length', str(len(r.content)))
            self.end_headers()
            self.wfile.write(r.content)

        def do_GET(self):
            path = self.path.split('?')[0]
            if path.startswith(('/cust_api', '/api/')):
                return self._proxy()
            if path.startswith('/media/'):
                file = MEDIA / requests.utils.unquote(path[7:])
            else:
                file = build / (path.removeprefix(base).lstrip('/') or 'index.html')
                if not file.is_file():
                    file = build / 'index.html'
            if not file.is_file():
                self.send_response(404)
                self.end_headers()
                return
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
    MAIL.mkdir(parents=True, exist_ok=True)
    servers = [ThreadingHTTPServer(('127.0.0.1', 18139), Razorpay), Threaded(('127.0.0.1', SMTP_PORT), Smtp),
               site(ROOT / 'admin' / 'build', '/admin', 18140), site(ROOT / 'ApnaGhar-Customer' / 'build', '', 18141)]
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    print('mock services ready', flush=True)
    servers[0].serve_forever()


def down():
    for name in CONTAINERS:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    shutil.rmtree(WORK, ignore_errors=True)
    print('test stack removed;', 'DATABASE STILL PRESENT' if DB in mongo.list_database_names() else 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down, 'serve': serve}[sys.argv[1]]()
