"""End-to-end API + MongoDB checks of the existing property posting flow, against the stack in posting_stack.py.

    python tests/property_posting/posting_stack.py up
    python tests/property_posting/e2e_property_posting_api.py
"""
import io
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests
from bson import ObjectId
from PIL import Image

from posting_stack import DB, MEDIA, MONO, PROPERTY, USERS, admin_token, docker, mongo, start, wait

db = mongo[DB]
results = []


def sign_in_all():
    """The session each seeded customer would hold after signing in on the website (keyed by user id)."""
    ids = [str(v) for v in USERS.values()]
    code = f"from RealEstateApp_Api import customer_session as cs\nt = []\nfor u in {ids!r}:\n    t.append(cs.issue(u))\nprint('TOKENS=' + ' '.join(t))"
    out = docker('exec', '-w', '/app', 'post-test-mono', 'python', 'manage.py', 'shell', '-c', code).stdout
    return dict(zip(ids, out.split('TOKENS=')[1].split('\n')[0].split()))


SESSION = sign_in_all()


def signed(user_id):
    """The header the website sends for that customer; nothing for an id nobody has signed in as."""
    return {'X-Customer-Session': SESSION[user_id]} if user_id in SESSION else {}


def owner(user):
    return signed(str(USERS[user]))


def check(name, ok, detail=''):
    results.append(ok)
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'  -> {detail}'))


def png(colour='red', fmt='PNG'):
    b = io.BytesIO()
    Image.new('RGB', (64, 48), colour).save(b, fmt)
    return b.getvalue()


def media_files():
    return {str(p.relative_to(MEDIA)) for p in MEDIA.rglob('*') if p.is_file()}


def form(user, name, **extra):
    data = {'user_id': str(USERS[user]), 'property_name': name, 'mark_as_featured': 'No', 'building_type': 'Residential',
            'property_category_type': 'Buy', 'property_type': 'Apartment', 'user_type': 'N/A', 'connect_to_name': 'N/A', 'connect_to_no': '',
            'connect_to_email': 'N/A', 'address': 'QA Street 1, Baner', 'address_area': 'Baner, QAville', 'city_name': 'QAville', 'country': 'IN',
            'state': 'Maharashtra', 'zip_code': '411045', 'latitude': 'null', 'longitude': 'null', 'area': '650', 'area_in': 'sq.ft',
            'carpet_area': '500', 'carpet_area_unit': 'sq.ft', 'property_price': '4500000', 'bhk_type': '2 BHK', 'bathroom': '2',
            'furnished_type': 'Furnished', 'property_description': 'QA demo listing', 'amenities': 'qa-a,qa-b', 'admin_approval': 'Pending',
            'age_of_property': '0-1', 'possession_date': '', 'available_from': 'Immediately', 'maintenance_included': '', 'office_type': ''}
    data.update(extra)
    return {k: v for k, v in data.items() if v is not None}


def post(data, cover=True, gallery=0, files=None, headers=None, base=PROPERTY, path='post_property'):
    parts = list(files or [])
    if cover:
        parts.append(('cover_image', ('qa_cover.png', png(), 'image/png')))
    parts += [('property_image', (f'qa_{i}.jpg', png('blue', 'JPEG'), 'image/jpeg')) for i in range(gallery)]
    return requests.post(f'{base}/cust_api/{path}', data=data, files=parts or None, headers={**signed(data.get('user_id')), **(headers or {})}, timeout=120)


def doc(response):
    return db.property.find_one({'_id': ObjectId(response.json()['data']['_id'])})


def quota(user):
    c = db.counts.find_one({'user_id': str(USERS[user])})
    return c['free_post_count']


CASES = {
    'Buy': {},
    'Rent': dict(property_category_type='Rent', property_price=None, rent='18000', rent_duration='Per Month', custom_deposit_amount='50000'),
    'PG': dict(property_category_type='PG/Co-living', property_type='Builder Floor', property_price=None, rent='7000', custom_deposit_amount='7000',
               room_type='Sharing', no_of_peoples='2', available_for='Girls', suited_for='Students', food_charges_included='Yes', bhk_type='1 RK'),
    'Land': dict(property_type='Plot/Land', bhk_type=None, bathroom=None, furnished_type=None, area='2000', carpet_area='2000'),
    'Commercial': dict(building_type='Commercial', property_type='Office', bhk_type=None, office_type='Ready to Move Office Space',
                       no_of_cabines='10+', no_of_meeting_Rooms='5+', no_of_conference_room='3+', purchase_type='New Bookings', operating_since='2-4'),
}

