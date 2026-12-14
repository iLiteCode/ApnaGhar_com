"""QA fixtures for checking Contact / WhatsApp / Call on the RUNNING stack (live database `ApnaGhar`), and their removal.

    python tests/contact/live_fixtures.py seed     # QA-only records + tests/contact/.live.json (sessions signed by the live backend)
    python tests/contact/live_fixtures.py clean    # removes exactly the QA records and everything the tests created for them
    python tests/contact/live_fixtures.py status   # QA records left, per collection

Every record written has a QA id (ObjectId 6f00000000..., far outside the range of real ids) or belongs to a QA user. No real
account, listing, plan or subscription is modified. QA purchases carry their own terms (snapshot) and point at plans that are not
in the plans list, except the three "real plan" customers, whose purchases copy the terms of the live Starter / Property Posting /
Premium plans (those plans are only read). A temporary Super Admin `qacontactstaff` (no usable password) exists while the tests run,
for the admin-visibility checks; `clean` deletes it and its token.
"""
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path


from pymongo import MongoClient

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import contact_stack as stack  # noqa: E402  (its data tables only; its seed() drops a database and is never called here)

DB = 'ApnaGhar'
STATE = HERE / '.live.json'
BACKEND = 'apnaghar-backend-1'
SITE, API = 'http://localhost:4000', 'http://localhost:8000'
QA_PREFIX = '6f00000000'
STAFF = 'qacontactstaff'
oid, IST = stack.oid, stack.IST
db = MongoClient('mongodb://localhost:27017/', serverSelectionTimeoutMS=20000)[DB]

# ---------------------------------------------------------------------------------------------------------- the QA world
USERS = {**stack.USERS,
         'builder':  (0x104, '9833344455', {}, 'Builder'),
         'starter':  (0x120, '9700000030', None, 'Owner'),          # counts from the real Starter plan (filled in seed)
         'realpost': (0x121, '9700000031', {'paid_post_count': 5, 'paid_view_count': 3}, 'Owner'),   # posting plan + left-over views
         'premium':  (0x122, '9700000032', None, 'Owner'),          # counts from the real Premium (featured) plan
         'dash':     (0x123, '9700000033', {'paid_view_count': 5}, 'Owner')}   # browser: My Plans remaining after unlocks
UTYPE = {'owner': 'Owner', 'agent': 'Agent', 'nonum': 'Owner', 'builder': 'Builder'}
BASE_PROP = {'property_category_type': 'Buy', 'building_type': 'Residential', 'property_type': 'Apartment', 'property_price': 5500000}
PROPS = {k: (*v, {}) for k, v in stack.PROPS.items()}
PROPS.update({
    'c_rent':    (0x230, 'owner', '9876543401', 'Approved', False, {'property_category_type': 'Rent', 'rent': 25000}),
    'c_pg':      (0x231, 'owner', '9876543402', 'Approved', False, {'property_category_type': 'PG/Co-living', 'rent': 9000}),
    'c_cbuy':    (0x232, 'owner', '9876543403', 'Approved', False, {'building_type': 'Commercial', 'property_type': 'Office Space'}),
    'c_crent':   (0x233, 'owner', '9876543404', 'Approved', False, {'property_category_type': 'Rent', 'building_type': 'Commercial',
                                                                    'property_type': 'Office Space', 'rent': 60000}),
    'c_builder': (0x234, 'builder', '9876543405', 'Approved', False, {}),
})
FEATURED = {'p5', 'p6', 'c_rent', 'c_builder'}
PROJECTS = stack.PROJECTS
PLANS = stack.PLANS                                   # synthetic terms; these plan ids are never inserted into subscription_plans
REAL_PLANS = {'starter': 'Contact Details', 'realpost': 'Post Properties', 'premium': 'Featured Properties'}   # user -> real plan category
PURCHASES = {k: (*v[:2], ('synthetic', v[2]), *v[3:]) for k, v in stack.PURCHASES.items()}
PURCHASES.update({
    'starter':  (0x510, 'starter', ('real', 'starter'), 'Active', -1, 29),
    'realpost': (0x511, 'realpost', ('real', 'realpost'), 'Active', -1, 29),
    'premium':  (0x512, 'premium', ('real', 'premium'), 'Active', -1, 14),
    'dash':     (0x513, 'dash', ('synthetic', 'contact'), 'Active', -1, 29),
})
FAVOURITES = stack.FAVOURITES
PRE_UNLOCKED = stack.PRE_UNLOCKED
TOURS = {0x601: ('nosub', 'p1'), 0x602: ('ui', 'p6')}
COUNT_FIELDS = stack.COUNT_FIELDS
REF_FIELDS = ('user_id', 'property_id', 'project_id', 'owner_id', 'property_owner_id', 'target_id', 'customer_id', 'receiver_id',
              'sender_id', 'to_user_id', 'from_user_id', 'viewer_id', 'listing_id', 'purchase_id', 'entity_id', 'actor_id')


