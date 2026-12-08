"""Isolated stack for the Staff Admin / RBAC tests: the real monolith, auth-user and property images against a TEMPORARY database, and the
built admin panel served on http://localhost:18220/admin with its API pointed back at that same address.

    python tests/rbac/rbac_stack.py up      # create database ApnaGhar_rbactest, start containers
    python tests/rbac/rbac_stack.py serve   # serve the built admin panel (admin/build)
    python tests/rbac/rbac_stack.py down    # remove containers, temporary database and media

The real database is only read (schema metadata and one listing / customer used as a template). No real account is touched.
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
SOURCE, DB = 'ApnaGhar', 'ApnaGhar_rbactest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'rbac-test-mono': ('apnaghar-backend:latest', 18211), 'rbac-test-auth': ('apnaghar/auth-user:dev', 18212), 'rbac-test-property': ('apnaghar/property:dev', 18213)}
SITE = 'http://localhost:18220'
MONO, AUTH, PROP = (f'http://localhost:{p}' for p in (18211, 18212, 18213))
MEDIA = Path(tempfile.gettempdir()) / 'apnaghar_rbactest_media'
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'
CUSTOMER, PROPERTY, PENDING_PROPERTY, PROJECT = (ObjectId(f'6e00000000000000000000{n:02d}') for n in (11, 12, 13, 14))
SUPER_PASSWORD = 'Qa!rbac-super-only-1'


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
                    db[coll].create_index(ix['key'], name=name, unique=ix.get('unique', False), sparse=ix.get('sparse', False),
                                    **{k: ix[k] for k in ('partialFilterExpression',) if k in ix})
                except Exception:     # noqa: BLE001
                    pass
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.users.insert_one({**src.users.find_one({'deleted_at': None}), '_id': CUSTOMER, 'full_name': 'QA Demo Customer', 'email': 'qa.customer@example.invalid',
                         'mobile_number': '9000000099', 'unverified_mobile': None, 'user_type': 'Owner', 'city': 'QA City', 'token': '', 'deleted_at': None,
                         'is_blocked': 0, 'status': 'Verified', 'profile_image': '', 'created_at': now})
    home = src.property.find_one({'deleted_at': None})
    base = {**home, 'user_id': str(CUSTOMER), 'city_name': 'QA City', 'property_category_type': 'Buy', 'building_type': 'Residential', 'property_type': 'Apartment',
            'property_price': 5500000, 'deleted_at': None, 'created_at': now}
    db.property.insert_one({**base, '_id': PROPERTY, 'property_name': 'QA Demo Residency', 'admin_approval': 'Approved'})
    db.property.insert_one({**base, '_id': PENDING_PROPERTY, 'property_name': 'QA Pending Villa', 'admin_approval': 'Pending'})
    project = src.project.find_one({'deleted_at': None}) if 'project' in src.list_collection_names() else None
    if project:
        db.project.insert_one({**project, '_id': PROJECT, 'project_name': 'QA Demo Towers', 'user_id': str(CUSTOMER), 'city_name': 'QA City', 'deleted_at': None, 'admin_approval': 'Pending'})


def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, p.stderr[-2000:]
    return p


def start(name):
    image, port = CONTAINERS[name]
    docker('rm', '-f', name, check=False)
    env = {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false', 'MEDIA_ROOT': '/app/media',
           'DJANGO_SECRET_KEY': 'rbac-test-only', 'ALLOWED_HOSTS': '*', 'CORS_ALLOWED_ORIGINS': SITE, 'DEBUG': 'false', 'GUNICORN_WORKERS': '1', 'GUNICORN_THREADS': '4'}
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


def manage(*args):
    return docker('exec', '-w', '/app', 'rbac-test-mono', 'python', 'manage.py', *args).stdout


def superuser():
    manage('shell', '-c', "from django.contrib.auth.models import User\n"
           "if not User.objects.filter(username='qasuper').first():\n"
           f"    u = User.objects.create_user('qasuper', 'qasuper@example.invalid', '{SUPER_PASSWORD}')\n"
           "    u.is_staff = True; u.is_superuser = True; u.save()\n")


def up():
    seed()
    MEDIA.mkdir(exist_ok=True)
    for name in CONTAINERS:
        start(name)
    for _, port in CONTAINERS.values():
        wait(port)
    superuser()
    print('test stack ready')


class Site(BaseHTTPRequestHandler):
    """Static admin build under /admin + a tiny reverse proxy, so the real bundle talks to the temporary stack."""
    build = ROOT / 'admin' / 'build'

    def log_message(self, *args):
        pass

    def _proxy(self):
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        headers = {k: v for k, v in self.headers.items() if k.lower() in ('content-type', 'authorization', 'accept')}
        r = requests.request(self.command, MONO + self.path, data=body, headers=headers, timeout=120)
        self.send_response(r.status_code)
        self.send_header('Content-Type', r.headers.get('Content-Type', 'application/json'))
        self.send_header('Content-Length', str(len(r.content)))
        self.end_headers()
        self.wfile.write(r.content)

    def do_GET(self):
        path = self.path.split('?')[0]
        if path.startswith(('/cust_api', '/api/', '/geo/')):
            return self._proxy()
        if path.startswith('/media/'):
            file = MEDIA / requests.utils.unquote(path[7:])
        else:
            file = self.build / path.removeprefix('/admin').lstrip('/')
            if not file.is_file():
                file = self.build / 'index.html'
        if not file.is_file():
            self.send_response(404)
            self.send_header('Content-Length', '0')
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
    ThreadingHTTPServer(('localhost', 18220), Site).serve_forever()


def down():
    for name in CONTAINERS:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    shutil.rmtree(MEDIA, ignore_errors=True)
    print('test stack removed;', 'DATABASE STILL PRESENT' if DB in mongo.list_database_names() else 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down, 'serve': serve}[sys.argv[1]]()
