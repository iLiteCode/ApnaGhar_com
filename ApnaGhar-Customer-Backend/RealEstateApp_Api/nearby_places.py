"""
Nearby Connectivity for the Property Details page and (ProjectNearbyAPIView, bottom of file) the Project Details page.

POST /cust_api/get_nearby_places  { property_id, category, radius_km [, latitude, longitude] }

* The search always uses the coordinates stored on the PROPERTY record. A client may also send latitude/longitude,
  but they must agree with the record, so this endpoint cannot be used as a free "search anywhere" proxy.
* Providers (NEARBY_PROVIDERS, default "google,overpass"): Google Places API (New) when GOOGLE_PLACES_API_KEY is set,
  OpenStreetMap (Overpass, several mirrors raced with a short hedge delay) otherwise or when Google fails.
* Results are cached in-process (L1) and in MongoDB `nearby_cache` (L2, shared by every replica). The cache stores the
  provider's raw places; distances are recomputed for each request from the property's own coordinates, and a larger
  cached radius is reused for a smaller one.
* Distances are straight-line (haversine). No travel time / road distance is returned: no routing provider is configured.
* Nothing is invented: a field the provider did not return is null.
"""
import hashlib
import json
import logging
import math
import os
import re
import threading
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import timedelta

import requests
from bson import ObjectId
from cachetools import TTLCache
from django.utils.timezone import now
from rest_framework import status as http
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import NearbyCache, Project, Property

log = logging.getLogger('nearby')

# --------------------------------------------------------------------------------------------------
# configuration (environment)
# --------------------------------------------------------------------------------------------------
def _env(name, default=''):
    """Environment value; an unset OR empty variable (docker compose passes unset ones as "") gives the default."""
    value = os.environ.get(name, '').strip()
    return value if value else default


PROVIDERS = [p.strip().lower() for p in _env('NEARBY_PROVIDERS', 'google,overpass').split(',') if p.strip()]
GOOGLE_KEY = _env('GOOGLE_PLACES_API_KEY')
# Ordered: the FIRST is the primary, the rest are fallbacks tried one at a time (never in parallel).
# Defaults were chosen by measurement (see the report); maps.mail.ru answered 504 / timeouts and is not used.
OVERPASS_URLS = [u.strip() for u in _env(
    'OVERPASS_URLS',
    'https://overpass.openstreetmap.fr/api/interpreter,https://overpass-api.de/api/interpreter,'
    'https://overpass.kumi.systems/api/interpreter',
).split(',') if u.strip()]
USER_AGENT = _env('NEARBY_USER_AGENT', 'ApnaGhar-Nearby/1.0')
CONNECT_TIMEOUT_S = float(_env('NEARBY_CONNECT_TIMEOUT', '3'))
PROVIDER_TIMEOUT_S = float(_env('NEARBY_READ_TIMEOUT', _env('NEARBY_PROVIDER_TIMEOUT', '12')))   # read timeout per attempt
RETRIES = int(_env('NEARBY_RETRIES', '1'))                      # extra attempts on the SAME mirror, only for quick transient errors
BACKOFF_S = float(_env('NEARBY_BACKOFF_S', '0.5'))              # exponential: 0.5 s, 1 s, 2 s ...
BREAKER_FAILURES = int(_env('NEARBY_BREAKER_FAILURES', '2'))    # consecutive failures that put a mirror on cooldown
BREAKER_COOLDOWN_S = float(_env('NEARBY_BREAKER_COOLDOWN', '60'))
DEADLINE_S = float(_env('NEARBY_DEADLINE', '30'))                   # background work on the providers may take this long
REQUEST_WAIT_S = float(_env('NEARBY_REQUEST_WAIT', '18'))           # a browser request waits at most this long
CACHE_TTL_S = int(_env('NEARBY_CACHE_TTL_SECONDS', str(3 * 86400)))
EMPTY_TTL_S = int(_env('NEARBY_EMPTY_CACHE_TTL_SECONDS', str(86400)))
L1_TTL_S = 900
CELL_DECIMALS = 3                  # ~110 m grid; the fetch radius gets a margin for it
CELL_MARGIN_KM = 0.2
RADIUS_OPTIONS = (1, 2, 5, 10, 15)
OVERPASS_CAP = 400                 # elements requested per Overpass query

_l1 = TTLCache(maxsize=2000, ttl=L1_TTL_S)
_l1_lock = threading.Lock()
_flight_locks = {}
_flight_guard = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix='nearby')            # single upstream attempts
_work_pool = ThreadPoolExecutor(max_workers=16, thread_name_prefix='nearby-work')  # whole provider lookups (own pool: no nested-wait deadlock)
_work = {}                                                                         # cache key -> running lookup (shared by every waiter)
_work_guard = threading.Lock()
_upstream = threading.BoundedSemaphore(10)   # Google: at most 10 requests at once per process
# Public Overpass servers allow only a couple of simultaneous queries per client IP and throttle the rest, so we queue
# our own requests instead of flooding them (the wait counts towards the request deadline).
_overpass_slots = threading.BoundedSemaphore(int(_env('NEARBY_OVERPASS_CONCURRENCY', '3')))


class ProviderError(Exception):
    def __init__(self, provider, message, retryable=True):
        super().__init__(f'{provider}: {message}')
        self.provider, self.retryable = provider, retryable


# --------------------------------------------------------------------------------------------------
# category registry
# --------------------------------------------------------------------------------------------------
def _name_re(pattern):
    return re.compile(pattern, re.I)


