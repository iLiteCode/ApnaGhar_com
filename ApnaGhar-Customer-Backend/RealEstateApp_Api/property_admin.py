"""Admin Property Management API (mirrors project_admin; property-specific rules).

DRF Token authentication + server-side authorisation on every call, JSON {status, message, ...}, append-only audit trail (reuses the
existing admin audit collection, action names are prefixed `property_`). Nothing is ever hard-deleted here.

STATUS MODEL: `admin_approval` is the single PUBLIC GATE (every public query already filters on it):
    Approved / Pending -> listed   (Pending is how new properties are listed today: kept, so nothing disappears)
    Review             -> new submission held for approval (setting) - hidden
    Disapproved        -> rejected - hidden       Unpublished -> approved but hidden       Blocked -> blocked by an admin - hidden
Sold / Rented live in `available_status` (public listings already show only 'Available'). Verification is a separate flag."""
import json
import logging
import re
from collections import Counter
from datetime import timedelta

from bson import ObjectId
from django.utils import timezone
from django.utils.dateparse import parse_date

from . import rbac
from . import auth_password as ap
from .config_manager import ConfigError, _Editor, _Viewer, _err, _get_row, _ok, _pub, _write_row
from .models import Amenity, ProjectAdminAudit, Property, PropertyEnquiry, PropertyImage, User, ViewProperty
from .project_admin import _admin_id, _iso, _media, _oid

log = logging.getLogger('apnaghar.property_admin')

PAGE_SIZES = (10, 25, 50, 100)
SORTS = ('created_desc', 'created_asc', 'price_asc', 'price_desc', 'name_asc', 'name_desc', 'views_desc')
SETTINGS_KEY = 'property_management:settings'
PUBLIC_GATES = ('Approved', 'Pending')
DEFAULTS = {'require_approval': False, 'auto_publish_on_approval': True, 'verification_required': False, 'min_images': 0, 'featured_default_days': 30,
            'listing_expiry_days': 0, 'edit_permission': 'staff', 'delete_permission': 'staff', 'block_permission': 'staff', 'restore_permission': 'staff',
            'default_view': 'table', 'default_page_size': 10, 'default_sort': 'created_desc', 'require_reject_reason': True, 'require_delete_reason': True,
            'require_block_reason': True}
BUY_CATS, RENT_CATS = ('Buy', 'Commercial Buy'), ('Rent', 'Commercial Lease', 'PG/Co-living')
FURNISHING = ('Furnished', 'Unfurnished', 'Semi-Furnished')
BHK = ('Studio/Single Room', '1 RK', '1 BHK', '1.5 BHK', '2 BHK', '2.5 BHK', '3 BHK', '3.5 BHK', '4 BHK', '5 BHK', '6 BHK', '6+ BHK')
TEXT_EDIT = {'property_name': 100, 'property_description': 5000, 'address': 1000, 'city_name': 100, 'address_area': 255, 'custom_deposit_amount': 50}
NUM_EDIT = ('property_price', 'rent')
AREA_EDIT = ('carpet_area', 'area')


# ---------------------------------------------------------------------------------------------------------------- helpers
def get_settings():
    try:
        row = _get_row(SETTINGS_KEY)
    except Exception:     # noqa: BLE001
        row = None
    return {**DEFAULTS, **{k: v for k, v in _pub(row).items() if k in DEFAULTS}}


def _bump_catalog():
    """Admin writes use queryset.update(), which sends no model signals, so the public catalog cache (Redis, 60 s TTL: filter_property,
    home data) would keep showing a blocked / unpublished / deleted item. Bumping the shared version makes the change visible at once."""
    try:
        from . import redis_cache
        redis_cache.bump('catalog')
    except Exception as e:     # noqa: BLE001 - fail open, exactly like the cache itself
        log.warning('catalog cache bump skipped: %s', type(e).__name__)


def _audit(request, pid, action, prev=None, new=None, reason='', ok=True, detail=''):
    _bump_catalog()
    try:
        ProjectAdminAudit.objects.create(
            actor_id=_admin_id(request), actor_username=str(getattr(request.user, 'username', '') or '')[:150], project_id=str(pid or ''), action='property_' + action,
            previous_json=json.dumps(prev or {}, default=str), updated_json=json.dumps(new or {}, default=str), reason=str(reason or '')[:500],
            ok=1 if ok else 0, detail=str(detail)[:300], ip_address=ap._ip(request))
    except Exception as e:     # noqa: BLE001
        log.error('property audit write failed: %s', type(e).__name__)


def _hist(h):
    return {'action': h.action.replace('property_', '', 1), 'actor': h.actor_username, 'reason': h.reason, 'ok': bool(h.ok), 'created_at': _iso(h.created_at),
            'previous': json.loads(h.previous_json or '{}'), 'updated': json.loads(h.updated_json or '{}'), 'property_id': h.project_id}


def _num(v):
    try:
        return float(str(v).replace(',', '').strip())
    except (TypeError, ValueError):
        return None


