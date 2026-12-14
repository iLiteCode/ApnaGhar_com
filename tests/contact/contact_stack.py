"""Isolated stack for the Contact / WhatsApp / Call access tests: the real monolith and property images against a TEMPORARY database,
and the built customer site served on http://localhost:18270 with its API pointed back at that same address.

    python tests/contact/contact_stack.py up      # database ApnaGhar_contacttest + containers, writes tests/contact/.stack.json
    python tests/contact/contact_stack.py serve   # serve a customer build (CONTACT_BUILD=<dir>, default ApnaGhar-Customer/build)
    python tests/contact/contact_stack.py down    # remove containers and the temporary database

The real database is only read (schema metadata, indexes, and one user / listing / project used as a field template; every
personal field of the template is overwritten). No real account, listing or subscription is touched, no SMS or e-mail is sent.
"""
import json
import mimetypes
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests
from bson import ObjectId
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
STATE = HERE / '.stack.json'
SOURCE, DB = 'ApnaGhar', 'ApnaGhar_contacttest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'ca-test-mono': ('apnaghar-backend:latest', 18261), 'ca-test-property': ('apnaghar/property:dev', 18262)}
MONO, PROPERTY_SVC = 'http://127.0.0.1:18261', 'http://127.0.0.1:18262'
SITE = 'http://localhost:18270'
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'
STAFF_PASSWORD = 'Qa!contact-staff-only-1'
IST = timezone(timedelta(hours=5, minutes=30))


def oid(n):
    return ObjectId(f'6f{n:022x}')