_METRO_TXT = _name_re(r'metro|subway')
_SUBURBAN_TXT = _name_re(r'suburban|local|commuter|emu|mrts')
_IT_NAME_OSM = ('IT Park|I\\.T\\. Park|Tech Park|Technology Park|Techpark|Tech Hub|Tech City|Software Park|Software Technology|'
                'Infotech|Info Park|Infopark|Cyber City|Cyber Park|Cybercity|Knowledge Park|IT SEZ|IT Hub|IT City|Tech Centre|Tech Center')
_IT_NAME_RE = _name_re(r'\b(i\.?t\.?|tech|technology|techno|software|info|infotech|cyber|knowledge)\s*(park|parks|city|hub|sez|campus|centre|center|tower|towers)\b'
                       r'|\b(techpark|infopark|cybercity|infotech)\b|\bit\s*sez\b')
_BUSINESS_NAME_OSM = 'Business Park|Business Hub|Business Centre|Business Center|Business Bay|Corporate Park|Corporate Tower|Trade Centre|Trade Center|Commercial Complex|Commercial Hub'
_BUSINESS_NAME_RE = _name_re(r'business\s*(park|hub|centre|center|bay)|corporate\s*(park|tower)|trade\s*(centre|center)|commercial\s*(complex|hub)')
_SOFTWARE_NAME_OSM = 'software|technolog|infotech|infosys|systems|solutions|labs|softech|digital'
_HUB_NAME_RE = _name_re(r'(plaza|complex|centre|center|tower|towers|hub|mall|market|chambers|arcade|square|business|trade|corporate)')


def _is_metro(t):
    modes = ('subway', 'light_rail', 'monorail')
    is_station = t.get('railway') in ('station', 'halt') or (
        t.get('public_transport') == 'station' and (t.get('subway') == 'yes' or t.get('light_rail') == 'yes'))
    # A metro line's stop position (railway=stop + subway=yes) stands for a station whose own object may be missing;
    # when both exist they are merged by name + proximity.
    is_stop = t.get('railway') == 'stop' and (t.get('subway') == 'yes' or t.get('station') in modes)
    if not (is_station or is_stop):
        return False
    text = ' '.join(str(t.get(k, '')) for k in ('network', 'operator', 'name', 'name:en', 'brand'))
    return t.get('station') in modes or any(t.get(m) == 'yes' for m in modes) or bool(_METRO_TXT.search(text))


def _is_suburban(t):
    text = ' '.join(str(t.get(k, '')) for k in ('network', 'operator', 'name', 'name:en', 'service'))
    return bool(_SUBURBAN_TXT.search(text)) or t.get('service') == 'commuter'


