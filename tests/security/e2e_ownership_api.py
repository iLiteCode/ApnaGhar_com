"""Security tests for server-side authentication and ownership (RealEstateApp_Api/ownership.py) and the contact-detail masking.

    python tests/security/e2e_ownership_api.py

Seeds a TEMPORARY database (ApnaGhar_sectest, dropped afterwards) with QA users and listings, then runs one throwaway container of the
backend image with the code of this checkout mounted over it, and calls the real Django middleware and views in-process. The real
database is only read for the seed's field templates. No server is started, nothing of the running stack is touched, no SMS / e-mail.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1] if len(HERE.parents) > 1 else HERE          # inside the container only HERE is used
DB = 'ApnaGhar_sectest'
IMAGE = os.environ.get('SECTEST_IMAGE', 'apnaghar-backend:latest')


# ====================================================================================================== host side
def host():
    sys.path.insert(0, str(ROOT / 'tests' / 'contact'))
    import contact_stack as stack
    stack.DB = DB
    stack.seed()
    backend = ROOT / 'ApnaGhar-Customer-Backend'
    env = {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false',
           'MEDIA_ROOT': '/tmp/media', 'DJANGO_SECRET_KEY': 'ownership-test-only', 'ALLOWED_HOSTS': '*', 'DEBUG': 'false',
           'MSG91_AUTH_KEY': '', 'TWOFACTOR_API_KEY': '', 'AUTH_EMAIL_HOST': '', 'RAZORPAY_KEY_ID': '', 'RAZORPAY_KEY_SECRET': '',
           'PYTHONDONTWRITEBYTECODE': '1'}
    mounts = [(backend / 'Admin', '/app/Admin'), (backend / 'Api', '/app/Api'), (backend / 'RealEstateApp_Api', '/app/RealEstateApp_Api'),
              (backend / stack.KEY, f'/app/{stack.KEY}'), (HERE, '/sectest')]
    state = {'ids': stack.ids()}
    cmd = ['docker', 'run', '--rm', '-i', '--name', 'ag-sectest', '--memory', '420m', '--cpus', '1.0',
           '--add-host', 'host.docker.internal:host-gateway', '-w', '/app']
    for source, target in mounts:
        cmd += ['-v', f'{source}:{target}:ro']
    for k, v in env.items():
        cmd += ['-e', f'{k}={v}']
    cmd += [IMAGE, 'python', '/sectest/e2e_ownership_api.py', '--inside']
    try:
        done = subprocess.run(cmd, input=json.dumps(state), text=True, encoding='utf-8', errors='replace', timeout=900)
    finally:
        stack.mongo.drop_database(DB)
        print('temporary database dropped:', DB not in stack.mongo.list_database_names())
    sys.exit(done.returncode)


# ====================================================================================================== inside the container
def inside():
    sys.path.insert(0, '/app')
    state = json.load(sys.stdin)
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'docker_settings')
    import django
    django.setup()

    import io
    import logging
    import time
    from unittest import mock

    from bson import ObjectId
    from django.conf import settings
    from django.contrib.auth.models import User as AdminUser
    from django.core import signing
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.db import connection
    from django.test import Client
    from PIL import Image
    from rest_framework.authtoken.models import Token

    from RealEstateApp_Api import customer_session as cs, ownership, rbac

    logging.disable(logging.ERROR)
    assert settings.DATABASES['default']['NAME'] == 'ApnaGhar_sectest', 'refusing to run against anything but the temporary database'
    connection.ensure_connection()
    db = connection.connection

    U, P, PR = state['ids']['users'], state['ids']['properties'], state['ids']['projects']
    SESSION = {name: cs.issue(uid) for name, uid in U.items()}
    staff = AdminUser.objects.create_user('qasecadmin', 'qa.admin@example.invalid', 'Qa!sec-admin-only-1')
    staff.is_staff = staff.is_superuser = True
    staff.save()
    ADMIN = f'Token {Token.objects.create(user=staff).key}'
    client = Client()
    results = []

    def check(name, ok, detail=''):
        results.append(bool(ok))
        print(('PASS  ' if ok else 'FAIL  ') + name + ('' if ok else f'\n      -> {str(detail)[:700]}'), flush=True)

    def call(path, who=None, data=None, method='post', as_json=True, token=None, admin=False, **extra):
        headers = dict(extra)
        if token is not None:
            headers['HTTP_X_CUSTOMER_SESSION'] = token
        elif who:
            headers['HTTP_X_CUSTOMER_SESSION'] = SESSION[who]
        if admin:
            headers['HTTP_AUTHORIZATION'] = ADMIN
        url = path if path.startswith('/') else f'/cust_api/{path}'
        send = getattr(client, method)
        if method == 'get':
            r = send(url, data or {}, **headers)
        elif as_json:
            r = send(url, json.dumps(data or {}), content_type='application/json', **headers)
        else:
            if method == 'post':
                r = send(url, data or {}, **headers)
            else:
                from django.test.client import BOUNDARY, MULTIPART_CONTENT, encode_multipart
                r = send(url, encode_multipart(BOUNDARY, data or {}), content_type=MULTIPART_CONTENT, **headers)
        try:
            body = r.json()
        except ValueError:
            body = {}
        return r.status_code, body if isinstance(body, dict) else {'list': body}

    def png(name='qa.png'):
        buf = io.BytesIO()
        Image.new('RGB', (32, 24), (210, 30, 70)).save(buf, 'PNG')
        return SimpleUploadedFile(name, buf.getvalue(), content_type='image/png')

    def doc(coll, key):
        return db[coll].find_one({'_id': ObjectId(key)})

    def snapshot():
        """Everything these calls could damage, to prove refused calls change nothing."""
        out = {}
        for coll in ('users', 'property', 'project', 'property_images', 'project_images', 'project_properties', 'counts', 'favourite_property',
                     'virtual_tour_schedules', 'purchase_plan_orders', 'offers', 'property_aminities', 'save_search_property'):
            out[coll] = sorted((json.dumps({k: str(v) for k, v in d.items()}, sort_keys=True) for d in db[coll].find()))
        return out

    owner, attacker = U['owner'], U['agent']
    p1, p_pending, pr1 = P['p1'], P['p_pending'], PR['pr1']
    db.property.update_one({'_id': ObjectId(p1)}, {'$set': {'mark_as_featured': 'No'}})
    db.project.update_one({'_id': ObjectId(pr1)}, {'$set': {'mark_as_featured': 'No'}})
    db.project_images.insert_one({'_id': ObjectId('6f0000000000000000000701'), 'project_id': ObjectId(pr1), 'image': 'project_images/qa.png'})
    db.property_images.insert_one({'_id': ObjectId('6f0000000000000000000702'), 'property_id': ObjectId(p1), 'image': 'property_images/qa.png'})
    db.property_aminities.insert_one({'_id': ObjectId('6f0000000000000000000703'), 'user_id': owner, 'amenity_name': 'QA Owner Amenity', 'amenity_icon': 'amenities/qa.png'})
    db.save_search_property.insert_one({'_id': ObjectId('6f0000000000000000000704'), 'user_id': owner})
    fav = db.favourite_property.find_one({'user_id': U['nosub']})
    fav_id = str(fav['_id'])
    PIMG, PRIMG, AMEN, SAVED, TOUR = '6f0000000000000000000702', '6f0000000000000000000701', '6f0000000000000000000703', '6f0000000000000000000704', '6f0000000000000000000601'

    # ---------------------------------------------------------------------------------------------- 1. every route is classified
    from django.urls import get_resolver
    from django.urls.resolvers import URLPattern, URLResolver
    import re as _re
    unclassified = []

    def walk(patterns, prefix):
        for item in patterns:
            if isinstance(item, URLResolver):
                walk(item.url_patterns, prefix + str(item.pattern))
            elif isinstance(item, URLPattern):
                path = _re.sub(r'[\^\$\\]', '', prefix + str(item.pattern))
                if '(?P<format' in path or path.startswith(('admin/', 'media', 'static', 'health')):
                    continue
                norm = rbac.normalise('/' + path)
                cls = getattr(item.callback, 'view_class', None) or getattr(item.callback, 'cls', None)
                writes = [m for m in ('post', 'put', 'patch', 'delete') if cls is not None and hasattr(cls, m)]
                if writes and ownership.classify(norm)[0] is None and rbac.match(norm)[1] not in (True, 'write'):
                    unclassified.append(norm)

    walk(get_resolver().url_patterns, '')
    # anything left is refused for everyone but administrators: only retired or admin-console legacy routes may be here
    retired = {'api/add_about', 'api/add_term', 'api/add_privacy', 'api/add_faq', 'api/add_plan', 'api/update_plan', 'api/delete_plan',
               'api/send_notification', 'api/update_offer_status'}
    left = sorted(set(unclassified) - retired)
    check('every writable route is classified (or admin-locked, or a retired legacy route)', not left, left)

    # ---------------------------------------------------------------------------------------------- 2. signed out: nothing personal, nothing written
    before = snapshot()
    anonymous = [
        ('edit_property', {'property_id': p1, 'property_name': 'HACKED'}, 'post'),
        ('delete_listing_property', {'property_id': p1}, 'delete'),
        ('change_property_status', {'property_id': p1, 'user_id': owner, 'available_status': 'Sold'}, 'post'),
        ('edit_project', {'project_id': pr1, 'project_name': 'HACKED'}, 'post'),
        ('delete_project', {'project_id': pr1}, 'delete'),
        ('add_project_property', {'project_id': pr1}, 'post'),
        ('remove_project_image', {'project_image_id': PRIMG}, 'delete'),
        ('remove_property_image', {'property_image_id': PIMG}, 'delete'),
        ('remove_property_amenity', {'property_amenity_id': AMEN}, 'delete'),
        ('post_property', {'user_id': owner, 'property_name': 'x'}, 'post'),
        ('post_project', {'user_id': owner, 'project_name': 'x'}, 'post'),
        ('add_offer', {'user_id': owner, 'property_id': p1, 'offer_name': 'x'}, 'post'),
        ('edit_profile', {'user_id': owner, 'full_name': 'HACKED'}, 'post'),
        ('get_profile', {'user_id': owner}, 'post'),
        ('delete_user', {'user_id': owner}, 'post'),
        ('auth/contact-mobile', {'user_id': U['nonum'], 'mobile_number': '9800000001', 'country_code': '+91'}, 'post'),
        ('register_user', {'mobile_number': '9700000010', 'country_code': '+91', 'full_name': 'QA Nosub', 'email': 'evil@example.invalid'}, 'post'),
        ('remove_from_favorite', {'favorite_id': fav_id}, 'delete'),
        ('delete_save_search', {'saved_search_id': SAVED}, 'delete'),
        ('get_property_enquiry', {'user_id': owner}, 'post'),
        ('get_virtual_tour_schedule', {'user_id': U['nosub']}, 'post'),
        ('update_tour_status', {'tour_schedule_id': TOUR, 'status': 'Rejected'}, 'post'),
        ('reschedule_virtual_tour', {'tour_schedule_id': TOUR, 'timeslot': '01:00'}, 'post'),
        ('purchase_plan', {'user_id': owner, 'plan_auto_id': '6f0000000000000000000401'}, 'post'),
        ('Plan_purchased_History', {'user_id': U['active']}, 'post'),
        ('add_count', {'user_id': owner, 'paid_view_count': 0}, 'post'),
        ('add_advertisement', {}, 'post'),
        ('update_plan_status', {}, 'post'),
        ('get_profile_by_number', {'mobile_number': '9811122233'}, 'post'),
        ('/api/get_property_enquiries', {'user_id': owner}, 'post'),
        ('/api/add_about', {}, 'post'),
    ]
    for path, data, method in anonymous:
        code, body = call(path, data=data, method=method)
        check(f'signed out: {path} refused', code in (401, 403) and body.get('status') in (0, '0', None), f'{code} {body}')
    code, body = call('get_nri_leads', method='get')
    check('signed out: the list of NRI leads (names, phones) is admin only', code == 401, f'{code} {body}')
    code, body = call('add_property_images', data={'property_id': p1, 'property_image': png()}, as_json=False)
    check('signed out: add_property_images refused', code == 401, f'{code} {body}')
    code, body = call('add_project_images', data={'project_id': pr1, 'project_image': png()}, as_json=False)
    check('signed out: add_project_images refused', code == 401, f'{code} {body}')
    check('signed out: the database is unchanged after all of those', snapshot() == before, 'changed')

    # ---------------------------------------------------------------------------------------------- 3. another customer's session
    before = snapshot()
    other = [
        ('edit_property', {'property_id': p1, 'property_name': 'HACKED'}, 'post'),
        ('edit_property', {'property_id': p1, 'user_id': attacker, 'property_name': 'HACKED'}, 'post'),
        ('delete_listing_property', {'property_id': p1}, 'delete'),
        ('change_property_status', {'property_id': p1, 'user_id': owner, 'available_status': 'Sold'}, 'post'),
        ('change_property_status', {'property_id': p1, 'user_id': attacker, 'available_status': 'Sold'}, 'post'),
        ('edit_project', {'project_id': pr1, 'project_name': 'HACKED'}, 'post'),
        ('delete_project', {'project_id': pr1}, 'delete'),
        ('add_project_property', {'project_id': pr1}, 'post'),
        ('remove_project_image', {'project_image_id': PRIMG}, 'delete'),
        ('remove_property_image', {'property_image_id': PIMG}, 'delete'),
        ('remove_property_amenity', {'property_amenity_id': AMEN}, 'delete'),
        ('post_property', {'user_id': owner, 'property_name': 'x'}, 'post'),
        ('add_offer', {'user_id': attacker, 'property_id': p1, 'offer_name': 'x'}, 'post'),
        ('add_offer', {'user_id': attacker, 'property_id': f"{P['p_agent']},{p1}", 'offer_name': 'x'}, 'post'),
        ('edit_profile', {'user_id': owner, 'full_name': 'HACKED'}, 'post'),
        ('get_profile', {'user_id': owner}, 'post'),
        ('delete_user', {'user_id': owner}, 'post'),
        ('remove_from_favorite', {'favorite_id': fav_id}, 'delete'),
        ('delete_save_search', {'saved_search_id': SAVED}, 'delete'),
        ('get_property_enquiry', {'user_id': owner}, 'post'),
        ('get_virtual_tour_schedule', {'user_id': U['nosub']}, 'post'),
        ('get_virtual_tour_schedule', {'user_id': U['nosub'], 'property_owner_id': attacker}, 'post'),
        ('update_tour_status', {'tour_schedule_id': TOUR, 'status': 'Rejected'}, 'post'),
        ('reschedule_virtual_tour', {'tour_schedule_id': TOUR, 'timeslot': '01:00'}, 'post'),
        ('Plan_purchased_History', {'user_id': U['active']}, 'post'),
        ('add_count', {'user_id': owner, 'paid_view_count': 0}, 'post'),
        ('get_favorite_properties', {'user_id': U['nosub']}, 'post'),
        ('/api/get_property_enquiries', {'user_id': owner}, 'post'),
        ('get_property_details', {'property_id': p1, 'user_id': owner}, 'post'),
        ('add_virtual_tour_schedule', {'user_id': U['nosub'], 'property_owner_id': owner, 'property_id': p1}, 'post'),
    ]
    for path, data, method in other:
        code, body = call(path, who='agent', data=data, method=method)
        check(f'another customer: {path} {sorted(data)[:3]} refused', code in (400, 403, 404) and body.get('code') in
              ('not_owner', 'wrong_account', 'account_required', 'missing_id', 'not_found'), f'{code} {body}')
    code, body = call('add_property_images', who='agent', data={'property_id': p1, 'property_image': png()}, as_json=False)
    check('another customer: add_property_images refused', code == 403 and body.get('code') == 'not_owner', f'{code} {body}')
    code, body = call('add_project_images', who='agent', data={'project_id': pr1, 'project_image': png()}, as_json=False)
    check('another customer: add_project_images refused', code == 403 and body.get('code') == 'not_owner', f'{code} {body}')
    check("another customer: nothing of the owner's changed", snapshot() == before, 'changed')

    # ---------------------------------------------------------------------------------------------- 4. tricks against the check itself
    before = snapshot()
    code, body = call(f'/cust_api/edit_profile?user_id={attacker}', who='agent', data={'user_id': owner, 'full_name': 'HACKED'})
    check('own id in the address but another id in the body: refused', code == 403, f'{code} {body}')
    code, body = call('edit_profile', who='agent', data={'user_id': [attacker, owner], 'full_name': 'HACKED'})
    check('a list of ids is refused', code == 403, f'{code} {body}')
    code, body = call('edit_profile', who='agent', data={'user_id': attacker, 'full_name': 'HACKED', 'profile_image': png()}, as_json=False)
    check('own id with an ordinary file upload passes', code == 200, f'{code} {body}')
    db.users.update_one({'_id': ObjectId(attacker)}, {'$set': {'full_name': 'QA Agent'}})
    code, body = call('get_favorite_properties', who='agent', data={'user_id': SimpleUploadedFile(U['nosub'], b'x')}, as_json=False)
    check('an id smuggled in as a file name is refused', code == 400 and body.get('code') == 'invalid_request', f'{code} {body}')
    r = client.post('/cust_api/get_profile', json.dumps({'user_id': owner}), content_type='*/*', HTTP_X_CUSTOMER_SESSION=SESSION['agent'])
    check('a wildcard content type cannot slip past the check', r.status_code == 415, f'{r.status_code}')
    r = client.post('/cust_api/get_profile.json', json.dumps({'user_id': owner}), content_type='application/json')
    check('a .json suffix does not avoid the check', r.status_code in (401, 404), f'{r.status_code}')
    with mock.patch('django.core.signing.time.time', return_value=time.time() - cs.MAX_AGE - 3600):
        expired = cs.issue(owner)
    forged = signing.dumps({'u': owner}, key='not-the-server-key', salt=cs.SALT, compress=False)
    for label, token in (('expired', expired), ('forged', forged), ('garbage', 'abc'), ('empty', '')):
        code, body = call('get_profile', data={'user_id': owner}, token=token)
        check(f'{label} session refused', code == 401 and body.get('code') == 'session_required', f'{code} {body}')
    for name, wanted in (('blocked', 'account_blocked'), ('deleted', 'account_unavailable')):
        code, body = call('get_profile', who=name, data={'user_id': U[name]})
        check(f'{name} account refused', code == 403 and body.get('code') == wanted, f'{code} {body}')
    old = SESSION['featured']
    db.users.update_one({'_id': ObjectId(U['featured'])}, {'$set': {'sessions_revoked_at': __import__('datetime').datetime.utcnow() + __import__('datetime').timedelta(seconds=2)}})
    code, body = call('get_profile', data={'user_id': U['featured']}, token=old)
    check('a session revoked by the administrator is refused', code == 401, f'{code} {body}')
    check('tricks: nothing of the owner changed', doc('users', owner)['full_name'] == 'QA Owner', doc('users', owner)['full_name'])

    # ---------------------------------------------------------------------------------------------- 5. the owner can do their own work
    code, body = call('get_profile', who='owner', data={'user_id': owner})
    check('owner reads own profile (own number and e-mail shown)', code == 200 and body['data']['mobile_number'] == '9811122233' and body['data']['email'] == 'qa.owner@example.invalid', f'{code} {body}')
    code, body = call('edit_property', who='owner', data={'property_id': p1, 'property_name': 'QA Renamed'})
    check('owner edits own listing', code == 200 and doc('property', p1)['property_name'] == 'QA Renamed', f'{code} {body}')
    code, body = call('edit_property', who='owner', data={'property_id': p_pending, 'admin_approval': 'Approved', 'user_id': owner,
                                                        'verification_status': 'Verified', 'deleted_at': '2030-01-01', 'posted_by_admin': 'Yes'})
    row = doc('property', p_pending)
    check('owner cannot approve, verify or delete through the edit form', code == 200 and row['admin_approval'] == 'Pending' and row.get('posted_by_admin') != 'Yes'
          and not row.get('deleted_at') and row.get('verification_status') != 'Verified', f'{code} {body} {row.get("admin_approval")}')
    code, body = call('edit_property', who='owner', data={'property_id': p1, 'mark_as_featured': 'Yes'})
    check('featuring without a featured balance is refused', code == 403 and body.get('code') == 'feature_limit_reached', f'{code} {body}')
    db.counts.update_one({'user_id': owner}, {'$set': {'feature_count': 1}})
    code, body = call('edit_property', who='owner', data={'property_id': p1, 'mark_as_featured': 'Yes'})
    check('featuring with a balance works and uses it', code == 200 and doc('property', p1)['mark_as_featured'] == 'Yes'
          and db.counts.find_one({'user_id': owner})['feature_count'] == 0, f'{code} {body}')
    db.counts.update_one({'user_id': owner}, {'$set': {'feature_count': 1}})
    code, body = call('edit_property', who='owner', data={'property_id': p1, 'mark_as_featured': 'Yes', 'property_name': 'QA Renamed'})
    check('editing an already featured listing uses no further credit', code == 200
          and db.counts.find_one({'user_id': owner})['feature_count'] == 1, f'{code} {body}')

    db.counts.update_one({'user_id': owner}, {'$set': {'mark_as_developer_count': 0}})
    code, body = call('edit_project', who='owner', data={'project_id': pr1, 'mark_as_featured': 'Yes'})
    check('featuring a project without a balance is refused', code == 403 and body.get('code') == 'feature_limit_reached', f'{code} {body}')
    db.counts.update_one({'user_id': owner}, {'$set': {'mark_as_developer_count': 1}})
    code, body = call('edit_project', who='owner', data={'project_id': pr1, 'mark_as_featured': 'Yes'})
    check('featuring a project with a balance works and uses it', code == 200 and doc('project', pr1)['mark_as_featured'] == 'Yes'
          and db.counts.find_one({'user_id': owner})['mark_as_developer_count'] == 0, f'{code} {body}')
    code, body = call('add_property_images', who='owner', data={'property_id': p1, 'property_image': png()}, as_json=False)
    check('owner adds a photo to own listing', code == 201 and db.property_images.count_documents({'property_id': ObjectId(p1)}) == 2, f'{code} {body}')
    code, body = call('remove_property_image', who='owner', data={'property_image_id': PIMG}, method='delete')
    check('owner removes own photo', code == 200 and doc('property_images', PIMG) is None, f'{code} {body}')
    code, body = call('change_property_status', who='owner', data={'property_id': p1, 'user_id': owner, 'available_status': 'Sold'})
    check('owner changes own availability', code == 200, f'{code} {body}')
    code, body = call('delete_listing_property', who='owner', data={'property_id': P['r9']}, method='delete')
    check('owner deletes own listing (soft delete)', code == 200 and doc('property', P['r9']).get('deleted_at'), f'{code} {body}')
    code, body = call('edit_project', who='owner', data={'project_id': pr1, 'project_name': 'QA Project Renamed', 'admin_approval': 'Approved'})
    check('owner edits own project', code == 200 and doc('project', pr1)['project_name'] == 'QA Project Renamed', f'{code} {body}')
    code, body = call('add_project_images', who='owner', data={'project_id': pr1, 'project_image': png()}, as_json=False)
    check('owner adds a project photo', code == 201, f'{code} {body}')
    code, body = call('remove_project_image', who='owner', data={'project_image_id': PRIMG}, method='delete')
    check('owner removes a project photo', code == 200 and doc('project_images', PRIMG) is None, f'{code} {body}')
    code, body = call('post_project', who='owner', data={'user_id': owner, 'project_name': 'x'})
    check('posting a project with no balance left is refused', code == 403 and body.get('code') == 'limit_reached', f'{code} {body}')
    db.counts.update_one({'user_id': owner}, {'$set': {'upcoming_project_count': 1, 'paid_post_count': 2}})
    code, body = call('post_project', who='owner', data={'user_id': owner, 'project_name': 'x'})
    check('with a balance the request reaches the form checks', code not in (401, 403), f'{code} {body}')
    code, body = call('post_property', who='owner', data={'user_id': owner, 'property_name': 'x'})
    check('owner reaches the property form checks', code == 400 and 'errors' in body, f'{code} {body}')
    code, body = call('edit_profile', who='owner', data={'user_id': owner, 'full_name': 'QA Owner', 'city': 'QA City'})
    check('owner edits own profile', code == 200, f'{code} {body}')
    code, body = call('add_to_favorite', who='owner', data={'user_id': owner, 'property_id': P['p2']})
    check('owner adds a favourite', code in (200, 201) and db.favourite_property.count_documents({'user_id': owner}) == 1, f'{code} {body}')
    mine = str(db.favourite_property.find_one({'user_id': owner})['_id'])
    code, body = call('get_favorite_properties', who='owner', data={'user_id': owner})
    check('owner reads own favourites', code == 200, f'{code} {body}')
    code, body = call('remove_from_favorite', who='owner', data={'favorite_id': mine}, method='delete')
    check('owner removes own favourite', code == 200, f'{code} {body}')
    code, body = call('update_tour_status', who='nosub', data={'tour_schedule_id': TOUR, 'status': 'Accepted'})
    check('the visitor cannot accept their own tour', code == 403, f'{code} {body}')
    code, body = call('get_virtual_tour_schedule', who='nosub', data={'user_id': U['nosub']})
    check('the visitor sees their tours', code == 200, f'{code} {body}')
    code, body = call('get_property_enquiry', who='owner', data={'user_id': owner})
    check('owner reads own leads', code in (200, 204), f'{code} {body}')
    code, body = call('my_properties_search', who='owner', data={'user_id': owner, 'search_keyword': 'QA'})
    check('owner lists own properties', code == 200, f'{code} {body}')
    code, body = call('my_properties_search', who='owner', data={})
    check('"my properties" without an account id lists nothing', code == 400, f'{code} {body}')
    code, body = call('remove_property_amenity', who='owner', data={'property_amenity_id': AMEN}, method='delete')
    check('owner removes own amenity', code == 200 and doc('property_aminities', AMEN) is None, f'{code} {body}')

    # ---------------------------------------------------------------------------------------------- 6. administrators are unaffected
    code, body = call('edit_property', admin=True, data={'property_id': p_pending, 'admin_approval': 'Approved'})
    check('admin approves through the same endpoint', code == 200 and doc('property', p_pending)['admin_approval'] == 'Approved', f'{code} {body}')
    code, body = call('get_profile', admin=True, data={'user_id': owner})
    check('admin reads a customer profile', code == 200 and body['data']['email'] == 'qa.owner@example.invalid', f'{code} {body}')
    code, body = call('get_profile', data={'user_id': owner}, HTTP_AUTHORIZATION='Token 0000000000000000000000000000000000000000')
    check('a made-up admin token is refused', code == 401, f'{code} {body}')

    # ---------------------------------------------------------------------------------------------- 7. public pages still work, contacts hidden
    public = [('filter_property', {}), ('get_property_details', {'property_id': p1}), ('get_property_details', {'property_id': p1, 'user_id': 'null'}),
              ('get_home_data', {'user_id': 'null'}), ('agent_property_list', {'user_id': owner}), ('all_project_list', {}),
              ('get_project_details', {'project_id': pr1}), ('get_property_images', {'property_id': p1}), ('get_amenities', {}),
              ('search_location', {}), ('get_recommended_properties', {}), ('get_featured_property', {})]
    leaks = []
    for path, data in public:
        code, body = call(path, data=data)
        text = json.dumps(body)
        check(f'signed out: {path} still works', code in (200, 204), f'{code} {str(body)[:300]}')
        leaks += [f'{path}: {value}' for value in ('qa.owner@example.invalid', '9811122233', '9876543210') if value in text]
    check('signed out: no owner e-mail or phone number in any public answer', not leaks, leaks[:8])
    code, body = call('get_property_details', who='owner', data={'property_id': p1, 'user_id': owner})
    text = json.dumps(body)
    check('the owner still sees own listing contact details', 'qa.owner@example.invalid' in text and '9876543210' in text, text[:400])
    code, body = call('get_property_details', who='agent', data={'property_id': p1, 'user_id': attacker})
    text = json.dumps(body)
    check('another customer does not see them', code == 200 and 'qa.owner@example.invalid' not in text and '9876543210' not in text, text[:400])
    code, body = call('add_nri_leads', data={'name': 'QA', 'email': 'qa.lead@example.invalid', 'phone': '9700000099', 'city': 'x', 'message': 'x'})
    check('the public NRI form is still open', code not in (401, 403), f'{code} {body}')
    code, body = call('user_login', data={'mobile_number': '9700000010', 'country_code': '+91', 'otp': '000000'})
    check('sign-in is still open (wrong OTP is answered by the sign-in itself)', body.get('code') not in ('auth_required', 'session_required'), f'{code} {body}')

    print(f'\n{sum(results)}/{len(results)} passed')
    sys.exit(0 if all(results) else 1)


if __name__ == '__main__':
    inside() if '--inside' in sys.argv else host()