def _gate(p):
    return p.admin_approval or 'Pending'


def _price(p):
    """Monthly rent for rent-type listings, sale price otherwise."""
    if (p.property_category_type or '') in RENT_CATS and p.rent:
        return float(p.rent)
    if p.property_price:
        return float(p.property_price)
    return float(p.rent) if p.rent else None


def _verified(p):
    return (p.verification_status or '') == 'Verified'


def _featured(p):
    if (p.mark_as_featured or '') != 'Yes':
        return False
    return not (p.featured_until and p.featured_until <= timezone.now())


def _approval_label(g):
    return {'Approved': 'Approved', 'Unpublished': 'Approved', 'Pending': 'Pending Approval', 'Review': 'Pending Approval', 'Disapproved': 'Rejected', 'Rejected': 'Rejected',
            'Blocked': 'Blocked'}.get(g, 'Pending Approval')


def _publication_label(g):
    return {'Approved': 'Published', 'Pending': 'Published', 'Unpublished': 'Unpublished', 'Review': 'Draft', 'Disapproved': 'Draft', 'Rejected': 'Draft', 'Blocked': 'Blocked'}.get(g, 'Draft')


def _state(p):
    if p.deleted_at is not None:
        return 'deleted'
    g = _gate(p)
    if g == 'Blocked':
        return 'blocked'
    if g in ('Disapproved', 'Rejected'):
        return 'rejected'
    if g == 'Unpublished':
        return 'unpublished'
    if (p.available_status or '') == 'Sold':
        return 'sold'
    if (p.available_status or '') == 'Rented':
        return 'rented'
    return 'pending' if g in ('Pending', 'Review') else 'active'


def _category(p):
    c = p.property_category_type or ''
    return {'Buy': 'Buy / Sale', 'Commercial Buy': 'Commercial Buy', 'Rent': 'Rent', 'Commercial Lease': 'Commercial Lease', 'PG/Co-living': 'PG / Co-living'}.get(c, c or '—')


def _name(p):
    return (p.property_name or '').strip() or (p.flat_name or '').strip() or ' '.join(x for x in (p.bhk_type, p.property_type, 'in ' + p.address_area if p.address_area else '') if x) or 'Untitled property'


def _owners(props):
    ids = list({_oid(p.user_id) for p in props if _oid(p.user_id)})
    return {str(u._id): u for u in User.objects.filter(_id__in=ids)} if ids else {}


def _count(model, field, ids):
    out = Counter()
    if ids:
        for x in model.objects.filter(**{field + '__in': ids}).values_list(field, flat=True):
            out[str(x)] += 1
    return out


def _contact(u):
    if not u:
        return '', ''
    m = re.sub(r'\D', '', str(u.mobile_number or ''))[-10:]
    if len(m) == 10:
        return m, u.country_code or '+91'
    m = re.sub(r'\D', '', str(u.unverified_mobile or ''))[-10:]
    return (m, u.unverified_country_code or '+91') if len(m) == 10 else ('', '')


def _row(p, owners, views, enq, imgs=None):
    o = owners.get(str(p.user_id))
    om, occ = _contact(o)
    pid = str(p._id)
    g = _gate(p)
    return {
        '_id': pid, 'property_name': _name(p), 'category': _category(p), 'category_raw': p.property_category_type or '', 'building_type': p.building_type or '',
        'property_type': p.property_type or '', 'configuration': p.bhk_type or '', 'owner_id': str(p.user_id or ''), 'owner_type': p.user_type or '',
        'owner_name': (o.full_name if o else '') or p.connect_to_name or '', 'owner_email': (o.email if o else '') or p.connect_to_email or '',
        'owner_mobile': om or p.connect_to_no or '', 'owner_country_code': occ, 'city_name': p.city_name or '', 'address_area': p.address_area or '',
        'price': _price(p), 'is_rent': (p.property_category_type or '') in RENT_CATS, 'rent_duration': p.rent_duration or '',
        'area': p.carpet_area or p.area or '', 'area_unit': p.carpet_area_unit or p.area_in or '', 'furnished_type': p.furnished_type or '',
        'approval_status': _approval_label(g), 'publication_status': _publication_label(g), 'property_status': p.available_status or 'Available',
        'verification_status': 'Verified' if _verified(p) else 'Unverified', 'featured': _featured(p), 'featured_until': _iso(p.featured_until),
        'state': _state(p), 'admin_approval': g, 'cover_image': _media(str(p.cover_image) if p.cover_image else ''), 'created_at': _iso(p.created_at), 'updated_at': _iso(p.updated_at),
        'views': views.get(pid, 0), 'enquiries': enq.get(pid, 0), 'rejection_reason': p.rejection_reason or '', 'block_reason': p.block_reason or '',
        'deleted_at': _iso(p.deleted_at), 'posted_by_admin': p.posted_by_admin or 'No', 'image_count': (imgs or {}).get(pid),
    }