def qa_ids():
    ids = [oid(v[0]) for v in USERS.values()] + [oid(v[0]) for v in PROPS.values()] + [oid(v[0]) for v in PROJECTS.values()]
    ids += [oid(v[0]) for v in PURCHASES.values()] + [oid(n) for n in TOURS] + [oid(v[0]) for v in PLANS.values()]
    assert all(str(i).startswith(QA_PREFIX) for i in ids)
    return ids


def ids():
    return {'users': {k: str(oid(v[0])) for k, v in USERS.items()}, 'properties': {k: str(oid(v[0])) for k, v in PROPS.items()},
            'projects': {k: str(oid(v[0])) for k, v in PROJECTS.items()}, 'purchases': {k: str(oid(v[0])) for k, v in PURCHASES.items()}}


def qa_numbers():
    nums = {v[1] for v in USERS.values() if v[1]}
    for table in (PROPS, PROJECTS):
        for v in table.values():
            d = re.sub(r'\D', '', v[2])
            if len(d) >= 10:
                nums.add(d[-10:])
    return sorted(nums)


def real_numbers():
    """Protected numbers of the REAL listings and their owners (for the leak scans; never printed in full)."""
    out = set()
    for coll in ('property', 'project'):
        for p in db[coll].find({'deleted_at': None}, {'connect_to_no': 1, 'property_owner_mobile_number': 1, 'user_id': 1}):
            if str(p['_id']).startswith(QA_PREFIX):
                continue
            for f in ('connect_to_no', 'property_owner_mobile_number'):
                d = re.sub(r'\D', '', str(p.get(f) or ''))
                if len(d) >= 10:
                    out.add(d[-10:])
    for u in db.users.find({}, {'mobile_number': 1, 'unverified_mobile': 1}):
        if str(u['_id']).startswith(QA_PREFIX):
            continue
        for f in ('mobile_number', 'unverified_mobile'):
            d = re.sub(r'\D', '', str(u.get(f) or ''))
            if len(d) >= 10:
                out.add(d[-10:])
    public = set()                     # numbers the site publishes on purpose (support / contact numbers in the site settings)
    for coll in ('settings', 'api_configurations'):
        for doc in db[coll].find():
            public |= {m[-10:] for m in re.findall(r'\d{10,13}', re.sub(r'[\s()+-]', '', json.dumps(doc, default=str)))}
    return sorted(out - public)


# ---------------------------------------------------------------------------------------------------------- live backend shell
def shell(code):
    p = subprocess.run(['docker', 'exec', '-w', '/app', BACKEND, 'python', '-c',
                        "import os,django\nos.environ['DJANGO_SETTINGS_MODULE']=os.environ.get('DJANGO_SETTINGS_MODULE') or 'docker_settings'\n"
                        f"django.setup()\n{code}"], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=300)
    assert p.returncode == 0, (p.stdout + p.stderr)[-3000:]
    return p.stdout


def bump_catalog():
    shell("from RealEstateApp_Api import redis_cache\nredis_cache.bump('catalog')\nprint('bumped')")