# Each entry:
#   osm      : Overpass selectors (an `(around:R,lat,lon)` clause is appended to each)
#   keep     : optional python filter on the OSM tags
#   google   : {"types": [...]} -> searchNearby, or {"text": "..."} -> searchText (types Google does not have)
#   max_km   : largest radius we search for this category (dense categories are capped so the result is meaningful)
#   floor_km : smallest radius (airports are never 1 km away)
CATEGORIES = {
    # ---- Metro + public transport
    'metro': dict(label='Metro Stations', group='transit', limit=30, dedupe_m=400, max_km=15,
                  osm=['nwr["railway"~"^(station|halt)$"]', 'nwr["public_transport"="station"]["subway"="yes"]',
                       'nwr["public_transport"="station"]["light_rail"="yes"]', 'nwr["railway"="stop"]["subway"="yes"]'],
                  keep=_is_metro, google={'types': ['subway_station', 'light_rail_station']}),
    'bus_stop': dict(label='Bus Stops', group='transit', limit=40, dedupe_m=60, max_km=5,
                     osm=['node["highway"="bus_stop"]'], google={'types': ['bus_stop']}),
    'railway_station': dict(label='Railway Stations', group='transit', limit=30, dedupe_m=300, max_km=15,
                            osm=['nwr["railway"="station"]'], keep=lambda t: not _is_metro(t), google={'types': ['train_station']}),
    'local_train': dict(label='Local Train Stations', group='transit', limit=30, dedupe_m=300, max_km=15,
                        osm=['nwr["railway"~"^(station|halt)$"]'], keep=lambda t: not _is_metro(t) and _is_suburban(t),
                        google={'text': 'local train station'}),
    'airport': dict(label='Airports', group='transit', limit=10, dedupe_m=1500, max_km=60, floor_km=50,
                    osm=['nwr["aeroway"="aerodrome"]["iata"]'], google={'types': ['airport']}),
    'bus_terminal': dict(label='Bus Terminals', group='transit', limit=20, dedupe_m=250, max_km=15,
                         osm=['nwr["amenity"="bus_station"]'], google={'types': ['bus_station']}),
    # ---- Education
    'school': dict(label='Schools', group='education', limit=40, dedupe_m=100, max_km=15,
                   osm=['nwr["amenity"="school"]'], google={'types': ['school']}),
    'college': dict(label='Colleges', group='education', limit=30, dedupe_m=150, max_km=15,
                    osm=['nwr["amenity"="college"]'], google={'text': 'college'}),
    'university': dict(label='Universities', group='education', limit=20, dedupe_m=300, max_km=15,
                       osm=['nwr["amenity"="university"]'], google={'types': ['university']}),
    'coaching': dict(label='Coaching Institutes', group='education', limit=30, dedupe_m=100, max_km=15,
                     osm=['nwr["amenity"~"^(prep_school|training)$"]'],
                     google={'text': 'coaching institute'}),
    # ---- Healthcare
    'hospital': dict(label='Hospitals', group='education', limit=30, dedupe_m=150, max_km=15,
                     osm=['nwr["amenity"="hospital"]', 'nwr["healthcare"="hospital"]'], google={'types': ['hospital']}),
    'clinic': dict(label='Clinics', group='education', limit=40, dedupe_m=80, max_km=10,
                   osm=['nwr["amenity"~"^(clinic|doctors)$"]', 'nwr["healthcare"~"^(clinic|doctor)$"]'], google={'types': ['doctor']}),
    'pharmacy': dict(label='Medical Stores', group='education', limit=40, dedupe_m=60, max_km=10,
                     osm=['nwr["amenity"="pharmacy"]', 'nwr["healthcare"="pharmacy"]'], google={'types': ['pharmacy']}),
    'emergency': dict(label='Emergency Services', group='education', limit=30, dedupe_m=150, max_km=15,
                      osm=['nwr["amenity"~"^(fire_station|police)$"]', 'nwr["emergency"="ambulance_station"]'],
                      google={'types': ['fire_station', 'police']}),
    # ---- IT and business
    # OSM: only cheap indexed tags are queried (a name regex over every object times out on Overpass);
    # the name test runs here in Python. Coverage of IT / business parks in OSM is thin: Google fills the gap.
    'it_park': dict(label='IT Parks', group='lifestyle', limit=30, dedupe_m=500, max_km=15,
                    osm=['way["landuse"="industrial"]["name"]', 'nwr["office"="it"]["name"]'],
                    keep=lambda t: bool(_IT_NAME_RE.search(f"{t.get('name', '')} {t.get('name:en', '')}")),
                    google={'text': 'IT park'}),
    'software_company': dict(label='Software Companies', group='lifestyle', limit=30, dedupe_m=100, max_km=10,
                             osm=['nwr["office"="it"]["name"]'],
                             google={'text': 'software company'}),
    'business_park': dict(label='Business Parks', group='lifestyle', limit=30, dedupe_m=300, max_km=15,
                          osm=['way["landuse"="industrial"]["name"]', 'nwr["office"="company"]["name"]'],
                          keep=lambda t: bool(_BUSINESS_NAME_RE.search(f"{t.get('name', '')} {t.get('name:en', '')}")),
                          google={'text': 'business park'}),
    'corporate_office': dict(label='Corporate Offices', group='lifestyle', limit=30, dedupe_m=80, max_km=10,
                             osm=['nwr["office"~"^(company|corporate)$"]["name"]'], google={'text': 'corporate office'}),
    'commercial_hub': dict(label='Commercial Hubs', group='lifestyle', limit=30, dedupe_m=300, max_km=15,
                           osm=['way["building"="commercial"]["name"]'],
                           keep=lambda t: bool(_HUB_NAME_RE.search(f"{t.get('name', '')} {t.get('name:en', '')}")),
                           google={'text': 'commercial hub'}),
    # ---- Shopping and entertainment
    'mall': dict(label='Malls', group='lifestyle', limit=30, dedupe_m=300, max_km=15,
                 osm=['nwr["shop"="mall"]'], google={'types': ['shopping_mall']}),
    'market': dict(label='Markets', group='lifestyle', limit=30, dedupe_m=150, max_km=15,
                   osm=['nwr["amenity"="marketplace"]'], google={'text': 'market'}),
    'supermarket': dict(label='Supermarkets', group='lifestyle', limit=40, dedupe_m=80, max_km=10,
                        osm=['nwr["shop"="supermarket"]'], google={'types': ['supermarket']}),
    'restaurant': dict(label='Restaurants', group='lifestyle', limit=40, dedupe_m=40, max_km=5,
                       osm=['nwr["amenity"="restaurant"]'], google={'types': ['restaurant']}),
    'cinema': dict(label='Cinemas', group='lifestyle', limit=30, dedupe_m=150, max_km=15,
                   osm=['nwr["amenity"="cinema"]'], google={'types': ['movie_theater']}),
    'entertainment': dict(label='Entertainment Centers', group='lifestyle', limit=30, dedupe_m=150, max_km=15,
                          osm=['nwr["leisure"~"^(amusement_arcade|bowling_alley|miniature_golf|water_park|escape_game)$"]',
                               'nwr["tourism"~"^(theme_park|zoo|aquarium)$"]', 'nwr["amenity"~"^(theatre|arts_centre|nightclub)$"]'],
                          google={'types': ['amusement_park', 'bowling_alley']}),
    # ---- Other important places
    'bank': dict(label='Banks', group='other', limit=40, dedupe_m=40, max_km=10,
                 osm=['nwr["amenity"="bank"]'], google={'types': ['bank']}),
    'atm': dict(label='ATMs', group='other', limit=40, dedupe_m=30, max_km=5,
                osm=['nwr["amenity"="atm"]'], google={'types': ['atm']}),
    'petrol_pump': dict(label='Petrol Pumps', group='other', limit=30, dedupe_m=60, max_km=10,
                        osm=['nwr["amenity"="fuel"]'], google={'types': ['gas_station']}),
    'park': dict(label='Parks', group='other', limit=30, dedupe_m=100, max_km=10,
                 osm=['nwr["leisure"="park"]'], google={'types': ['park']}),
    'garden': dict(label='Gardens', group='other', limit=30, dedupe_m=100, max_km=10,
                   osm=['nwr["leisure"="garden"]["name"]'], google={'text': 'garden'}),
    'religious': dict(label='Religious Places', group='other', limit=40, dedupe_m=40, max_km=5,
                      osm=['nwr["amenity"="place_of_worship"]'], google={'types': ['hindu_temple', 'mosque', 'church', 'sikh_temple']}),
}


# --------------------------------------------------------------------------------------------------
# geometry
# --------------------------------------------------------------------------------------------------
def haversine_m(lat1, lon1, lat2, lon2):
    r = 6371008.8
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _norm_name(name):
    return re.sub(r'\b(station|stop|road|rd|marg|school|hospital)\b|[^a-z0-9]+', ' ', name.lower()).strip()


