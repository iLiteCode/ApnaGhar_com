"""Isolated stack for the Enquiries & Leads tests: the real monolith + leads images against a TEMPORARY database, and the built admin
panel served on http://localhost:18120/admin with its API pointed back at that same address. Nothing is e-mailed or messaged.

    python tests/enquiries/enquiry_stack.py up      # create database ApnaGhar_enqtest, start containers
    python tests/enquiries/enquiry_stack.py serve   # serve the built admin panel (admin/build)
    python tests/enquiries/enquiry_stack.py down    # remove containers, temporary database and media

The real database is only read: schema metadata, the existing enquiries (copied, to prove old records display and stay unchanged) and the
listings/users they refer to. The copy is dropped by `down`.
"""
import mimetypes
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from bson import ObjectId
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]
SOURCE, DB = 'ApnaGhar', 'ApnaGhar_enqtest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'enq-test-mono': ('apnaghar-backend:latest', 18111), 'enq-test-leads': ('apnaghar/leads:dev', 18112)}
SITE = 'http://localhost:18120'
MONO, LEADS = 'http://localhost:18111', 'http://localhost:18112'
MEDIA = Path(tempfile.gettempdir()) / 'apnaghar_enqtest_media'
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'
LEAD_ROUTES = ('add_property_enquiry', 'get_property_enquiry', 'add_project_enquiry', 'get_project_enquiry')
CUSTOMER, PROPERTY, PROJECT = (ObjectId(f'6e00000000000000000000{n:02d}') for n in (1, 2, 3))
PASSWORD = 'Qa!enquiry-only-1'


def seed():
    mongo.drop_database(DB)
    src, db = mongo[SOURCE], mongo[DB]
    for coll in ('__schema__', 'django_content_type', 'auth_permission', 'django_migrations'):
        docs = list(src[coll].find())
        if docs:
            db[coll].insert_many(docs)
    for coll in src.list_collection_names():
        for name, ix in src[coll].index_information().items():
            if name != '_id_' and not coll.startswith('system.'):
                try:
                    db[coll].create_index(ix['key'], name=name, unique=ix.get('unique', False), sparse=ix.get('sparse', False))
                except Exception:     # noqa: BLE001
                    pass
    existing = list(src.property_enquiry.find())
    if existing:
        db.property_enquiry.insert_many(existing)
    for coll, key in (('property', 'property_id'), ('users', 'user_id'), ('users', 'customer_id')):
        for e in existing:
            if ObjectId.is_valid(str(e.get(key) or '')):
                doc = src[coll].find_one({'_id': ObjectId(str(e[key]))})
                if doc:
                    db[coll].replace_one({'_id': doc['_id']}, doc, upsert=True)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    user = {**src.users.find_one({'deleted_at': None}), '_id': CUSTOMER, 'full_name': 'QA Demo Customer', 'email': 'qa.customer@example.invalid',
            'mobile_number': '9000000099', 'unverified_mobile': None, 'user_type': 'Owner', 'city': 'QA City', 'token': 'qa', 'deleted_at': None,
            'is_blocked': 0, 'profile_image': '', 'created_at': now}
    db.users.insert_one(user)
    home = src.property.find_one({'deleted_at': None})
    db.property.insert_one({**home, '_id': PROPERTY, 'property_name': 'QA Demo Residency', 'user_id': str(CUSTOMER), 'city_name': 'QA City',
                            'property_category_type': 'Buy', 'building_type': 'Residential', 'property_type': 'Apartment', 'property_price': 5500000,
                            'deleted_at': None, 'created_at': now})
    project = src.project.find_one({'deleted_at': None}) if 'project' in src.list_collection_names() else None
    if project:
        db.project.insert_one({**project, '_id': PROJECT, 'project_name': 'QA Demo Towers', 'user_id': str(CUSTOMER), 'city_name': 'QA City', 'deleted_at': None})


def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, p.stderr[-2000:]
    return p