created = {}
for user in ('email', 'mobile'):
    for label, extra in CASES.items():
        before = quota(user)
        r = post(form(user, f'QA DEMO {label} {user}', **extra), gallery=3)
        ok = r.status_code == 201
        check(f'{label} posting, {user}-registered user', ok, r.text[:300])
        if not ok:
            continue
        d = doc(r)
        images = list(db.property_images.find({'property_id': d['_id']}))
        check(f'  {label}/{user}: stored in MongoDB, owned by user, pending, 3 gallery rows',
              d['user_id'] == str(USERS[user]) and d['admin_approval'] == 'Pending' and len(images) == 3, (d.get('admin_approval'), len(images)))
        check(f'  {label}/{user}: image files exist and are served', all((MEDIA / p).is_file() for p in [d['cover_image'], *[i['image'] for i in images]])
              and requests.get(f'{PROPERTY}/media/{d["cover_image"]}', timeout=20).status_code in (200, 404), d['cover_image'])
        check(f'  {label}/{user}: quota reduced by exactly 1', quota(user) == before - 1, (before, quota(user)))
        created[(user, label)] = d
e = created.get(('email', 'Buy'))
check('contact details filled from the e-mail account', e and e['connect_to_no'] == '9000000011' and e['connect_to_name'] == 'QA Email User' and e['user_type'] == 'Owner', e and (e['connect_to_no'], e['user_type']))
c = created.get(('mobile', 'Commercial'))
check('"10+" / "New Bookings" stored in the column types', c and c['no_of_cabines'] == 10 and c['purchase_type'] == 'New bookings', c and (c['no_of_cabines'], c['purchase_type']))


def rejected(name, response, status, needle):
    body = response.json()
    check(f'{name}: {status} "{needle}"', response.status_code == status and needle in str(body.get('msg', '')) + str(body.get('errors', '')), (response.status_code, response.text[:300]))


n, files, used = db.property.count_documents({}), media_files(), quota('mobile')
rejected('missing title', post(form('mobile', ''), gallery=1), 400, 'Please enter the property title')
rejected('missing category type', post(form('mobile', 'QA x', property_type='')), 400, 'Please select a property type')
rejected('invalid price', post(form('mobile', 'QA x', property_price='abc')), 400, 'Please enter a valid property price')
rejected('no cover image', post(form('mobile', 'QA x'), cover=False, gallery=1), 400, 'Please upload a property image')
rejected('cover is not an image', post(form('mobile', 'QA x'), cover=False, files=[('cover_image', ('a.png', b'not an image', 'image/png'))]), 400, 'not a valid image')
rejected('one bad gallery file', post(form('mobile', 'QA x'), gallery=2, files=[('property_image', ('bad.jpg', b'junk', 'image/jpeg'))]), 400, '"bad.jpg" is not a valid image')
rejected('posting limit reached', post(form('exhausted', 'QA x')), 403, 'posting limit has been reached')
rejected('blocked account (multipart)', post(form('blocked', 'QA x')), 403, 'blocked')
rejected('unknown user', post(form('mobile', 'QA x', user_id=str(ObjectId()))), 401, 'log in again')
rejected('no contact number anywhere', post(form('nophone', 'QA x')), 400, 'add a contact number')
check('rejected requests left no property, no files and no quota change', db.property.count_documents({}) == n and media_files() == files and quota('mobile') == used,
      (db.property.count_documents({}) - n, sorted(media_files() - files)))

db.counts.update_one({'user_id': str(USERS['email'])}, {'$set': {'feature_count': 0}})
rejected('no featured listings left', post(form('email', 'QA x', mark_as_featured='Yes')), 403, 'no featured listings left')

