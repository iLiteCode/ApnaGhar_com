"""Admin Project Management API.

Same conventions as user_admin / config_manager: DRF Token authentication, server-side authorisation on every call (staff = admin
panel account; settings need a superuser), JSON {status, message, ...}, append-only audit trail (project_admin_audit_log).

STATUS MODEL (no duplicate status fields): the existing `admin_approval` column is the single PUBLIC GATE that every public query already
filters on (`admin_approval='Approved'`). The two admin-facing statuses are derived from it:
    Approved     -> approval Approved,       publication Published     (public)
    Unpublished  -> approval Approved,       publication Unpublished   (hidden)
    Pending      -> approval Pending Review, publication Draft         (hidden)
    Disapproved  -> approval Rejected,       publication Draft         (hidden)
Soft delete reuses `deleted_at`. Featured reuses `mark_as_featured` plus an optional `featured_until`. Nothing is ever hard-deleted here."""
import json
import logging
import re
from collections import Counter
from datetime import datetime, timedelta, timezone as dt_tz

from bson import ObjectId
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from . import rbac
from . import auth_password as ap
from .config_manager import ConfigError, _Editor, _Viewer, _err, _get_row, _ok, _pub, _write_row
from .models import Amenity, Project, ProjectAdminAudit, ProjectEnquiry, ProjectImage, User, ViewProject

log = logging.getLogger('apnaghar.project_admin')

PAGE_SIZES = (10, 25, 50, 100)
SORTS = ('created_desc', 'created_asc', 'name_asc', 'name_desc', 'price_asc', 'price_desc', 'views_desc', 'enquiries_desc')
SETTINGS_KEY = 'project_management:settings'
DEFAULTS = {'require_approval': False, 'auto_publish_on_approval': True, 'default_view': 'grid', 'default_page_size': 10, 'default_sort': 'created_desc',
            'require_reject_reason': True, 'require_delete_reason': True, 'notify_on_approve': False, 'notify_on_reject': False,
            'featured_default_days': 30, 'max_images_per_project': 20, 'max_image_size_mb': 10}
EDITABLE = {'project_name': 100, 'project_description': 5000, 'rera_id': 100, 'construction_status': 100, 'possession_status': 100,
            'average_project_price': 100, 'city_name': 100, 'address_area': 255, 'congfigurations': 255, 'near_landmark': 255}
APPROVAL_LABEL = {'Approved': 'Approved', 'Unpublished': 'Approved', 'Pending': 'Pending Review', 'Disapproved': 'Rejected', 'Rejected': 'Rejected'}
PUBLICATION_LABEL = {'Approved': 'Published', 'Unpublished': 'Unpublished', 'Pending': 'Draft', 'Disapproved': 'Draft', 'Rejected': 'Draft'}


# ------------------------------------------------------------------------------------------------------------------ helpers
def _iso(v):
    return v.isoformat() if hasattr(v, 'isoformat') else v


def _oid(v):
    v = str(v or '').strip()
    return ObjectId(v) if ObjectId.is_valid(v) else None


def _admin_id(request):
    return str(getattr(request.user, 'pk', '') or '')


def _media(name):
    n = str(name or '').strip()
    if not n:
        return ''
    return n if n.startswith(('http://', 'https://', '/')) else '/media/' + n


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
            actor_id=_admin_id(request), actor_username=str(getattr(request.user, 'username', '') or '')[:150], project_id=str(pid or ''), action=action,
            previous_json=json.dumps(prev or {}, default=str), updated_json=json.dumps(new or {}, default=str), reason=str(reason or '')[:500],
            ok=1 if ok else 0, detail=str(detail)[:300], ip_address=ap._ip(request))
    except Exception as e:     # noqa: BLE001 - an audit failure must not hide the real outcome
        log.error('project audit write failed: %s', type(e).__name__)


def _hist(h):
    return {'action': h.action, 'actor': h.actor_username, 'reason': h.reason, 'ok': bool(h.ok), 'created_at': _iso(h.created_at),
            'previous': json.loads(h.previous_json or '{}'), 'updated': json.loads(h.updated_json or '{}'), 'project_id': h.project_id}