# --------------------------------------------------------------------------------------------------
# provider: OpenStreetMap / Overpass
# --------------------------------------------------------------------------------------------------
def _osm_query(cfg, lat, lon, radius_m):
    around = f'(around:{int(radius_m)},{lat:.6f},{lon:.6f})'
    body = ';'.join(f'{sel}{around}' for sel in cfg['osm'])
    return f'[out:json][timeout:{max(int(PROVIDER_TIMEOUT_S) - 2, 5)}];({body};);out center tags {OVERPASS_CAP};'


class AttemptError(ProviderError):
    """One failed attempt on one mirror. kind: timeout | overload | network | http | invalid | fatal"""

    def __init__(self, kind, message):
        super().__init__('overpass', message)
        self.kind = kind


_breaker = {}                      # mirror url -> {'fails': consecutive failures, 'open_until': epoch seconds}
_breaker_lock = threading.Lock()


def _mirror_order():
    """Configured order, but a mirror that just failed repeatedly is skipped until its cooldown is over.
    If EVERY mirror is cooling down, the one that recovers first is tried anyway (never a permanent lockout)."""
    now_s = time.time()
    with _breaker_lock:
        ready = [u for u in OVERPASS_URLS if _breaker.get(u, {}).get('open_until', 0) <= now_s]
        if ready:
            return ready
        return sorted(OVERPASS_URLS, key=lambda u: _breaker.get(u, {}).get('open_until', 0))[:1]


def _breaker_record(url, ok):
    with _breaker_lock:
        st = _breaker.setdefault(url, {'fails': 0, 'open_until': 0})
        if ok:
            st['fails'], st['open_until'] = 0, 0
        else:
            st['fails'] += 1
            if st['fails'] >= BREAKER_FAILURES:
                st['open_until'] = time.time() + BREAKER_COOLDOWN_S
                log.warning('overpass mirror on cooldown for %.0fs after %d failures: %s', BREAKER_COOLDOWN_S, st['fails'], url)


def _overpass_attempt(url, query):
    """One request to one mirror. Validates the HTTP status AND the body; returns the elements list."""
    host = url.split('/')[2]
    try:
        with _overpass_slots:
            r = requests.post(url, data={'data': query}, headers={'User-Agent': USER_AGENT},
                              timeout=(CONNECT_TIMEOUT_S, PROVIDER_TIMEOUT_S))
    except requests.Timeout:
        raise AttemptError('timeout', f'{host}: timed out')
    except requests.RequestException as e:
        raise AttemptError('network', f'{host}: {type(e).__name__}')
    if r.status_code in (429, 500, 502, 503, 504):
        raise AttemptError('http', f'{host}: HTTP {r.status_code}')
    if r.status_code != 200:
        raise AttemptError('fatal', f'{host}: HTTP {r.status_code} {r.text[:120]!r}')     # e.g. 400 = our query is wrong
    try:
        data = r.json()
    except ValueError:
        raise AttemptError('invalid', f'{host}: response is not JSON')
    if not isinstance(data, dict) or not isinstance(data.get('elements'), list):
        raise AttemptError('invalid', f'{host}: response has no "elements" list')
    if re.search(r'timed out|out of memory|too many requests|rate_limit', str(data.get('remark', '')), re.I):
        raise AttemptError('overload', f'{host}: {str(data["remark"])[:80]}')              # partial / empty because the server gave up
    return data['elements']


def _overpass(query):
    """Controlled strategy: mirrors are tried ONE AT A TIME in the configured order.
    * quick transient failures (HTTP 429/5xx, connection errors) are retried once on the same mirror after an
      exponential backoff;
    * a slow failure (read timeout / server-side timeout) is NOT retried: we move to the next mirror;
    * a mirror that failed BREAKER_FAILURES times in a row is skipped for BREAKER_COOLDOWN_S;
    * the whole thing stops at DEADLINE_S, and a 4xx (our own query is wrong) is never retried anywhere."""
    deadline = time.time() + DEADLINE_S
    errors = []
    for url in _mirror_order():
        for attempt in range(RETRIES + 1):
            if time.time() >= deadline:
                break
            t0 = time.time()
            try:
                elements = _overpass_attempt(url, query)
                _breaker_record(url, True)
                if errors:
                    log.info('overpass ok on %s after %d failed attempt(s) elsewhere', url.split('/')[2], len(errors))
                return elements
            except AttemptError as e:
                errors.append(str(e))
                log.warning('overpass attempt failed kind=%s attempt=%d/%d ms=%d %s', e.kind, attempt + 1, RETRIES + 1,
                            (time.time() - t0) * 1000, e)
                if e.kind == 'fatal':
                    raise ProviderError('overpass', str(e), retryable=False)
                _breaker_record(url, False)
                if e.kind in ('http', 'network') and attempt < RETRIES and time.time() + BACKOFF_S * 2 ** attempt < deadline:
                    time.sleep(BACKOFF_S * 2 ** attempt)        # quick failure: one more try on this mirror after a pause
                    continue
                break                                           # slow / invalid / retries used up: next mirror
    raise ProviderError('overpass', '; '.join(errors[-4:]) or 'no mirror available before the deadline')


def _osm_address(t):
    parts = [t.get('addr:housename'), ' '.join(x for x in (t.get('addr:housenumber'), t.get('addr:street')) if x) or None,
             t.get('addr:suburb') or t.get('addr:neighbourhood'), t.get('addr:city') or t.get('addr:town') or t.get('addr:village'),
             t.get('addr:postcode')]
    text = ', '.join(p for p in parts if p)
    return text or t.get('addr:full') or None