def credentials():
    users = {k: str(oid(v[0])) for k, v in USERS.items()}
    out = shell(
        "import json, time\nfrom unittest import mock\nfrom django.core import signing\nfrom RealEstateApp_Api import customer_session as cs\n"
        f"users = {json.dumps(users)}\n"
        "tokens = {k: cs.issue(v) for k, v in users.items()}\n"
        "with mock.patch('django.core.signing.time.time', return_value=time.time() - cs.MAX_AGE - 3600):\n"
        "    expired = cs.issue(users['active'])\n"
        "forged = signing.dumps({'u': users['active']}, key='not-the-server-key', salt=cs.SALT, compress=False)\n"
        "from django.contrib.auth.models import User\nfrom rest_framework.authtoken.models import Token\n"
        f"u = User.objects.filter(username='{STAFF}').first() or User.objects.create_user('{STAFF}', 'qa.staff@example.invalid')\n"
        "u.set_unusable_password(); u.is_staff = True; u.is_superuser = True; u.save()\n"
        "print('JSON' + json.dumps({'sessions': tokens, 'expired': expired, 'forged': forged, 'staff_token': Token.objects.get_or_create(user=u)[0].key}))\n")
    line = next(x for x in out.splitlines() if x.startswith('JSON'))
    return json.loads(line[4:])


# ---------------------------------------------------------------------------------------------------------- seed / clean
def real_plan(category):
    """The live plan the 'real plan' customers bought: Starter (Contact Details), Property Posting (Post Properties, no extras),
    Premium (Featured Properties). Only read."""
    plans = [p for p in db.subscription_plans.find({'category_type': category, 'deleted_at': None, 'status': 'Active'})]
    if category == 'Post Properties':
        plans = [p for p in plans if not p.get('extra_limits')]
    assert plans, f'no active real plan for {category}'
    return sorted(plans, key=lambda p: float(str(p.get('final_price') or p.get('plan_price') or 0) or 0))[0]


def snapshot(plan, now):
    keep = ('plan_name', 'plan_price', 'final_price', 'offer_percentage', 'validity', 'validity_unit', 'category_type', 'no_of_units',
            'features', 'features_list', 'extra_limits', 'plan_image', 'description')
    return {**{k: plan.get(k) for k in keep if k in plan}, 'captured': 'purchase', 'captured_at': now}


def preflight():
    existing = {c: db[c].count_documents({'_id': {'$in': qa_ids()}}) for c in ('users', 'property', 'project', 'purchase_plan_orders',
                                                                             'virtual_tour_schedules', 'subscription_plans')}
    assert not any(existing.values()), f'QA records already present (run clean first): {existing}'
    taken = set(qa_numbers()) & set(real_numbers())
    assert not taken, f'{len(taken)} QA numbers belong to real records'