def expire_featured():
    """A featured period that has run out is switched off the next time anything reads projects (admin or public lists)."""
    try:
        Project.objects.filter(mark_as_featured='Yes', featured_until__lte=timezone.now()).update(mark_as_featured='No', featured_until=None)
        _bump_catalog()
    except Exception as e:     # noqa: BLE001
        log.warning('featured expiry skipped: %s', type(e).__name__)


def _num(v):
    try:
        return float(str(v).replace(',', '').strip())
    except (TypeError, ValueError):
        return None


def _price_range(p):
    """average_project_price is free text such as '1500000' or '500000 - 7500000'. Returns (min, max) or (None, None)."""
    parts = [x for x in (_num(t) for t in re.split(r'\s*-\s*|\s+to\s+', str(p.average_project_price or ''))) if x is not None]
    return (min(parts), max(parts)) if parts else (None, None)


def _bhks(p):
    return [float(x) for x in re.findall(r'\d+(?:\.\d+)?', str(p.congfigurations or ''))]


def _state(p):
    if p.deleted_at is not None:
        return 'deleted'
    return {'Approved': 'published', 'Unpublished': 'unpublished', 'Pending': 'pending', 'Disapproved': 'rejected', 'Rejected': 'rejected'}.get(p.admin_approval or '', 'pending')


def _featured(p):
    if (p.mark_as_featured or '') != 'Yes':
        return False
    return not (p.featured_until and p.featured_until <= timezone.now())


def _builders(projects):
    ids = list({_oid(p.user_id) for p in projects if _oid(p.user_id)})
    return {str(u._id): u for u in User.objects.filter(_id__in=ids)} if ids else {}


def _counts(model, field, ids):
    out = Counter()
    if ids:
        for x in model.objects.filter(**{field + '__in': ids}).values_list(field, flat=True):
            out[str(x)] += 1
    return out


def _row(p, builders, views, enq):
    b = builders.get(str(p.user_id))
    lo, hi = _price_range(p)
    pid = str(p._id)
    return {
        '_id': pid, 'project_name': p.project_name or '', 'builder_id': str(p.user_id or ''),
        'builder_name': (b.full_name if b else '') or p.connect_to_name or '', 'company_name': (b.company_name if b else '') or p.developer or '',
        'city_name': p.city_name or '', 'address_area': p.address_area or '', 'building_type': p.building_type or '', 'project_type': p.sub_sub_project_type or '',
        'average_project_price': p.average_project_price or '', 'price_min': lo, 'price_max': hi, 'congfigurations': p.congfigurations or '',
        'carpet_area': p.carpet_area or '', 'carpet_area_unit': p.carpet_area_unit or '', 'rera_id': p.rera_id or '',
        'construction_status': p.possession_status or p.construction_status or '', 'possession_date': _iso(p.possession_date) if p.possession_date else (p.possession_by or ''),
        'approval_status': APPROVAL_LABEL.get(p.admin_approval or '', 'Pending Review'), 'publication_status': PUBLICATION_LABEL.get(p.admin_approval or '', 'Draft'),
        'state': _state(p), 'admin_approval': p.admin_approval or '', 'featured': _featured(p), 'featured_until': _iso(p.featured_until),
        'cover_image': _media(str(p.cover_image) if p.cover_image else ''), 'logo': _media(str(p.logo) if p.logo else ''),
        'created_at': _iso(p.created_at), 'updated_at': _iso(p.updated_at), 'views': views.get(pid, 0), 'enquiries': enq.get(pid, 0),
        'rejection_reason': p.rejection_reason or '', 'deleted_at': _iso(p.deleted_at), 'posted_by_admin': p.posted_by_admin or 'No',
    }


def _load(projects):
    ids = [str(p._id) for p in projects]
    return _builders(projects), _counts(ViewProject, 'project_id', ids), _counts(ProjectEnquiry, 'project_id', ids)


def _get(pid):
    oid = _oid(pid)
    return Project.objects.filter(_id=oid).first() if oid else None