def _osm_places(cfg, elements):
    out, seen_ids = [], set()
    for el in elements:
        oid = (el.get('type'), el.get('id'))      # one OSM object can match two selectors of a union
        if oid in seen_ids:
            continue
        seen_ids.add(oid)
        t = el.get('tags') or {}
        if cfg.get('keep') and not cfg['keep'](t):
            continue
        lat = el.get('lat', (el.get('center') or {}).get('lat'))
        lon = el.get('lon', (el.get('center') or {}).get('lon'))
        name = str(t.get('name:en') or t.get('name') or t.get('brand') or t.get('operator') or '').strip()[:120]
        if lat is None or lon is None or not name:
            continue
        website = t.get('website') or t.get('contact:website') or t.get('url')
        out.append({
            'place_id': f"osm:{el.get('type', 'n')[0]}{el.get('id')}", 'name': name, 'latitude': float(lat), 'longitude': float(lon),
            'address': _osm_address(t), 'phone': t.get('phone') or t.get('contact:phone') or t.get('mobile'),
            'website': website, 'rating': None, 'rating_count': None, 'open_status': None,
            'opening_hours': t.get('opening_hours'), 'maps_url': None,
        })
    return out, len(elements) >= OVERPASS_CAP


def _fetch_osm(cfg, lat, lon, radius_km):
    elements = _overpass(_osm_query(cfg, lat, lon, radius_km * 1000))
    places, truncated = _osm_places(cfg, elements)
    return places, truncated


# --------------------------------------------------------------------------------------------------
# provider: Google Places API (New)  (used only when GOOGLE_PLACES_API_KEY is set)
# --------------------------------------------------------------------------------------------------
_G_FIELDS = ','.join('places.' + f for f in (
    'id', 'displayName', 'formattedAddress', 'location', 'rating', 'userRatingCount', 'nationalPhoneNumber',
    'internationalPhoneNumber', 'websiteUri', 'currentOpeningHours.openNow', 'googleMapsUri'))


def _google_place(p):
    loc = p.get('location') or {}
    name = ((p.get('displayName') or {}).get('text') or '').strip()
    if 'latitude' not in loc or 'longitude' not in loc or not name:
        return None
    open_now = (p.get('currentOpeningHours') or {}).get('openNow')
    return {
        'place_id': f"g:{p.get('id')}", 'name': name[:120], 'latitude': float(loc['latitude']), 'longitude': float(loc['longitude']),
        'address': p.get('formattedAddress'), 'phone': p.get('nationalPhoneNumber') or p.get('internationalPhoneNumber'),
        'website': p.get('websiteUri'), 'rating': p.get('rating'), 'rating_count': p.get('userRatingCount'),
        'open_status': None if open_now is None else ('open' if open_now else 'closed'), 'opening_hours': None,
        'maps_url': p.get('googleMapsUri'),
    }


def _fetch_google(cfg, lat, lon, radius_km):
    spec = cfg.get('google')
    if not spec:
        raise ProviderError('google', 'category has no Google mapping', retryable=False)
    circle = {'center': {'latitude': lat, 'longitude': lon}, 'radius': float(min(radius_km * 1000, 50000))}
    headers = {'X-Goog-Api-Key': GOOGLE_KEY, 'X-Goog-FieldMask': _G_FIELDS, 'Content-Type': 'application/json'}
    if 'types' in spec:
        url = 'https://places.googleapis.com/v1/places:searchNearby'
        body = {'includedTypes': spec['types'], 'maxResultCount': 20, 'rankPreference': 'DISTANCE',
                'locationRestriction': {'circle': circle}, 'regionCode': 'IN'}
    else:
        url = 'https://places.googleapis.com/v1/places:searchText'
        body = {'textQuery': spec['text'], 'maxResultCount': 20, 'rankPreference': 'DISTANCE',
                'locationBias': {'circle': circle}, 'regionCode': 'IN'}
    try:
        with _upstream:
            r = requests.post(url, json=body, headers=headers, timeout=(3, PROVIDER_TIMEOUT_S))
    except requests.RequestException as e:
        raise ProviderError('google', type(e).__name__)
    if r.status_code != 200:
        msg = ''
        try:
            msg = (r.json().get('error') or {}).get('status', '')
        except ValueError:
            pass
        raise ProviderError('google', f'HTTP {r.status_code} {msg}'.strip(), retryable=r.status_code >= 500 or r.status_code == 429)
    raw = r.json().get('places', [])
    places = [x for x in (_google_place(p) for p in raw) if x]
    return places, len(raw) >= 20


# --------------------------------------------------------------------------------------------------
# cache (L1 memory + L2 MongoDB), coalescing of simultaneous misses
# --------------------------------------------------------------------------------------------------
def _cell(lat, lon):
    return f'{round(lat, CELL_DECIMALS):.{CELL_DECIMALS}f},{round(lon, CELL_DECIMALS):.{CELL_DECIMALS}f}'


def _ckey(category, lat, lon, radius_km):
    return f'{category}|{_cell(lat, lon)}|{radius_km}'


def _cache_get(key):
    with _l1_lock:
        hit = _l1.get(key)
    if hit is not None:
        return hit, 'memory'
    try:
        row = NearbyCache.objects.filter(cache_key=key).first()
    except Exception as e:     # noqa: BLE001 - the cache must never break the request
        log.warning('cache read failed: %s', e)
        return None, None
    if not row or row.expires_at <= now():
        return None, None
    try:
        entry = json.loads(row.payload)
    except ValueError:
        return None, None
    with _l1_lock:
        _l1[key] = entry
    return entry, 'database'