# ---------------------------------------------------------------------------------------------------------- the seeded world
USERS = {   # name: (n, account mobile, counts, user_type)
    'owner':      (0x101, '9811122233', {}, 'Owner'),
    'agent':      (0x102, '9822233344', {}, 'Agent'),
    'nonum':      (0x103, '',           {}, 'Owner'),           # owner without any number on the account
    'nosub':      (0x110, '9700000010', {}, 'Owner'),
    'free':       (0x111, '9700000011', {'free_view_count': 2}, 'Owner'),
    'active':     (0x112, '9700000012', {'paid_view_count': 5}, 'Owner'),          # the Rs 49 Starter Plan of the task: 5 views
    'expired':    (0x113, '9700000013', {'paid_view_count': 3}, 'Owner'),          # left-over views of a plan whose date has passed
    'exhausted':  (0x114, '9700000014', {}, 'Owner'),
    'posting':    (0x115, '9700000015', {'paid_view_count': 4, 'paid_post_count': 5}, 'Owner'),   # legacy views, posting plan only
    'featured':   (0x116, '9700000016', {'paid_view_count': 2, 'feature_count': 3}, 'Owner'),
    'bundle':     (0x117, '9700000017', {'paid_view_count': 2, 'paid_post_count': 5}, 'Owner'),
    'race':       (0x118, '9700000018', {'paid_view_count': 3}, 'Owner'),
    'blocked':    (0x119, '9700000019', {'paid_view_count': 5}, 'Owner'),
    'deleted':    (0x11a, '9700000020', {'paid_view_count': 5}, 'Owner'),
    'ui':         (0x11b, '9700000021', {'paid_view_count': 40}, 'Owner'),         # browser test customer with a plan (enough views for every page;
                                                                                    # the 5-view Starter arithmetic is tested on 'active')
    'uinosub':    (0x11c, '9700000022', {}, 'Owner'),                              # browser test customer without one
    'multi':      (0x11d, '9700000023', {'paid_view_count': 10}, 'Owner'),         # projects, profiles and number formats
}
PROPS = {   # name: (n, owner, connect_to_no, admin_approval, deleted)
    'p1': (0x201, 'owner', '9876543210', 'Approved', False),
    'p2': (0x202, 'owner', '9876543211', 'Approved', False),
    'p3': (0x203, 'owner', '9876543212', 'Approved', False),
    'p4': (0x204, 'owner', '9876543213', 'Approved', False),
    'p5': (0x205, 'owner', '9876543214', 'Approved', False),
    'p6': (0x206, 'owner', '9876543215', 'Approved', False),
    'p_lead0': (0x207, 'owner', '09876543216', 'Approved', False),        # national number with a trunk 0
    'p_cc':    (0x208, 'owner', '+91 98765 43217', 'Approved', False),    # already with +91
    'p_intl':  (0x209, 'owner', '+44 20 7946 0958', 'Approved', False),   # another country
    'p_pending': (0x20a, 'owner', '9876543218', 'Pending', False),
    'p_rejected': (0x20b, 'owner', '9876543219', 'Rejected', False),
    'p_deleted': (0x20c, 'owner', '9876543220', 'Approved', True),
    'p_nonum': (0x20d, 'nonum', '', 'Approved', False),                    # no number anywhere -> unavailable
    'p_bad':   (0x20e, 'nonum', '12345', 'Approved', False),               # invalid number, no account number -> unavailable
    'p_fallback': (0x20f, 'owner', '', 'Approved', False),                 # no listing number -> owner's account number
    'p_agent': (0x210, 'agent', '9876543221', 'Approved', False),
    **{f'r{i}': (0x220 + i, 'owner', f'98765433{i:02d}', 'Approved', False) for i in range(10)},   # race targets
}
PROJECTS = {
    'pr1': (0x301, 'owner', '9876543230', 'Approved', False),
    'pr_pending': (0x302, 'owner', '9876543231', 'Pending', False),
}
PLANS = {   # name: (n, category, units, extra_limits)
    'contact':  (0x401, 'Contact Details', 5, {}),
    'posting':  (0x402, 'Post Properties', 5, {}),
    'featured': (0x403, 'Featured Properties', 3, {}),
    'bundle':   (0x404, 'Post Properties', 5, {'Contact Details': 2}),
}
PURCHASES = {   # name: (n, user, plan, stored status, start offset days, expiry offset days)
    'active':    (0x501, 'active', 'contact', 'Active', -5, 25),
    'expired':   (0x502, 'expired', 'contact', 'Active', -40, -10),     # date passed (stored status not yet updated)
    'exhausted': (0x503, 'exhausted', 'contact', 'Expired', -5, 25),    # views ran out: the existing rule marks it Expired
    'posting':   (0x504, 'posting', 'posting', 'Active', -5, 25),
    'featured':  (0x505, 'featured', 'featured', 'Active', -5, 25),
    'bundle':    (0x506, 'bundle', 'bundle', 'Active', -5, 25),
    'race':      (0x507, 'race', 'contact', 'Active', -5, 25),
    'blocked':   (0x508, 'blocked', 'contact', 'Active', -5, 25),
    'deleted':   (0x509, 'deleted', 'contact', 'Active', -5, 25),
    'ui':        (0x50a, 'ui', 'contact', 'Active', -5, 25),
    'multi':     (0x50b, 'multi', 'contact', 'Active', -5, 25),
}
FAVOURITES = [('nosub', 'p1'), ('nosub', 'p2'), ('ui', 'p1'), ('ui', 'p2'), ('uinosub', 'p1')]   # wishlist rows
PRE_UNLOCKED = [('expired', 'property', 'p1'), ('exhausted', 'property', 'p1')]   # unlocked while their plans still ran
COUNT_FIELDS = ('free_view_count', 'free_post_count', 'free_project_view_count', 'free_project_post_count', 'paid_view_count', 'paid_post_count',
                'feature_count', 'offer_count', 'upcoming_project_count', 'mark_as_developer_count')


def ids():
    return {'users': {k: str(oid(v[0])) for k, v in USERS.items()}, 'properties': {k: str(oid(v[0])) for k, v in PROPS.items()},
            'projects': {k: str(oid(v[0])) for k, v in PROJECTS.items()}, 'purchases': {k: str(oid(v[0])) for k, v in PURCHASES.items()}}


def seeded_numbers():
    """Every protected number the seed contains (digits only, national part), for the leak scans."""
    nums = {v[1] for v in USERS.values() if v[1]}
    for table in (PROPS, PROJECTS):
        for v in table.values():
            d = ''.join(c for c in v[2] if c.isdigit())
            if len(d) >= 10:
                nums.add(d[-10:])         # the national part (for the UK number: 2079460958)
    return sorted(nums)