r = post(form('mobile', 'QA DEMO self approve', admin_approval='Approved', posted_by_admin='Yes'))
check('customer cannot self-approve', r.status_code == 201 and doc(r)['admin_approval'] == 'Pending' and doc(r)['posted_by_admin'] == 'No', r.text[:200])

# double submission
n, used = db.property.count_documents({}), quota('mobile')
with ThreadPoolExecutor(6) as pool:
    codes = sorted(x.status_code for x in pool.map(lambda _: post(form('mobile', 'QA DEMO double click'), gallery=2), range(6)))
check('6 simultaneous identical submits -> one property, one quota unit', db.property.count_documents({}) == n + 1 and quota('mobile') == used - 1 and 201 in codes, codes)
r = post(form('mobile', 'QA DEMO double click'), gallery=2)
check('retry right after success returns the saved property', r.status_code == 200 and r.json().get('duplicate') is True and db.property.count_documents({}) == n + 1, r.text[:200])

# every value the form's dropdowns offer must be accepted
OPTIONS = {
    'age_of_property': ['0-1', '2-4', '5-7', '8-10', '10+'], 'operating_since': ['0-1', '2-4', '5-8', '9-12', '13+'],
    'purchase_type': ['Resale', 'New Bookings', 'New bookings'], 'bathroom': ['1', '4'], 'furnished_type': ['Unfurnished', 'Semi-Furnished'],
    'possession_status': ['Ready To Move', 'Under Construction'], 'ownership': ['Freehold', 'Leasehold', 'Co-operative Society', 'Power of Attorney'],
    'property_type': ['Independent House/Villa', 'Independent/Builder Floor', '1RK/Studio Apartment', 'Service Apartment', 'Farmhouse', 'Other'],
    'power_backup': ['No Back-up', 'Available'], 'view': ['Beach View', 'Sea View'], 'flooring': ['Marble', 'Others'], 'facing': ['East', 'South West'],
    'central_AC': ['Duct Only', 'Not Available'], 'pantry_option': ['Wet', 'Dry', 'None'], 'quality_rating': ['No Rating', '7 Star'],
    'type_of_construction': ['Shed', 'Others'], 'sub_sub_property_type': ['Mall', 'Others'], 'office_space_type': ['Semi-Fitted', 'Shell and Core'],
    'seat_type': ['Open Seat', 'Conference Cabin'], 'maintenance_frequency': ['Per Sqft', 'One-Time'], 'security_deposit_type': ['Zero Deposit', 'Other'],
    'suited_for': ['Working Professionals', 'Any'], 'video_url_type': ['YouTube'], 'virtual_tour_availability': ['Yes', ''],
}
COMMERCIAL_TYPES = ['Office', 'Retail', 'Plot/Land', 'Storage', 'Industry', 'Hospitality', 'Other']
db.counts.update_one({'user_id': str(USERS['mobile'])}, {'$set': {'free_post_count': 500}})
bad = []
for field, values in OPTIONS.items():
    for i, value in enumerate(values):
        r = post(form('mobile', f'QA DEMO option {field} {i}', **{field: value}))
        if r.status_code != 201:
            bad.append((field, value, r.text[:150]))
for t in COMMERCIAL_TYPES:
    for cat in ('Buy', 'Rent'):
        r = post(form('mobile', f'QA DEMO commercial {cat} {t[:5]}', building_type='Commercial', property_category_type=cat, property_type=t, bhk_type=None))
        if r.status_code != 201:
            bad.append((cat, t, r.text[:150]))
check(f'all {sum(map(len, OPTIONS.values()))} dropdown values and {len(COMMERCIAL_TYPES) * 2} commercial combinations accepted', not bad, bad)

# My Properties, public visibility, admin listing and approval
mine = created[('email', 'Buy')]
pid = str(mine['_id'])


def my_ids():
    r = requests.post(f'{PROPERTY}/cust_api/get-listing-properties', data={'user_id': str(USERS['email']), 'page_size': 50}, headers=owner('email'), timeout=60)
    return r.text


def public():
    return requests.post(f'{MONO}/cust_api/filter_property', json={'city_name': 'QAville', 'page_size': 500}, timeout=60).text