def _cache_put(key, entry, ttl_s):
    with _l1_lock:
        _l1[key] = entry
    try:
        NearbyCache.objects.filter(cache_key=key).delete()
        NearbyCache.objects.create(cache_key=key, payload=json.dumps(entry), source=entry.get('source', ''),
                                   expires_at=now() + timedelta(seconds=ttl_s))
        if int(time.time()) % 50 == 0:    # now and then drop expired rows
            NearbyCache.objects.filter(expires_at__lt=now()).delete()
    except Exception as e:     # noqa: BLE001
        log.warning('cache write failed: %s', e)


def _usable(entry, lat, lon, radius_km):
    """A cached entry can answer `radius_km` if it covered at least that radius and was not cut off before reaching it."""
    if entry['radius_km'] < radius_km:
        return False
    if not entry.get('truncated'):
        return True
    far = max((haversine_m(lat, lon, p['latitude'], p['longitude']) for p in entry['places']), default=0) / 1000
    return far >= radius_km


def _flight_lock(key):
    with _flight_guard:
        return _flight_locks.setdefault(key, threading.Lock())


def _fetch_from_providers(category, cfg, lat, lon, radius_km):
    errors = []
    for name in PROVIDERS:
        if name == 'google' and not GOOGLE_KEY:
            continue
        t0 = time.time()
        try:
            places, truncated = (_fetch_google if name == 'google' else _fetch_osm)(cfg, lat, lon, radius_km + CELL_MARGIN_KM)
            ms = int((time.time() - t0) * 1000)
            log.info('provider ok category=%s radius=%s provider=%s ms=%s raw=%s', category, radius_km, name, ms, len(places))
            return {'places': places, 'radius_km': radius_km, 'truncated': truncated,
                    'source': 'google' if name == 'google' else 'osm', 'fetched_at': now().isoformat(), 'provider_ms': ms}
        except ProviderError as e:
            errors.append(str(e))
            log.warning('provider failed category=%s radius=%s %s (%d ms)', category, radius_km, e, (time.time() - t0) * 1000)
        except Exception as e:     # noqa: BLE001
            errors.append(f'{name}: {type(e).__name__}')
            log.exception('provider crashed category=%s provider=%s', category, name)
    raise ProviderError('all', '; '.join(errors) or 'no provider configured')


def _work_fetch(key, category, cfg, lat, lon, eff):
    """Runs in the background: ask the providers, then store the answer. Keeps going after the request that
    started it gave up, so the user's retry (or the next visitor) is served from the cache."""
    try:
        entry = _fetch_from_providers(category, cfg, lat, lon, eff)
        _cache_put(key, entry, CACHE_TTL_S if entry['places'] else EMPTY_TTL_S)
        return entry
    finally:
        try:
            from django.db import connections
            connections.close_all()      # this is not a request thread: release its DB connection
        except Exception:                # noqa: BLE001
            pass


def _await_fetch(key, category, cfg, lat, lon, eff):
    with _work_guard:                    # identical simultaneous misses share ONE lookup
        fut = _work.get(key)
        if fut is None:
            fut = _work_pool.submit(_work_fetch, key, category, cfg, lat, lon, eff)
            _work[key] = fut
            fut.add_done_callback(lambda f, k=key: _work.pop(k, None))
    try:
        return fut.result(timeout=REQUEST_WAIT_S)
    except FutureTimeout:
        raise ProviderError('all', f'still loading after {REQUEST_WAIT_S:.0f}s; the lookup continues in the background')


def search(category, lat, lon, radius_km):
    """-> (results, meta). Raises ProviderError when no provider could answer and nothing usable is cached."""
    cfg = CATEGORIES[category]
    eff = min(max(radius_km, cfg.get('floor_km', 0)), cfg['max_km'])
    tiers = [r for r in RADIUS_OPTIONS if r >= eff]
    if cfg.get('floor_km') or eff not in RADIUS_OPTIONS:
        tiers = sorted(set(tiers + [eff]))
    cache_state, entry = 'miss', None
    for tier in tiers:                      # same radius first, then any larger cached radius
        e, where = _cache_get(_ckey(category, lat, lon, tier))
        if e and _usable(e, lat, lon, eff):
            entry, cache_state = e, f'hit-{where}'
            break
    if entry is None:
        key = _ckey(category, lat, lon, eff)
        e, where = _cache_get(key)
        if e and _usable(e, lat, lon, eff):
            entry, cache_state = e, f'hit-{where}'
        else:
            entry = _await_fetch(key, category, cfg, lat, lon, eff)
            cache_state = 'miss'
    # distances from the property's own coordinates; filter / sort / de-duplicate
    items = []
    for p in entry['places']:
        d = haversine_m(lat, lon, p['latitude'], p['longitude'])
        if d <= eff * 1000:
            items.append({**p, 'distance_m': round(d), 'distance_km': round(d / 1000, 2)})
    items.sort(key=lambda x: x['distance_m'])
    kept = []
    for it in items:
        n = _norm_name(it['name'])
        if any(_norm_name(k['name']) == n and haversine_m(k['latitude'], k['longitude'], it['latitude'], it['longitude']) <= cfg['dedupe_m'] for k in kept):
            continue
        kept.append(it)
    total_found = len(kept)
    kept = kept[:cfg['limit']]
    for it in kept:
        it['category'] = category
        it['travel_time_min'] = None      # no routing provider configured: never estimated
    meta = {'total_found': total_found, 'limit': cfg['limit'], 'radius_km': eff, 'source': entry['source'], 'cache': cache_state, 'fetched_at': entry['fetched_at'],
            'provider_ms': entry.get('provider_ms')}
    return kept, meta


# --------------------------------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------------------------------
def _coords_of(prop):
    try:
        lat, lon = float(prop.latitude), float(prop.longitude)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or (lat == 0 and lon == 0):
        return None
    return lat, lon


