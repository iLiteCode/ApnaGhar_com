"""Homepage search support: filtering of the public project list and the city / locality / name suggestions.

Visibility is exactly what the public listing APIs already use:
  properties  admin_approval Approved or Pending, not deleted
  projects    admin_approval Approved, not deleted
The homepage AUTOCOMPLETE (bottom of this file) is stricter: only Approved records are ever suggested."""
import re
import threading
from datetime import date

from bson import ObjectId
from django.conf import settings
from pymongo import MongoClient
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Project, ProjectProperty, Property, User
from .property_type_filters import BHK_DEFS, TYPE_DEFS

LAND_TYPES = ('Plot/Land', 'Plot', 'Land')
PROJECT_STATUSES = ('under_construction', 'ready_to_move', 'upcoming')


class SearchInputError(ValueError):
    pass


def _low(v):
    return str(v or '').strip().lower()


def price_bounds(data):
    """-> (min or None, max or None). Raises SearchInputError for anything that is not a sensible range."""
    out = []
    for name in ('min_price', 'max_price'):
        raw = str(data.get(name) or '').strip()
        if not raw:
            out.append(None)
            continue
        try:
            value = float(raw)
        except ValueError:
            raise SearchInputError(f'{name} must be a number.')
        if not 0 <= value < 1e13:
            raise SearchInputError(f'{name} is out of range.')
        out.append(value)
    if out[0] is not None and out[1] is not None and out[0] > out[1]:
        raise SearchInputError('The minimum budget cannot be more than the maximum budget.')
    return tuple(out)


# ------------------------------------------------------------------------------------------------------------------ projects
def public_projects():
    return Project.objects.filter(admin_approval='Approved', deleted_at__isnull=True)


def statuses_of(p):
    """A project's stages, read from the two columns the project forms write (possession_status and the older construction_status)."""
    possession, construction = _low(p.possession_status), _low(getattr(p, 'construction_status', ''))
    launch = getattr(p, 'launch_date', None)
    launch = launch.date() if hasattr(launch, 'date') else launch
    upcoming = construction == 'new launch' or bool(isinstance(launch, date) and launch > date.today())
    out = set()
    if upcoming:
        out.add('upcoming')
    if possession == 'under construction' or construction in ('under construction', 'ongoing'):
        out.add('under_construction')
    if not upcoming and (possession == 'ready to move' or construction in ('ready to move', 'completed')):
        out.add('ready_to_move')
    return out


def _numbers(text):
    return [float(n) for n in re.findall(r'\d+(?:\.\d+)?', str(text or '').replace(',', '')) if float(n) > 0]


def project_prices(p, units):
    """(lowest, highest) price over the configured units and the headline price; None when no price is recorded."""
    values = [float(u.price) for u in units if u.price and float(u.price) > 0] + _numbers(p.average_project_price)
    return (min(values), max(values)) if values else None


def _owner_names(projects):
    ids = {ObjectId(p.user_id) for p in projects if ObjectId.is_valid(str(p.user_id or ''))}
    return {str(u._id): u.full_name or '' for u in User.objects.filter(_id__in=list(ids))} if ids else {}


def filter_projects(projects, data):
    """Narrow an already-public project list by the optional search fields. No field = nothing removed."""
    city = [c.strip().lower() for c in str(data.get('city_name') or '').split(',') if c.strip()]
    words = [w.strip().lower() for w in str(data.get('search_keyword') or '').split(',') if w.strip()]
    builder = _low(data.get('builder_name'))
    building = _low(data.get('building_type'))
    wanted = [s.strip() for s in str(data.get('project_status') or '').split(',') if s.strip()]
    only = str(data.get('project_id') or '').strip()      # a project picked from the homepage suggestions
    if any(s not in PROJECT_STATUSES for s in wanted):
        raise SearchInputError('Unknown project status.')
    low, high = price_bounds(data)
    if not (only or city or words or builder or building or wanted or low is not None or high is not None):
        return projects
    owners = _owner_names(projects) if (words or builder) else {}
    out = []
    for p in projects:
        owner = owners.get(str(p.user_id), '').lower()
        developer = _low(getattr(p, 'developer', ''))
        if only and str(p._id) != only:
            continue
        if city and _low(p.city_name) not in city:
            continue
        if building and _low(p.building_type) != building:
            continue
        if builder and builder not in owner and builder not in developer:
            continue
        if words:
            haystack = ' | '.join(_low(x) for x in (p.project_name, p.address, p.address_area, p.city_name, p.state, p.near_landmark)) + f' | {owner} | {developer}'
            if not all(w in haystack for w in words):
                continue
        if wanted and not statuses_of(p) & set(wanted):
            continue
        if low is not None or high is not None:
            span = project_prices(p, ProjectProperty.objects.filter(project_id=ObjectId(p._id)))
            if span is None or (low is not None and span[1] < low) or (high is not None and span[0] > high):
                continue
        out.append(p)
    return out


