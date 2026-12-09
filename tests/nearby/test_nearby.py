"""Isolated tests for Nearby Connectivity (error paths, caching, filtering). Providers and the cache store are faked:
nothing is sent to Google / OpenStreetMap and nothing is read from or written to the database.

    docker compose cp tests/nearby/test_nearby.py backend:/tmp/ && docker compose exec -T -w /app backend python /tmp/test_nearby.py
"""
import os
import sys
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.getcwd())
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'docker_settings')
import django  # noqa: E402

django.setup()

import requests  # noqa: E402

from RealEstateApp_Api import nearby_places as nb  # noqa: E402
from RealEstateApp_Api import places_config as pc  # noqa: E402
from RealEstateApp_Api import redis_cache as rc  # noqa: E402

LAT, LON = 18.5292922, 73.8742466


class Resp:
    def __init__(self, status, body=None):
        self.status_code, self.body, self.text = status, body, str(body)

    def json(self):
        if self.body is None:
            raise ValueError('not json')
        return self.body


def osm_node(i, dlat, name=None):
    return {'type': 'node', 'id': i, 'lat': LAT + dlat, 'lon': LON, 'tags': {'name': name or f'Place {i}', 'amenity': 'hospital'}}


def conf(key=''):
    return {'key': key, 'enabled': True, 'timeout_seconds': 2, 'max_results': 20, 'source': 'test', 'version': 't'}


class Base(unittest.TestCase):
    key = ''

    def setUp(self):
        nb._l1.clear()
        nb._hits.clear()
        nb._breaker.clear()
        nb._google_blocked.update(until=0.0, version=None)
        self.rows = mock.MagicMock()           # cache writes
        reads = mock.MagicMock()
        reads.__getitem__.return_value.find_one.return_value = None
        for p in (mock.patch.object(nb.NearbyCache, 'objects', self.rows), mock.patch.object(nb, '_db', lambda: reads),
                  mock.patch.object(rc, 'get_json', lambda k: None), mock.patch.object(rc, 'set_json', lambda *a: None),
                  mock.patch.object(rc, '_redis', lambda: None), mock.patch.object(pc, 'get_config', lambda: conf(self.key)),
                  mock.patch.object(pc, 'note', lambda *a: None), mock.patch.object(nb, 'BACKOFF_S', 0.01),
                  mock.patch.object(nb, 'HEDGE_S', 0.2)):
            p.start()
            self.addCleanup(p.stop)

    def post(self, fn):
        p = mock.patch.object(nb._http, 'post', side_effect=fn)
        self.addCleanup(p.stop)
        return p.start()


class Classification(unittest.TestCase):
    def test_google_errors(self):
        def body(message='', reason='', status=''):
            return {'error': {'message': message, 'status': status, 'details': [{'reason': reason}]}}
        self.assertEqual(pc.classify(400, body('API key not valid', 'API_KEY_INVALID')), 'invalid_key')
        self.assertEqual(pc.classify(403, body('Places API (New) has not been used', 'SERVICE_DISABLED')), 'api_not_enabled')
        self.assertEqual(pc.classify(403, body('This API method requires billing', 'BILLING_DISABLED')), 'billing')
        self.assertEqual(pc.classify(403, body('Permission denied on the service.', 'ACCESS_DENIED')), 'key_restricted')
        self.assertEqual(pc.classify(429, body(status='RESOURCE_EXHAUSTED')), 'quota')
        self.assertEqual(pc.classify(503, None), 'provider_error')
        self.assertEqual(pc.classify(400, body('Unsupported types: x')), 'bad_request')


class Google(Base):
    key = 'test-key'

    def test_bad_key_is_not_retried_and_falls_back_to_osm(self):
        calls = []

        def fn(url, **kw):
            calls.append(url)
            if 'googleapis' in url:
                return Resp(400, {'error': {'details': [{'reason': 'API_KEY_INVALID'}]}})
            return Resp(200, {'elements': [osm_node(1, 0.001)]})
        self.post(fn)
        results, meta = nb.search('hospital', LAT, LON, 5)
        self.assertEqual((meta['source'], len(results)), ('osm', 1))
        self.assertEqual(sum('googleapis' in u for u in calls), 1)
        self.assertFalse(nb.google_usable())          # no further requests with a key that cannot work

    def test_google_results_are_not_stored(self):
        self.post(lambda url, **kw: Resp(200, {'places': [{'id': 'a', 'displayName': {'text': 'H'}, 'location': {'latitude': LAT, 'longitude': LON}}]}))
        results, meta = nb.search('hospital', LAT, LON, 5)
        self.assertEqual((meta['source'], results[0]['rating'], results[0]['address']), ('google', None, None))
        self.rows.create.assert_not_called()
        self.assertEqual(len(nb._l1), 0)

    def test_request_shape(self):
        sent = {}

        def fn(url, json=None, headers=None, **kw):
            sent.update(url=url, body=json, headers=headers)
            return Resp(200, {'places': []})
        self.post(fn)
        nb.search('hospital', LAT, LON, 2)
        self.assertTrue(sent['url'].endswith('/places:searchNearby'))
        self.assertEqual(sent['body']['locationRestriction']['circle']['radius'], 2200.0)
        self.assertIn('places.id', sent['headers']['X-Goog-FieldMask'])
        self.assertNotIn(self.key, sent['url'])