def start(name):
    image, port = CONTAINERS[name]
    docker('rm', '-f', name, check=False)
    env = {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false', 'MEDIA_ROOT': '/app/media',
           'DJANGO_SECRET_KEY': 'enquiry-test-only', 'ALLOWED_HOSTS': '*', 'CORS_ALLOWED_ORIGINS': SITE, 'DEBUG': 'false', 'GUNICORN_WORKERS': '1', 'GUNICORN_THREADS': '4'}
    docker('run', '-d', '--name', name, '--memory', '350m', '--add-host', 'host.docker.internal:host-gateway', '-p', f'127.0.0.1:{port}:8000',
           '-v', f'{ROOT / "ApnaGhar-Customer-Backend" / KEY}:/app/{KEY}:ro', '-v', f'{MEDIA}:/app/media',
           *[x for k, v in env.items() for x in ('-e', f'{k}={v}')], image)


def wait(port):
    for _ in range(150):
        try:
            requests.get(f'http://localhost:{port}/', timeout=3)
            return
        except requests.RequestException:
            time.sleep(2)
    raise SystemExit(f'service on {port} did not start')


def accounts():
    """{'super': (token), 'staff': (token)} for two throw-away administrator accounts in the temporary database."""
    code = ("from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
            "for name, sup in (('qaadmin', True), ('qastaff', False)):\n"
            "    u = User.objects.filter(username=name).first()\n"
            "    if u is None:\n"
            f"        u = User.objects.create_user(name, name + '@example.invalid', '{PASSWORD}')\n"
            "        u.is_staff = True; u.is_superuser = sup; u.save()\n"
            "    print(name + '=' + Token.objects.get_or_create(user=u)[0].key + ';' + str(u.pk))\n")
    out = docker('exec', '-w', '/app', 'enq-test-mono', 'python', 'manage.py', 'shell', '-c', code).stdout
    found = dict(line.split('=', 1) for line in out.split() if line.startswith('qa'))
    return {key: tuple(found[name].split(';')) for key, name in (('super', 'qaadmin'), ('staff', 'qastaff'))}


def up():
    seed()
    MEDIA.mkdir(exist_ok=True)
    for name, (_, port) in CONTAINERS.items():
        start(name)
    for _, port in CONTAINERS.values():
        wait(port)
    print('test stack ready')


class Site(BaseHTTPRequestHandler):
    """Static admin build under /admin + a tiny reverse proxy, so the real bundle talks to the temporary stack."""
    build = ROOT / 'admin' / 'build'

    def log_message(self, *args):
        pass

    def handle_error(self, *args):
        pass

    def _proxy(self):
        tail = self.path.split('?')[0].rstrip('/').rsplit('/', 1)[-1]
        target = (LEADS if tail in LEAD_ROUTES else MONO) + self.path
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        headers = {k: v for k, v in self.headers.items() if k.lower() in ('content-type', 'authorization', 'accept')}
        r = requests.request(self.command, target, data=body, headers=headers, timeout=120)
        self.send_response(r.status_code)
        self.send_header('Content-Type', r.headers.get('Content-Type', 'application/json'))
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
            file = self.build / path.removeprefix('/admin').lstrip('/')
            if not file.is_file():
                file = self.build / 'index.html'
        if not file.is_file():
            self.send_response(404)
            self.end_headers()
            return
        data = file.read_bytes()
        if file.suffix == '.js':
            data = data.replace(b'http://localhost:8000', SITE.encode())
        self.send_response(200)
        self.send_header('Content-Type', mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_DELETE = do_PUT = do_PATCH = _proxy


def serve():
    ThreadingHTTPServer(('localhost', 18120), Site).serve_forever()


def down():
    for name in CONTAINERS:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    shutil.rmtree(MEDIA, ignore_errors=True)
    print('test stack removed;', 'DATABASE STILL PRESENT' if DB in mongo.list_database_names() else 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down, 'serve': serve}[sys.argv[1]]()