def _load(props):
    ids = [str(p._id) for p in props]
    return _owners(props), _count(ViewProperty, 'property_id', ids), _count(PropertyEnquiry, 'property_id', ids)


def _get(pid):
    oid = _oid(pid)
    return Property.objects.filter(_id=oid).first() if oid else None


def _need_perm(request, key, label):
    if get_settings()[key] == 'superuser' and not request.user.is_superuser:
        return _err(f"You are signed in as '{request.user.username}' (staff). The current setting lets only a superuser {label}.", 403, code='elevated_required')
    return None


def expire_featured():
    try:
        Property.objects.filter(mark_as_featured='Yes', featured_until__lte=timezone.now()).update(mark_as_featured='No', featured_until=None)
        _bump_catalog()
    except Exception as e:     # noqa: BLE001
        log.warning('featured expiry skipped: %s', type(e).__name__)


def expire_listings():
    """Setting 'listing expiry (days)': 0 = off. Listings older than N days are unpublished (hidden), not deleted."""
    days = int(get_settings().get('listing_expiry_days') or 0)
    if days <= 0:
        return 0
    try:
        qs = Property.objects.filter(admin_approval__in=list(PUBLIC_GATES), deleted_at__isnull=True, created_at__lt=timezone.now() - timedelta(days=days))
        n = qs.count()
        if n:
            qs.update(admin_approval='Unpublished', updated_at=timezone.now())
            _bump_catalog()
        return n
    except Exception as e:     # noqa: BLE001
        log.warning('listing expiry skipped: %s', type(e).__name__)
        return 0


# ---------------------------------------------------------------------------------------------------------------- list / stats
def _filtered(d):
    expire_featured()
    expire_listings()
    scope = str(d.get('scope') or 'all').lower()
    qs = Property.objects.filter(deleted_at__isnull=False) if scope == 'deleted' else Property.objects.filter(deleted_at__isnull=True)
    props = list(qs)
    owners, views, enq = _load(props)
    rows = [_row(p, owners, views, enq) for p in props]
    s = str(d.get('search') or '').strip().lower()
    oid = _oid(s)
    txt = lambda r, k: str(r.get(k) or '').lower()

    def keep(r):
        st = r['state']
        sc = {'active': st == 'active', 'pending': st == 'pending', 'verified': r['verification_status'] == 'Verified' and st != 'deleted', 'rejected': st == 'rejected',
              'featured': r['featured'], 'sold': st == 'sold', 'rented': st == 'rented', 'blocked': st == 'blocked', 'unpublished': st == 'unpublished'}
        if scope in sc and not sc[scope]:
            return False
        if s and not (s in txt(r, 'property_name') or s in txt(r, 'owner_name') or s in txt(r, 'owner_email') or s in txt(r, 'owner_mobile') or s in txt(r, 'city_name')
                      or s in txt(r, 'address_area') or (oid and r['_id'] == str(oid))):
            return False
        cat = str(d.get('category') or '').lower()
        c = r['category_raw']
        if cat == 'buy' and c not in BUY_CATS:
            return False
        if cat == 'rent' and c != 'Rent':
            return False
        if cat == 'pg' and c != 'PG/Co-living':
            return False
        if cat == 'commercial' and r['building_type'] != 'Commercial':
            return False
        if cat == 'residential' and r['building_type'] != 'Residential':
            return False
        if cat == 'plots' and not re.search(r'plot|land', r['property_type'], re.I):
            return False
        for k, f in (('property_type', 'property_type'), ('configuration', 'configuration'), ('furnished_type', 'furnished_type'), ('building_type', 'building_type'),
                     ('property_status', 'property_status'), ('verification_status', 'verification_status'), ('approval_status', 'approval_status'), ('publication_status', 'publication_status')):
            v = str(d.get(k) or '').strip()
            if v and r[f].lower() != v.lower():
                return False
        for k, f in (('city', 'city_name'), ('locality', 'address_area'), ('owner', 'owner_name')):
            v = str(d.get(k) or '').strip().lower()
            if v and v not in txt(r, f):
                return False
        ot = str(d.get('owner_type') or '').strip()
        if ot and r['owner_type'] != ot:
            return False
        ft = d.get('featured')
        if ft in (True, 'true', '1') and not r['featured']:
            return False
        if ft in (False, 'false', '0') and r['featured']:
            return False
        lo, hi = _num(d.get('min_price')), _num(d.get('max_price'))
        if (lo is not None or hi is not None) and r['price'] is None:
            return False
        if lo is not None and r['price'] < lo:
            return False
        if hi is not None and r['price'] > hi:
            return False
        d1, d2 = parse_date(str(d.get('date_from') or '')), parse_date(str(d.get('date_to') or ''))
        cd = (r['created_at'] or '')[:10]
        if d1 and cd < d1.isoformat():
            return False
        if d2 and cd > d2.isoformat():
            return False
        return True
    return scope, [r for r in rows if keep(r)]


