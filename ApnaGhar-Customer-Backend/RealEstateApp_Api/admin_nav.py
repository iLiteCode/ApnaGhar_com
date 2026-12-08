"""Admin console navigation API: who is signed in, what they may open, live sidebar counts, the admin account list and the audit feed.

Authorisation is decided HERE and in rbac.py from the authenticated Django account (token), never from anything the browser sends:
  * superuser -> every module and permission
  * staff     -> only the permissions a Super Admin stored for that account (rbac.py); Settings, Legal, Admin Accounts and Audit Logs never."""
import logging
from datetime import timedelta, timezone as dt_tz

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication
from rest_framework.authtoken.models import Token
from rest_framework.permissions import BasePermission
from rest_framework.views import APIView

from . import rbac
from .config_manager import _Viewer, _ok, _err
from .models import AuthAuditLog, ConfigurationAuditLog, Project, ProjectAdminAudit, ProjectEnquiry, Property, PropertyEnquiry, UserAdminAudit

log = logging.getLogger('apnaghar.admin_nav')


class IsActiveSuperuser(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active and u.is_staff and u.is_superuser)


class _Super(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsActiveSuperuser]


def _iso(v):
    return v.isoformat() if hasattr(v, 'isoformat') else v


class NavMeAPIView(_Viewer):
    def post(self, request):
        u = request.user
        full = (' '.join(x for x in (u.first_name, u.last_name) if x)).strip()
        profile = {} if u.is_superuser else rbac.profile_of(u.pk)
        return _ok('OK', admin={'id': u.pk, 'username': u.username, 'full_name': full or u.username, 'email': u.email or '', 'role': rbac.role_label(u),
                                'role_code': rbac.role_of(u), 'is_superuser': bool(u.is_superuser), 'is_staff': bool(u.is_staff),
                                'department': profile.get('department', ''), 'designation': profile.get('designation', ''),
                                'must_change_password': bool(profile.get('must_change_password'))},
                   modules=rbac.nav_modules(u), permissions=sorted(rbac.permissions_for(u)), super_only=list(rbac.SUPER_ONLY))


class NavDeniedAPIView(_Viewer):
    """The console reports that a signed-in admin typed a URL they may not open (the page itself loads no data)."""

    def post(self, request):
        path = str(request.data.get('path') or '')[:200]
        rbac.audit(request, 'unauthorized_page', module='console', ok=False, detail=path.split('?')[0])
        return _ok('Recorded.')


class NavCountsAPIView(_Viewer):
    """Live numbers for the sidebar badges. `new_enquiries` = enquiries received in the last 7 days (enquiries carry no read/handled flag).
    A Staff Admin only receives the counts of modules the account can open."""

    def post(self, request):
        since = timezone.now() - timedelta(days=7)
        out = {}
        try:
            if rbac.has(request.user, 'properties.view', 'property_approvals.view'):
                out['pending_properties'] = Property.objects.filter(deleted_at__isnull=True, admin_approval__in=['Pending', 'Review']).count()
            if rbac.has(request.user, 'projects.view', 'project_approvals.view'):
                out['pending_projects'] = Project.objects.filter(deleted_at__isnull=True, admin_approval='Pending').count()
            if rbac.has(request.user, 'enquiries.view'):
                from .enquiry_center import visible
                out['new_enquiries'] = (visible(PropertyEnquiry.objects.filter(created_at__gte=since), 'property').count()
                                        + visible(ProjectEnquiry.objects.filter(created_at__gte=since), 'project').count())
        except Exception as e:     # noqa: BLE001
            log.error('nav counts failed: %s', type(e).__name__)
            return _err('Counts are temporarily unavailable.', 503, code='counts_unavailable')
        return _ok('OK', counts=out, window_days=7, generated_at=_iso(timezone.now()))


