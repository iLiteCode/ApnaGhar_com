"""Isolated tests of the homepage autocomplete: made-up rows in memory only, no database access.

    docker compose cp tests/search/test_autocomplete.py search:/tmp/ && docker compose exec -T -w /app search python /tmp/test_autocomplete.py
"""
import os
import sys
import unittest
from unittest import mock

from bson import ObjectId

sys.path.insert(0, os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'docker_settings')
import django  # noqa: E402

django.setup()

from RealEstateApp_Api import search_options as so  # noqa: E402


def prop(name, cat='Buy', ptype='Apartment', bhk='2 BHK', city='Pune', area='Wakad, Pune', building='Residential', approval='Approved', **extra):
    return {'_id': ObjectId(), 'property_name': name, 'property_category_type': cat, 'property_type': ptype, 'bhk_type': bhk,
            'city_name': city, 'address_area': area, 'building_type': building, 'admin_approval': approval, 'deleted_at': None, **extra}


def proj(name, city='Pune', area='Hinjewadi, Pune', approval='Approved', developer='Acme Builders', **extra):
    return {'_id': ObjectId(), 'project_name': name, 'city_name': city, 'address_area': area, 'building_type': 'Residential',
            'admin_approval': approval, 'deleted_at': None, 'developer': developer, **extra}


class FakeCollection:
    def __init__(self, rows):
        self.rows = rows

    def find(self, query, projection):
        def ok(row):
            return all(row.get(k) in v['$in'] if isinstance(v, dict) else row.get(k) == v for k, v in query.items())
        return [{k: v for k, v in r.items() if k == '_id' or k in projection} for r in self.rows if ok(r)]


class Autocomplete(unittest.TestCase):
    def setUp(self):
        self.properties = [
            prop('Green Nest', bhk='1 BHK'), prop('Green Nest', bhk='1 BHK'),      # two real listings with the same name
            prop('Blue Court', cat='Rent', bhk='1 BHK'),
            prop('Corner Office', ptype='Office', bhk='', building='Commercial'),
            prop('Open Acre', ptype='Plot/Land', bhk=''),
            prop('Waiting One', approval='Pending'), prop('Refused One', approval='Disapproved'),
            prop('Removed One', deleted_at='2026-01-01'), prop('Hidden One', approval='Blocked'),
        ]
        self.projects = [proj('Skyline Heights'), proj('Pending Towers', approval='Pending')]
        tables = {so.Property._meta.db_table: FakeCollection(self.properties), so.Project._meta.db_table: FakeCollection(self.projects),
                  so.User._meta.db_table: FakeCollection([]),
                  so.ProjectProperty._meta.db_table: FakeCollection([{'_id': ObjectId(), 'project_id': self.projects[0]['_id'], 'bhk_type': b}
                                                                     for b in ('2 BHK', '3 BHK')])}
        p = mock.patch.object(so, '_db', lambda: tables)
        p.start()
        self.addCleanup(p.stop)

    def labels(self, q):
        return [s['label'] for s in so.autocomplete(q)]

    def test_under_three_characters(self):
        for q in ('', 'P', 'Pu', '  a  '):
            self.assertEqual(so.autocomplete(q), [], q)

    def test_city_gives_searches_of_every_category(self):
        got = {s['label']: s['category'] for s in so.autocomplete('pUn')}
        for label, category in (('1 BHK in Pune', 'Buy'), ('1 BHK for Rent in Pune', 'Rent'), ('Commercial Office in Pune', 'Commercial'),
                                ('Residential Plot in Pune', 'Plot'), ('New Projects in Pune', 'Projects')):
            self.assertEqual(got.get(label), category, got)
        self.assertLessEqual(len(got), 10)

    def test_filters_carried_by_a_search(self):
        item = next(s for s in so.autocomplete('pun') if s['label'] == '1 BHK for Rent in Pune')
        self.assertEqual((item['id'], item['type_keys'], item['bhk_keys'], item['city']), ('', ['flat'], ['1'], 'Pune'))

    def test_partial_bhk(self):
        found = so.autocomplete('1 B')
        self.assertTrue(found)
        self.assertTrue(all(s['bhk'].startswith('1') for s in found), found)

    def test_project_unit_configurations(self):
        self.assertIn('Skyline Heights – Hinjewadi', self.labels('3 bhk'))

    def test_never_non_public(self):
        for q in ('one', 'pun', 'towers', 'wakad'):
            for s in so.autocomplete(q):
                for word in ('Waiting', 'Refused', 'Removed', 'Hidden', 'Pending Towers'):
                    self.assertNotIn(word, s['label'])
        self.assertEqual(so.autocomplete('waiting'), [])

    def test_project_name_and_builder(self):
        for q in ('skyl', 'acme'):
            found = [s for s in so.autocomplete(q) if s['id']]
            self.assertEqual([(s['label'], s['category'], s['id']) for s in found],
                             [('Skyline Heights – Hinjewadi', 'Projects', str(self.projects[0]['_id']))], q)

    def test_locality(self):
        labels = self.labels('hinje')
        self.assertIn('New Projects in Hinjewadi', labels)
        self.assertIn('Skyline Heights – Hinjewadi', labels)
        self.assertIn('1 BHK in Wakad', self.labels('waka'))
        self.assertNotIn('1 BHK in Wakad', self.labels('pun'))       # the city already matched

    def test_distinct_records_are_not_merged_but_searches_are(self):
        found = so.autocomplete('green nest')
        self.assertEqual(len({s['id'] for s in found if s['id']}), 2)
        self.assertEqual(self.labels('pun').count('1 BHK in Pune'), 1)

    def test_nothing_and_odd_input(self):
        for q in ('zzzz', '(((', '.*+', '$where'):
            self.assertEqual(so.autocomplete(q), [], q)

    def test_project_id_filter(self):
        class P:
            def __init__(self, i):
                self._id, self.user_id = i, ''
        rows = [P('a'), P('b')]
        self.assertEqual(so.filter_projects(rows, {}), rows)
        with mock.patch.object(so, '_low', lambda v: ''):
            self.assertEqual([p._id for p in so.filter_projects(rows, {'project_id': 'b'}) if p], ['b'])


if __name__ == '__main__':
    unittest.main(verbosity=1)