def _reject(request, code, message, http_status, **extra):
    """4xx answer + a log line that says WHY (parameters included), so rejected requests are never silent."""
    d = request.data
    log.warning('nearby rejected code=%s status=%s params={property_id=%r category=%r radius_km=%r lat=%r lon=%r}',
                code, http_status, d.get('property_id'), d.get('category'), d.get('radius_km'), d.get('latitude'), d.get('longitude'))
    return Response({'success': False, 'status': 0, 'error': {'code': code, 'message': message, **extra}}, status=http_status)


class GetNearbyPlacesAPIView(APIView):
    def post(self, request):
        t0 = time.time()
        d = request.data
        pid = str(d.get('property_id') or '').strip()
        category = str(d.get('category') or '').strip()
        if category not in CATEGORIES:
            return _reject(request, 'invalid_category', 'Unknown category.', 400, allowed=sorted(CATEGORIES))
        try:
            radius = int(float(d.get('radius_km', 5)))
        except (TypeError, ValueError):
            radius = 0
        if radius not in RADIUS_OPTIONS:
            return _reject(request, 'invalid_radius', f'radius_km must be one of {list(RADIUS_OPTIONS)}.', 400)
        if not ObjectId.is_valid(pid):
            return _reject(request, 'invalid_property', 'A valid property_id is required.', 400)
        prop = Property.objects.filter(_id=ObjectId(pid), deleted_at__isnull=True).first()
        if not prop:
            return _reject(request, 'property_not_found', 'Property not found.', 404)
        coords = _coords_of(prop)
        if not coords:
            return _reject(request, 'no_coordinates', 'This property has no usable map coordinates.', 422)
        lat, lon = coords
        coords_ignored = False
        # Optional client coordinates are only informational (within ~100 m of the record they are fine).
        try:
            if d.get('latitude') not in (None, '') and d.get('longitude') not in (None, ''):
                if haversine_m(lat, lon, float(d['latitude']), float(d['longitude'])) > 100:
                    # The search always uses the stored coordinates, so a differing client value is harmless: log it
                    # (it points at a front-end problem) instead of failing the user's request.
                    coords_ignored = True
                    log.warning('nearby client coordinates ignored property=%s sent=(%r,%r) stored=(%s,%s)',
                                pid, d.get('latitude'), d.get('longitude'), lat, lon)
        except (TypeError, ValueError):
            return _reject(request, 'invalid_coordinates', 'latitude/longitude must be numbers.', 400)
        try:
            results, meta = search(category, lat, lon, radius)
        except ProviderError as e:
            log.error('nearby failed property=%s category=%s radius=%s: %s', pid, category, radius, e)
            return Response({'success': False, 'status': 0, 'category': category, 'radius_km': radius,
                             'error': {'code': 'provider_unavailable', 'retryable': True,
                                       'message': 'The places service did not answer in time. Please try again.'}},
                            status=http.HTTP_503_SERVICE_UNAVAILABLE)
        total_ms = int((time.time() - t0) * 1000)
        log.info('nearby property=%s category=%s radius=%s cache=%s source=%s results=%s total_ms=%s',
                 pid, category, radius, meta['cache'], meta['source'], len(results), total_ms)
        return Response({
            'success': True, 'status': 1, 'property_location': {'latitude': lat, 'longitude': lon},
            'category': category, 'category_label': CATEGORIES[category]['label'],
            'requested_radius_km': radius, 'radius_km': meta['radius_km'], 'total_results': len(results),
            'total_found': meta['total_found'], 'has_more': meta['total_found'] > len(results), 'results': results,
            'source': meta['source'], 'cache': meta['cache'], 'fetched_at': meta['fetched_at'], 'total_ms': total_ms,
            'distance_type': 'straight_line', 'travel_time_available': False, 'client_coordinates_ignored': coords_ignored,
        })


# --------------------------------------------------------------------------------------------------
# Project Details page
# --------------------------------------------------------------------------------------------------
GEOCODE_TTL_S = 30 * 86400


