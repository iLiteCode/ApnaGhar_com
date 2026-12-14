"""Which signed-in customer may call what, and on whose records. Enforced on the server, for every service.

The website names the acting account in the request (`user_id` / `customer_id`). Anyone can type those, so this middleware - part of the
shared base MIDDLEWARE, so the monolith and every microservice run it - requires the signed customer session (customer_session.py) and
compares it with what the request claims:

  SIGNED_IN  a valid session, and the account named in the request is that session's own
  OWNER      as above, and the record being changed belongs to that customer
  OPTIONAL   public pages that also work signed out: an account id is accepted only together with that account's session
  OPEN       sign-in, sign-up, public content and forms, and routes that check a proof of their own (OTP, password, signature, session)
  ADMIN      an admin token only

A request with a valid admin token is left to RBACMiddleware, which has already decided what that account may do.
A POST / PUT / PATCH / DELETE on a route that is in none of the lists is REFUSED, so a new endpoint stays closed until somebody
classifies it here (tests/security/e2e_ownership_api.py fails on any that are not).
"""
import json
import logging
import re

from bson import ObjectId
from django.http import JsonResponse
from rest_framework.authentication import TokenAuthentication

from . import customer_session, rbac

log = logging.getLogger('apnaghar.ownership')

UNSAFE = ('POST', 'PUT', 'PATCH', 'DELETE')
FORM_TYPES = ('application/x-www-form-urlencoded', 'multipart/form-data')
PLACEHOLDERS = frozenset(('', 'null', 'undefined', 'none', 'n/a'))          # what the website sends when nobody is signed in

ALL, ANY, FIRST = 'all', 'any', 'first'     # how several account fields are checked
ME = (('user_id',), ALL)


def _cust(*names):
    return ['cust_api/' + n for n in names]


OPEN = frozenset(['api/login', 'api/logout', 'api/profile', 'api/change-password', 'api/get_plan_details'] + _cust(
    # public content and search helpers
    'site_config', 'get-about-us', 'get-faqs', 'get-privacy-policy', 'get-term-conditions', 'get_setting', 'get_subscription_plans',
    'get_citywise_property_count', 'get_user_property_count', 'get_advertisement', 'get_property_images', 'get_project_images',
    'get_project_property', 'get_nearby_places', 'get_project_nearby_places', 'amenity_catalog', 'feedback_options',
    'legal/documents', 'legal/document', 'legal/faqs', 'legal/signup-requirements',
    # public forms
    'app_download', 'app_download/notify', 'app_download/send_link', 'add_nri_leads',
    # sign-in and sign-up: each checks an OTP, a password or an e-mailed code itself
    'generate-otp', 'generate-login-otp', 'verify-otp', 'user_login', 'auth/config', 'auth/email-login', 'auth/email-verify',
    'auth/password-reset/request', 'auth/password-reset/verify', 'auth/password-reset/confirm', 'auth/password-set',
    'auth/password-validate', 'auth/whatsapp-consent', 'auth/email-signup/start', 'auth/email-signup/resend', 'auth/email-signup/verify',
    # these verify the signed session (or the provider's signature) themselves and answer with their own messages
    'auth/change-email/start', 'auth/change-email/confirm', 'contact_access/reveal', 'create_razorpay_order', 'verify_payment',
    'my_payments', 'payment_status', 'payment_closed', 'receipt/download', 'receipt/resend', 'razorpay_webhook',
    # admin console helpers that check their own token
    'admin_nav/me', 'admin_nav/counts', 'admin_nav/denied'))

OPEN_PATTERNS = (re.compile(r'^cust_api/projects/[^/]+/nearby-connectivity$'),)

