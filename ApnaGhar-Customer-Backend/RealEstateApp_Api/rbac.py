"""Role-based access control for the admin console. This module is the single authority on what an admin account may do.

Roles come from the Django account only (never from the browser):
  SUPER_ADMIN  = active, is_staff and is_superuser      -> everything
  STAFF_ADMIN  = active, is_staff and not is_superuser  -> only the "module.action" pairs a Super Admin stored in `staff_profiles`

`RBACMiddleware` is part of the base MIDDLEWARE, so the monolith and every microservice enforce the same table:
  * a Staff Admin request that no rule allows is refused (deny by default);
  * admin-only routes that historically accepted anonymous calls now need an admin token (`lock`);
  * routes the customer website also uses are unchanged for customers and anonymous visitors.
Permissions are read from MongoDB on every request, so a change applies to the very next call without any restart."""
import json
import logging
import re
from datetime import datetime, timezone as dt_tz

from django.db import connection
from django.http import JsonResponse
from rest_framework.authentication import TokenAuthentication

log = logging.getLogger('apnaghar.rbac')

SUPER_ADMIN, STAFF_ADMIN = 'SUPER_ADMIN', 'STAFF_ADMIN'

ACTION_LABELS = {'view': 'View', 'create': 'Create', 'edit': 'Edit', 'delete': 'Delete', 'approve': 'Approve', 'reject': 'Reject', 'export': 'Export'}

# (group, ((module, label, applicable actions, note), ...)). Only actions that really exist for a Staff Admin are offered.
CATALOG = (
    ('Dashboard', (
        ('dashboard', 'Admin Overview', ('view',), 'Statistics are limited to the modules this account can open.'),
        ('activity', 'Recent Activity', ('view',), ''),
    )),
    ('Real Estate Management', (
        ('properties', 'Property Management', ('view', 'create', 'edit', 'delete', 'export'), 'Edit covers publish, verify, feature, block and availability.'),
        ('projects', 'Project Management', ('view', 'create', 'edit', 'delete', 'export'), 'Edit covers publish, feature and quick updates.'),
        ('amenities', 'Amenities Management', ('view', 'create', 'edit', 'delete'), ''),
        ('property_approvals', 'Property Listing Approvals', ('view', 'approve', 'reject'), 'View alone shows pending and rejected listings only.'),
        ('project_approvals', 'Project Listing Approvals', ('view', 'approve', 'reject'), 'View alone shows pending and rejected listings only.'),
    )),
    ('Customer Management', (
        ('users', 'User Management', ('view', 'edit', 'delete'), 'Changing e-mail, mobile or role stays with the Super Admin.'),
        ('enquiries', 'Enquiries & Leads', ('view', 'create', 'edit', 'delete', 'export'), ''),
        ('virtual_tours', 'Virtual Tours', ('view', 'create', 'edit', 'approve', 'reject', 'export'), 'Approve = confirm a tour, Reject = cancel it. Assigning and deleting stay with the Super Admin.'),
        ('feedback', 'Customer Feedback', ('view', 'edit', 'export'), 'Assigning and deleting stay with the Super Admin.'),
    )),
    ('Business & Marketing', (
        ('plans', 'Subscription Plans', ('view', 'create', 'edit'), 'Deleting plans and adjusting subscriptions stay with the Super Admin.'),
        ('plan_history', 'Plan History', ('view', 'export'), 'Refunds and receipt settings stay with the Super Admin.'),
        ('offers', 'Offers & Coupons', ('view', 'create', 'edit', 'delete', 'approve', 'reject', 'export'), 'Delete archives an offer or coupon.'),
        ('notifications', 'Notifications', ('view', 'create', 'edit', 'delete', 'export'), 'Create includes sending to customers.'),
    )),
)
MODULES = {m: (label, actions) for _g, rows in CATALOG for m, label, actions, _n in rows}
ALL_PERMISSIONS = tuple(f'{m}.{a}' for m, (_l, actions) in MODULES.items() for a in actions)

# sidebar module id -> the permission modules that open it
NAV = {'dashboard': ('dashboard', 'activity'), 'properties': ('properties',), 'projects': ('projects',), 'amenities': ('amenities',),
       'approvals': ('property_approvals', 'project_approvals'), 'users': ('users',), 'enquiries': ('enquiries',), 'virtual_tours': ('virtual_tours',),
       'feedback': ('feedback',), 'plans': ('plans',), 'plan_history': ('plan_history',), 'offers': ('offers',), 'notifications': ('notifications',)}
