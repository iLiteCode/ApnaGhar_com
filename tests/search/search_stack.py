"""Isolated stack for the homepage search tests: the real search / project service images against a TEMPORARY database.

    python tests/search/search_stack.py up      # create database ApnaGhar_searchtest, seed it, start three containers
    python tests/search/search_stack.py down    # remove the containers and drop the temporary database

The real database is only read (schema metadata and one record of each kind used as a field template). The containers get no Redis,
Kafka or SMTP settings, so nothing they do can reach the running site.
"""
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import requests
from bson import ObjectId
from pymongo import MongoClient

SOURCE, DB = 'ApnaGhar', 'ApnaGhar_searchtest'
mongo = MongoClient('mongodb://localhost:27017/')
CONTAINERS = {'srch-test-search': ('apnaghar/search:dev', 18001), 'srch-test-project': ('apnaghar/project:dev', 18002),
              'srch-test-mono': ('apnaghar-backend:latest', 18000)}
OWNER, BUILDER = ObjectId(), ObjectId()
L, CR = 100000, 10000000
KEY = 'houzza-customer-app-firebase-adminsdk-aa5pa-e421ee356a.json'      # mounted exactly as compose does; the services import it at start
KEY_PATH = Path(__file__).resolve().parents[2] / 'ApnaGhar-Customer-Backend' / KEY


def template(coll, strip):
    doc = mongo[SOURCE][coll].find_one({'deleted_at': None}) or mongo[SOURCE][coll].find_one()
    doc.pop('_id')
    for k in doc:
        if any(s in k for s in strip):
            doc[k] = ''
    return doc


PRIVATE = ('connect_to', 'image', 'video', 'logo', 'brochure', 'email', 'mobile', 'token', 'otp', 'description')


def seed():
    mongo.drop_database(DB)
    src, db = mongo[SOURCE], mongo[DB]
    for coll in ('__schema__', 'django_content_type', 'auth_permission', 'django_migrations'):
        docs = list(src[coll].find())
        if docs:
            db[coll].insert_many(docs)
    for coll in ('auth_user', 'auth_group', 'authtoken_token'):
        for name, ix in src[coll].index_information().items():
            if name != '_id_':
                db[coll].create_index(ix['key'], name=name, unique=ix.get('unique', False))
    now = datetime.utcnow()
    user = template('users', PRIVATE)
    db.users.insert_many([{**user, '_id': OWNER, 'full_name': 'Test Owner', 'status': 'Verified', 'mobile_number': '9000000001', 'email': 'owner@example.invalid'},
                          {**user, '_id': BUILDER, 'full_name': 'Zenith Buildcon', 'status': 'Verified', 'mobile_number': '9000000002', 'email': 'builder@example.invalid'}])

    base = template('property', PRIVATE)

    def prop(name, cat, building, ptype, city, area, price=None, rent=None, **extra):
        doc = {**base, '_id': ObjectId(), 'user_id': str(OWNER), 'property_name': name, 'property_category_type': cat, 'building_type': building,
               'property_type': ptype, 'city_name': city, 'address_area': f'{area}, {city}', 'address': f'{area}, {city}', 'near_landmark': '',
               'property_price': price, 'rent': rent, 'admin_approval': 'Approved', 'deleted_at': None, 'office_type': '', 'bhk_type': '',
               'furnished_type': '', 'available_for': '', 'room_type': '', 'no_of_peoples': '', 'developer': '', 'mark_as_featured': 'No',
               'latitude': 18.5, 'longitude': 73.8, 'created_at': now, 'updated_at': now}
        doc.update(extra)
        return doc

    pg = lambda *a, **k: prop(a[0], 'PG/Co-living', 'Residential', 'Apartment', a[1], a[2], rent=a[3], **k)
    db.property.insert_many([
        prop('QA Buy Flat Baner', 'Buy', 'Residential', 'Apartment', 'Pune', 'Baner', price=45 * L, bhk_type='2 BHK'),
        prop('QA Buy Villa Kharadi', 'Buy', 'Residential', 'Independent House/Villa', 'Pune', 'Kharadi', price=int(1.5 * CR), bhk_type='4 BHK'),
        prop('QA Buy Floor Andheri', 'Buy', 'Residential', 'Independent/Builder Floor', 'Mumbai', 'Andheri', price=80 * L, bhk_type='3 BHK'),
        prop('QA Pending Flat Baner', 'Buy', 'Residential', 'Apartment', 'PUNE', 'Baner', price=46 * L, bhk_type='2 BHK', admin_approval='Pending'),
        prop('QA HIDDEN Deleted', 'Buy', 'Residential', 'Apartment', 'Pune', 'Baner', price=45 * L, deleted_at=now),
        prop('QA HIDDEN Rejected', 'Buy', 'Residential', 'Apartment', 'Pune', 'Baner', price=45 * L, admin_approval='Rejected'),
        prop('QA Rent Furnished Baner', 'Rent', 'Residential', 'Apartment', 'Pune', 'Baner', rent=15000.0, furnished_type='Furnished', bhk_type='2 BHK'),
        prop('QA Rent Bare Wakad', 'Rent', 'Residential', 'Independent House/Villa', 'Pune', 'Wakad', rent=30000.0, furnished_type='Unfurnished', bhk_type='3 BHK'),
        pg('QA PG Girls Double', 'Pune', 'Kothrud', 7000.0, available_for='Girls', room_type='Sharing', no_of_peoples='2'),
        pg('QA PG Men Private', 'Pune', 'Hinjawadi', 9000.0, available_for='Single Men', room_type='Private'),
        pg('QA PG Boys Triple', 'Pune', 'Kothrud', 4500.0, available_for='Boys', room_type='Sharing', no_of_peoples='3'),
        prop('QA Plot Residential', 'Buy', 'Residential', 'Plot/Land', 'Pune', 'Lohegaon', price=20 * L),
        prop('QA Plot Commercial', 'Buy', 'Commercial', 'Plot/Land', 'Pune', 'Chakan', price=60 * L, office_type='Commercial Land/Inst. Land'),
        prop('QA Plot Farm', 'Buy', 'Commercial', 'Plot/Land', 'Pune', 'Mulshi', price=8 * L, office_type='Agricultural/Farm Land'),
        prop('QA Plot Industrial Legacy', 'Commercial Buy', 'Commercial', 'Plot/Land', 'Pune', 'Talegaon', price=2 * CR, office_type='Industrial Lands/Plots'),
        prop('QA Office Sale', 'Buy', 'Commercial', 'Office', 'Pune', 'Baner', price=90 * L),
        prop('QA Showroom Sale', 'Buy', 'Commercial', 'Retail', 'Pune', 'Camp', price=2 * CR, office_type='Commercial Showrooms'),
        prop('QA Factory Sale', 'Buy', 'Commercial', 'Industry', 'Pune', 'Chakan', price=4 * CR, office_type='Factory'),
        prop('QA Shop Rent', 'Rent', 'Commercial', 'Retail', 'Pune', 'Camp', rent=40000.0, office_type='Commercial Shops'),
        prop('QA Warehouse Lease Legacy', 'Commercial Lease', 'Commercial', 'Storage', 'Pune', 'Chakan', rent=150000.0, office_type='Ware House'),
    ])

    proj = template('project', PRIVATE)

    def project(name, building, city, area, price='', **extra):
        doc = {**proj, '_id': ObjectId(), 'user_id': str(OWNER), 'project_name': name, 'building_type': building, 'city_name': city,
               'address_area': f'{area}, {city}', 'address': f'{area}, {city}', 'near_landmark': '', 'average_project_price': price, 'developer': '',
               'possession_status': 'Ready To Move', 'construction_status': '', 'launch_date': None, 'admin_approval': 'Approved', 'deleted_at': None,
               'mark_as_featured': 'No', 'created_at': now, 'updated_at': now}
        doc.update(extra)
        return doc

    skyline = project('QA Skyline Heights', 'Residential', 'Pune', 'Baner', developer='Skyline Developers', possession_status='Under Construction')
    db.project.insert_many([
        skyline,
        project('QA Trade Square', 'Commercial', 'Mumbai', 'Andheri', str(3 * CR), user_id=str(BUILDER)),
        project('QA Future Greens', 'Residential', 'Pune', 'Kharadi', str(90 * L), possession_status='', construction_status='New Launch',
                launch_date=now + timedelta(days=200)),
        project('QA HIDDEN Pending Project', 'Residential', 'Pune', 'Baner', str(50 * L), admin_approval='Pending'),
        project('QA HIDDEN Rejected Project', 'Residential', 'Pune', 'Baner', str(50 * L), admin_approval='Rejected'),
        project('QA HIDDEN Deleted Project', 'Residential', 'Pune', 'Baner', str(50 * L), deleted_at=now),
    ])
    unit = template('project_properties', PRIVATE)
    db.project_properties.insert_many([{**unit, '_id': ObjectId(), 'project_id': skyline['_id'], 'price': float(p), 'created_at': now, 'updated_at': now}
                                       for p in (55 * L, 75 * L)])