SIGNED_IN = {path: ME for path in _cust(
    'get_profile', 'edit_profile', 'delete_user', 'auth/contact-mobile',
    'add_to_favorite', 'add_favorite_project', 'get_favorite_properties', 'get_favorite_projects', 'get_contact', 'add_contact',
    'get_save_search', 'add_save_search_property', 'get_recent_search_properties', 'get_view_property', 'get_view_project',
    'get_views_data', 'get_leads_data', 'get_tours_data', 'get-listing-properties', 'my_properties_search', 'my_properties_search_filter',
    'my_properties_filter', 'my_project_search', 'my_project_search_filter', 'my_project_filter',
    'post_property', 'post_project', 'add_property_amenities', 'generate_property_description',
    'add_count', 'purchase_plan', 'Plan_purchased_History', 'coupon_quote', 'coupon_release', 'promo_consent',
    'legal/pending', 'legal/accept', 'my_feedback', 'my_notifications', 'my_notifications/read', 'notification_preferences',
    'add_virtual_tour_schedule', 'get_offer_booking_info', 'create_offer_appointment', 'get_my_offer_appointments',
    'get_offer_appointment_requests', 'get_offer_appointment_history', 'accept_offer_appointment', 'reject_offer_appointment',
    'reschedule_offer_appointment', 'respond_offer_reschedule', 'cancel_offer_appointment', 'complete_offer_appointment',
    'get_appointment_notifications', 'mark_appointment_notifications_read')}
SIGNED_IN.update({
    'api/get_property_enquiries': ME,
    'cust_api/add_view_property': (('customer_id',), ALL),            # user_id there is the listing owner, not the caller
    'cust_api/add_view_project': (('customer_id',), ALL),
    'cust_api/add_property_enquiry': (('customer_id', 'user_id'), FIRST),
    'cust_api/add_project_enquiry': (('customer_id', 'user_id'), FIRST),
    'cust_api/get_property_enquiry': (('user_id', 'customer_id'), ANY),       # the view filters by BOTH, so one of them being yours is enough
    'cust_api/get_project_enquiry': (('user_id', 'customer_id'), ANY),
    'cust_api/get_virtual_tour_schedule': (('user_id', 'property_owner_id'), ALL),
    'cust_api/register_user': None,                                           # identified by mobile number: checked separately
})

OPTIONAL = {path: ('user_id',) for path in _cust(
    'get_property_list', 'get_property_details', 'get_project_details', 'get_project_list', 'all_project_list', 'filter_property',
    'search_properties', 'search_location', 'search_suggestions', 'search_options', 'get_featured_property', 'get_recommended_properties',
    'get_home_data', 'get_offered_property', 'check_offer_property', 'get-properties-by-category-type', 'property_search_filter',
    'get_amenities', 'add_recent_search_properties', 'give_us_feedback', 'offer_event')}
OPTIONAL.update({
    'cust_api/get_offer': ('user_id', 'viewer_id'),
    'cust_api/agent_property_list': ('customer_id',),          # user_id there is the agent being looked at
    'cust_api/agent_project_list': ('customer_id',),
})

# route: (field naming the record, kind of record)
OWNER = {'cust_api/' + route: spec for route, spec in {
    'edit_property': ('property_id', 'property'), 'add_property_images': ('property_id', 'property'),
    'delete_listing_property': ('property_id', 'property'), 'change_property_status': ('property_id', 'property'),
    'remove_property_image': ('property_image_id', 'property_image'), 'add_offer': ('property_id', 'property_list'),
    'update_offer': ('offer_auto_id', 'offer'), 'delete_offer': ('offer_auto_id', 'offer'),
    'edit_project': ('project_id', 'project'), 'delete_project': ('project_id', 'project'),
    'add_project_images': ('project_id', 'project'), 'add_project_property': ('project_id', 'project'),
    'change_project_status': ('Project_id', 'project'), 'remove_project_image': ('project_image_id', 'project_image'),
    'remove_project_property': ('project_property_id', 'project_property'),
    'remove_property_amenity': ('property_amenity_id', 'amenity'), 'remove_from_favorite': ('favorite_id', 'favorite'),
    'remove_favorite_project': ('favorite_id', 'favorite_project'), 'delete_save_search': ('saved_search_id', 'saved_search'),
    'update_tour_status': ('tour_schedule_id', 'tour_as_owner'),       # only the listing's owner accepts or rejects a tour
    'reschedule_virtual_tour': ('tour_schedule_id', 'tour_as_party'),
}.items()}

ADMIN = frozenset(_cust('add_advertisement', 'update_advertisement', 'delete_advertisement', 'get_nri_leads', 'get_nri_leads_details',
                        'delete_nri_leads', 'update_plan_status', 'get_profile_by_number', 'restore_user'))