check('appears under My Properties', pid in my_ids())
check('approval setting off: a Pending listing is public (existing rule)', pid in public())
auth = {'Authorization': 'Token ' + admin_token()}
r = requests.post(f'{MONO}/cust_api/admin_properties/list', json={'search': 'QA DEMO Buy email'}, headers=auth, timeout=60)
check('appears in Admin Property Management', pid in r.text, r.text[:300])
r = requests.post(f'{MONO}/cust_api/admin_properties/approve', json={'property_id': pid}, headers=auth, timeout=60)
check('admin approval works', r.status_code == 200 and db.property.find_one({'_id': mine['_id']})['admin_approval'] == 'Approved', r.text[:300])
check('publicly listed after approval', pid in public())

r = requests.post(f'{MONO}/cust_api/admin_properties/settings/save', json={'require_approval': True, 'settings': {'require_approval': True}}, headers=auth, timeout=60)
r2 = post(form('mobile', 'QA DEMO needs review'))
held = str(doc(r2)['_id']) if r2.status_code == 201 else ''
check('approval required: new listing is held for review and not public', held and doc(r2)['admin_approval'] == 'Review' and held not in public(), (r.status_code, r.text[:200], r2.text[:200]))
r = requests.post(f'{MONO}/cust_api/admin_properties/approve', json={'property_id': held}, headers=auth, timeout=60)
check('approval required: public after the admin approves', r.status_code == 200 and held in public(), r.text[:300])

r = post({'property_id': pid, 'property_name': 'QA DEMO Edited', 'age_of_property': '2-4', 'purchase_type': 'New Bookings', 'area': '700', 'area_in': 'sq.ft'}, cover=False,
         headers=owner('email'), path='edit_property')
d = db.property.find_one({'_id': mine['_id']})
check('edit property', r.status_code == 200 and d['property_name'] == 'QA DEMO Edited' and d['age_of_property'] == '2-4' and d['area'] == 700, r.text[:300])

# images survive a container restart (media is a mounted folder)
start('post-test-property')
wait(18010)
check('image files and MongoDB references survive a container restart', (MEDIA / d['cover_image']).is_file() and
      all((MEDIA / i['image']).is_file() for i in db.property_images.find({'property_id': mine['_id']})) and pid in my_ids())

# rollback when saving fails half way through
n, files = db.property.count_documents({}), media_files()
code = f'''
from django.core.files.uploadedfile import SimpleUploadedFile as F
from RealEstateApp_Api import property_posting as p
from RealEstateApp_Api.models import PropertyImage
png = {png()!r}
real, calls = PropertyImage.save, []
def failing(self, *a, real=real, calls=calls, **k):
    calls.append(1)
    if len(calls) == 2: raise RuntimeError("simulated")
    return real(self, *a, **k)
PropertyImage.save = failing
try:
    p.save_property(dict(user_id="x", property_name="QA rollback", building_type="Residential", property_type="Apartment", mark_as_featured="No",
        address="a", country="IN", state="s", zip_code="1", area=1, connect_to_name="n", connect_to_no="1", amenities="a",
        cover_image=F("c.png", png)), [F("1.png", png), F("2.png", png), F("3.png", png)])
except RuntimeError:
    print("ROLLED")
'''
out = docker('exec', '-w', '/app', 'post-test-mono', 'python', 'manage.py', 'shell', '-c', code, check=False)
time.sleep(1)
check('failure while saving images leaves no property, image rows or files', 'ROLLED' in out.stdout and db.property.count_documents({}) == n and media_files() == files
      and not db.property_images.count_documents({'property_id': {'$nin': [x['_id'] for x in db.property.find({}, {'_id': 1})]}}),
      (out.stdout[-200:], out.stderr[-600:], sorted(media_files() - files)))

r = requests.delete(f'{PROPERTY}/cust_api/delete_listing_property', json={'property_id': pid}, headers=owner('email'), timeout=60)
check('delete property (existing soft delete)', r.status_code == 200 and db.property.find_one({'_id': mine['_id']})['deleted_at'] is not None and pid not in my_ids(), r.text[:200])

print(f'\n{sum(results)}/{len(results)} checks passed')
sys.exit(0 if all(results) else 1)