def _reason(request, setting, label):
    reason = re.sub(r'\s+', ' ', str(request.data.get('reason') or '')).strip()
    if get_settings()[setting] and len(reason) < 3:
        return None, _err(f'{label} reason is required.', code='reason_required')
    return reason[:500], None


def _notify_builder(p, kind):
    """E-mails the project owner (existing e-mail service, existing 'security_notification' template wording is generic, so this is
    opt-in via settings and off by default)."""
    if not get_settings().get(kind):
        return
    try:
        from . import email_service as es
        u = User.objects.filter(_id=_oid(p.user_id)).first()
        if u and u.email and es.email_available():
            es.send_template_async(u.email.strip().lower(), 'security_notification', {'user_name': (u.full_name or '').strip() or 'there'}, 'en',
                                   email_type='security_notification', user_id=str(u._id))
    except Exception as e:     # noqa: BLE001
        log.warning('project notification failed: %s', type(e).__name__)


# ------------------------------------------------------------------------------------------------------------------ list / stats
def _filtered_rows(d):
    expire_featured()
    scope = str(d.get('scope') or 'all').lower()
    qs = Project.objects.all()
    qs = qs.filter(deleted_at__isnull=False) if scope == 'deleted' else qs.filter(deleted_at__isnull=True)
    s = str(d.get('search') or '').strip()
    projects = list(qs)
    builders, views, enq = _load(projects)
    rows = [_row(p, builders, views, enq) for p in projects]
    oid = _oid(s)

    def txt(r, k):
        return str(r.get(k) or '').lower()

    def keep(r):
        st = r['state']
        if scope == 'published' and st != 'published':
            return False
        if scope in ('pending', 'rejected', 'unpublished') and st != scope:
            return False
        if scope == 'featured' and not (r['featured'] and st != 'deleted'):
            return False
        if scope == 'under_construction' and 'under' not in txt(r, 'construction_status'):
            return False
        if scope == 'ready' and 'ready' not in txt(r, 'construction_status'):
            return False
        if s and not (s.lower() in txt(r, 'project_name') or s.lower() in txt(r, 'builder_name') or s.lower() in txt(r, 'company_name') or s.lower() in txt(r, 'city_name')
                      or s.lower() in txt(r, 'address_area') or s.lower() in txt(r, 'rera_id') or (oid and r['_id'] == str(oid))):
            return False
        for k, f in (('project_name', 'project_name'), ('builder_name', 'builder_name'), ('city', 'city_name'), ('locality', 'address_area')):
            v = str(d.get(k) or '').strip().lower()
            if v and v not in txt(r, f):
                return False
        bt = str(d.get('building_type') or '').strip().lower()
        if bt and txt(r, 'building_type') != bt:
            return False
        if str(d.get('approval_status') or '') and r['approval_status'] != d['approval_status']:
            return False
        if str(d.get('publication_status') or '') and r['publication_status'] != d['publication_status']:
            return False
        cs = str(d.get('construction_status') or '').strip().lower()
        if cs and cs not in txt(r, 'construction_status'):
            return False
        ft = d.get('featured')
        if ft in (True, 'true', '1') and not r['featured']:
            return False
        if ft in (False, 'false', '0') and r['featured']:
            return False
        rs = str(d.get('rera_status') or '').lower()
        if rs == 'provided' and not r['rera_id'].strip():
            return False
        if rs == 'not_provided' and r['rera_id'].strip():
            return False
        lo, hi = _num(d.get('min_price')), _num(d.get('max_price'))
        if lo is not None and (r['price_max'] is None or r['price_max'] < lo):
            return False
        if hi is not None and (r['price_min'] is None or r['price_min'] > hi):
            return False
        bhk = str(d.get('configuration') or '').strip()
        if bhk:
            nums = [float(x) for x in re.findall(r'\d+(?:\.\d+)?', r['congfigurations'])]
            want = 5.0 if bhk.startswith('5') else float(bhk[0])
            if not any((n >= 5 if bhk.startswith('5') else n == want) for n in nums):
                return False
        d1, d2 = parse_date(str(d.get('date_from') or '')), parse_date(str(d.get('date_to') or ''))
        cd = (r['created_at'] or '')[:10]
        if d1 and cd < d1.isoformat():
            return False
        if d2 and cd > d2.isoformat():
            return False
        p1, p2 = parse_date(str(d.get('possession_from') or '')), parse_date(str(d.get('possession_to') or ''))
        pdv = str(r['possession_date'] or '')[:10]
        if (p1 or p2) and not re.match(r'\d{4}-\d{2}-\d{2}', pdv):
            return False
        if p1 and pdv < p1.isoformat():
            return False
        if p2 and pdv > p2.isoformat():
            return False
        return True
    rows = [r for r in rows if keep(r)]
    return scope, rows