def classify(path):
    """path as rbac.normalise gives it -> (category, spec); (None, None) when nobody has classified it."""
    if path in OPEN or any(p.match(path) for p in OPEN_PATTERNS):
        return 'open', None
    if path in ADMIN:
        return 'admin', None
    if path in OWNER:
        return 'owner', OWNER[path]
    if path in SIGNED_IN:
        return 'signed_in', SIGNED_IN[path]
    if path in OPTIONAL:
        return 'optional', OPTIONAL[path]
    return None, None


class _Unreadable(Exception):
    pass


def _values(request):
    """Every value sent under each name (query string and body), read exactly the way the view will read it. -> (values, file field names)"""
    values = {name: list(request.GET.getlist(name)) for name in request.GET}
    files = set()
    if request.method in UNSAFE:
        kind = request.content_type or ''
        if kind == 'application/json':
            data = json.loads(request.body or b'{}')
            if isinstance(data, dict):
                for name, value in data.items():
                    values.setdefault(name, []).append(value)
        elif kind in FORM_TYPES:
            for name in request.POST:
                values.setdefault(name, []).extend(request.POST.getlist(name))
            files = set(request.FILES)
        elif int(request.META.get('CONTENT_LENGTH') or 0):
            raise _Unreadable()          # the view's parser might read a body this check cannot
    return values, files


def _given(values, name):
    """The real values sent under this name, as text."""
    out = []
    for value in values.get(name, []):
        text = '' if value is None else str(value).strip()
        if text.lower() not in PLACEHOLDERS:
            out.append(text)
    return out


def _last(values, name):
    found = values.get(name)
    return found[-1] if found else None


def _refuse(status, code, message):
    return JsonResponse({'status': 0, 'success': False, 'code': code, 'msg': message, 'message': message, 'error': message}, status=status)


def _login_again():
    return _refuse(401, 'session_required', customer_session.LOGIN_REQUIRED)


def _wrong_account():
    return _refuse(403, 'wrong_account', 'You can only do this for your own account.')


def _session(request, values):
    """-> (customer, None) or (None, refusal)."""
    user, problem = customer_session.signed_user(request.META.get('HTTP_X_CUSTOMER_SESSION') or _last(values, 'session_token'))
    if user is not None:
        return user, None
    from .account_guard import BLOCKED_MESSAGE, UNAVAILABLE_MESSAGE
    if problem == 'blocked':
        return None, _refuse(403, 'account_blocked', BLOCKED_MESSAGE)
    if problem == 'deleted':
        return None, _refuse(403, 'account_unavailable', UNAVAILABLE_MESSAGE)
    return None, _login_again()


def _owners(kind, record_id):
    """The customer ids entitled to this record, or None when there is no such record."""
    from . import models as m
    oid = ObjectId(record_id)
    simple = {'property': m.Property, 'project': m.Project, 'offer': m.Offer, 'amenity': m.Amenity, 'favorite': m.Favorite,
              'favorite_project': m.FavoriteProjects, 'saved_search': m.SaveSearch}
    if kind in simple:
        row = simple[kind].objects.filter(_id=oid).first()
        return None if row is None else {str(row.user_id or '')}
    linked = {'property_image': (m.PropertyImage, 'property_id', 'property'), 'project_image': (m.ProjectImage, 'project_id', 'project'),
              'project_property': (m.ProjectProperty, 'project_id', 'project')}
    if kind in linked:
        model, key, parent = linked[kind]
        row = model.objects.filter(_id=oid).first()
        parent_id = str(getattr(row, key, '') or '') if row is not None else ''
        return _owners(parent, parent_id) if ObjectId.is_valid(parent_id) else None
    tour = m.VirtualTour.objects.filter(_id=oid).first()
    if tour is None:
        return None
    owner = str(tour.property_owner_id or '')
    return {owner} if kind == 'tour_as_owner' else {owner, str(tour.user_id or '')}


def _check_records(values, field, kind, uid):
    """Every record named in `field` must exist and be this customer's. -> refusal or None."""
    given = _given(values, field)
    if kind == 'property_list':                          # add_offer sends "id1,id2"
        given = [part.strip() for text in given for part in text.split(',') if part.strip()]
        kind = 'property'
    if not given:
        return _refuse(400, 'missing_id', f'{field} is required.')
    for record_id in set(given):
        if not ObjectId.is_valid(record_id):
            return _refuse(400, 'invalid_id', f'{field} is not valid.')
        owners = _owners(kind, record_id)
        if owners is None:
            return _refuse(404, 'not_found', 'This record was not found.')
        if uid not in owners:
            return _refuse(403, 'not_owner', 'You can only change your own listings and records.')
    return None