class Overpass(Base):
    def test_all_mirrors_fail_once_then_recover(self):
        n = {'calls': 0}

        def fn(url, **kw):
            n['calls'] += 1
            if n['calls'] <= len(nb.OVERPASS_URLS) * (nb.RETRIES + 1):
                return Resp(502)
            return Resp(200, {'elements': [osm_node(1, 0.001)]})
        self.post(fn)
        results, _ = nb.search('hospital', LAT, LON, 5)
        self.assertEqual(len(results), 1)

    def test_failure_is_an_error_not_an_empty_result(self):
        self.post(lambda url, **kw: Resp(502))
        with self.assertRaises(nb.ProviderError) as ctx:
            nb.search('hospital', LAT, LON, 5)
        self.assertEqual(ctx.exception.code, 'provider_unavailable')
        self.rows.create.assert_not_called()

    def test_timeout(self):
        def fn(url, **kw):
            raise requests.Timeout()
        self.post(fn)
        with self.assertRaises(nb.ProviderError):
            nb.search('hospital', LAT, LON, 5)

    def test_slow_lookup_answers_still_loading_then_is_cached(self):
        def fn(url, **kw):
            time.sleep(0.6)
            return Resp(200, {'elements': [osm_node(1, 0.001)]})
        self.post(fn)
        with mock.patch.object(nb, 'REQUEST_WAIT_S', 0.1):
            with self.assertRaises(nb.ProviderError) as ctx:
                nb.search('hospital', LAT, LON, 5)
        self.assertEqual(ctx.exception.code, 'still_loading')
        time.sleep(1.0)
        self.assertEqual(nb.search('hospital', LAT, LON, 5)[1]['cache'], 'hit-memory')

    def test_only_a_few_requests_may_wait_on_a_slow_provider(self):
        def fn(url, **kw):
            time.sleep(1.0)
            return Resp(200, {'elements': []})
        self.post(fn)
        no_hedge = mock.patch.object(nb, 'HEDGE_S', 30)      # one attempt per lookup, nothing left over for later tests
        no_hedge.start()
        self.addCleanup(no_hedge.stop)
        took = []

        def ask(category):
            t0 = time.time()
            try:
                nb.search(category, LAT, LON, 5)
            except nb.ProviderError:
                pass
            took.append(time.time() - t0)
        threads = [threading.Thread(target=ask, args=(c,)) for c in ('bank', 'atm', 'park', 'gym', 'mall', 'hotel')]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(sum(s > 0.8 for s in took), nb.MAX_WAITERS)
        time.sleep(1.5)

    def test_two_mirrors_are_offered_even_when_all_are_cooling_down(self):
        for url in nb.OVERPASS_URLS:
            for _ in range(nb.BREAKER_FAILURES):
                nb._breaker_record(url, False)
        self.assertGreaterEqual(len(nb._mirror_order()), 2)

    def test_no_results(self):
        self.post(lambda url, **kw: Resp(200, {'elements': []}))
        results, meta = nb.search('hospital', LAT, LON, 5)
        self.assertEqual((results, meta['total_found']), ([], 0))

    def test_radius_filter_order_and_reuse(self):
        # ~0.5 km, ~1.6 km, ~4.4 km, ~11 km north
        mock_post = self.post(lambda url, **kw: Resp(200, {'elements': [osm_node(i, d) for i, d in enumerate((0.1, 0.0045, 0.0144, 0.04), 1)]}))
        for radius, expected in ((15, 4), (10, 3), (5, 3), (2, 2), (1, 1)):
            results, _ = nb.search('hospital', LAT, LON, radius)
            self.assertEqual(len(results), expected, radius)
            self.assertEqual([r['distance_m'] for r in results], sorted(r['distance_m'] for r in results))
        self.assertEqual(mock_post.call_count, 1)      # the wider list answers the narrower filters

    def test_cut_off_list_is_not_used_for_a_smaller_radius(self):
        entry = {'radius_km': 15, 'truncated': True, 'source': 'osm', 'places': [{'latitude': LAT + 0.1, 'longitude': LON}]}
        self.assertTrue(nb._usable(entry, LAT, LON, 15))
        self.assertFalse(nb._usable(entry, LAT, LON, 5))

    def test_other_location_does_not_reuse_results(self):
        self.assertNotEqual(nb._ckey('hospital', LAT, LON, 5), nb._ckey('hospital', LAT + 0.01, LON, 5))

    def test_simultaneous_requests_share_one_lookup(self):
        def fn(url, **kw):
            time.sleep(0.1)
            return Resp(200, {'elements': [osm_node(1, 0.001)]})
        mock_post = self.post(fn)
        out = []
        threads = [threading.Thread(target=lambda: out.append(len(nb.search('hospital', LAT, LON, 5)[0]))) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual((out, mock_post.call_count), ([1] * 20, 1))

    def test_rate_limit(self):
        self.post(lambda url, **kw: Resp(200, {'elements': []}))
        with mock.patch.object(nb, 'RATE_PER_MINUTE', 1):
            nb.search('hospital', LAT, LON, 5, client='1.2.3.4')
            with self.assertRaises(nb.ProviderError) as ctx:
                nb.search('bank', LAT, LON, 5, client='1.2.3.4')
        self.assertEqual(ctx.exception.code, 'rate_limited')


class RedisDown(unittest.TestCase):
    def test_unreachable_redis_is_a_miss_not_a_crash(self):
        import redis
        broken = redis.Redis.from_url('redis://127.0.0.1:1/0', socket_connect_timeout=0.2)
        with mock.patch.object(rc, '_redis', lambda: broken), mock.patch.dict(rc._client, {'down_until': 0.0}):
            self.assertIsNone(rc.get_json('x'))
            rc.set_json('x', {}, 5)


class Coordinates(unittest.TestCase):
    def test_validation(self):
        for bad in ((None, None), ('', ''), ('abc', '1'), (0, 0), (91, 10), (18, 181), (18.5, 0)):
            self.assertIsNone(nb._valid_coords(*bad), bad)
        self.assertEqual(nb._valid_coords('18.5', '73.8'), (18.5, 73.8))


if __name__ == '__main__':
    unittest.main(verbosity=2)