class ProjectListAPIView(_Viewer):
    def post(self, request):
        d = request.data
        cfg = get_settings()
        scope, rows = _filtered_rows(d)
        sort = d.get('sort') if d.get('sort') in SORTS else cfg['default_sort']
        keyf = {'created': lambda r: r['created_at'] or '', 'name': lambda r: (r['project_name'] or '').casefold(), 'price': lambda r: r['price_min'] if r['price_min'] is not None else -1,
                'views': lambda r: r['views'], 'enquiries': lambda r: r['enquiries']}[sort.split('_')[0]]
        rows.sort(key=keyf, reverse=sort.endswith('_desc'))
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
        empty_db = total == 0 and not Project.objects.filter(deleted_at__isnull=True).exists() and scope != 'deleted'
        return _ok('OK', projects=rows[(page - 1) * size: page * size], total=total, page=page, page_size=size, pages=pages, sort=sort, database_empty=empty_db)


class ProjectStatsAPIView(_Viewer):
    def post(self, request):
        expire_featured()
        projects = list(Project.objects.filter(deleted_at__isnull=True))
        c = Counter()
        for p in projects:
            st = _state(p)
            c['total'] += 1
            c[st] += 1
            cs = (p.possession_status or p.construction_status or '').lower()
            c['under_construction'] += 'under' in cs
            c['ready'] += 'ready' in cs
            c['featured'] += _featured(p)
        return _ok('OK', stats={'total': c['total'], 'published': c['published'], 'pending': c['pending'], 'rejected': c['rejected'], 'unpublished': c['unpublished'],
                                'under_construction': c['under_construction'], 'ready': c['ready'], 'featured': c['featured'],
                                'deleted': Project.objects.filter(deleted_at__isnull=False).count()})


# ------------------------------------------------------------------------------------------------------------------ detail
class ProjectDetailAPIView(_Viewer):
    def post(self, request):
        p = _get(request.data.get('project_id'))
        if p is None:
            return _err('Project not found.', 404, code='project_not_found')
        b, v, e = _load([p])
        d = _row(p, b, v, e)
        builder = b.get(str(p.user_id))
        ids = [x for x in re.split(r'\s*,\s*', str(p.amenities or '')) if ObjectId.is_valid(x)]
        groups = {}
        for a in Amenity.objects.filter(_id__in=[ObjectId(x) for x in ids]):
            icon = ''
            try:
                icon = a.amenity_icon.url if a.amenity_icon and a.amenity_icon.name else ''
            except Exception:     # noqa: BLE001
                icon = ''
            groups.setdefault(a.category or 'Other', []).append({'_id': str(a._id), 'name': a.amenity_name, 'icon': icon})
        gallery = [_media(str(i.image)) for i in ProjectImage.objects.filter(project=p)]
        d.update({
            'description': p.project_description or '', 'builder': {'_id': str(p.user_id), 'name': (builder.full_name if builder else '') or p.connect_to_name or '',
                                                                      'company': (builder.company_name if builder else '') or p.developer or '',
                                                                      'email': (builder.email if builder else '') or p.connect_to_email or '', 'phone': p.connect_to_no or '',
                                                                      'city': (builder.city if builder else '') or ''},
            'contact': {'name': p.connect_to_name or '', 'email': p.connect_to_email or '', 'phone': p.connect_to_no or ''},
            'address': p.address or '', 'state_name': p.state or '', 'country': p.country or '', 'zip_code': p.zip_code or '', 'latitude': p.latitude or '', 'longitude': p.longitude or '',
            'near_landmark': p.near_landmark or '', 'launch_date': _iso(p.launch_date) if p.launch_date else '', 'built_up_area': getattr(p, 'area', '') or '',
            'furnished_type': p.furnished_type or '', 'total_project_size': p.total_project_size or '', 'units': p.units or '',
            'gallery': gallery, 'brochure': _media(str(p.brochure_doc)) if p.brochure_doc else '', 'video_url': p.video_url or '', 'property_video': _media(str(p.property_video)) if p.property_video else '',
            'virtual_tour': p.virtual_tour_availability or '', 'amenity_groups': groups,
            'approved_by': p.approved_by or '', 'approved_at': _iso(p.approved_at), 'rejected_at': _iso(p.rejected_at),
            'delete_reason': p.delete_reason or '', 'public_url': f'/projectdetail/{p._id}',
            'history': [_hist(h) for h in ProjectAdminAudit.objects.filter(project_id=str(p._id)).order_by('-created_at')[:15]],
        })
        return _ok('OK', project=d)