# ------------------------------------------------------------------------------------------------------------------ suggestions
def _rows(category):
    """Public records relevant to a homepage tab."""
    if category == 'Projects':
        return list(public_projects())
    rows = list(Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True))
    if category in ('Buy', 'Rent'):
        return [p for p in rows if p.property_category_type == category and p.building_type != 'Commercial']      # commercial has its own tab
    if category == 'PG':
        return [p for p in rows if p.property_category_type == 'PG/Co-living']
    if category == 'Plot':
        return [p for p in rows if p.property_type in LAND_TYPES]
    if category == 'Commercial':
        return [p for p in rows if p.building_type == 'Commercial']
    return rows


def _tidy(v):
    return re.sub(r'\s+', ' ', str(v or '')).strip(' ,')


def _locality(row):
    area, city = _tidy(row.address_area), _tidy(row.city_name)
    if city and area.lower().endswith(city.lower()):
        area = area[:-len(city)].strip(' ,')
    return area


def _distinct(values):
    """Case-insensitive de-duplication that keeps the most common spelling, ordered by how many records use it."""
    seen = {}
    for v in values:
        if v:
            entry = seen.setdefault(v.lower(), {})
            entry[v] = entry.get(v, 0) + 1
    out = [(max(e, key=e.get), sum(e.values())) for e in seen.values()]
    return sorted(out, key=lambda x: (-x[1], x[0].lower()))