def seed():
    mongo.drop_database(DB)
    src, db = mongo[SOURCE], mongo[DB]
    for coll in ('__schema__', 'django_content_type', 'auth_permission', 'django_migrations'):
        docs = list(src[coll].find())
        if docs:
            db[coll].insert_many(docs)
    for coll in src.list_collection_names():
        if coll.startswith('system.'):
            continue
        for name, ix in src[coll].index_information().items():
            if name != '_id_':
                try:
                    db[coll].create_index(ix['key'], name=name, unique=ix.get('unique', False), sparse=ix.get('sparse', False),
                                          **{k: ix[k] for k in ('partialFilterExpression',) if k in ix})
                except Exception:     # noqa: BLE001
                    pass
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    today = datetime.now(IST).date()

    tpl_user = src.users.find_one({'deleted_at': None})
    for k in ('mobile_key', 'email_key'):
        tpl_user.pop(k, None)
    for name, (n, mobile, counts, utype) in USERS.items():
        doc = {**tpl_user, '_id': oid(n), 'full_name': f'QA {name.title()}', 'email': f'qa.{name}@example.invalid', 'mobile_number': mobile or None,
               'country_code': '+91', 'unverified_mobile': None, 'unverified_country_code': None, 'user_type': utype, 'city': 'QA City', 'token': '',
               'deleted_at': now if name == 'deleted' else None, 'is_blocked': 1 if name == 'blocked' else 0,
               'status': 'Blocked' if name == 'blocked' else 'Verified', 'blocked_until': None, 'profile_image': '', 'created_at': now}
        for k in ('address', 'whatsapp_number', 'fcm_token', 'device_token', 'about', 'company_name', 'rera_number', 'gst_number'):
            if k in doc:
                doc[k] = ''
        db.users.insert_one(doc)
        db.counts.insert_one({'user_id': str(oid(n)), **{f: 0 for f in COUNT_FIELDS}, **counts})

    tpl_prop = src.property.find_one({'deleted_at': None})
    for name, (n, owner, number, approval, deleted) in PROPS.items():
        db.property.insert_one({**tpl_prop, '_id': oid(n), 'user_id': str(oid(USERS[owner][0])), 'property_name': f'QA Listing {name}',
                                'connect_to_no': number, 'connect_to_name': f'QA {owner.title()}', 'property_owner_mobile_number': number,
                                'admin_approval': approval, 'deleted_at': now if deleted else None, 'city_name': 'QA City',
                                'property_category_type': 'Buy', 'building_type': 'Residential', 'property_type': 'Apartment',
                                'property_price': 5500000, 'created_at': now})
    tpl_proj = src.project.find_one({'deleted_at': None})
    for name, (n, owner, number, approval, deleted) in PROJECTS.items():
        db.project.insert_one({**tpl_proj, '_id': oid(n), 'user_id': str(oid(USERS[owner][0])), 'project_name': f'QA Project {name}',
                               'connect_to_no': number, 'connect_to_name': f'QA {owner.title()}', 'admin_approval': approval,
                               'deleted_at': now if deleted else None, 'city_name': 'QA City', 'created_at': now})

    for name, (n, cat, units, extras) in PLANS.items():
        db.subscription_plans.insert_one({'_id': oid(n), 'plan_name': f'QA {name.title()} Plan', 'category_type': cat, 'no_of_units': str(units),
                                          'plan_price': '49', 'final_price': '49', 'offer_percentage': '0', 'validity': '30', 'validity_unit': 'Days',
                                          'features': '', 'features_list': [], 'extra_limits': extras, 'status': 'Active', 'created_at': now})
    for name, (n, user, plan, stored, start, end) in PURCHASES.items():
        pn, cat, units, extras = PLANS[plan]
        snapshot = {'plan_name': f'QA {plan.title()} Plan', 'plan_price': '49', 'final_price': '49', 'offer_percentage': '0', 'validity': '30',
                    'validity_unit': 'Days', 'category_type': cat, 'no_of_units': str(units), 'features': '', 'features_list': [],
                    'extra_limits': extras, 'captured': 'purchase', 'captured_at': now}
        db.purchase_plan_orders.insert_one({'_id': oid(n), 'user_id': str(oid(USERS[user][0])), 'plan_auto_id': str(oid(pn)),
                                            'plan_name': snapshot['plan_name'], 'category_type': cat, 'no_of_units': str(units), 'plan_status': stored,
                                            'plan_purchase_date': str(today + timedelta(days=start)), 'plan_start_date': str(today + timedelta(days=start)),
                                            'plan_expiry_date': str(today + timedelta(days=end)), 'payment_status': 'paid', 'transaction_status': 'success',
                                            'payment_mode': 'QA', 'verified': True, 'managed': True, 'snapshot': snapshot, 'created_at': now, 'history': []})
    for user, prop in FAVOURITES:
        db.favourite_property.insert_one({'user_id': str(oid(USERS[user][0])), 'property_id': str(oid(PROPS[prop][0]))})
    # a virtual tour the customer without a plan booked on the owner's listing (its answer must not carry the owner's number)
    future = str(today + timedelta(days=3))
    db.virtual_tour_schedules.insert_one({'_id': oid(0x601), 'user_id': str(oid(USERS['nosub'][0])), 'property_owner_id': str(oid(USERS['owner'][0])),
                                          'property_id': str(oid(PROPS['p1'][0])), 'agora_token': '', 'channel_name': 'qa', 'schedule_date': future,
                                          'timeslot': '11:00', 'time_unit': 'AM', 'status': 'Accepted', 'tour_type': 'Property', 'timestamp': now,
                                          'created_at': now, 'updated_at': now, 'deleted_at': None})
    db.virtual_tour_schedules.insert_one({'_id': oid(0x602), 'user_id': str(oid(USERS['ui'][0])), 'property_owner_id': str(oid(USERS['owner'][0])),
                                          'property_id': str(oid(PROPS['p6'][0])), 'agora_token': '', 'channel_name': 'qa-ui', 'schedule_date': future,
                                          'timeslot': '11:00', 'time_unit': 'AM', 'status': 'Accepted', 'tour_type': 'Property', 'timestamp': now,
                                          'created_at': now, 'updated_at': now, 'deleted_at': None})     # browser test: Virtual Tours > Sent
    for user, kind, target in PRE_UNLOCKED:
        tid = str(oid((PROPS if kind == 'property' else PROJECTS)[target][0]))
        db.contact_unlocks.insert_one({'user_id': str(oid(USERS[user][0])), 'kind': kind, 'target_id': tid, 'owner_id': str(oid(USERS['owner'][0])),
                                       'state': 'unlocked', 'source': 'paid', 'first_action': 'contact', 'actions': {'contact': 1},
                                       'created_at': now - timedelta(days=12), 'unlocked_at': now - timedelta(days=12)})


