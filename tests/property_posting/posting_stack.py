"""Isolated stack for the property posting tests: the real property + monolith images against a TEMPORARY database and media folder,
and the built customer website served on http://localhost:18020 with its API pointed back at that same address.

    python tests/property_posting/posting_stack.py up      # create database ApnaGhar_posttest, start containers
    python tests/property_posting/posting_stack.py serve   # serve the built site (run in a second terminal, Ctrl+C to stop)
    python tests/property_posting/posting_stack.py down    # remove containers, temporary database and temporary media

Build first: `docker compose ... build backend property` and `npm run build` in ApnaGhar-Customer. The real database is only read
(schema metadata, the amenity catalogue and one user record used as a field template).
"""
import json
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
SOURCE, DB = 'ApnaGhar', 'ApnaGhar_posttest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'post-test-property': ('apnaghar/property:dev', 18010), 'post-test-mono': ('apnaghar-backend:latest', 18011)}
SITE = 'http://localhost:18020'
PROPERTY, MONO = 'http://localhost:18010', 'http://localhost:18011'
MEDIA = Path(tempfile.gettempdir()) / 'apnaghar_posttest_media'
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'
PROPERTY_ROUTES = ('post_property', 'edit_property', 'add_property_images', 'get-listing-properties', 'delete_listing_property',
                   'get_property_details', 'get_property_images')
USERS = {name: ObjectId(f'6c00000000000000000000{n:02d}') for n, name in enumerate(('email', 'mobile', 'exhausted', 'blocked', 'nophone'), 1)}


def seed():
    mongo.drop_database(DB)
    src, db = mongo[SOURCE], mongo[DB]
    for coll in ('__schema__', 'django_content_type', 'auth_permission', 'django_migrations', 'property_aminities'):
        docs = list(src[coll].find())
        if docs:
            db[coll].insert_many(docs)
    for coll in ('auth_user', 'auth_group', 'authtoken_token', 'users', 'property', 'property_images', 'counts'):
        for name, ix in src[coll].index_information().items():
            if name != '_id_':
                db[coll].create_index(ix['key'], name=name, **{k: ix[k] for k in ('unique', 'sparse', 'partialFilterExpression') if k in ix})
    template = src.users.find_one({'deleted_at': None})
    for k in list(template):
        if any(s in k for s in ('mobile', 'email', 'token', 'otp', 'image', 'name', 'city', 'blocked')):
            template[k] = None

    def user(key, **extra):
        doc = {**template, '_id': USERS[key], 'full_name': f'QA {key.title()} User', 'user_type': 'Owner', 'status': 'Verified', 'is_blocked': 0,
               'deleted_at': None, 'country_code': '+91', 'mobile_number': None, 'email': f'{key}@example.invalid', 'city': 'QA-Nowhere',
               'token': '', 'created_at': datetime.now(timezone.utc).replace(tzinfo=None)}
        doc.update(extra)
        return doc

    rows = [user('email', registration_method='email', email_verified=True, unverified_mobile='9000000011', unverified_country_code='+91'),
            user('mobile', registration_method='mobile', mobile_number='9000000012', mobile_verified=True),
            user('exhausted', mobile_number='9000000013'),
            user('blocked', mobile_number='9000000014', status='Block', is_blocked=1),
            user('nophone', registration_method='email', email_verified=True, unverified_mobile=None)]
    for row in rows:      # unique indexes must not see several explicit nulls
        db.users.insert_one({k: v for k, v in row.items() if v is not None or k in ('deleted_at',)})
    for key, uid in USERS.items():
        left = 0 if key == 'exhausted' else 50
        db.counts.insert_one({'_id': ObjectId(), 'user_id': str(uid), 'free_view_count': 5, 'free_post_count': left, 'free_project_view_count': 5,
                              'free_project_post_count': 5, 'paid_view_count': 0, 'paid_post_count': 0, 'feature_count': 1 if left else 0,
                              'offer_count': 0, 'upcoming_project_count': 0, 'mark_as_developer_count': 0})


def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, p.stderr[-2000:]
    return p


def start(name):
    image, port = CONTAINERS[name]
    docker('rm', '-f', name, check=False)
    env = {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false', 'MEDIA_ROOT': '/app/media',
           'DJANGO_SECRET_KEY': 'posting-test-only', 'ALLOWED_HOSTS': '*', 'CORS_ALLOWED_ORIGINS': SITE, 'DEBUG': 'false', 'GUNICORN_WORKERS': '1', 'GUNICORN_THREADS': '8'}
    docker('run', '-d', '--name', name, '--memory', '400m', '--add-host', 'host.docker.internal:host-gateway', '-p', f'127.0.0.1:{port}:8000',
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


def up():
    seed()
    MEDIA.mkdir(exist_ok=True)
    for name, (_, port) in CONTAINERS.items():
        start(name)
    for _, port in CONTAINERS.values():
        wait(port)
    print('test stack ready')


def admin_token():
    code = ("from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
            "u=User.objects.filter(username='qaadmin').first() or User.objects.create_superuser('qaadmin','qa@example.invalid','Qa!posting-only-1')\n"
            "print('TOKEN='+Token.objects.get_or_create(user=u)[0].key)")
    out = docker('exec', '-w', '/app', 'post-test-mono', 'python', 'manage.py', 'shell', '-c', code).stdout
    return out.split('TOKEN=')[1].split()[0]


class Site(BaseHTTPRequestHandler):
    """Static build + a tiny reverse proxy, so the real bundle talks to the temporary stack."""
    build = ROOT / 'ApnaGhar-Customer' / 'build'

    def log_message(self, *args):
        pass

    def _proxy(self):
        tail = self.path.split('?')[0].rstrip('/').rsplit('/', 1)[-1]
        target = (PROPERTY if tail in PROPERTY_ROUTES else MONO) + self.path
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
        if path.startswith(('/cust_api', '/api/', '/geo/')):
            return self._proxy()
        if path.startswith('/media/'):
            file = MEDIA / requests.utils.unquote(path[7:])
        else:
            file = self.build / path.lstrip('/')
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

    do_POST = do_DELETE = do_PUT = _proxy


def serve():
    ThreadingHTTPServer(('localhost', 18020), Site).serve_forever()


def down():
    for name in CONTAINERS:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    shutil.rmtree(MEDIA, ignore_errors=True)
    print('test stack removed;', 'DATABASE STILL PRESENT' if DB in mongo.list_database_names() else 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down, 'serve': serve}[sys.argv[1]]()