def seed():
    preflight()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    today = datetime.now(IST).date()
    real = {k: real_plan(cat) for k, cat in REAL_PLANS.items()}

    def counts_for(name, c):
        if c is not None:
            return c
        snap = snapshot(real[name], now)
        out = {stack_benefit(snap['category_type']): int(snap['no_of_units'])}
        for k, v in (snap.get('extra_limits') or {}).items():
            if k != snap['category_type'] and int(v or 0) > 0:
                out[stack_benefit(k)] = int(v)
        return out

    for name, (n, mobile, counts, utype) in USERS.items():
        db.users.insert_one({'_id': oid(n), 'full_name': f'QA {name.title()}', 'email': f'qa.{name}@example.invalid', 'mobile_number': mobile or None,
                             'country_code': '+91', 'unverified_mobile': None, 'unverified_country_code': None, 'user_type': utype, 'account_type': '',
                             'city': 'QA City', 'company_name': '', 'experience': None, 'proprietorship': '', 'profile_image': '', 'otp': '', 'token': '',
                             'status': 'Blocked' if name == 'blocked' else 'Verified', 'is_blocked': 1 if name == 'blocked' else 0, 'blocked_until': None,
                             'deleted_at': now if name == 'deleted' else None, 'created_at': now, 'updated_at': now})
        db.counts.insert_one({'user_id': str(oid(n)), **{f: 0 for f in COUNT_FIELDS}, **counts_for(name, counts)})

    tpl_prop = db.property.find_one({'deleted_at': None}) or {}            # a real listing's descriptive fields (preflight: no QA rows yet)
    tpl_prop = {k: v for k, v in tpl_prop.items() if not str(k).startswith('_')}
    for name, (n, owner, number, approval, deleted, extra) in PROPS.items():
        db.property.insert_one({**tpl_prop, **BASE_PROP, '_id': oid(n), 'user_id': str(oid(USERS[owner][0])), 'user_type': UTYPE.get(owner, 'Owner'),
                                'property_name': f'QA Listing {name}', 'connect_to_no': number, 'connect_to_name': f'QA {owner.title()}',
                                'connect_to_email': f'qa.{owner}@example.invalid', 'property_owner_mobile_number': number, 'admin_approval': approval,
                                'mark_as_featured': 'Yes' if name in FEATURED else 'No', 'deleted_at': now if deleted else None,
                                'city_name': 'QA City', 'created_at': now, 'updated_at': now, **extra})
    tpl_proj = db.project.find_one({'deleted_at': None}) or {}
    tpl_proj = {k: v for k, v in tpl_proj.items() if not str(k).startswith('_')}
    for name, (n, owner, number, approval, deleted) in PROJECTS.items():
        db.project.insert_one({**tpl_proj, '_id': oid(n), 'user_id': str(oid(USERS[owner][0])), 'project_name': f'QA Project {name}',
                               'connect_to_no': number, 'connect_to_name': f'QA {owner.title()}', 'connect_to_email': f'qa.{owner}@example.invalid',
                               'admin_approval': approval, 'deleted_at': now if deleted else None, 'city_name': 'QA City', 'created_at': now})

    for name, (n, user, (kind, plan), stored, start, end) in PURCHASES.items():
        if kind == 'real':
            p = real[plan]
            snap, plan_id = snapshot(p, now), str(p['_id'])
        else:
            pn, cat, units, extras = PLANS[plan]
            snap = {'plan_name': f'QA {plan.title()} Plan', 'plan_price': '49', 'final_price': '49', 'offer_percentage': '0', 'validity': '30',
                    'validity_unit': 'Days', 'category_type': cat, 'no_of_units': str(units), 'features': '', 'features_list': [],
                    'extra_limits': extras, 'captured': 'purchase', 'captured_at': now}
            plan_id = str(oid(pn))
        db.purchase_plan_orders.insert_one({'_id': oid(n), 'user_id': str(oid(USERS[user][0])), 'plan_auto_id': plan_id, 'plan_name': snap['plan_name'],
                                            'category_type': snap['category_type'], 'no_of_units': str(snap['no_of_units']), 'plan_status': stored,
                                            'plan_purchase_date': str(today + timedelta(days=start)), 'plan_start_date': str(today + timedelta(days=start)),
                                            'plan_expiry_date': str(today + timedelta(days=end)), 'payment_status': 'paid', 'transaction_status': 'success',
                                            'payment_mode': 'QA', 'verified': True, 'managed': True, 'snapshot': snap, 'created_at': now, 'history': []})
    for user, prop in FAVOURITES:
        db.favourite_property.insert_one({'user_id': str(oid(USERS[user][0])), 'property_id': str(oid(PROPS[prop][0]))})
    future = str(today + timedelta(days=3))
    for n, (user, prop) in TOURS.items():
        db.virtual_tour_schedules.insert_one({'_id': oid(n), 'user_id': str(oid(USERS[user][0])), 'property_owner_id': str(oid(USERS[PROPS[prop][1]][0])),
                                              'property_id': str(oid(PROPS[prop][0])), 'agora_token': '', 'channel_name': f'qa-{n:x}', 'schedule_date': future,
                                              'timeslot': '11:00', 'time_unit': 'AM', 'status': 'Accepted', 'tour_type': 'Property', 'timestamp': now,
                                              'created_at': now, 'updated_at': now, 'deleted_at': None})
    for user, kind, target in PRE_UNLOCKED:
        tid = str(oid((PROPS if kind == 'property' else PROJECTS)[target][0]))
        db.contact_unlocks.insert_one({'user_id': str(oid(USERS[user][0])), 'kind': kind, 'target_id': tid, 'owner_id': str(oid(USERS['owner'][0])),
                                       'state': 'unlocked', 'source': 'paid', 'first_action': 'contact', 'actions': {'contact': 1},
                                       'created_at': now - timedelta(days=12), 'unlocked_at': now - timedelta(days=12)})
    bump_catalog()
    STATE.write_text(json.dumps({**credentials(), 'live': True, 'ids': ids(), 'numbers': qa_numbers(), 'real_numbers': real_numbers(), 'db': DB,
                                 'listing_numbers': {str(oid(v[0])): v[2] for v in PROPS.values()}, 'own': {k: v[1] for k, v in USERS.items()},
                                 'mono': API, 'property': API, 'api': API, 'site': SITE,
                                 'real_plans': {k: {'id': str(p['_id']), 'name': p.get('plan_name'), 'category': p.get('category_type'),
                                                    'units': p.get('no_of_units'), 'price': p.get('final_price'), 'extras': p.get('extra_limits')}
                                                for k, p in real.items()}}, indent=1), encoding='utf-8')
    print('QA fixtures seeded in the live database; state in', STATE)