class ProjectEnquiriesAPIView(_Viewer):
    def post(self, request):
        p = _get(request.data.get('project_id'))
        if p is None:
            return _err('Project not found.', 404, code='project_not_found')
        from .enquiry_center import visible
        items = visible(ProjectEnquiry.objects.filter(project_id=str(p._id)), 'project').order_by('-created_at')[:100]
        return _ok('OK', total=visible(ProjectEnquiry.objects.filter(project_id=str(p._id)), 'project').count(),
                   items=[{'_id': str(e._id), 'name': e.name, 'contact_number': e.contact_number, 'message': e.message, 'created_at': _iso(e.created_at)} for e in items])


class ProjectActivityAPIView(_Viewer):
    def post(self, request):
        qs = ProjectAdminAudit.objects.all()
        pid = str(request.data.get('project_id') or '').strip()
        if pid:
            qs = qs.filter(project_id=pid)
        try:
            limit = min(100, max(1, int(request.data.get('limit') or 25)))
        except (TypeError, ValueError):
            limit = 25
        qs = qs.order_by('-created_at')
        return _ok('OK', total=qs.count(), items=[_hist(h) for h in qs[:limit]])


# ------------------------------------------------------------------------------------------------------------------ analytics
def _month(dt):
    return dt.strftime('%Y-%m') if dt else ''


class ProjectAnalyticsAPIView(_Viewer):
    def post(self, request):
        projects = list(Project.objects.filter(deleted_at__isnull=True))
        builders, views, enq = _load(projects)
        names = {str(p._id): p.project_name for p in projects}
        by_city, by_builder, by_cs, monthly = Counter(), Counter(), Counter(), Counter()
        for p in projects:
            by_city[p.city_name or 'Not set'] += 1
            b = builders.get(str(p.user_id))
            by_builder[((b.full_name if b else '') or p.connect_to_name or 'Unknown')] += 1
            by_cs[(p.possession_status or p.construction_status or 'Not set')] += 1
            monthly[_month(p.created_at)] += 1
        ids = list(names)
        v_month, e_month = Counter(), Counter()
        for ts in ViewProject.objects.filter(project_id__in=ids).values_list('timestamp', flat=True):
            v_month[_month(ts)] += 1
        for ts in ProjectEnquiry.objects.filter(project_id__in=ids).values_list('created_at', flat=True):
            e_month[_month(ts)] += 1
        top = sorted(ids, key=lambda i: views.get(i, 0), reverse=True)[:5]
        top_enq = sorted(ids, key=lambda i: enq.get(i, 0), reverse=True)[:5]
        pack = lambda c, n=12: [{'label': k, 'value': v} for k, v in sorted(c.items(), key=lambda x: x[0])[-n:] if k]
        rank = lambda c, n=8: [{'label': k, 'value': v} for k, v in c.most_common(n)]
        tracked = ViewProject.objects.count() > 0
        return _ok('OK', analytics={
            'total_views': sum(views.values()) if tracked else None, 'total_enquiries': sum(enq.values()),
            'most_viewed': [{'_id': i, 'label': names[i], 'value': views.get(i, 0)} for i in top] if tracked else None,
            'most_enquired': [{'_id': i, 'label': names[i], 'value': enq.get(i, 0)} for i in top_enq if enq.get(i, 0)],
            'by_city': rank(by_city), 'by_builder': rank(by_builder), 'by_construction_status': rank(by_cs),
            'monthly_submissions': pack(monthly), 'monthly_views': pack(v_month) if tracked else None, 'enquiry_trend': pack(e_month) if sum(e_month.values()) else None,
            'note': 'Figures come from the viewed_project and project enquiry records; a section is null when nothing has been tracked.'})