def _valid_coords(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or lat == 0 or lon == 0:
        return None
    return lat, lon


GEOCODE_CITY_GUARD_KM = 30      # a geocoded point further than this from the project's city centre is rejected


def _geocode_one(params):
    """One geocoding lookup -> (lat, lon) | None. Google Geocoding when a key is configured, else Nominatim."""
    q = params.get('q') or params.get('postalcode')
    if GOOGLE_KEY:
        try:
            r = requests.get('https://maps.googleapis.com/maps/api/geocode/json',
                             params={'address': q, 'components': 'country:IN', 'key': GOOGLE_KEY},
                             timeout=(CONNECT_TIMEOUT_S, 6))
            res = r.json().get('results') or []
            if res:
                loc = res[0]['geometry']['location']
                return _valid_coords(loc['lat'], loc['lng'])
        except Exception as e:     # noqa: BLE001
            log.warning('google geocode failed: %s', e)
    time.sleep(1.1)   # Nominatim usage policy: at most 1 request per second
    try:
        r = requests.get('https://nominatim.openstreetmap.org/search',
                         params={**params, 'format': 'jsonv2', 'limit': 1, 'countrycodes': 'in'},
                         headers={'User-Agent': USER_AGENT}, timeout=(CONNECT_TIMEOUT_S, 6))
        res = r.json() if r.status_code == 200 else []
        if res:
            return _valid_coords(res[0]['lat'], res[0]['lon'])
    except Exception as e:     # noqa: BLE001
        log.warning('nominatim geocode failed: %s', e)
    return None


def _geocode_project(project):
    """Resolve the project's own address. Candidates, most precise first; each one must land within
    GEOCODE_CITY_GUARD_KM of the project's city centre, because a loose query such as "Narhe, Pune" can match a
    same-named village in another taluka. Returns (lat, lon, precision) or None."""
    city = ', '.join(str(x).strip() for x in (project.city_name, project.state) if x and str(x).strip())
    centre = _geocode_one({'q': city}) if city else None
    addr = ', '.join(str(x).strip() for x in (project.address, project.city_name, project.state) if x and str(x).strip())
    area = ', '.join(str(x).strip() for x in (project.address_area, project.city_name, project.state) if x and str(x).strip())
    pin = re.search(r'\b[1-9]\d{5}\b', f'{project.address or ""} {project.address_area or ""}')
    candidates = [({'q': addr}, 'address'), ({'q': area}, 'area')]
    if pin:
        candidates.append(({'postalcode': pin.group(0)}, 'postcode'))
    for params, precision in candidates:
        if not (params.get('q') or params.get('postalcode')) or (precision == 'area' and not project.address_area):
            continue
        c = _geocode_one(params)
        if not c:
            continue
        if centre and haversine_m(c[0], c[1], centre[0], centre[1]) > GEOCODE_CITY_GUARD_KM * 1000:
            log.info('geocode candidate rejected (outside city guard) project=%s precision=%s', project._id, precision)
            continue
        if not centre and precision != 'address':
            continue          # without a city to check against, only a full-address match is trusted
        return c[0], c[1], precision
    return None


def _project_coords(project):
    """-> (lat, lon, source, precision) | None. Stored coordinates first; otherwise the project's own address is
    geocoded (result cached; the project record itself is never modified)."""
    c = _valid_coords(project.latitude, project.longitude)
    if c:
        return c[0], c[1], 'project', 'exact'
    if not ((project.address or '').strip() or (project.address_area or '').strip()):
        return None
    sig = f'{project.address}|{project.address_area}|{project.city_name}|{project.state}'
    key = f'geo2|{project._id}|{hashlib.md5(sig.encode()).hexdigest()[:12]}'
    hit, _ = _cache_get(key)
    if hit is None:
        g = _geocode_project(project)
        hit = {'lat': g[0] if g else None, 'lon': g[1] if g else None, 'precision': g[2] if g else None,
               'source': 'geocode', 'places': [], 'radius_km': 0}
        _cache_put(key, hit, GEOCODE_TTL_S if g else 120)
    return (hit['lat'], hit['lon'], 'geocoded', hit['precision']) if hit.get('lat') else None


def _perr(code, message, status, **extra):
    return Response({'success': False, 'status': 0, 'error': {'code': code, 'message': message, **extra}}, status=status)


class ProjectNearbyAPIView(APIView):
    """GET/POST nearby places around a PROJECT. Reuses search() (providers, L1/L2 cache, in-flight sharing)."""

    def get(self, request, project_id=None):
        return self._handle(request.query_params, project_id)

    def post(self, request, project_id=None):
        return self._handle(request.data, project_id)

    def _handle(self, d, project_id):
        t0 = time.time()
        pid = str(project_id or d.get('project_id') or '').strip()
        category = str(d.get('category') or '').strip()
        if category not in CATEGORIES:
            return _perr('invalid_category', 'Unknown category.', 400, allowed=sorted(CATEGORIES))
        try:
            radius = int(float(d.get('radius_km', 5)))
        except (TypeError, ValueError):
            radius = 0
        if radius not in RADIUS_OPTIONS:
            return _perr('invalid_radius', 'radius_km must be one of %s.' % list(RADIUS_OPTIONS), 400)
        if not ObjectId.is_valid(pid):
            return _perr('invalid_project', 'A valid project id is required.', 400)
        project = Project.objects.filter(_id=ObjectId(pid), deleted_at__isnull=True).first()
        if not project:
            return _perr('project_not_found', 'Project not found.', 404)
        loc = _project_coords(project)
        if not loc:
            log.warning('project nearby: no usable location project=%s', pid)
            return _perr('no_coordinates', 'This project has no usable map location.', 422)
        lat, lon, loc_src, loc_prec = loc
        loc_payload = {'latitude': lat, 'longitude': lon, 'address': project.address or project.address_area,
                       'city': project.city_name, 'source': loc_src, 'precision': loc_prec}
        if str(d.get('resolve_only') or '').lower() in ('1', 'true', 'yes'):
            # location only (no provider call): lets the page learn the project's coordinates before it asks for places
            return Response({'success': True, 'status': 1, 'project_id': pid, 'project_name': project.project_name,
                             'project_location': loc_payload})
        try:
            results, meta = search(category, lat, lon, radius)
        except ProviderError as e:
            log.error('project nearby failed project=%s category=%s radius=%s: %s', pid, category, radius, e)
            return _perr('provider_unavailable', 'The places service did not answer in time. Please try again.', 503, retryable=True)
        total_ms = int((time.time() - t0) * 1000)
        log.info('project nearby project=%s category=%s radius=%s cache=%s source=%s results=%s total_ms=%s',
                 pid, category, radius, meta['cache'], meta['source'], len(results), total_ms)
        results = [{**it, 'road_distance_km': None, 'travel_time_minutes': None} for it in results]
        return Response({
            'success': True, 'status': 1, 'project_id': pid, 'project_name': project.project_name,
            'project_location': loc_payload,
            'category': category, 'category_label': CATEGORIES[category]['label'],
            'requested_radius_km': radius, 'radius_km': meta['radius_km'], 'total_results': len(results),
            'total_found': meta['total_found'], 'has_more': meta['total_found'] > len(results), 'results': results,
            'source': meta['source'], 'cache': meta['cache'], 'fetched_at': meta['fetched_at'], 'total_ms': total_ms,
            'distance_type': 'straight_line', 'travel_time_available': False,
        })