def _registering_self(values, uid):
    """register_user finds the account by mobile number (the same lookup as the view): it must be the one that just proved the OTP."""
    from . import identity
    from .models import User
    mobile, _cc = identity.tidy_mobile(_last(values, 'mobile_number'), _last(values, 'country_code'))
    account = User.objects.filter(mobile_number=mobile, deleted_at__isnull=True).first()
    return account is None or str(account._id) == uid


def _check_identity(values, spec, uid):
    fields, mode = spec
    present = [(name, _given(values, name)) for name in fields]
    present = [(name, found) for name, found in present if found]
    if not present:
        return _refuse(400, 'account_required', 'Please log in to continue.')
    if mode == FIRST:
        present = present[:1]
    matches = [all(v == uid for v in found) for _name, found in present]
    if not (any(matches) if mode == ANY else all(matches)):
        return _wrong_account()
    return None


def _is_admin(request):
    try:
        found = TokenAuthentication().authenticate(request)
    except Exception:     # noqa: BLE001 - an unknown or revoked token is simply not an admin
        return False
    return bool(found and rbac.is_admin(found[0]))


class CustomerOwnershipMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            denied = self._check(request)
        except Exception:     # noqa: BLE001 - when in doubt, refuse
            log.exception('ownership check failed on %s', request.path_info)
            denied = _refuse(500, 'check_failed', 'Something went wrong. Please try again.')
        if denied is None:
            return self.get_response(request)
        log.info('refused %s %s (%s)', request.method, request.path_info, denied.status_code)
        return denied

    def _check(self, request):
        path = rbac.normalise(request.path_info)
        if request.method in ('OPTIONS', 'HEAD') or path.split('/', 1)[0] in rbac.EXEMPT:
            return None
        category, spec = classify(path)
        if category == 'open' or (category is None and request.method not in UNSAFE):
            return None
        if _is_admin(request):
            return None
        if category in (None, 'admin'):
            return _refuse(401, 'auth_required', 'Admin login required.')
        try:
            values, files = _values(request)
        except (_Unreadable, ValueError):
            return _refuse(415, 'unreadable_request', 'The request could not be read.')
        identity_fields = ('user_id', 'customer_id', 'viewer_id', 'property_owner_id', 'mobile_number')
        record_fields = (spec[0],) if category == 'owner' else ()
        if files.intersection(identity_fields + record_fields):
            return _refuse(400, 'invalid_request', 'The request could not be read.')          # an id is never a file
        if category == 'optional' and not any(_given(values, name) for name in spec):
            return None
        user, refusal = _session(request, values)
        if refusal is not None:
            return refusal
        uid = str(user._id)
        if category == 'optional':
            return None if all(v == uid for name in spec for v in _given(values, name)) else _wrong_account()
        if category == 'owner':
            if any(v != uid for v in _given(values, 'user_id')):
                return _wrong_account()
            return _check_records(values, spec[0], spec[1], uid)
        if spec is None:          # register_user
            return None if _registering_self(values, uid) else _wrong_account()
        return _check_identity(values, spec, uid)


# ------------------------------------------------------------------------------------------------------------------ field-level rules
def customer_listing_data(request, data, creating):
    """A customer's own add / edit request cannot set what only the server or an administrator decides (approval, verification,
    who posted it, deletion) and cannot hand a listing to another account. Administrators' requests are returned unchanged."""
    if rbac.is_admin(request.user):
        return data
    from .property_posting import mutable_copy
    data = mutable_copy(data)
    for name in rbac.PROTECTED_LISTING_FIELDS + ('posted_by_admin',):
        data.pop(name, None)
    if creating:
        if data.get('admin_approval'):
            data['admin_approval'] = 'Pending'
    else:
        data.pop('admin_approval', None)          # an edit never changes the moderation state
        data.pop('user_id', None)
    return data


def lacks_quota(request, user_id, *fields):
    """True when this customer has a quota record and one of these balances is used up (accounts without one are unchanged)."""
    if rbac.is_admin(request.user):
        return False
    from .models import Counts
    counts = Counts.objects.filter(user_id=str(user_id)).first()
    return counts is not None and any((getattr(counts, f, 0) or 0) <= 0 for f in fields)