# ------------------------------------------------------------------------------------------------------------------ workflow actions
def _flip(request, new_gate, action, allowed_from, why, extra=None, reason=''):
    p = _get(request.data.get('project_id'))
    if p is None:
        return None, _err('Project not found.', 404, code='project_not_found')
    if p.deleted_at is not None:
        return None, _err('This project is deleted. Restore it first.', 409, code='project_deleted')
    cur = p.admin_approval or 'Pending'
    if cur not in allowed_from:
        return None, _err(why, 409, code='invalid_state', current=cur)
    fields = {'admin_approval': new_gate, 'updated_at': timezone.now(), **(extra or {})}
    Project.objects.filter(_id=p._id).update(**fields)
    _audit(request, p._id, action, {'admin_approval': cur}, {'admin_approval': new_gate}, reason)
    return _get(p._id), None


class ProjectApproveAPIView(_Editor):
    def post(self, request):
        gate = 'Approved' if get_settings()['auto_publish_on_approval'] else 'Unpublished'
        p, bad = _flip(request, gate, 'approve', ('Pending', 'Disapproved', 'Rejected'), 'Only a pending or rejected project can be approved.',
                       {'approved_by': _admin_id(request), 'approved_at': timezone.now(), 'rejection_reason': None})
        if bad:
            return bad
        _notify_builder(p, 'notify_on_approve')
        b, v, e = _load([p])
        return _ok('Project approved' + (' and published.' if gate == 'Approved' else '. Publish it when ready.'), project=_row(p, b, v, e))


class ProjectRejectAPIView(_Editor):
    def post(self, request):
        reason, bad = _reason(request, 'require_reject_reason', 'Rejection')
        if bad:
            return bad
        p, bad = _flip(request, 'Disapproved', 'reject', ('Pending', 'Approved', 'Unpublished'), 'This project is already rejected.',
                       {'rejection_reason': reason, 'rejected_by': _admin_id(request), 'rejected_at': timezone.now()}, reason)
        if bad:
            return bad
        _notify_builder(p, 'notify_on_reject')
        b, v, e = _load([p])
        return _ok('Project rejected. The builder can see the reason and resubmit.', project=_row(p, b, v, e))


class ProjectReopenAPIView(_Editor):
    """Sends a rejected project back to review (after the builder has corrected it)."""

    def post(self, request):
        p, bad = _flip(request, 'Pending', 'reopen', ('Disapproved', 'Rejected'), 'Only a rejected project can be sent back to review.')
        if bad:
            return bad
        b, v, e = _load([p])
        return _ok('Project is back in Pending Review.', project=_row(p, b, v, e))


class ProjectPublishAPIView(_Editor):
    def post(self, request):
        p, bad = _flip(request, 'Approved', 'publish', ('Unpublished',), 'Only an approved, unpublished project can be published. Approve it first.')
        if bad:
            return bad
        b, v, e = _load([p])
        return _ok('Project published. It is now visible on the customer website.', project=_row(p, b, v, e))


class ProjectUnpublishAPIView(_Editor):
    def post(self, request):
        reason = str(request.data.get('reason') or '').strip()[:500]
        p, bad = _flip(request, 'Unpublished', 'unpublish', ('Approved',), 'Only a published project can be unpublished.', None, reason)
        if bad:
            return bad
        b, v, e = _load([p])
        return _ok('Project unpublished. It is hidden from the customer website.', project=_row(p, b, v, e))