# ---------------------------------------------------------------------------------------------------------- containers
def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, (p.stdout + p.stderr)[-3000:]
    return p


def start(name):
    image, port = CONTAINERS[name]
    docker('rm', '-f', name, check=False)
    env = {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false', 'MEDIA_ROOT': '/app/media',
           'DJANGO_SECRET_KEY': 'contact-test-only', 'ALLOWED_HOSTS': '*', 'CORS_ALLOWED_ORIGINS': SITE, 'DEBUG': 'false',
           'GUNICORN_WORKERS': '2', 'GUNICORN_THREADS': '8', 'MSG91_AUTH_KEY': '', 'TWOFACTOR_API_KEY': '', 'AUTH_EMAIL_HOST': '',
           'RAZORPAY_KEY_ID': '', 'RAZORPAY_KEY_SECRET': ''}
    docker('run', '-d', '--name', name, '--memory', '400m', '--add-host', 'host.docker.internal:host-gateway', '-p', f'127.0.0.1:{port}:8000',
           '-v', f'{ROOT / "ApnaGhar-Customer-Backend" / KEY}:/app/{KEY}:ro',
           *[x for k, v in env.items() for x in ('-e', f'{k}={v}')], image)


def wait(port):
    for _ in range(180):
        try:
            requests.get(f'http://127.0.0.1:{port}/', timeout=3)
            return
        except requests.RequestException:
            time.sleep(2)
    raise SystemExit(f'service on {port} did not start')