SUPER_ONLY = ('settings', 'legal', 'admin_accounts', 'audit_logs')


def now():
    return datetime.now(dt_tz.utc)


def db():
    connection.ensure_connection()
    return connection.connection


def is_admin(user):
    return bool(user and user.is_authenticated and user.is_active and user.is_staff)


def role_of(user):
    if not is_admin(user):
        return None
    return SUPER_ADMIN if user.is_superuser else STAFF_ADMIN


def role_label(user):
    return 'Super Admin' if user.is_superuser else ('Staff Admin' if user.is_staff else 'No admin access')


def profile_of(user_id):
    return db().staff_profiles.find_one({'_id': int(user_id)}) or {}


def clean_permissions(values):
    """Only known pairs survive. Any action on a module implies View on it (an account cannot act on what it cannot see)."""
    wanted = {str(v) for v in values or ()}
    wanted |= {p.split('.')[0] + '.view' for p in wanted if p in ALL_PERMISSIONS}
    return [p for p in ALL_PERMISSIONS if p in wanted]


def permissions_for(user):
    if not is_admin(user):
        return set()
    if user.is_superuser:
        return set(ALL_PERMISSIONS)
    row = profile_of(user.pk)
    if row.get('deleted_at'):
        return set()
    return set(clean_permissions(row.get('permissions')))


def has(user, *perms):
    """True when the account holds ANY of the given "module.action" pairs (Super Admin always does)."""
    if not is_admin(user):
        return False
    return bool(user.is_superuser or permissions_for(user).intersection(perms))


def nav_modules(user):
    if not is_admin(user):
        return []
    if user.is_superuser:
        return list(NAV) + list(SUPER_ONLY)
    held = {p.split('.')[0] for p in permissions_for(user)}
    return [nav for nav, sources in NAV.items() if held.intersection(sources)]