class SearchOptionsView(APIView):
    """POST {category, city?, query?} -> cities that have listings, localities of the chosen city, and typed suggestions."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        if str(request.data.get('autocomplete') or '') in ('1', 'true', 'True'):
            query = _tidy(request.data.get('query'))[:80]
            return Response({'status': 1, 'query': query, 'suggestions': autocomplete(query)})
        category = str(request.data.get('category') or '')
        if category not in ('Buy', 'Rent', 'PG', 'Plot', 'Commercial', 'Projects'):
            return Response({'status': 0, 'msg': 'Unknown search category.'}, status=status.HTTP_400_BAD_REQUEST)
        city = _tidy(request.data.get('city')).lower()
        query = _tidy(request.data.get('query')).lower()[:80]
        rows = _rows(category)
        everything = rows + list(public_projects() if category != 'Projects' else Property.objects.filter(admin_approval__in=['Approved', 'Pending'], deleted_at__isnull=True))
        counts = dict((n.lower(), c) for n, c in _distinct(_tidy(r.city_name) for r in rows))
        cities = [{'name': n, 'count': counts.get(n.lower(), 0)} for n, _ in _distinct(_tidy(r.city_name) for r in everything)]
        cities.sort(key=lambda c: c['name'].lower())
        in_city = [r for r in rows if not city or _tidy(r.city_name).lower() == city]
        localities = [n for n, _ in _distinct(_locality(r) for r in in_city)][:12] if city else []
        found = []
        if len(query) >= 2:
            def add(kind, text, town=''):
                if text and query in text.lower() and not any(f['text'].lower() == text.lower() and f['type'] == kind for f in found):
                    found.append({'type': kind, 'text': text, 'city': town})
            for c in cities:
                if not city:
                    add('city', c['name'], c['name'])
            for r in in_city:
                add('locality', _locality(r), _tidy(r.city_name))
            for r in in_city:
                add('project' if category == 'Projects' else 'property', _tidy(r.project_name if category == 'Projects' else r.property_name), _tidy(r.city_name))
            if category == 'Projects':
                for name in _owner_names(in_city).values():
                    add('builder', _tidy(name))
        return Response({'status': 1, 'cities': cities, 'localities': localities, 'suggestions': found[:10]})


# ------------------------------------------------------------------------------------------------------------- autocomplete
# Suggestions across ALL categories, built from live Approved records. Two shapes:
#   a search   "2 BHK in Pune", "Commercial Office in Wakad", "New Projects in Pune"   (no id: applies filters)
#   a record   "Acorn Park – Narhe"                                                    (id: opens exactly that listing)
MIN_QUERY, MAX_SUGGESTIONS, MAX_SEARCHES = 3, 10, 7

# homepage property-type keys per tab, most specific first (the conditions themselves come from property_type_filters)
_TAB_KEYS = {
    'Buy': ('builder_floor', 'house_villa', 'farm_house', 'flat'),
    'Rent': ('builder_floor', 'house_villa', 'farm_house', 'flat'),
    'PG': ('builder_floor', 'house_villa', 'flat'),
    'Plot': ('plot', 'commercial_plot', 'industrial_land', 'agricultural_land'),
    'Commercial': ('office_space', 'shop', 'showroom', 'warehouse_godown', 'industrial', 'hospitality'),
}
_TYPE_LABELS = {
    'flat': 'Apartment', 'house_villa': 'House / Villa', 'builder_floor': 'Builder Floor', 'farm_house': 'Farm House',
    'plot': 'Residential Plot', 'commercial_plot': 'Commercial Plot', 'industrial_land': 'Industrial Land',
    'agricultural_land': 'Agricultural Land', 'office_space': 'Commercial Office', 'shop': 'Commercial Shop',
    'showroom': 'Showroom', 'warehouse_godown': 'Warehouse', 'industrial': 'Industrial Property', 'hospitality': 'Hospitality Property',
}
_TAB_WORDS = {'Buy': 'buy sale', 'Rent': 'rent rental', 'PG': 'pg paying guest co-living', 'Plot': 'plot land',
              'Commercial': 'commercial', 'Projects': 'new projects project'}

_client, _client_lock = None, threading.Lock()


def _db():
    """Pooled client: the Django adapter opens a new connection per request, far too slow for typing."""
    global _client
    with _client_lock:
        if _client is None:
            _client = MongoClient(**settings.DATABASES['default'].get('CLIENT', {}))
    return _client[settings.DATABASES['default']['NAME']]


def _words(text):
    return re.findall(r'[a-z0-9]+(?:\.[0-9]+)?', str(text or '').lower())


def _matches(terms, hay):
    """Every typed word starts a word of the record (3+ letters may also sit inside one, "jewadi" -> Hinjewadi)."""
    return all(any(w.startswith(t) or (len(t) >= 3 and t in w) for w in hay) for t in terms)


def _area(doc):
    city, area = _tidy(doc.get('city_name')), _tidy(doc.get('address_area'))
    if city and area.lower().endswith(city.lower()):
        area = area[:-len(city)].strip(' ,')
    return area.split(',')[0].strip()


def _type_key(doc, tab):
    for key in _TAB_KEYS.get(tab, ()):
        rule = TYPE_DEFS[key]
        if all(_tidy(doc.get(f)) in rule[f] for f in ('building_type', 'property_type', 'office_type') if f in rule):
            return key
    return ''


def _tab_of(doc):
    if _tidy(doc.get('property_type')) in LAND_TYPES:
        return 'Plot'
    if doc.get('building_type') == 'Commercial':
        return 'Commercial'
    return {'PG/Co-living': 'PG', 'Rent': 'Rent', 'Commercial Lease': 'Rent'}.get(doc.get('property_category_type'), 'Buy')


def _bhk_key(doc, tab):
    value = _tidy(doc.get('bhk_type')).upper()
    return next((k for k, values in BHK_DEFS.items() if value in values), '') if tab in ('Buy', 'Rent') else ''


def _public(collection, fields):
    return list(_db()[collection].find({'admin_approval': 'Approved', 'deleted_at': None}, {f: 1 for f in fields}))


def _records():
    """-> one plain dict per public property / project."""
    base = ('building_type', 'city_name', 'address_area', 'developer')
    for d in _public(Property._meta.db_table, base + ('property_name', 'property_category_type', 'property_type', 'office_type', 'bhk_type')):
        tab = _tab_of(d)
        key, bhk = _type_key(d, tab), _bhk_key(d, tab)
        label = _TYPE_LABELS.get(key) or ' '.join(x for x in (_tidy(d.get('building_type')), _tidy(d.get('property_type'))) if x)
        developer = _tidy(d.get('developer'))
        yield {'entity': 'property', 'id': str(d['_id']), 'name': _tidy(d.get('property_name')), 'category': tab,
               'city': _tidy(d.get('city_name')), 'locality': _area(d), 'area': _tidy(d.get('address_area')),
               'type_key': key, 'bhk_key': bhk, 'bhk': _tidy(d.get('bhk_type')), 'type_label': label,
               'builder': '' if ObjectId.is_valid(developer) else developer}
    projects = _public(Project._meta.db_table, base + ('project_name', 'user_id', 'bhk_type'))
    owner_ids = [ObjectId(d['user_id']) for d in projects if ObjectId.is_valid(str(d.get('user_id') or ''))]
    owners = {str(u['_id']): u.get('full_name') or '' for u in _db()[User._meta.db_table].find({'_id': {'$in': owner_ids}}, {'full_name': 1})}
    units = {}      # a project's configurations: its own field plus every unit added to it
    for u in _db()[ProjectProperty._meta.db_table].find({'project_id': {'$in': [d['_id'] for d in projects]}}, {'project_id': 1, 'bhk_type': 1}):
        units.setdefault(u['project_id'], []).append(_tidy(u.get('bhk_type')))
    for d in projects:
        configs = ', '.join(dict.fromkeys(b for b in [_tidy(d.get('bhk_type')), *units.get(d['_id'], [])] if b))
        yield {'entity': 'project', 'id': str(d['_id']), 'name': _tidy(d.get('project_name')), 'category': 'Projects',
               'city': _tidy(d.get('city_name')), 'locality': _area(d), 'area': _tidy(d.get('address_area')),
               'type_key': '', 'bhk_key': '', 'bhk': configs,
               'type_label': ' '.join(x for x in (_tidy(d.get('building_type')), 'Project') if x),
               # "builder" as the project search itself reads it: the developer field, else the account that posted it
               'builder': _tidy(d.get('developer')) or _tidy(owners.get(str(d.get('user_id'))))}


def _search_label(r, place):
    if r['category'] == 'Projects':
        return f'New Projects in {place}'
    what = f"{r['bhk_key']} BHK" if r['bhk_key'] and r['bhk_key'] != '5plus' else r['type_label']
    suffix = ' for Rent' if r['category'] == 'Rent' else ' PG' if r['category'] == 'PG' else ''
    return f'{what}{suffix} in {place}'


def autocomplete(query):
    typed = _tidy(query).lower()
    terms = _words(typed)
    if len(typed) < MIN_QUERY or not terms:
        return []
    wanted_bhk = re.match(r'(\d)(?:\.5)?\s*b(?:h|hk)?\b', typed)      # "1 b", "2 bhk": only that many bedrooms
    searches, records = {}, []
    for r in _records():
        if wanted_bhk and not any(c.strip().startswith((wanted_bhk.group(1) + ' b', wanted_bhk.group(1) + '.5 b'))
                                  for c in r['bhk'].lower().split(',')):
            continue
        traits = [r['type_label'], r['bhk'], _TAB_WORDS[r['category']]]
        common = {'entity': r['entity'], 'category': r['category'], 'property_type': r['type_label']}
        # 1) a search: for the city; for the locality only when the city alone does not match what was typed
        for place, extra, locality in ((r['city'], [], ''), (r['locality'], [r['area'], r['city']], r['locality'])):
            label = _search_label(r, place) if place else ''
            if not label or not r['city'] or not _matches(terms, _words(' '.join([label, *traits, *extra]))):
                continue
            key = (label.lower(), r['category'], r['city'].lower())
            item = searches.setdefault(key, {**common, 'id': '', 'label': label, 'city': r['city'], 'locality': locality,
                                             'bhk': r['bhk'] if r['bhk_key'] else '', 'type_keys': [], 'bhk_keys': [], 'count': 0})
            item['count'] += 1
            for name, value in (('type_keys', r['type_key']), ('bhk_keys', r['bhk_key'])):
                if value and value not in item[name]:
                    item[name].append(value)
            break
        # 2) the listing itself
        if r['name'] and _matches(terms, _words(' '.join([r['name'], r['locality'], r['area'], r['city'], r['builder'], *traits]))):
            where = r['locality'] or r['city']
            records.append({**common, 'id': r['id'], 'label': f"{r['name']} – {where}" if where else r['name'], 'name': r['name'],
                            'city': r['city'], 'locality': r['locality'], 'bhk': r['bhk'], 'type_keys': [], 'bhk_keys': [], 'count': 1})

    def rank(item):
        text = item['label'].lower()
        return (0 if text.startswith(typed) else 1 if typed in text else 2, 1 if item['id'] else 0, -item['count'], text)

    chosen = sorted(searches.values(), key=rank)
    if records:
        chosen = chosen[:max(MAX_SEARCHES, MAX_SUGGESTIONS - len(records))]       # keep room for actual listings
    chosen = chosen[:MAX_SUGGESTIONS]
    chosen += sorted(records, key=rank)[:MAX_SUGGESTIONS - len(chosen)]
    return [{k: v for k, v in item.items() if k != 'count'} for item in sorted(chosen, key=rank)]
