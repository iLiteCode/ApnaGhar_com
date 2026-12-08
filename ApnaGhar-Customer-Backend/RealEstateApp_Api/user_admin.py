"""Admin User Management API (customers / owners / agents / builders).

Conventions follow config_manager / email_admin: DRF Token authentication, server-side authorisation on every call
(staff = admin panel account; identity / role edits and settings need a superuser, identity edits also re-enter the admin password),
JSON {status, message, ...} bodies, and an append-only audit trail (user_admin_audit_log) that never holds passwords, hashes, OTPs or tokens.
Existing fields are reused: status ('Block' while blocked), deleted_at (soft delete). Hard deletion is intentionally not offered."""
import json
import os
import re
import logging
from datetime import datetime, timedelta, timezone as dt_tz

from bson import ObjectId
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from . import rbac
from . import auth_password as ap
from . import email_service as es
from . import identity
from .account_guard import BLOCKED_STATUSES, expire_due_blocks, is_blocked_now
from .config_manager import ConfigError, _Editor, _Viewer, _err, _get_row, _ok, _pub, _write_row
from .email_signup import ALLOWED_CC
from .models import PlanPurchase, Project, Property, User, UserAdminAudit, UserCredential

log = logging.getLogger('apnaghar.user_admin')

PAGE_SIZES = (10, 25, 50, 100)
DURATIONS = {'24h': timedelta(hours=24), '7d': timedelta(days=7), '30d': timedelta(days=30), 'permanent': None}
SORTS = ('created_desc', 'created_asc', 'name_asc', 'name_desc', 'login_desc', 'login_asc')
USER_TYPES = ('Owner', 'Agent', 'Builder', 'Cp')
ACCOUNT_TYPES = ('public', 'private')
SETTINGS_KEY = 'user_management:settings'
DEFAULTS = {'default_page_size': 10, 'default_block_duration': '7d', 'require_block_reason': True, 'require_delete_reason': True,
            'notify_on_block': False, 'notify_on_unblock': False, 'notify_on_delete': False, 'default_sort': 'created_desc'}
EMAIL_RE = re.compile(r'^[^\s@]+@[^\s@]+\.[^\s@]{2,}$')
SENSITIVE = ('email', 'mobile_number', 'country_code', 'user_type', 'account_type')


def _sensitive_policy():
    """Who may change e-mail / mobile / role / account type (always together with re-entering their own password).
    USER_ADMIN_SENSITIVE_EDITORS=superuser (default, strictest) or staff (every active admin-panel account), same idea as CONFIG_EDITORS."""
    return 'staff' if (os.environ.get('USER_ADMIN_SENSITIVE_EDITORS') or '').strip().lower() == 'staff' else 'superuser'


def _may_edit_sensitive(u):
    # trusted, server-side facts only: the authenticated Django account, never anything the browser says about its role
    return bool(u and u.is_authenticated and u.is_active and u.is_staff and (u.is_superuser or _sensitive_policy() == 'staff'))


def _who(u):
    return f"'{u.username}' ({'superuser' if u.is_superuser else 'staff'})"


# ---------------------------------------------------------------------------------------------------------------- helpers
def _iso(v):
    return v.isoformat() if hasattr(v, 'isoformat') else v


def _oid(v):
    v = str(v or '').strip()
    return ObjectId(v) if ObjectId.is_valid(v) else None


def _admin_id(request):
    return str(getattr(request.user, 'pk', '') or '')


def _audit(request, user_id, action, prev=None, new=None, reason='', ok=True, detail=''):
    try:
        UserAdminAudit.objects.create(
            actor_id=_admin_id(request), actor_username=str(getattr(request.user, 'username', '') or '')[:150], target_user_id=str(user_id or ''),
            action=action, previous_json=json.dumps(prev or {}, default=str), updated_json=json.dumps(new or {}, default=str),
            reason=str(reason or '')[:500], ok=1 if ok else 0, detail=str(detail)[:300], ip_address=ap._ip(request))
    except Exception as e:     # noqa: BLE001 - an audit failure must not hide the real outcome
        log.error('user audit write failed: %s', type(e).__name__)


def get_settings():
    try:
        row = _get_row(SETTINGS_KEY)
    except Exception:     # noqa: BLE001
        row = None
    return {**DEFAULTS, **{k: v for k, v in _pub(row).items() if k in DEFAULTS}}