class NavAccountsAPIView(_Super):
    """Admin-panel accounts (Django auth). No passwords, hashes or token values are ever returned."""

    def post(self, request):
        role = str(request.data.get('role') or 'all').lower()
        U = get_user_model()
        tokens = set(Token.objects.values_list('user_id', flat=True))
        deleted = {p['_id'] for p in rbac.db().staff_profiles.find({'deleted_at': {'$ne': None}}, {'_id': 1})}
        everyone = []
        for u in sorted(U.objects.all(), key=lambda x: x.pk):          # boolean filters on auth_user are not supported by the Mongo driver
            if not u.is_staff or u.pk in deleted:
                continue
            full = (' '.join(x for x in (u.first_name, u.last_name) if x)).strip()
            everyone.append({'id': u.pk, 'username': u.username, 'full_name': full or '', 'email': u.email or '', 'role': rbac.role_label(u), 'is_superuser': bool(u.is_superuser),
                             'is_active': bool(u.is_active), 'last_login': _iso(u.last_login), 'date_joined': _iso(u.date_joined), 'has_active_session': u.pk in tokens})
        # counted over ALL accounts, so the tab numbers do not change with the tab being viewed
        counts = {'all': len(everyone), 'super': sum(r['is_superuser'] for r in everyone), 'staff': sum(not r['is_superuser'] for r in everyone)}
        rows = [r for r in everyone if not (role == 'super' and not r['is_superuser'] or role == 'staff' and r['is_superuser'])]
        return _ok('OK', accounts=rows, total=len(rows), counts=counts)


SOURCES = ('all', 'staff', 'users', 'properties', 'projects', 'auth', 'settings')


class NavAuditAPIView(_Super):
    """One read-only feed over the existing audit collections. Only who / what / when / why is shown, never the stored before/after values."""

    def post(self, request):
        src = str(request.data.get('source') or 'all').lower()
        if src not in SOURCES:
            return _err('Unknown log source.', 400, code='invalid_source')
        q = str(request.data.get('search') or '').strip().lower()
        try:
            size = min(100, max(10, int(request.data.get('page_size') or 25)))
            page = max(1, int(request.data.get('page') or 1))
        except (TypeError, ValueError):
            size, page = 25, 1
        rows = []
        cap = 400      # newest rows per source; plenty for an admin feed and keeps the response small
        if src in ('all', 'staff'):
            for r in rbac.db().staff_audit_log.find().sort('at', -1).limit(cap):
                at = r['at'] if r['at'].tzinfo else r['at'].replace(tzinfo=dt_tz.utc)
                rows.append({'source': 'staff', 'action': r['action'], 'actor': r['actor'], 'target': r.get('target', ''), 'reason': r.get('detail', '') or r.get('module', ''),
                             'ok': bool(r['ok']), 'created_at': at})
        if src in ('all', 'users'):
            for r in UserAdminAudit.objects.order_by('-created_at')[:cap]:
                rows.append({'source': 'users', 'action': r.action, 'actor': r.actor_username, 'target': r.target_user_id, 'reason': r.reason, 'ok': bool(r.ok), 'created_at': r.created_at})
        if src in ('all', 'properties', 'projects'):
            for r in ProjectAdminAudit.objects.order_by('-created_at')[:cap * 2]:
                is_prop = r.action.startswith('property_')
                if src == 'properties' and not is_prop or src == 'projects' and is_prop:
                    continue
                rows.append({'source': 'properties' if is_prop else 'projects', 'action': r.action.replace('property_', '', 1), 'actor': r.actor_username, 'target': r.project_id, 'reason': r.reason,
                             'ok': bool(r.ok), 'created_at': r.created_at})
        if src in ('all', 'auth'):
            for r in AuthAuditLog.objects.order_by('-created_at')[:cap]:
                rows.append({'source': 'auth', 'action': f'{r.event_type} ({r.authentication_method})' if r.authentication_method else r.event_type, 'actor': 'customer', 'target': r.user_id, 'reason': r.reason,
                             'ok': r.result == 'ok', 'created_at': r.created_at})
        if src in ('all', 'settings'):
            for r in ConfigurationAuditLog.objects.order_by('-created_at')[:cap]:
                rows.append({'source': 'settings', 'action': r.action, 'actor': r.actor_username, 'target': r.target, 'reason': r.detail, 'ok': bool(r.ok), 'created_at': r.created_at})
        if q:
            rows = [r for r in rows if q in f"{r['action']} {r['actor']} {r['target']} {r['reason']}".lower()]
        rows.sort(key=lambda r: r['created_at'], reverse=True)
        total = len(rows)
        pages = max(1, -(-total // size))
        page = min(page, pages)
        out = [{**r, 'created_at': _iso(r['created_at'])} for r in rows[(page - 1) * size: page * size]]
        return _ok('OK', logs=out, total=total, page=page, pages=pages, page_size=size, source=src)