def docker(*args, check=True):
    p = subprocess.run(['docker', *args], capture_output=True, text=True, encoding='utf-8', errors='replace')
    assert not check or p.returncode == 0, p.stderr[-2000:]
    return p


def up():
    seed()
    for name, (image, port) in CONTAINERS.items():
        docker('rm', '-f', name, check=False)
        env = {'MONGO_URI': 'mongodb://host.docker.internal:27017/', 'MONGO_DB': DB, 'REDIS_URL': '', 'EVENTS_ENABLED': 'false',
               'DJANGO_SECRET_KEY': 'search-test-only', 'ALLOWED_HOSTS': '*', 'CORS_ALLOWED_ORIGINS': 'http://localhost:4000', 'DEBUG': 'false'}
        docker('run', '-d', '--name', name, '--add-host', 'host.docker.internal:host-gateway', '-p', f'127.0.0.1:{port}:8000',
               '-v', f'{KEY_PATH}:/app/{KEY}:ro',
               *[x for k, v in env.items() for x in ('-e', f'{k}={v}')], image)
    for name, (_, port) in CONTAINERS.items():
        for _ in range(90):
            try:
                requests.get(f'http://localhost:{port}/', timeout=3)
                break
            except requests.RequestException:
                time.sleep(2)
        else:
            raise SystemExit(f'{name} did not start:\n' + docker('logs', '--tail', '40', name).stderr)
    print('test stack ready')


def down():
    for name in CONTAINERS:
        docker('rm', '-f', name, check=False)
    mongo.drop_database(DB)
    print('test stack removed;', DB in mongo.list_database_names() and 'DATABASE STILL PRESENT' or 'temporary database dropped')


if __name__ == '__main__':
    {'up': up, 'down': down}[sys.argv[1]]()