def _contact(u):
    m = re.sub(r'\D', '', str(u.mobile_number or ''))[-10:]
    if len(m) == 10:
        return m, u.country_code or '+91'
    m = re.sub(r'\D', '', str(u.unverified_mobile or ''))[-10:]
    if len(m) == 10:
        return m, u.unverified_country_code or '+91'
    return '', ''


def _reg_method(u):
    return u.registration_method or ('mobile' if (u.mobile_number or '').strip() else 'email')


def _email_verified(u, cred):
    if u.email_verified == 1:
        return True
    return bool(cred and cred.email_verified and (cred.verified_email or '').strip().lower() == (u.email or '').strip().lower() and u.email)


def _mobile_verified(u):
    return u.mobile_verified == 1 or (bool((u.mobile_number or '').strip()) and u.registration_method != 'email' and u.mobile_verified is None)


def _state(u):
    if u.deleted_at is not None:
        return 'deleted'
    if (u.status or '') in BLOCKED_STATUSES:
        return 'blocked'
    if u.status == 'Unverified':
        return 'unverified'
    return 'active'


def _image_url(u):
    try:
        return u.profile_image.url if u.profile_image and u.profile_image.name else ''
    except Exception:     # noqa: BLE001
        return ''


def _row(u, cred=None):
    mob, cc = _contact(u)
    return {
        '_id': str(u._id), 'full_name': u.full_name or '', 'email': u.email or '', 'company_name': u.company_name or '', 'city': u.city or '',
        'user_type': u.user_type or '', 'account_type': u.account_type or '', 'profile_image': _image_url(u),
        'mobile_number': mob, 'country_code': cc, 'contact_is_verified_identity': bool((u.mobile_number or '').strip()),
        'registration_method': _reg_method(u), 'email_verified': _email_verified(u, cred), 'mobile_verified': _mobile_verified(u),
        'state': _state(u), 'status': u.status or '', 'created_at': _iso(u.created_at), 'updated_at': _iso(u.updated_at),
        'last_login_at': _iso(cred.last_login_at) if cred and cred.last_login_at else None,
        'blocked_until': _iso(u.blocked_until), 'block_reason': u.block_reason or '', 'deleted_at': _iso(u.deleted_at),
    }


def _creds_for(users):
    ids = [str(u._id) for u in users]
    return {c.user_id: c for c in UserCredential.objects.filter(user_id__in=ids)} if ids else {}


def _get_user(uid):
    oid = _oid(uid)
    return User.objects.filter(_id=oid).first() if oid else None


def _need_reason(request, key, setting, label):
    reason = re.sub(r'\s+', ' ', str(request.data.get('reason') or '')).strip()
    if get_settings()[setting] and len(reason) < 3:
        return None, _err(f'{label} reason is required.', code='reason_required')
    return reason[:500], None


def _notify(user, kind):
    if not get_settings().get(kind) or not user.email or not es.email_available():
        return
    try:
        es.send_template_async(user.email.strip().lower(), 'security_notification', {'user_name': (user.full_name or '').strip() or 'there'},
                               'en', email_type='security_notification', user_id=str(user._id))
    except Exception as e:     # noqa: BLE001
        log.warning('notification failed: %s', type(e).__name__)


def _revoke(uid):
    User.objects.filter(_id=_oid(uid)).update(sessions_revoked_at=timezone.now())


# ---------------------------------------------------------------------------------------------------------------- list / stats
def _filtered(data):
    """ORM filters for simple columns; derived ones (verification / method / login sort) are applied in Python by the caller."""
    scope = str(data.get('scope') or 'all').lower()
    qs = User.objects.all()
    if scope == 'duplicates':                   # deleted accounts hold their number / address too
        pass
    elif scope == 'deleted':
        qs = qs.filter(deleted_at__isnull=False)
    else:
        qs = qs.filter(deleted_at__isnull=True)
    ut = str(data.get('user_type') or '').strip()
    if ut in USER_TYPES:
        qs = qs.filter(user_type=ut)
    city = str(data.get('city') or '').strip()
    if city:
        qs = qs.filter(city__iexact=city)
    d1, d2 = parse_date(str(data.get('date_from') or '')), parse_date(str(data.get('date_to') or ''))
    tz = timezone.get_current_timezone()
    if d1:
        qs = qs.filter(created_at__gte=timezone.make_aware(datetime(d1.year, d1.month, d1.day), tz))
    if d2:
        d2 = d2 + timedelta(days=1)
        qs = qs.filter(created_at__lt=timezone.make_aware(datetime(d2.year, d2.month, d2.day), tz))
    s = str(data.get('search') or '').strip()
    if s:
        q = Q(full_name__icontains=s) | Q(email__icontains=s) | Q(company_name__icontains=s) | Q(mobile_number__icontains=s) | Q(unverified_mobile__icontains=s)
        oid = _oid(s)
        if oid:
            q |= Q(_id=oid)
        qs = qs.filter(q)
    return scope, qs


