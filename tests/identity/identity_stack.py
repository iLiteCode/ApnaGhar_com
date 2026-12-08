"""Isolated stack for the unique mobile / e-mail tests: the real monolith and auth-user images against a TEMPORARY database,
Local Mock OTP (no SMS can be sent) and a local SMTP sink (no e-mail leaves this computer).

    python tests/identity/identity_stack.py up      # database ApnaGhar_idtest + containers
    python tests/identity/e2e_identity_api.py       # runs its own mail sink on :18253
    python tests/identity/identity_stack.py down    # remove containers and the temporary database

The real database is only read (schema metadata, indexes and the general settings row)."""
import base64
import subprocess
import sys
import time
from pathlib import Path

import requests
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]
SOURCE, DB = 'ApnaGhar', 'ApnaGhar_idtest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'id-test-mono': ('apnaghar-backend:latest', 18251), 'id-test-auth': ('apnaghar/auth-user:dev', 18252)}
MONO, AUTH, SMTP_PORT = 'http://127.0.0.1:18251', 'http://127.0.0.1:18252', 18253
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'
PASSWORD = 'Qa!identity-only-1'


def seed():
    mongo.drop_database(DB)
    src, db = mongo[SOURCE], mongo[DB]
    for coll in ('__schema__', 'django_content_type', 'auth_permission', 'django_migrations', 'settings'):
        docs = list(src[coll].find())
        if docs:
            db[coll].insert_many(docs)
    for coll in src.list_collection_names():
        for name, ix in src[coll].index_information().items():
            if name != '_id_' and coll != 'users' and not coll.startswith('system.'):
                try:
                    db[coll].create_index(ix['key'], name=name, unique=ix.get('unique', False), sparse=ix.get('sparse', False))
                except Exception:     # noqa: BLE001
                    pass


def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, (p.stdout + p.stderr)[-3000:]
    return p


def start(name, image, port):
    docker('rm', '-f', name, check=False)
    env = {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false', 'MEDIA_ROOT': '/app/media',
           'DJANGO_SECRET_KEY': 'identity-test-only', 'ALLOWED_HOSTS': '*', 'DEBUG': 'false', 'GUNICORN_WORKERS': '2', 'GUNICORN_THREADS': '8',
           'APP_ENV': 'development', 'CONFIG_ENCRYPTION_KEY': base64.urlsafe_b64encode(b'identity-test-key-not-a-secret!!').decode(),
           'CONFIG_CACHE_TTL_SECONDS': '0.01', 'OTP_IP_HOURLY_LIMIT': '500', 'MSG91_AUTH_KEY': '', 'AUTH_EMAIL_HOST': 'host.docker.internal',
           'AUTH_EMAIL_PORT': str(SMTP_PORT), 'AUTH_EMAIL_USE_TLS': 'false', 'AUTH_EMAIL_USE_SSL': 'false', 'AUTH_EMAIL_FROM': 'qa@example.invalid'}
    docker('run', '-d', '--name', name, '--memory', '350m', '--add-host', 'host.docker.internal:host-gateway', '-p', f'127.0.0.1:{port}:8000',
           '-v', f'{ROOT / "ApnaGhar-Customer-Backend" / KEY}:/app/{KEY}:ro',
           *[x for k, v in env.items() for x in ('-e', f'{k}={v}')], image)


def wait(port):
    for _ in range(150):
        try:
            requests.get(f'http://127.0.0.1:{port}/', timeout=3)
            return
        except requests.RequestException:
            time.sleep(2)
    raise SystemExit(f'service on {port} did not start')


def shell(code, container='id-test-mono'):
    return docker('exec', '-w', '/app', container, 'python', '-c',
                  f"import os,django\nos.environ['DJANGO_SETTINGS_MODULE']=os.environ.get('DJANGO_SETTINGS_MODULE') or 'docker_settings'\ndjango.setup()\n{code}").stdout


def up():
    seed()
    for name, (image, port) in CONTAINERS.items():
        start(name, image, port)
    for _, port in CONTAINERS.values():
        wait(port)
    print('test stack ready')


def down():
    for name in CONTAINERS:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    print('test stack removed;', 'DATABASE STILL PRESENT' if DB in mongo.list_database_names() else 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down}[sys.argv[1]]()