class ProjectFeatureAPIView(_Editor):
    def post(self, request):
        p = _get(request.data.get('project_id'))
        if p is None:
            return _err('Project not found.', 404, code='project_not_found')
        if p.deleted_at is not None:
            return _err('This project is deleted. Restore it first.', 409, code='project_deleted')
        cfg = get_settings()
        raw = request.data.get('days', cfg['featured_default_days'])
        until = None
        if str(raw) not in ('0', 'permanent', ''):
            try:
                days = int(raw)
                assert 1 <= days <= 3650
            except (TypeError, ValueError, AssertionError):
                return _err('Featured duration must be between 1 and 3650 days (or 0 for no expiry).', 400, code='invalid_duration')
            until = timezone.now() + timedelta(days=days)
        Project.objects.filter(_id=p._id).update(mark_as_featured='Yes', featured_until=until, featured_by=_admin_id(request), updated_at=timezone.now())
        _audit(request, p._id, 'feature', {'featured': _featured(p)}, {'featured': True, 'featured_until': until})
        p = _get(p._id)
        b, v, e = _load([p])
        return _ok('Project marked as featured.', project=_row(p, b, v, e))


class ProjectUnfeatureAPIView(_Editor):
    def post(self, request):
        p = _get(request.data.get('project_id'))
        if p is None:
            return _err('Project not found.', 404, code='project_not_found')
        Project.objects.filter(_id=p._id).update(mark_as_featured='No', featured_until=None, updated_at=timezone.now())
        _audit(request, p._id, 'unfeature', {'featured': _featured(p)}, {'featured': False})
        p = _get(p._id)
        b, v, e = _load([p])
        return _ok('Featured status removed.', project=_row(p, b, v, e))


class ProjectDeleteAPIView(_Editor):
    def post(self, request):
        p = _get(request.data.get('project_id'))
        if p is None:
            return _err('Project not found.', 404, code='project_not_found')
        if p.deleted_at is not None:
            return _err('This project is already deleted.', 409, code='already_deleted')
        reason, bad = _reason(request, 'require_delete_reason', 'Delete')
        if bad:
            return bad
        now = timezone.now()
        # soft delete: images, enquiries, payments and the audit trail stay exactly where they are; public queries already skip deleted_at
        Project.objects.filter(_id=p._id).update(deleted_at=now, deleted_by=_admin_id(request), delete_reason=reason, status_before_delete=p.admin_approval or 'Pending', updated_at=now)
        _audit(request, p._id, 'delete', {'admin_approval': p.admin_approval}, {'deleted_at': now}, reason, detail=f'enquiries={ProjectEnquiry.objects.filter(project_id=str(p._id)).count()}')
        return _ok('Project deleted. It can be restored from the Deleted tab.')


class ProjectRestoreAPIView(_Editor):
    def post(self, request):
        p = _get(request.data.get('project_id'))
        if p is None:
            return _err('Project not found.', 404, code='project_not_found')
        if p.deleted_at is None:
            return _err('This project is not deleted.', 409, code='not_deleted')
        prev = p.status_before_delete or p.admin_approval or 'Pending'
        gate = 'Unpublished' if prev == 'Approved' else prev          # a restored project never goes public by itself
        Project.objects.filter(_id=p._id).update(deleted_at=None, deleted_by=None, delete_reason=None, status_before_delete=None, admin_approval=gate, updated_at=timezone.now())
        _audit(request, p._id, 'restore', {'deleted_at': p.deleted_at, 'admin_approval': p.admin_approval}, {'admin_approval': gate})
        p = _get(p._id)
        b, v, e = _load([p])
        return _ok('Project restored' + (' (not public until you publish it).' if gate == 'Unpublished' else '.'), project=_row(p, b, v, e))