def shell(code, container='ca-test-mono'):
    return docker('exec', '-w', '/app', container, 'python', '-c',
                  "import os,django\nos.environ['DJANGO_SETTINGS_MODULE']=os.environ.get('DJANGO_SETTINGS_MODULE') or 'docker_settings'\n"
                  f"django.setup()\n{code}").stdout


def credentials():
    """Customer sessions (signed by the test container's key), a forged and an expired one, and a staff API token."""
    users = {k: str(oid(v[0])) for k, v in USERS.items()}
    out = shell(
        "import json, time\nfrom unittest import mock\nfrom django.core import signing\nfrom RealEstateApp_Api import customer_session as cs\n"
        f"users = {json.dumps(users)}\n"
        "tokens = {k: cs.issue(v) for k, v in users.items()}\n"
        "with mock.patch('django.core.signing.time.time', return_value=time.time() - cs.MAX_AGE - 3600):\n"
        "    expired = cs.issue(users['active'])\n"
        "forged = signing.dumps({'u': users['active']}, key='not-the-server-key', salt=cs.SALT, compress=False)\n"
        "from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
        "u = User.objects.filter(username='qacontactstaff').first()\n"
        f"u = u or User.objects.create_user('qacontactstaff', 'qa.staff@example.invalid', '{STAFF_PASSWORD}')\n"
        "u.is_staff = True; u.is_superuser = True; u.save()\n"   # Super Admin: rbac.py denies other staff by default
        "print('JSON' + json.dumps({'sessions': tokens, 'expired': expired, 'forged': forged, 'staff_token': Token.objects.get_or_create(user=u)[0].key}))\n")
    line = next(x for x in out.splitlines() if x.startswith('JSON'))
    return json.loads(line[4:])


def up():
    seed()
    for name in CONTAINERS:
        start(name)
    for _, port in CONTAINERS.values():
        wait(port)
    STATE.write_text(json.dumps({**credentials(), 'ids': ids(), 'numbers': seeded_numbers(), 'db': DB, 'mono': MONO, 'property': PROPERTY_SVC,
                                 'site': SITE}, indent=1), encoding='utf-8')
    print('test stack ready; state in', STATE)


# ---------------------------------------------------------------------------------------------------------- the site
class Site(BaseHTTPRequestHandler):
    """The real customer build + a tiny reverse proxy, so the bundle talks to the temporary stack (never to the live API)."""
    build = Path(os.environ.get('CONTACT_BUILD') or ROOT / 'ApnaGhar-Customer' / 'build')
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _proxy(self):
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        if self.command == 'OPTIONS':
            return self._send(200, b'', 'text/plain')
        if self.path.startswith('/cust_api/get_nearby_places'):     # calls public map servers: would only tie up the small test workers
            return self._send(200, b'{"status":0,"data":[]}', 'application/json')
        headers = {k: v for k, v in self.headers.items() if k.lower() in ('content-type', 'authorization', 'accept', 'x-customer-session')}
        try:
            r = requests.request(self.command, MONO + self.path, data=body, headers=headers, timeout=120)
        except requests.RequestException:
            return self._send(502, b'{"status":0}', 'application/json')
        return self._send(r.status_code, r.content, r.headers.get('Content-Type', 'application/json'))

    def do_GET(self):
        path = self.path.split('?')[0]
        if path.startswith(('/cust_api', '/api/', '/geo/', '/media/')):
            return self._proxy()
        file = self.build / path.lstrip('/')
        if not file.is_file():
            file = self.build / 'index.html'
        data = file.read_bytes()
        if file.suffix == '.js':
            data = data.replace(b'http://localhost:8000', SITE.encode())
        return self._send(200, data, mimetypes.guess_type(file.name)[0] or 'application/octet-stream')

    do_POST = do_DELETE = do_PUT = do_PATCH = do_OPTIONS = _proxy


def serve():
    print('serving', Site.build, 'on', SITE)
    ThreadingHTTPServer(('localhost', 18270), Site).serve_forever()


def down():
    for name in CONTAINERS:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    STATE.unlink(missing_ok=True)
    print('test stack removed;', 'DATABASE STILL PRESENT' if DB in mongo.list_database_names() else 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down, 'serve': serve}[sys.argv[1]]()
