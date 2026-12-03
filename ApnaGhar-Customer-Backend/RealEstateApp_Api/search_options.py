"""Homepage search support: filtering of the public project list and the city / locality / name suggestions.

Visibility is exactly what the public listing APIs already use:
  properties  admin_approval Approved or Pending, not deleted
  projects    admin_approval Approved, not deleted"""
import re
from datetime import date

from bson import ObjectId
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Project, ProjectProperty, Property, User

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
    if any(s not in PROJECT_STATUSES for s in wanted):
        raise SearchInputError('Unknown project status.')
    low, high = price_bounds(data)
    if not (city or words or builder or building or wanted or low is not None or high is not None):
        return projects
    owners = _owner_names(projects) if (words or builder) else {}
    out = []
    for p in projects:
        owner = owners.get(str(p.user_id), '').lower()
        developer = _low(getattr(p, 'developer', ''))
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