class UserListAPIView(_Viewer):
    def post(self, request):
        d = request.data
        expire_due_blocks()
        cfg = get_settings()
        scope, qs = _filtered(d)
        users = list(qs)
        creds = _creds_for(users)
        rows = [_row(u, creds.get(str(u._id))) for u in users]
        if scope == 'duplicates' and not request.user.is_superuser:
            return _err('Only the Super Admin can view duplicate accounts.', 403, code='elevated_required')
        if request.user.is_superuser:
            flags = _duplicate_flags(identity.duplicate_groups())
            for r in rows:
                r['duplicate_mobile'], r['duplicate_email'] = 'mobile' in flags.get(r['_id'], ()), 'email' in flags.get(r['_id'], ())

        def keep(r):
            if scope == 'duplicates' and not (r.get('duplicate_mobile') or r.get('duplicate_email')):
                return False
            if scope == 'active'and r['state'] != 'active':
                return False
            if scope == 'blocked' and r['state'] != 'blocked':
                return False
            m = str(d.get('registration_method') or '').lower()
            if m in ('email', 'mobile') and r['registration_method'] != m:
                return False
            for key in ('email_verified', 'mobile_verified'):
                want = d.get(key)
                if want in (True, 'true', '1', 1) and not r[key]:
                    return False
                if want in (False, 'false', '0', 0) and r[key]:
                    return False
            return True
        rows = [r for r in rows if keep(r)]
        sort = d.get('sort') if d.get('sort') in SORTS else cfg['default_sort']
        key = {'created': lambda r: r['created_at'] or '', 'name': lambda r: (r['full_name'] or '').casefold(), 'login': lambda r: r['last_login_at'] or ''}[sort.split('_')[0]]
        rows.sort(key=key, reverse=sort.endswith('_desc'))
        try:
            size = int(d.get('page_size') or cfg['default_page_size'])
        except (TypeError, ValueError):
            size = cfg['default_page_size']
        size = size if size in PAGE_SIZES else cfg['default_page_size']
        total = len(rows)
        pages = max(1, -(-total // size))
        try:
            page = min(max(1, int(d.get('page') or 1)), pages)
        except (TypeError, ValueError):
            page = 1
        return _ok('OK', users=rows[(page - 1) * size: page * size], total=total, page=page, page_size=size, pages=pages, sort=sort)


class UserStatsAPIView(_Viewer):
    def post(self, request):
        expire_due_blocks()
        users = list(User.objects.filter(deleted_at__isnull=True))
        creds = _creds_for(users)
        c = {'total': 0, 'active': 0, 'verified': 0, 'blocked': 0, 'email_registered': 0, 'mobile_registered': 0}
        for u in users:
            r = _row(u, creds.get(str(u._id)))
            c['total'] += 1
            c['active'] += r['state'] == 'active'
            c['blocked'] += r['state'] == 'blocked'
            c['verified'] += (u.status or '') == 'Verified'
            c['email_registered'] += r['registration_method'] == 'email'
            c['mobile_registered'] += r['registration_method'] == 'mobile'
        c['deleted'] = User.objects.filter(deleted_at__isnull=False).count()
        if request.user.is_superuser:
            c['duplicate_accounts'] = len(_duplicate_flags(identity.duplicate_groups()))
        return _ok('OK', stats=c, definitions={
            'active': 'not blocked, not deleted, verified', 'verified': 'account status Verified', 'email_registered': 'created through Email Sign Up',
            'mobile_registered': 'created through Mobile OTP'})


class UserDetailAPIView(_Viewer):
    def post(self, request):
        u = _get_user(request.data.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        is_blocked_now(u)
        u = _get_user(request.data.get('user_id'))
        cred = UserCredential.objects.filter(user_id=str(u._id)).first()
        uid = str(u._id)
        plan = PlanPurchase.objects.filter(user_id=uid, plan_status__iexact='Active').first()
        d = _row(u, cred)
        d.update({
            'posted_properties': Property.objects.filter(user_id=uid, deleted_at__isnull=True).count(),
            'posted_projects': Project.objects.filter(user_id=uid, deleted_at__isnull=True).count(),
            'subscription': {'plan_name': plan.plan_name, 'expires': plan.plan_expiry_date} if plan else None,
            'blocked_at': _iso(u.blocked_at), 'blocked_by': u.blocked_by or '', 'unblocked_at': _iso(u.unblocked_at), 'unblocked_by': u.unblocked_by or '',
            'delete_reason': u.delete_reason or '', 'deleted_by': u.deleted_by or '',
            'unverified_mobile_saved': bool(u.unverified_mobile), 'email_verified_at': _iso(u.email_verified_at), 'mobile_verified_at': _iso(u.mobile_verified_at),
            'password_set': bool(cred and cred.password_hash),             # a yes/no only, never the hash
        })
        hist = UserAdminAudit.objects.filter(target_user_id=uid).order_by('-created_at')[:15]
        d['history'] = [_hist(h) for h in hist]
        return _ok('OK', user=d)


def _hist(h):
    return {'action': h.action, 'actor': h.actor_username, 'reason': h.reason, 'ok': bool(h.ok), 'created_at': _iso(h.created_at),
            'previous': json.loads(h.previous_json or '{}'), 'updated': json.loads(h.updated_json or '{}'), 'target_user_id': h.target_user_id}


# ---------------------------------------------------------------------------------------------------------------- update
class UserUpdateAPIView(_Editor):
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def post(self, request):
        d = request.data
        u = _get_user(d.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        if u.deleted_at is not None:
            return _err('Restore the user before editing.', 409, code='user_deleted')
        cur_mobile, cur_cc = _contact(u)
        new = {}
        errors = {}

        name = re.sub(r'\s+', ' ', str(d.get('full_name', u.full_name) or '')).strip()
        if len(name) < 2 or len(name) > 100:
            errors['full_name'] = 'Enter a valid name (2-100 characters).'
        city = str(d.get('city', u.city) or '').strip()
        if not city or len(city) > 500:
            errors['city'] = 'City is required.'
        utype = str(d.get('user_type', u.user_type) or '').strip()
        if utype not in USER_TYPES:
            errors['user_type'] = 'Unknown user type.'
        company = re.sub(r'\s+', ' ', str(d.get('company_name', u.company_name) or '')).strip()
        if utype == 'Builder' and not company:
            errors['company_name'] = 'Company name is required for builders.'
        email = str(d.get('email', u.email) or '').strip().lower()
        if not EMAIL_RE.match(email) or len(email) > 254:
            errors['email'] = 'Enter a valid email address.'
        cc = str(d.get('country_code', cur_cc or '+91') or '+91').strip()
        mobile, cc = identity.tidy_mobile(str(d.get('mobile_number', cur_mobile) or '').strip(), cc)
        if not mobile:
            errors['mobile_number'] = 'Mobile number is required.'
        elif not re.fullmatch(r'\d{10}', mobile) or cc not in ALLOWED_CC or (cc == '+91' and not re.fullmatch(r'[6-9]\d{9}', mobile)):
            errors['mobile_number'] = 'Enter a valid 10-digit mobile number.'
        atype = str(d.get('account_type', u.account_type) or '').strip() or (u.account_type or 'public')
        if atype not in ACCOUNT_TYPES:
            errors['account_type'] = 'Unknown account type.'
        if errors:
            return _err('Please correct the highlighted fields.', 400, code='validation_error', errors=errors)

        email_changed = email != (u.email or '').strip().lower()
        mobile_changed = (mobile, cc) != (cur_mobile, cur_cc)
        sensitive = email_changed or mobile_changed or utype != u.user_type or atype != (u.account_type or 'public')
        if sensitive:
            if not _may_edit_sensitive(request.user):
                _audit(request, u._id, 'user_update', ok=False, detail='elevated permission required')
                return _err(f'You are signed in as {_who(request.user)}. Changing e-mail, mobile, role or account type needs a superuser account. '
                            'Sign in with a superuser admin, or ask the site owner to grant this account the permission.', 403, code='elevated_required')
            pw = str(d.get('admin_password') or '')
            if not pw or not request.user.check_password(pw):
                _audit(request, u._id, 'user_update', ok=False, detail='reauthentication failed')
                return _err('Enter your admin password to confirm this change.', 403, code='reauth_required')
        if email_changed and identity.taken(email=email, exclude=u._id):
            return _err('This email address is already used by another account.', 409, code='email_exists', errors={'email': 'Already registered.'})
        if mobile_changed and identity.taken(mobile, cc, exclude=u._id):
            return _err('This mobile number is already registered to another account.', 409, code='mobile_exists', errors={'mobile_number': 'Already registered.'})

        prev = {'full_name': u.full_name, 'email': u.email, 'mobile': cur_mobile, 'country_code': cur_cc, 'city': u.city, 'user_type': u.user_type,
                'company_name': u.company_name, 'account_type': u.account_type, 'email_verified': u.email_verified, 'mobile_verified': u.mobile_verified}
        fields = dict(full_name=name, city=city, user_type=utype, company_name=company or None, account_type=atype, updated_at=timezone.now())
        if email_changed:               # new address: not verified until the user proves it (login then asks for an e-mail code)
            fields.update(email=email, email_verified=0, email_verified_at=None)
        if mobile_changed:
            if (u.mobile_number or '').strip():     # already their (OTP-proven) login number: the new one starts unverified
                fields.update(mobile_number=mobile, country_code=cc, mobile_verified=0, mobile_verified_at=None)
            else:                                    # contact-only number of an e-mail account: stays contact-only
                fields.update(unverified_mobile=mobile, unverified_country_code=cc, mobile_verified=u.mobile_verified or 0)
        keys = identity.keys_for(u._id, fields)
        with identity.guard():
            User.objects.filter(_id=u._id).update(**fields, **keys)
        if email_changed:
            UserCredential.objects.filter(user_id=str(u._id)).update(email_verified=0, verified_email='')
        img = request.FILES.get('profile_image') if hasattr(request, 'FILES') else None
        if img:
            if img.size > 5 * 1024 * 1024 or not str(getattr(img, 'content_type', '')).startswith('image/'):
                return _err('Profile photo must be an image under 5 MB.', 400, code='invalid_image', errors={'profile_image': 'Invalid image.'})
            fresh = _get_user(u._id)
            fresh.profile_image = img
            fresh.save()
        u2 = _get_user(u._id)
        newv = {'full_name': u2.full_name, 'email': u2.email, 'mobile': _contact(u2)[0], 'country_code': _contact(u2)[1], 'city': u2.city,
                'user_type': u2.user_type, 'company_name': u2.company_name, 'account_type': u2.account_type, 'email_verified': u2.email_verified,
                'mobile_verified': u2.mobile_verified, 'profile_image_changed': bool(img)}
        _audit(request, u._id, 'user_update', prev, newv, detail='sensitive' if sensitive else '')
        return _ok('User updated successfully.', user=_row(u2, UserCredential.objects.filter(user_id=str(u2._id)).first()),
                   verification_reset={'email': email_changed, 'mobile': mobile_changed and bool((u.mobile_number or '').strip())})


# ---------------------------------------------------------------------------------------------------------------- block / unblock
class UserBlockAPIView(_Editor):
    def post(self, request):
        d = request.data
        u = _get_user(d.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        if u.deleted_at is not None:
            return _err('A deleted user cannot be blocked. Restore the user first.', 409, code='user_deleted')
        if is_blocked_now(u):
            return _err('This user is already blocked.', 409, code='already_blocked')
        reason, bad = _need_reason(request, 'reason', 'require_block_reason', 'Block')
        if bad:
            return bad
        duration = str(d.get('duration') or get_settings()['default_block_duration'])
        now = timezone.now()
        if duration == 'custom':
            until = parse_datetime(str(d.get('custom_until') or ''))
            if until is None:
                return _err('Choose a valid expiry date and time.', 400, code='invalid_expiry')
            if timezone.is_naive(until):
                until = timezone.make_aware(until, dt_tz.utc)
            if until <= now or until > now + timedelta(days=3650):
                return _err('The expiry must be in the future (within 10 years).', 400, code='invalid_expiry')
        elif duration in DURATIONS:
            until = now + DURATIONS[duration] if DURATIONS[duration] else None
        else:
            return _err('Unknown block duration.', 400, code='invalid_duration')
        prev_status = u.status if (u.status or '') not in BLOCKED_STATUSES else (u.status_before_block or 'Verified')
        User.objects.filter(_id=u._id).update(status='Block', status_before_block=prev_status, is_blocked=1, block_reason=reason, blocked_at=now,
                                              blocked_by=_admin_id(request), blocked_until=until, sessions_revoked_at=now, updated_at=now)
        _audit(request, u._id, 'block', {'status': prev_status}, {'status': 'Block', 'blocked_until': until, 'duration': duration}, reason)
        _notify(u, 'notify_on_block')
        return _ok('User blocked.', user=_row(_get_user(u._id)))


class UserUnblockAPIView(_Editor):
    def post(self, request):
        u = _get_user(request.data.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        if (u.status or '') not in BLOCKED_STATUSES:
            return _err('This user is not blocked.', 409, code='not_blocked')
        prev = u.status_before_block or 'Verified'        # password and verification flags are not touched
        now = timezone.now()
        User.objects.filter(_id=u._id).update(status=prev, is_blocked=0, unblocked_at=now, unblocked_by=_admin_id(request), updated_at=now)
        _audit(request, u._id, 'unblock', {'status': 'Block', 'block_reason': u.block_reason}, {'status': prev}, str(request.data.get('reason') or '')[:500])
        _notify(u, 'notify_on_unblock')
        return _ok('User unblocked.', user=_row(_get_user(u._id)))


# ---------------------------------------------------------------------------------------------------------------- delete / restore
class UserDeleteAPIView(_Editor):
    def post(self, request):
        u = _get_user(request.data.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        if u.deleted_at is not None:
            return _err('This user is already deleted.', 409, code='already_deleted')
        reason, bad = _need_reason(request, 'reason', 'require_delete_reason', 'Delete')
        if bad:
            return bad
        uid = str(u._id)
        now = timezone.now()
        # soft delete only: properties, projects, payments and the credential record stay exactly as they are
        User.objects.filter(_id=u._id).update(deleted_at=now, deleted_by=_admin_id(request), delete_reason=reason, sessions_revoked_at=now, updated_at=now)
        _audit(request, uid, 'delete', {'status': u.status}, {'deleted_at': now}, reason,
               detail=f'properties={Property.objects.filter(user_id=uid, deleted_at__isnull=True).count()} projects={Project.objects.filter(user_id=uid, deleted_at__isnull=True).count()}')
        _notify(u, 'notify_on_delete')
        return _ok('User deleted. They can be restored from the Deleted Users tab.')


class UserRestoreAPIView(_Editor):
    def post(self, request):
        u = _get_user(request.data.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        if u.deleted_at is None:
            return _err('This user is not deleted.', 409, code='not_deleted')
        conflicts = identity.active_conflicts(u._id)
        if conflicts:
            what = 'email address' if conflicts[0] == 'email' else 'mobile number'
            return _err(f'Another active account already uses this {what}.', 409, code=identity.CODES[conflicts[0]])
        User.objects.filter(_id=u._id).update(deleted_at=None, deleted_by=None, delete_reason=None, updated_at=timezone.now())   # status (incl. a block) is untouched
        _audit(request, u._id, 'restore', {'deleted_at': u.deleted_at, 'delete_reason': u.delete_reason}, {'status': u.status})
        return _ok('User restored.', user=_row(_get_user(u._id)))


# ---------------------------------------------------------------------------------------------------------------- duplicate identities
def _duplicate_flags(groups):
    flags = {}
    for g in groups:
        for uid in g['user_ids']:
            flags.setdefault(uid, set()).add(g['kind'])
    return flags


def _related(uid):
    """What is attached to the account, so the Super Admin can tell which one the customer really uses. Counts only; nothing moves."""
    db = identity.users().database
    return {'properties': db.property.count_documents({'user_id': uid}), 'projects': db.project.count_documents({'user_id': uid}),
            'plan_orders': db.purchase_plan_orders.count_documents({'user_id': uid}), 'offers': db.offers.count_documents({'user_id': uid}),
            'enquiries': db.property_enquiry.count_documents({'user_id': uid}) + db.project_enquiry.count_documents({'user_id': uid}),
            'virtual_tours': db.virtual_tour_schedules.count_documents({'$or': [{'user_id': uid}, {'property_owner_id': uid}]}),
            'saved_properties': db.favourite_property.count_documents({'user_id': uid})}


class UserDuplicatesAPIView(_Viewer):
    def post(self, request):
        if not request.user.is_superuser:
            return _err('Only the Super Admin can view duplicate accounts.', 403, code='elevated_required')
        groups = identity.duplicate_groups()
        ids = sorted({i for g in groups for i in g['user_ids']})
        found = [u for u in (_get_user(i) for i in ids) if u]
        creds = _creds_for(found)
        accounts = {str(u._id): {**_row(u, creds.get(str(u._id))), 'related': _related(str(u._id)),
                                 'password_set': bool(creds.get(str(u._id)) and creds[str(u._id)].password_hash)} for u in found}
        return _ok('OK', total_accounts=len(ids),
                   groups=[{'kind': g['kind'], 'value': g['value'], 'accounts': [accounts[i] for i in g['user_ids'] if i in accounts]} for g in groups])


class UserDuplicateReleaseAPIView(_Editor):
    """Resolves one conflict by taking the shared number / address OFF one account. Nothing else changes: the account, its listings,
    payments and history stay, and the removed value is kept on the record (users.released_identities) and in the audit log."""

    def post(self, request):
        if not request.user.is_superuser:
            return _err('Only the Super Admin can resolve duplicate accounts.', 403, code='elevated_required')
        d = request.data
        u = _get_user(d.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        kind, value = str(d.get('kind') or ''), str(d.get('value') or '')
        group = next((g for g in identity.duplicate_groups() if g['kind'] == kind and g['value'] == value), None)
        if group is None or str(u._id) not in group['user_ids']:
            return _err('This account is no longer part of that duplicate.', 409, code='not_duplicate')
        reason = re.sub(r'\s+', ' ', str(d.get('reason') or '')).strip()[:500]
        if len(reason) < 3:
            return _err('A reason is required.', code='reason_required')
        pw = str(d.get('admin_password') or '')
        if not pw or not request.user.check_password(pw):
            _audit(request, u._id, 'duplicate_release', ok=False, detail='reauthentication failed')
            return _err('Enter your admin password to confirm this change.', 403, code='reauth_required')

        unset, removed = {}, []
        if kind == 'email':
            removed.append({'field': 'email', 'stored': u.email})
            unset = {'email': None, 'email_verified': 0, 'email_verified_at': None}
        else:
            if identity.canonical_mobile(u.mobile_number, u.country_code) == value:
                removed.append({'field': 'mobile_number', 'stored': u.mobile_number, 'country_code': u.country_code})
                unset.update(mobile_number='', mobile_verified=0, mobile_verified_at=None)
            if identity.canonical_mobile(u.unverified_mobile, u.unverified_country_code or u.country_code) == value:
                removed.append({'field': 'unverified_mobile', 'stored': u.unverified_mobile, 'country_code': u.unverified_country_code})
                unset.update(unverified_mobile=None, unverified_country_code=None)
        keeps_mobile = bool(unset.get('mobile_number', u.mobile_number))
        keeps_email = bool(unset.get('email', u.email))
        if u.deleted_at is None and not (keeps_mobile or keeps_email) and str(d.get('confirm_no_login')).lower() not in ('true', '1'):
            return _err('This account would be left with no way to sign in. Confirm that this is intended.', 409, code='no_sign_in_left')

        now = timezone.now()
        identity.users().update_one({'_id': u._id}, {
            '$set': {**unset, 'updated_at': now, 'mobile_key': None, 'email_key': None},
            '$push': {'released_identities': {'$each': [{**r, 'at': now, 'by': request.user.username, 'reason': reason} for r in removed]}}})
        if kind == 'email':
            UserCredential.objects.filter(user_id=str(u._id)).update(email_verified=0, verified_email='')
        identity.sync_keys()
        _audit(request, u._id, 'duplicate_release', {r['field']: r['stored'] for r in removed}, {r['field']: '' for r in removed}, reason)
        return _ok('Removed from this account. The account and all of its data are unchanged.', user=_row(_get_user(u._id)))


# ---------------------------------------------------------------------------------------------------------------- password reset
class UserPasswordResetAPIView(_Editor):
    """Sends the user the normal "forgot password" e-mail code at their VERIFIED address. The admin never sees or sets a password."""

    def post(self, request):
        u = _get_user(request.data.get('user_id'))
        if u is None:
            return _err('User not found.', 404, code='user_not_found')
        cred = UserCredential.objects.filter(user_id=str(u._id)).first()
        email = (u.email or '').strip().lower()
        if u.deleted_at is not None or is_blocked_now(u) or (u.status or '') != 'Verified':
            return _err('Only active, verified accounts can receive a reset code.', 409, code='not_eligible')
        if not email or not _email_verified(u, cred):
            return _err('This account has no verified e-mail address.', 409, code='email_not_verified')
        if not es.email_available():
            _audit(request, u._id, 'password_reset', ok=False, detail='email service unavailable')
            return _err('The e-mail service is not available right now.', 503, code='email_unavailable')
        ok, wait = ap._can_send(email, ap._ip(request))
        if not ok:
            return _err(f'A code was sent recently. Try again in {wait} seconds.' if wait <= 600 else 'Too many requests for this address. Try again later.',
                        429, code='resend_wait', retry_in=wait)
        ap._count_send(email, ap._ip(request))
        sent, code = es.send_template(email, 'forgot_password_otp', {'user_name': (u.full_name or '').strip() or 'there', 'otp': ap._issue_code('reset_password', email, u._id),
                                                                       'expiry_minutes': str(max(1, int(ap._code_ttl().total_seconds() // 60)))},
                                      'en', email_type='reset_password', user_id=str(u._id))
        _audit(request, u._id, 'password_reset', ok=sent, detail='' if sent else f'delivery failed: {code}')
        if not sent:
            return _err('The reset e-mail could not be delivered. Check the e-mail settings.', 502, code='email_failed')
        return _ok('A password reset code has been e-mailed to the user. They complete it from "Forgot password" on the website.')


# ---------------------------------------------------------------------------------------------------------------- activity / settings
class UserActivityAPIView(_Viewer):
    def post(self, request):
        qs = UserAdminAudit.objects.all()
        uid = str(request.data.get('user_id') or '').strip()
        if uid:
            qs = qs.filter(target_user_id=uid)
        try:
            limit = min(100, max(1, int(request.data.get('limit') or 25)))
            offset = max(0, int(request.data.get('offset') or 0))
        except (TypeError, ValueError):
            limit, offset = 25, 0
        qs = qs.order_by('-created_at')
        return _ok('OK', total=qs.count(), items=[_hist(h) for h in qs[offset: offset + limit]])


class UserSettingsAPIView(_Viewer):
    def post(self, request):
        cfg = get_settings()
        if not request.user.is_superuser:
            cfg = {k: v for k, v in cfg.items() if k in rbac.PAGE_RULE_KEYS}
        return _ok('OK', settings=cfg, can_edit=bool(request.user.is_superuser), can_edit_sensitive=_may_edit_sensitive(request.user),
                   viewer={'username': request.user.username, 'is_staff': bool(request.user.is_staff), 'is_superuser': bool(request.user.is_superuser)},
                   sensitive_policy=_sensitive_policy(), options={
            'page_sizes': list(PAGE_SIZES), 'durations': list(DURATIONS), 'sorts': list(SORTS)})


class UserSettingsSaveAPIView(_Editor):
    def post(self, request):
        if not request.user.is_superuser:
            return _err(f'You are signed in as {_who(request.user)}. Only a superuser can change User Management settings.', 403, code='elevated_required')
        d = request.data
        cur, new, errors = get_settings(), {}, {}
        try:
            new['default_page_size'] = int(d.get('default_page_size', cur['default_page_size']))
        except (TypeError, ValueError):
            new['default_page_size'] = -1
        if new['default_page_size'] not in PAGE_SIZES:
            errors['default_page_size'] = 'Choose 10, 25, 50 or 100.'
        new['default_block_duration'] = str(d.get('default_block_duration', cur['default_block_duration']))
        if new['default_block_duration'] not in DURATIONS:
            errors['default_block_duration'] = 'Choose 24h, 7d, 30d or permanent.'
        new['default_sort'] = str(d.get('default_sort', cur['default_sort']))
        if new['default_sort'] not in SORTS:
            errors['default_sort'] = 'Unknown sort order.'
        for k in ('require_block_reason', 'require_delete_reason', 'notify_on_block', 'notify_on_unblock', 'notify_on_delete'):
            v = d.get(k, cur[k])
            new[k] = v is True or str(v).strip().lower() in ('1', 'true', 'yes', 'on')
        if errors:
            return _err('Please correct the highlighted settings.', 400, code='validation_error', errors=errors)
        try:                    # audit logging and authentication security have no switch here by design
            _write_row(SETTINGS_KEY, 'user_management', new, None, str(request.user.username))
        except ConfigError as e:
            return _err(str(e), 409, code='conflict')
        _audit(request, '', 'settings_update', cur, new)
        return _ok('Settings saved.', settings=get_settings())