def stack_benefit(category):
    return {'Contact Details': 'paid_view_count', 'Post Properties': 'paid_post_count', 'Featured Properties': 'feature_count',
            'Offers': 'offer_count', 'Upcoming Projects': 'upcoming_project_count', 'Top Developers': 'mark_as_developer_count'}[category]


def _qa_filter():
    oids = qa_ids()
    strs = [str(i) for i in oids]
    return {'$or': [{'_id': {'$in': oids + strs}}] + [{f: {'$in': strs + oids}} for f in REF_FIELDS]}


def status(quiet=False):
    f, left = _qa_filter(), {}
    for c in sorted(db.list_collection_names()):
        if c.startswith('system.'):
            continue
        n = db[c].count_documents(f)
        if n:
            left[c] = n
    if not quiet:
        print('QA records:', left or 'none')
    return left


def residue():
    """Anything still mentioning a QA id (nested fields included), in collections small enough to read."""
    found = {}
    for c in sorted(db.list_collection_names()):
        if c.startswith('system.') or c.endswith('.chunks') or db[c].estimated_document_count() > 50000:
            continue
        n = sum(1 for d in db[c].find() if QA_PREFIX in json.dumps(d, default=str))
        if n:
            found[c] = n
    return found


def clean():
    f = _qa_filter()
    for c in sorted(db.list_collection_names()):
        if c.startswith('system.'):
            continue
        n = db[c].count_documents(f)
        if n:
            print(f'  {c}: removing {n} QA record(s)')
            db[c].delete_many(f)
    # djongo cannot run Django's cascade delete (a join), so the QA staff user and its token are removed by id here.
    for u in db.auth_user.find({'username': STAFF}, {'id': 1}):
        for c in ('authtoken_token', 'auth_user_groups', 'auth_user_user_permissions', 'django_admin_log'):
            db[c].delete_many({'user_id': u['id']})
        db.auth_user.delete_one({'_id': u['_id']})
        print('  QA staff user removed')
    try:
        bump_catalog()
    except Exception as e:     # noqa: BLE001
        print('  backend shell unavailable, remove the QA staff user / bump the catalog later:', str(e)[:200])
    left, nested = status(quiet=True), residue()
    staff = db.auth_user.count_documents({'username': STAFF})
    print('left after clean:', left or 'none', '| nested mentions:', nested or 'none', '| QA staff accounts:', staff)
    if STATE.exists():
        STATE.unlink()


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'status'
    {'seed': seed, 'clean': clean, 'status': lambda: (status(), print('nested mentions:', residue() or 'none'))}[cmd]()