class PropertyListAPIView(_Viewer):
    def post(self, request):
        d = request.data
        cfg = get_settings()
        scope, rows = _filtered(d)
        sort = d.get('sort') if d.get('sort') in SORTS else cfg['default_sort']
        key = {'created': lambda r: r['created_at'] or '', 'price': lambda r: r['price'] if r['price'] is not None else -1, 'name': lambda r: r['property_name'].casefold(), 'views': lambda r: r['views']}[sort.split('_')[0]]
        rows.sort(key=key, reverse=sort.endswith('_desc'))
        export = d.get('export') in (True, 'true', 1, '1')
        try:
            size = int(d.get('page_size') or cfg['default_page_size'])
        except (TypeError, ValueError):
            size = cfg['default_page_size']
        size = 1000 if export else (size if size in PAGE_SIZES else cfg['default_page_size'])
        total = len(rows)
        pages = max(1, -(-total // size))
        try:
            page = min(max(1, int(d.get('page') or 1)), pages)
        except (TypeError, ValueError):
            page = 1
        empty_db = total == 0 and not Property.objects.filter(deleted_at__isnull=True).exists() and scope != 'deleted'
        return _ok('OK', properties=rows[(page - 1) * size: page * size], total=total, page=page, page_size=size, pages=pages, sort=sort, database_empty=empty_db)


class PropertyStatsAPIView(_Viewer):
    def post(self, request):
        expire_featured()
        expire_listings()
        c = Counter()
        for p in Property.objects.filter(deleted_at__isnull=True):
            st = _state(p)
            c['total'] += 1
            c[st] += 1
            c['verified'] += _verified(p)
            c['featured'] += _featured(p)
        return _ok('OK', stats={'total': c['total'], 'active': c['active'], 'pending': c['pending'], 'verified': c['verified'], 'rejected': c['rejected'], 'featured': c['featured'],
                                'sold': c['sold'], 'rented': c['rented'], 'blocked': c['blocked'], 'unpublished': c['unpublished'],
                                'deleted': Property.objects.filter(deleted_at__isnull=False).count()},
                   definitions={'active': 'listed (approved or pending) and still available', 'pending': 'awaiting approval and not sold / rented / blocked'})


# ---------------------------------------------------------------------------------------------------------------- detail / enquiries / activity
def _amenity_groups(p):
    ids = [x for x in re.split(r'\s*,\s*', str(p.amenities or '')) if ObjectId.is_valid(x)]
    groups = {}
    for a in Amenity.objects.filter(_id__in=[ObjectId(x) for x in ids]):
        try:
            icon = a.amenity_icon.url if a.amenity_icon and a.amenity_icon.name else ''
        except Exception:     # noqa: BLE001
            icon = ''
        groups.setdefault(a.category or 'Other', []).append({'_id': str(a._id), 'name': a.amenity_name, 'icon': icon})
    return groups, ids


class PropertyDetailAPIView(_Viewer):
    def post(self, request):
        p = _get(request.data.get('property_id'))
        if p is None:
            return _err('Property not found.', 404, code='property_not_found')
        o, v, e = _load([p])
        d = _row(p, o, v, e)
        own = o.get(str(p.user_id))
        groups, ids = _amenity_groups(p)
        images = [_media(str(i.image)) for i in PropertyImage.objects.filter(property=p)]
        cover = _media(str(p.cover_image)) if p.cover_image else ''
        if cover and cover not in images:          # a property with only a cover photo still shows it
            images.insert(0, cover)
        d.update({
            'description': p.property_description or '', 'address': p.address or '', 'state_name': p.state or '', 'country': p.country or '', 'zip_code': p.zip_code or '',
            'latitude': p.latitude or '', 'longitude': p.longitude or '', 'near_landmark': p.near_landmark or '', 'ownership': p.ownership or '', 'age_of_property': p.age_of_property or '',
            'carpet_area': p.carpet_area or '', 'carpet_area_unit': p.carpet_area_unit or '', 'built_up_area': p.area or '', 'built_up_unit': p.area_in or '',
            'bathrooms': p.bathroom or '', 'balcony': p.balcony or '', 'total_floor': p.total_floor or '', 'property_floor': p.property_floor or '', 'facing': p.facing or '',
            'parking': p.parking_availability or p.total_number_parking or '', 'price_negotiable': p.price_negotiable or '', 'maintenance_cost': p.maintenance_cost or '',
            'security_deposit_type': p.security_deposit_type or '', 'deposit': p.custom_deposit_amount or '', 'available_from': p.available_from or '',
            'owner': {'_id': str(p.user_id), 'name': d['owner_name'], 'email': d['owner_email'], 'mobile': d['owner_mobile'], 'type': p.user_type or '', 'company': (own.company_name if own else '') or ''},
            'images': images, 'video_url': p.video_url or '', 'property_video': _media(str(p.property_video)) if p.property_video else '', 'virtual_tour': p.virtual_tour_availability or '',
            'amenity_groups': groups, 'amenity_ids': ids, 'approved_at': _iso(p.approved_at), 'verified_at': _iso(p.verified_at), 'public_url': f'/propertydetails/{p._id}',
            'history': [_hist(h) for h in ProjectAdminAudit.objects.filter(project_id=str(p._id), action__startswith='property_').order_by('-created_at')[:15]],
        })
        return _ok('OK', property=d)


class PropertyEnquiriesAPIView(_Viewer):
    def post(self, request):
        p = _get(request.data.get('property_id'))
        if p is None:
            return _err('Property not found.', 404, code='property_not_found')
        from .enquiry_center import visible
        qs = visible(PropertyEnquiry.objects.filter(property_id=str(p._id)), 'property').order_by('-created_at')
        return _ok('OK', total=qs.count(), items=[{'_id': str(e._id), 'name': e.name, 'contact_number': getattr(e, 'contact_number', ''), 'message': getattr(e, 'message', ''),
                                                    'created_at': _iso(getattr(e, 'created_at', None))} for e in qs[:100]])


class PropertyActivityAPIView(_Viewer):
    def post(self, request):
        qs = ProjectAdminAudit.objects.filter(action__startswith='property_')
        pid = str(request.data.get('property_id') or '').strip()
        if pid:
            qs = qs.filter(project_id=pid)
        try:
            limit = min(100, max(1, int(request.data.get('limit') or 25)))
        except (TypeError, ValueError):
            limit = 25
        qs = qs.order_by('-created_at')
        return _ok('OK', total=qs.count(), items=[_hist(h) for h in qs[:limit]])


class PropertyAmenitiesMasterAPIView(_Viewer):
    """The existing categorised amenities master data (no second amenities system)."""

    def post(self, request):
        groups = {}
        for a in Amenity.objects.all():
            try:
                icon = a.amenity_icon.url if a.amenity_icon and a.amenity_icon.name else ''
            except Exception:     # noqa: BLE001
                icon = ''
            groups.setdefault(a.category or 'Other', []).append({'_id': str(a._id), 'name': a.amenity_name, 'icon': icon})
        return _ok('OK', groups=groups)


# ---------------------------------------------------------------------------------------------------------------- actions (shared by single + bulk)
def _image_count(p):
    return PropertyImage.objects.filter(property=p).count() + (1 if p.cover_image else 0) * 0


def _apply(request, p, action, data):
    """Returns (ok, message, code). Every action validates the current state, writes the change and one audit row."""
    cfg = get_settings()
    now = timezone.now()
    g = _gate(p)
    reason = re.sub(r'\s+', ' ', str(data.get('reason') or '')).strip()[:500]
    upd = Property.objects.filter(_id=p._id)
    if p.deleted_at is not None and action not in ('restore',):
        return False, 'This property is deleted. Restore it first.', 'property_deleted'
    if action in ('approve', 'publish'):
        if action == 'approve' and g not in ('Pending', 'Review', 'Disapproved', 'Rejected', 'Unpublished'):
            return False, 'This property is already approved.', 'invalid_state'
        if action == 'publish' and g != 'Unpublished':
            return False, 'Only an approved, unpublished property can be published.', 'invalid_state'
        if cfg['verification_required'] and not _verified(p):
            return False, 'Verification is required before approval or publishing. Verify the property first.', 'verification_required'
        if cfg['min_images'] and PropertyImage.objects.filter(property=p).count() < int(cfg['min_images']):
            return False, f"At least {cfg['min_images']} image(s) are required before approval or publishing.", 'images_required'
        new = 'Approved' if (action == 'publish' or cfg['auto_publish_on_approval']) else 'Unpublished'
        extra = {'approved_by': _admin_id(request), 'approved_at': now, 'rejection_reason': None} if action == 'approve' else {}
        upd.update(admin_approval=new, updated_at=now, **extra)
        _audit(request, p._id, action, {'admin_approval': g, 'name': _name(p)}, {'admin_approval': new})
        return True, ('Property approved' + (' and published.' if new == 'Approved' else '. Publish it when ready.')) if action == 'approve' else 'Property published.', ''
    if action == 'reject':
        if cfg['require_reject_reason'] and len(reason) < 3:
            return False, 'Rejection reason is required.', 'reason_required'
        if g in ('Disapproved', 'Rejected'):
            return False, 'This property is already rejected.', 'invalid_state'
        upd.update(admin_approval='Disapproved', rejection_reason=reason, rejected_by=_admin_id(request), rejected_at=now, updated_at=now)
        _audit(request, p._id, 'reject', {'admin_approval': g, 'name': _name(p)}, {'admin_approval': 'Disapproved'}, reason)
        return True, 'Property rejected. The owner can see the reason.', ''
    if action == 'unpublish':
        if g not in PUBLIC_GATES:
            return False, 'Only a listed property can be unpublished.', 'invalid_state'
        upd.update(admin_approval='Unpublished', updated_at=now)
        _audit(request, p._id, 'unpublish', {'admin_approval': g, 'name': _name(p)}, {'admin_approval': 'Unpublished'}, reason)
        return True, 'Property unpublished. It is hidden from the customer website.', ''
    if action in ('verify', 'unverify'):
        if action == 'verify':
            upd.update(verification_status='Verified', verified_by=_admin_id(request), verified_at=now, updated_at=now)
        else:
            upd.update(verification_status='Unverified', verified_by=None, verified_at=None, updated_at=now)
        _audit(request, p._id, action, {'verification': p.verification_status or 'Unverified', 'name': _name(p)}, {'verification': 'Verified' if action == 'verify' else 'Unverified'}, reason)
        return True, 'Property marked as verified. (Verification is an admin review flag, not a legal check.)' if action == 'verify' else 'Verification removed.', ''
    if action == 'feature':
        raw = data.get('days', cfg['featured_default_days'])
        until = None
        if str(raw) not in ('0', 'permanent', ''):
            try:
                days = int(raw)
                assert 1 <= days <= 3650
            except (TypeError, ValueError, AssertionError):
                return False, 'Featured duration must be between 1 and 3650 days (or 0 for no expiry).', 'invalid_duration'
            until = now + timedelta(days=days)
        upd.update(mark_as_featured='Yes', featured_until=until, featured_by=_admin_id(request), updated_at=now)
        _audit(request, p._id, 'feature', {'featured': _featured(p), 'name': _name(p)}, {'featured': True, 'featured_until': until})
        return True, 'Property marked as featured.', ''
    if action == 'unfeature':
        upd.update(mark_as_featured='No', featured_until=None, updated_at=now)
        _audit(request, p._id, 'unfeature', {'featured': _featured(p), 'name': _name(p)}, {'featured': False})
        return True, 'Featured status removed.', ''
    if action in ('sold', 'rented', 'available'):
        cat = p.property_category_type or ''
        if action == 'sold' and cat not in BUY_CATS:
            return False, 'Only a property listed for sale can be marked as sold.', 'invalid_state'
        if action == 'rented' and cat not in RENT_CATS:
            return False, 'Only a property listed for rent can be marked as rented.', 'invalid_state'
        new = {'sold': 'Sold', 'rented': 'Rented', 'available': 'Available'}[action]
        upd.update(available_status=new, updated_at=now)
        _audit(request, p._id, 'mark_' + action, {'available_status': p.available_status, 'name': _name(p)}, {'available_status': new}, reason)
        return True, f'Property marked as {new.lower()}.', ''
    if action == 'block':
        bad = _need_perm(request, 'block_permission', 'block properties')
        if bad:
            return False, bad.data['message'], 'elevated_required'
        if cfg['require_block_reason'] and len(reason) < 3:
            return False, 'Block reason is required.', 'reason_required'
        if g == 'Blocked':
            return False, 'This property is already blocked.', 'invalid_state'
        upd.update(admin_approval='Blocked', status_before_block=g, block_reason=reason, blocked_by=_admin_id(request), blocked_at=now, updated_at=now)
        _audit(request, p._id, 'block', {'admin_approval': g, 'name': _name(p)}, {'admin_approval': 'Blocked'}, reason)
        return True, 'Property blocked. It is hidden everywhere on the customer website.', ''
    if action == 'unblock':
        bad = _need_perm(request, 'block_permission', 'unblock properties')
        if bad:
            return False, bad.data['message'], 'elevated_required'
        if g != 'Blocked':
            return False, 'This property is not blocked.', 'invalid_state'
        prev = p.status_before_block or 'Unpublished'
        prev = 'Unpublished' if prev == 'Blocked' else prev
        upd.update(admin_approval=prev, block_reason=None, updated_at=now)
        _audit(request, p._id, 'unblock', {'admin_approval': 'Blocked', 'name': _name(p)}, {'admin_approval': prev}, reason)
        return True, 'Property unblocked.', ''
    if action == 'delete':
        bad = _need_perm(request, 'delete_permission', 'delete properties')
        if bad:
            return False, bad.data['message'], 'elevated_required'
        if cfg['require_delete_reason'] and len(reason) < 3:
            return False, 'Delete reason is required.', 'reason_required'
        upd.update(deleted_at=now, deleted_by=_admin_id(request), delete_reason=reason, status_before_delete=g, updated_at=now)
        _audit(request, p._id, 'delete', {'admin_approval': g, 'name': _name(p)}, {'deleted_at': now}, reason, detail=f'enquiries={PropertyEnquiry.objects.filter(property_id=str(p._id)).count()}')
        return True, 'Property deleted. It can be restored from the Deleted tab.', ''
    if action == 'restore':
        bad = _need_perm(request, 'restore_permission', 'restore properties')
        if bad:
            return False, bad.data['message'], 'elevated_required'
        if p.deleted_at is None:
            return False, 'This property is not deleted.', 'invalid_state'
        prev = p.status_before_delete or 'Unpublished'
        gate = 'Unpublished' if prev in PUBLIC_GATES else prev          # a restored property never becomes public by itself
        upd.update(deleted_at=None, deleted_by=None, delete_reason=None, status_before_delete=None, admin_approval=gate, updated_at=now)
        _audit(request, p._id, 'restore', {'deleted_at': p.deleted_at, 'name': _name(p)}, {'admin_approval': gate})
        return True, 'Property restored' + (' (not listed until you publish it).' if gate == 'Unpublished' else '.'), ''
    return False, 'Unknown action.', 'unknown_action'


def _single(action):
    class _V(_Editor):
        def post(self, request):
            p = _get(request.data.get('property_id'))
            if p is None:
                return _err('Property not found.', 404, code='property_not_found')
            if action not in ('block', 'unblock', 'delete', 'restore'):
                bad = _need_perm(request, 'edit_permission', 'change properties')
                if bad:
                    return bad
            ok, msg, code = _apply(request, p, action, request.data)
            if not ok:
                return _err(msg, 403 if code == 'elevated_required' else 409 if code in ('invalid_state', 'property_deleted', 'verification_required', 'images_required') else 400, code=code)
            p = _get(p._id)
            o, v, e = _load([p])
            return _ok(msg, property=_row(p, o, v, e))
    _V.__name__ = 'Property' + action.title().replace('_', '') + 'APIView'
    return _V


PropertyApproveAPIView, PropertyRejectAPIView, PropertyPublishAPIView, PropertyUnpublishAPIView = (_single(a) for a in ('approve', 'reject', 'publish', 'unpublish'))
PropertyVerifyAPIView, PropertyUnverifyAPIView, PropertyFeatureAPIView, PropertyUnfeatureAPIView = (_single(a) for a in ('verify', 'unverify', 'feature', 'unfeature'))
PropertySoldAPIView, PropertyRentedAPIView, PropertyAvailableAPIView = (_single(a) for a in ('sold', 'rented', 'available'))
PropertyBlockAPIView, PropertyUnblockAPIView, PropertyDeleteAPIView, PropertyRestoreAPIView = (_single(a) for a in ('block', 'unblock', 'delete', 'restore'))


class PropertyBulkAPIView(_Editor):
    """Runs one action over up to 100 properties. Each property succeeds or fails on its own; the response lists every result."""
    ALLOWED = ('approve', 'reject', 'publish', 'unpublish', 'block', 'delete')

    def post(self, request):
        action = str(request.data.get('action') or '')
        ids = request.data.get('ids')
        if action not in self.ALLOWED:
            return _err('Unsupported bulk action.', 400, code='invalid_action')
        if not isinstance(ids, list) or not ids or len(ids) > 100:
            return _err('Select between 1 and 100 properties.', 400, code='invalid_selection')
        if action not in ('block', 'delete'):
            bad = _need_perm(request, 'edit_permission', 'change properties')
            if bad:
                return bad
        results, okc = [], 0
        for pid in dict.fromkeys(str(i) for i in ids):
            p = _get(pid)
            if p is None:
                results.append({'_id': pid, 'name': '', 'ok': False, 'message': 'Property not found.'})
                continue
            ok, msg, _code = _apply(request, p, action, request.data)
            okc += ok
            results.append({'_id': pid, 'name': _name(p), 'ok': ok, 'message': msg})
        failed = len(results) - okc
        return _ok(f'{okc} of {len(results)} succeeded' + (f', {failed} failed.' if failed else '.'), results=results, succeeded=okc, failed=failed, all_ok=failed == 0)


class PropertyUpdateAPIView(_Editor):
    """Quick edit of the commonly corrected fields + amenities. The full form (Edit Property) keeps using the existing update API."""

    def post(self, request):
        bad = _need_perm(request, 'edit_permission', 'edit properties')
        if bad:
            return bad
        p = _get(request.data.get('property_id'))
        if p is None:
            return _err('Property not found.', 404, code='property_not_found')
        if p.deleted_at is not None:
            return _err('Restore the property before editing.', 409, code='property_deleted')
        d = request.data
        changes, prev, errors = {}, {}, {}
        for k, mx in TEXT_EDIT.items():
            if k in d:
                v = re.sub(r'\s+', ' ', str(d.get(k) or '')).strip() if k != 'property_description' else str(d.get(k) or '').strip()
                if k == 'city_name' and not v:
                    errors[k] = 'City is required.'
                elif len(v) > mx:
                    errors[k] = f'At most {mx} characters.'
                elif v != (getattr(p, k) or ''):
                    prev[k], changes[k] = getattr(p, k) or '', v
        for k in NUM_EDIT:
            if k in d and str(d.get(k)).strip() != '':
                n = _num(d.get(k))
                if n is None or n < 0 or n > 1e11:
                    errors[k] = 'Enter a valid amount.'
                elif n != (getattr(p, k) or 0):
                    prev[k], changes[k] = getattr(p, k), n
        for k in AREA_EDIT:
            if k in d and str(d.get(k)).strip() != '':
                n = _num(d.get(k))
                if n is None or n <= 0 or n > 1e8:
                    errors[k] = 'Enter a valid area.'
                else:
                    cur = getattr(p, k)
                    if str(n).rstrip('0').rstrip('.') != str(cur).rstrip('0').rstrip('.'):
                        prev[k], changes[k] = cur, (n if Property._meta.get_field(k).get_internal_type() in ('FloatField', 'IntegerField', 'DecimalField') else str(n).rstrip('0').rstrip('.'))
        if 'furnished_type' in d and str(d.get('furnished_type')).strip():
            v = str(d.get('furnished_type')).strip()
            if v not in FURNISHING:
                errors['furnished_type'] = 'Unknown furnishing option.'
            elif v != p.furnished_type:
                prev['furnished_type'], changes['furnished_type'] = p.furnished_type, v
        if 'bhk_type' in d and str(d.get('bhk_type')).strip():
            v = str(d.get('bhk_type')).strip()
            if v not in BHK:
                errors['bhk_type'] = 'Unknown configuration.'
            elif v != p.bhk_type:
                prev['bhk_type'], changes['bhk_type'] = p.bhk_type, v
        if 'amenities' in d:
            ids = d.get('amenities') if isinstance(d.get('amenities'), list) else [x for x in re.split(r'\s*,\s*', str(d.get('amenities') or '')) if x]
            ids = [str(i) for i in dict.fromkeys(ids)]
            known = {str(a._id) for a in Amenity.objects.filter(_id__in=[ObjectId(i) for i in ids if ObjectId.is_valid(i)])} if ids else set()
            if any(i not in known for i in ids):
                errors['amenities'] = 'One or more amenities do not exist in the amenity master list.'
            elif ','.join(ids) != (p.amenities or ''):
                prev['amenities'], changes['amenities'] = p.amenities or '', ','.join(ids)
        if errors:
            return _err('Please correct the highlighted fields.', 400, code='validation_error', errors=errors)
        if not changes:
            return _ok('Nothing to change.')
        Property.objects.filter(_id=p._id).update(updated_at=timezone.now(), **changes)
        _audit(request, p._id, 'update', {**prev, 'name': _name(p)}, changes)
        p = _get(p._id)
        o, v, e = _load([p])
        return _ok('Property updated successfully.', property=_row(p, o, v, e))


# ---------------------------------------------------------------------------------------------------------------- settings
class PropertySettingsAPIView(_Viewer):
    def post(self, request):
        cfg = get_settings()
        if not request.user.is_superuser:
            cfg = {k: v for k, v in cfg.items() if k in rbac.PAGE_RULE_KEYS}
        return _ok('OK', settings=cfg, can_edit=bool(request.user.is_superuser), viewer={'username': request.user.username, 'is_superuser': bool(request.user.is_superuser)},
                   options={'page_sizes': list(PAGE_SIZES), 'sorts': list(SORTS)})


class PropertySettingsSaveAPIView(_Editor):
    def post(self, request):
        if not request.user.is_superuser:
            return _err(f"You are signed in as '{request.user.username}' (staff). Only a superuser can change Property Management settings.", 403, code='elevated_required')
        d = request.data
        cur, new, errors = get_settings(), {}, {}
        for k in ('require_approval', 'auto_publish_on_approval', 'verification_required', 'require_reject_reason', 'require_delete_reason', 'require_block_reason'):
            v = d.get(k, cur[k])
            new[k] = v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')
        for k in ('edit_permission', 'delete_permission', 'block_permission', 'restore_permission'):
            new[k] = str(d.get(k, cur[k]))
            if new[k] not in ('staff', 'superuser'):
                errors[k] = 'Choose staff or superuser.'
        new['default_view'] = str(d.get('default_view', cur['default_view']))
        if new['default_view'] not in ('grid', 'table'):
            errors['default_view'] = 'Choose grid or table.'
        new['default_sort'] = str(d.get('default_sort', cur['default_sort']))
        if new['default_sort'] not in SORTS:
            errors['default_sort'] = 'Unknown sort order.'
        for k, lo, hi in (('default_page_size', 10, 100), ('featured_default_days', 1, 3650), ('min_images', 0, 50), ('listing_expiry_days', 0, 3650)):
            try:
                new[k] = int(d.get(k, cur[k]))
            except (TypeError, ValueError):
                new[k] = -1
            if not (lo <= new[k] <= hi) or (k == 'default_page_size' and new[k] not in PAGE_SIZES):
                errors[k] = f'Enter a value between {lo} and {hi}.'
        if errors:
            return _err('Please correct the highlighted settings.', 400, code='validation_error', errors=errors)
        try:
            _write_row(SETTINGS_KEY, 'property_management', new, None, str(request.user.username))
        except ConfigError as e:
            return _err(str(e), 409, code='conflict')
        _audit(request, '', 'settings_update', cur, new)
        return _ok('Settings saved.', settings=get_settings())