class ProjectUpdateAPIView(_Editor):
    """Quick update of the commonly corrected fields. The full form (Edit Project) keeps using the existing update_project API."""

    def post(self, request):
        p = _get(request.data.get('project_id'))
        if p is None:
            return _err('Project not found.', 404, code='project_not_found')
        if p.deleted_at is not None:
            return _err('Restore the project before editing.', 409, code='project_deleted')
        changes, prev, errors = {}, {}, {}
        for k, mx in EDITABLE.items():
            if k in request.data:
                v = re.sub(r'\s+', ' ', str(request.data.get(k) or '')).strip() if k != 'project_description' else str(request.data.get(k) or '').strip()
                if k == 'project_name' and len(v) < 2:
                    errors[k] = 'Project name is required.'
                elif len(v) > mx:
                    errors[k] = f'At most {mx} characters.'
                elif k == 'average_project_price' and v and not re.fullmatch(r'[\d,\.\s\-]+|[\d,\.\s]+\s*to\s*[\d,\.\s]+', v):
                    errors[k] = 'Use a number or a range such as 5000000 - 7500000.'
                elif v != (getattr(p, k) or ''):
                    prev[k], changes[k] = getattr(p, k) or '', v
        if errors:
            return _err('Please correct the highlighted fields.', 400, code='validation_error', errors=errors)
        if not changes:
            return _ok('Nothing to change.')
        Project.objects.filter(_id=p._id).update(updated_at=timezone.now(), **changes)
        _audit(request, p._id, 'project_update', prev, changes)
        p = _get(p._id)
        b, v, e = _load([p])
        return _ok('Project updated successfully.', project=_row(p, b, v, e))


# ------------------------------------------------------------------------------------------------------------------ settings
class ProjectSettingsAPIView(_Viewer):
    def post(self, request):
        cfg = get_settings()
        if not request.user.is_superuser:
            cfg = {k: v for k, v in cfg.items() if k in rbac.PAGE_RULE_KEYS}
        return _ok('OK', settings=cfg, can_edit=bool(request.user.is_superuser),
                   viewer={'username': request.user.username, 'is_superuser': bool(request.user.is_superuser)}, options={'page_sizes': list(PAGE_SIZES), 'sorts': list(SORTS)})


class ProjectSettingsSaveAPIView(_Editor):
    def post(self, request):
        if not request.user.is_superuser:
            return _err(f"You are signed in as '{request.user.username}' (staff). Only a superuser can change Project Management settings.", 403, code='elevated_required')
        d = request.data
        cur, new, errors = get_settings(), {}, {}

        def boolean(k):
            v = d.get(k, cur[k])
            return v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')

        for k in ('require_approval', 'auto_publish_on_approval', 'require_reject_reason', 'require_delete_reason', 'notify_on_approve', 'notify_on_reject'):
            new[k] = boolean(k)
        new['default_view'] = str(d.get('default_view', cur['default_view']))
        if new['default_view'] not in ('grid', 'table'):
            errors['default_view'] = 'Choose grid or table.'
        new['default_sort'] = str(d.get('default_sort', cur['default_sort']))
        if new['default_sort'] not in SORTS:
            errors['default_sort'] = 'Unknown sort order.'
        for k, lo, hi in (('default_page_size', 10, 100), ('featured_default_days', 1, 3650), ('max_images_per_project', 1, 100), ('max_image_size_mb', 1, 50)):
            try:
                new[k] = int(d.get(k, cur[k]))
            except (TypeError, ValueError):
                new[k] = -1
            if not (lo <= new[k] <= hi) or (k == 'default_page_size' and new[k] not in PAGE_SIZES):
                errors[k] = f'Enter a value between {lo} and {hi}' + (' (10, 25, 50 or 100)' if k == 'default_page_size' else '') + '.'
        if errors:
            return _err('Please correct the highlighted settings.', 400, code='validation_error', errors=errors)
        try:
            _write_row(SETTINGS_KEY, 'project_management', new, None, str(request.user.username))
        except ConfigError as e:
            return _err(str(e), 409, code='conflict')
        _audit(request, '', 'settings_update', cur, new)
        return _ok('Settings saved.', settings=get_settings())