# ------------------------------------------------------------------------------------------------------------------ audit
def client_ip(request):
    return str(request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR') or '')[:60]


def audit(request, action, module='accounts', target='', ok=True, previous=None, updated=None, detail='', actor=None):
    """Append-only. Callers pass only non-secret values: never passwords, OTPs, API keys or tokens."""
    try:
        u = actor if actor is not None else getattr(request, 'user', None)
        known = bool(u is not None and getattr(u, 'is_authenticated', False))
        db().staff_audit_log.insert_one({
            'at': now(), 'actor_id': str(u.pk) if known else '', 'actor': str(u.username)[:150] if known else str(getattr(u, 'username', '') or 'anonymous')[:150],
            'action': str(action)[:80], 'module': str(module)[:40], 'target': str(target)[:100], 'ok': bool(ok),
            'previous': previous, 'updated': updated, 'detail': str(detail)[:300], 'ip': client_ip(request) if request is not None else ''})
    except Exception as e:     # noqa: BLE001 - an audit failure must not hide the real outcome
        log.error('staff audit write failed: %s', type(e).__name__)


# ------------------------------------------------------------------------------------------------------------------ request helpers
def field(request, name):
    """One value of the request body, read without disturbing what the view will parse later."""
    ctype = (request.META.get('CONTENT_TYPE') or '').lower()
    if 'json' in ctype:
        data = json.loads(request.body or b'{}')
        return data.get(name) if isinstance(data, dict) else None
    if ctype.startswith(('multipart/form-data', 'application/x-www-form-urlencoded')) and request.method == 'POST':
        return request.POST.get(name)
    return request.GET.get(name)


def _truthy(v):
    return v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')


def _bulk(request):
    """True when the call asks for a bulk extract (the CSV exports of the console)."""
    try:
        size = int(str(field(request, 'page_size') or 0))
    except (TypeError, ValueError):
        size = 0
    return _truthy(field(request, 'export')) or size > 100


# ------------------------------------------------------------------------------------------------------------------ route table
# A rule answers "which permissions open this call": ANY (every admin), SUPER, or a tuple of alternatives.
ANY, SUPER = 'any', 'super'
# the only Property / Project / User settings a Staff Admin's list page receives (they drive its confirmation dialogs)
PAGE_RULE_KEYS = ('default_view', 'default_sort', 'default_page_size', 'featured_default_days', 'require_reject_reason', 'require_delete_reason', 'require_block_reason', 'auto_publish_on_approval', 'default_block_duration')


def _need(*perms):
    return lambda request, route: perms


def _listing(kind):
    """admin_properties/* and admin_projects/*"""
    single = 'property' if kind == 'properties' else 'project'
    view, approvals = f'{kind}.view', f'{single}_approvals'
    views = (view, f'{approvals}.view')

    def by_action(action):
        if action in ('approve', 'reject'):
            return (f'{approvals}.{action}',)
        if action == 'reopen':
            return (f'{approvals}.approve', f'{approvals}.reject')
        if action in ('delete', 'restore'):
            return (f'{kind}.delete',)
        return (f'{kind}.edit',)

    def rule(request, route):
        if route == 'settings/save':
            return SUPER
        if route == 'list':
            if _bulk(request):
                return (f'{kind}.export',)
            if str(field(request, 'scope') or '') in ('pending', 'rejected'):
                return views
            return (view,)
        if route in ('stats', 'detail', 'enquiries', 'activity', 'amenities', 'analytics', 'settings'):
            return views
        if route == 'bulk':
            return by_action(str(field(request, 'action') or ''))
        return by_action(route)
    return rule


def _users(request, route):
    if route == 'settings/save' or route.startswith('duplicates'):          # duplicate identities: Super Admin only
        return SUPER
    if route in ('list', 'stats', 'detail', 'activity', 'settings'):
        return ('users.export',) if route == 'list' and _bulk(request) else ('users.view',)          # users.export does not exist: Super Admin only
    return ('users.delete',) if route in ('delete', 'restore') else ('users.edit',)


def _enquiries(request, route):
    if route.startswith('settings'):
        return SUPER
    if route == 'list':
        return ('enquiries.export',) if _bulk(request) else ('enquiries.view',)
    if route in ('detail', 'analytics'):
        return ('enquiries.view',)
    if route == 'listings':
        return ('enquiries.view', 'enquiries.create')
    if route == 'create':
        return ('enquiries.create',)
    return ('enquiries.delete',) if str(field(request, 'action') or '') == 'delete' else ('enquiries.edit',)


def _tours(request, route):
    if route in ('settings', 'settings/save', 'assign', 'delete', 'restore'):
        return SUPER
    if route == 'list':
        return ('virtual_tours.export',) if _bulk(request) else ('virtual_tours.view',)
    return {'stats': ('virtual_tours.view',), 'detail': ('virtual_tours.view',), 'calendar': ('virtual_tours.view',), 'export': ('virtual_tours.export',),
            'lookup': ('virtual_tours.create', 'virtual_tours.edit'), 'create': ('virtual_tours.create',), 'confirm': ('virtual_tours.approve',),
            'cancel': ('virtual_tours.reject',)}.get(route, ('virtual_tours.edit',))


def _feedback(request, route):
    if route.startswith('settings'):
        return SUPER
    if route == 'list':
        return ('feedback.export',) if _bulk(request) else ('feedback.view',)
    if route in ('detail', 'attachment', 'analytics'):
        return ('feedback.view',)
    if route == 'action' and str(field(request, 'action') or '') in ('delete', 'assign'):
        return SUPER
    return ('feedback.edit',)


def _plans(request, route):
    if route.startswith(('settings', 'receipt-settings')) or route == 'subscriptions/adjust':
        return SUPER
    if route in ('list', 'detail'):
        return ('plans.view', 'plan_history.view')
    if route in ('subscriptions', 'payments'):
        return ('plan_history.export',) if _bulk(request) else ('plan_history.view',)
    if route in ('payments/detail', 'payments/receipt'):
        return ('plan_history.view',)
    if route == 'payments/action':          # resend / regenerate a receipt
        return ('plans.edit',)
    if route == 'create':
        return ('plans.create',)
    if route == 'action':
        action = str(field(request, 'action') or '')
        if action == 'delete':
            return SUPER
        return ('plans.create',) if action == 'duplicate' else ('plans.edit',)
    return ('plans.edit',) if route == 'update' else SUPER


def _offers(request, route):
    if route in ('notify', 'settings', 'settings/save'):
        return SUPER
    if route in ('list', 'coupons', 'redemptions'):
        return ('offers.export',) if _bulk(request) else ('offers.view',)
    if route in ('detail', 'analytics'):
        return ('offers.view',)
    if route in ('create', 'coupons/generate'):
        return ('offers.create',)
    if route == 'update':
        return ('offers.edit',)
    if route == 'coupons/save':
        return ('offers.edit',) if field(request, 'coupon_id') or field(request, 'id') else ('offers.create',)
    if route in ('action', 'coupons/action'):
        action = str(field(request, 'action') or '')
        if action in ('approve', 'reject'):
            return (f'offers.{action}',)
        if action in ('archive', 'restore', 'delete'):
            return ('offers.delete',)
        return ('offers.create',) if action == 'duplicate' else ('offers.edit',)
    return SUPER


def _notifications(request, route):
    if route.startswith('settings'):
        return SUPER
    if route == 'list':
        return ('notifications.export',) if _bulk(request) else ('notifications.view',)
    if route in ('estimate', 'report', 'analytics', 'templates'):
        return ('notifications.view',)
    if route == 'save':          # sending or scheduling always needs Create, even for an existing draft
        if str(field(request, 'mode') or 'draft') != 'draft':
            return ('notifications.create',)
        return ('notifications.edit',) if field(request, 'notification_id') else ('notifications.create',)
    if route == 'templates/save':
        action = str(field(request, 'action') or '')
        if action == 'archive':
            return ('notifications.delete',)
        return ('notifications.edit',) if field(request, 'template_id') and action != 'duplicate' else ('notifications.create',)
    if route == 'test':
        return ('notifications.create',)
    action = str(field(request, 'action') or '')
    if action in ('archive', 'delete'):
        return ('notifications.delete',)
    return ('notifications.create',) if action == 'duplicate' else ('notifications.edit',)


def _app_launch(request, route):
    if route == 'list':
        return ('notifications.export',) if _bulk(request) else ('notifications.view',)
    if route == 'export':
        return ('notifications.export',)
    return ('notifications.delete',) if str(field(request, 'action') or '') == 'delete' else ('notifications.edit',)


def _approval_value(kind, single):
    def rule(request, route):
        value = str(field(request, 'admin_approval') or '')
        if value == 'Approved':
            return (f'{single}_approvals.approve',)
        if value in ('Disapproved', 'Rejected'):
            return (f'{single}_approvals.reject',)
        return (f'{kind}.edit',)
    return rule


def _amenity_save(request, route):
    return ('amenities.edit',) if field(request, '_id') or field(request, 'id') else ('amenities.create',)


PROPERTY_SEE = ('properties.view', 'property_approvals.view')
PROJECT_SEE = ('projects.view', 'project_approvals.view')
LISTING_FORMS = ('properties.view', 'properties.create', 'properties.edit', 'projects.view', 'projects.create', 'projects.edit', 'amenities.view')

# (regex over the path without leading/trailing slashes, rule, lock)
#   lock: False = anonymous/customer callers are unaffected; True = needs an admin token; 'write' = only non-GET needs one
RULES = tuple((re.compile(pattern), rule, lock) for pattern, rule, lock in (
    # every signed-in admin
    (r'^api/(login|logout|profile|change-password)$', ANY, False),
    (r'^cust_api/admin_nav/(me|counts|denied)$', ANY, False),
    (r'^cust_api/(site_config|get-faqs|get-privacy-policy|get-about-us|get-term-conditions|get_setting|get_subscription_plans)$', ANY, False),
    (r'^cust_api/(app_download(/.*)?|legal/(documents|document|faqs|signup-requirements))$', ANY, False),
    # Super Admin only
    (r'^cust_api/admin_nav/(accounts|audit)$', SUPER, True),
    (r'^cust_api/(admin_staff|admin_config|admin_legal|admin_general)(/.*)?$', SUPER, True),
    (r'^cust_api/(add_setting|add_description|delete_description|get_descriptions)$', SUPER, True),
    (r'^api/(add_dynamic_pricing_keys|get_dynamic_pricing_keys)$', SUPER, True),
    (r'^Customer(/.*)?$', SUPER, True),
    (r'^api/(Inquiry|voice|feedback|notifications)(/.*)?$', SUPER, True),
    (r'^(api/(properties|cities|area|map|topproperty|productsold)|geo/list)(/.*)?$', SUPER, 'write'),
    # admin modules
    (r'^cust_api/admin_properties/(.+)$', _listing('properties'), True),
    (r'^cust_api/admin_projects/(.+)$', _listing('projects'), True),
    (r'^cust_api/admin_users/(.+)$', _users, True),
    (r'^cust_api/admin_enquiries/(.+)$', _enquiries, True),
    (r'^cust_api/admin_tours/(.+)$', _tours, True),
    (r'^cust_api/admin_feedback/(.+)$', _feedback, True),
    (r'^cust_api/admin_plans/(.+)$', _plans, True),
    (r'^cust_api/admin_offers/(.+)$', _offers, True),
    (r'^cust_api/admin_notifications/(.+)$', _notifications, True),
    (r'^cust_api/admin_app_launch/(.+)$', _app_launch, True),
    # admin-only routes outside the admin_* prefixes
    (r'^api/get_dashboard$', _need('dashboard.view'), True),
    (r'^api/get_activities$', _need('activity.view'), True),
    (r'^api/recently_posted_properties$', _need(*PROPERTY_SEE), True),
    (r'^api/recently_posted_project$', _need(*PROJECT_SEE), True),
    (r'^api/update_property_status$', _approval_value('properties', 'property'), True),
    (r'^api/update_project_status$', _approval_value('projects', 'project'), True),
    (r'^api/update_developer_status$', _need('users.edit'), True),
    (r'^api/top_developers$', _need('users.view'), False),
    (r'^api/get_users$', _need('users.view'), True),
    (r'^api/update_user_status$', _need('users.edit'), True),
    (r'^api/get_feedbacks$', _need('feedback.view'), True),
    (r'^api/plan_purchase_history$', _need('plan_history.view'), True),
    (r'^api/get_property_enquiry$', _need('enquiries.view'), True),
    (r'^api/get_offers$', _need('offers.view'), True),
    (r'^api/get_notifications$', _need('notifications.view'), False),
    (r'^cust_api/(my_properties_search_filter_admin|get-listing-properties-admin)$', _need('properties.view'), True),
    (r'^cust_api/(my_project_search_filter_admin|get_project_list_admin)$', _need('projects.view'), True),
    (r'^cust_api/amenity_save$', _amenity_save, True),
    (r'^cust_api/amenity_status$', _need('amenities.edit'), True),
    (r'^cust_api/amenity_delete$', _need('amenities.delete'), True),
    # shared with the customer website: unchanged for customers, permission-checked for a Staff Admin token
    (r'^cust_api/(amenity_catalog|get_amenities)$', _need(*LISTING_FORMS), False),
    (r'^cust_api/(get_property_details|get_property_images|add_view_property|add_property_enquiry|get_nearby_places)$', _need(*PROPERTY_SEE, 'properties.create', 'properties.edit'), False),
    (r'^cust_api/(get_project_details|get_project_images|get_project_property|add_view_project|get_project_nearby_places|projects/[^/]+/nearby-connectivity)$', _need(*PROJECT_SEE, 'projects.create', 'projects.edit'), False),
    (r'^cust_api/get_profile_by_number$', _need('properties.create', 'properties.edit', 'projects.create', 'projects.edit', 'users.view'), False),
    (r'^cust_api/get_profile$', _need('users.view'), False),
    (r'^cust_api/get-listing-properties$', _need('users.view', 'properties.view'), False),
    (r'^cust_api/post_property$', _need('properties.create'), False),
    (r'^cust_api/(add_property_images|add_property_amenities|remove_property_amenity|generate_property_description)$', _need('properties.create', 'properties.edit'), False),
    (r'^cust_api/(edit_property|remove_property_image|delete_property_image|change_property_status)$', _need('properties.edit'), False),
    (r'^cust_api/delete_listing_property$', _need('properties.delete'), False),
    (r'^cust_api/post_project$', _need('projects.create'), False),
    (r'^cust_api/(add_project_images|add_project_property)$', _need('projects.create', 'projects.edit'), False),
    (r'^cust_api/(edit_project|remove_project_image|remove_project_property|change_project_status)$', _need('projects.edit'), False),
    (r'^cust_api/delete_project$', _need('projects.delete'), False),
    (r'^cust_api/(get_property_enquiry|get_project_enquiry)$', _need('enquiries.view'), False),
    (r'^cust_api/add_offer$', _need('offers.create'), False),
    (r'^cust_api/update_offer$', _need('offers.edit'), False),
    (r'^cust_api/delete_offer$', _need('offers.delete'), False),
))

EXEMPT = ('admin', 'media', 'static', 'health')          # Django admin has its own permission system; the rest serve no data
BEFORE_PASSWORD_CHANGE = re.compile(r'^(api/(login|logout|change-password)|cust_api/(admin_nav/me|site_config))$')
TARGET_FIELDS = ('property_id', 'project_id', 'user_id', 'offer_id', 'coupon_id', 'plan_id', 'tour_id', 'enquiry_id', 'feedback_id', 'notification_id', 'amenity_id', 'id', '_id')


def normalise(path):
    p = path.strip('/')
    return p if p.startswith(('media/', 'static/')) else re.sub(r'\.[a-z0-9]+(?=/|$)', '', p)          # DRF accepts /Customer.json as /Customer/


def match(path):
    for pattern, rule, lock in RULES:
        found = pattern.match(path)
        if found:
            route = found.group(1) if pattern.groups and found.groups() and found.group(1) else ''
            return rule, lock, route
    return None, False, ''


def _admin_of(request):
    try:
        found = TokenAuthentication().authenticate(request)
    except Exception:     # noqa: BLE001 - unknown, revoked or inactive token: the caller is simply not an admin
        return None
    user = found[0] if found else getattr(request, 'user', None)
    return user if is_admin(user) else None


def _deny(status, code, message):
    return JsonResponse({'status': 0, 'success': False, 'code': code, 'msg': message, 'message': message}, status=status)


class RBACMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = normalise(request.path_info)
        if request.method == 'OPTIONS' or path.split('/', 1)[0] in EXEMPT:
            return self.get_response(request)
        user = _admin_of(request)
        if user is not None and user.is_superuser:
            return self.get_response(request)
        rule, lock, route = match(path)
        if user is None:
            if lock is True or (lock == 'write' and request.method not in ('GET', 'HEAD')):
                return _deny(401, 'auth_required', 'Admin login required.')
            return self.get_response(request)
        return self._staff(request, user, path, rule, route)

    def _staff(self, request, user, path, rule, route):
        module, mutating, target = path, request.method not in ('GET', 'HEAD'), ''
        try:
            profile = profile_of(user.pk)
            if profile.get('must_change_password') and not BEFORE_PASSWORD_CHANGE.match(path):
                return _deny(403, 'password_change_required', 'Change your temporary password to continue.')
            needed = SUPER if rule is None else rule if rule in (ANY, SUPER) else rule(request, route)
            allowed = needed == ANY or (needed != SUPER and has(user, *needed))
            if needed not in (ANY, SUPER) and needed:
                module = needed[0].split('.')[0]
                mutating = any(not p.endswith('.view') for p in needed)
            else:
                mutating = False
            if mutating:
                target = next((str(v) for v in (field(request, f) for f in TARGET_FIELDS) if v), '')
        except Exception:     # noqa: BLE001 - when in doubt, refuse
            log.exception('permission check failed')
            allowed = False
        if not allowed:
            audit(request, 'unauthorized_access', module=module, ok=False, detail=f'{request.method} /{path}', actor=user)
            return _deny(403, 'forbidden', 'You do not have permission for this. Ask a Super Admin if you need access.')
        response = self.get_response(request)
        if mutating:
            action = str(field_safe(request, 'action') or field_safe(request, 'admin_approval') or '')
            audit(request, f'{path.split("cust_api/")[-1]}' + (f':{action}' if action else ''), module=module, target=target, ok=_succeeded(response), actor=user, detail=f'HTTP {response.status_code}')
        return response


def field_safe(request, name):
    try:
        return field(request, name)
    except Exception:     # noqa: BLE001
        return None


def _succeeded(response):
    if response.status_code >= 400:
        return False
    data = getattr(response, 'data', None)
    return not (isinstance(data, dict) and str(data.get('status')) == '0')


# ------------------------------------------------------------------------------------------------------------------ field-level rules
PROTECTED_LISTING_FIELDS = ('deleted_at', 'deleted_by', 'verification_status', 'verified_by', 'verified_at', 'approved_by', 'approved_at', 'rejected_by', 'rejected_at',
                            'blocked_by', 'blocked_at', 'block_reason', 'status_before_block', 'status_before_delete')


def staff_listing_data(user, data, kind, current=None):
    """The full Add / Edit forms post every field. For a Staff Admin, moderation and bookkeeping fields must not travel with them.

    Returns (data, error). `kind` is 'property' or 'project'; `current` is the stored approval value when editing (None when creating)."""
    if not is_admin(user) or user.is_superuser:
        return data, None
    from .property_posting import mutable_copy          # QueryDict.copy() cannot deep-copy uploaded files
    data = mutable_copy(data)
    for name in PROTECTED_LISTING_FIELDS:
        data.pop(name, None)
    wanted = str(data.get('admin_approval') or '')
    if current is None:
        if not has(user, f'{kind}_approvals.approve'):
            data['admin_approval'] = 'Pending'          # a new listing by staff without Approve waits for moderation
    elif wanted and wanted != current:
        need = f'{kind}_approvals.approve' if wanted == 'Approved' else f'{kind}_approvals.reject' if wanted in ('Disapproved', 'Rejected') else None
        if need is None or not has(user, need):
            return data, 'You do not have permission to change the approval status of this listing.'
    return data, None
