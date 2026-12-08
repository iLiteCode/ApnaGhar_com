"""Staff Admin account management (Super Admin only).

Accounts are ordinary Django users (is_staff=True, is_superuser=False) so the existing login, password hashing and tokens are reused.
Everything Django's user has no column for lives in the `staff_profiles` collection, keyed by the user id. No endpoint here can create,
change or remove a superuser: the target of every operation is looked up as a non-superuser, and role flags are never read from the request.

MongoDB runs without a replica set, so multi-document transactions are unavailable; creation undoes its own writes if a later step fails."""
import re
import secrets
import string

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from pymongo.errors import DuplicateKeyError
from rest_framework.authtoken.models import Token

from . import rbac
from .admin_common import EMAIL_RE, AdminView, Refused, iso, ok, paginate, text, truthy

DEPARTMENTS = ('Property Management', 'Project Management', 'Customer Support', 'Sales & Marketing', 'Operations', 'Finance', 'Content Management')
CUSTOM = 'Custom Department'
USERNAME_RE = re.compile(r'^[A-Za-z0-9_.\-]{3,30}$')
SYMBOLS = '!@#$%^&*?-_+='


def ensure_indexes():
    rbac.db().staff_profiles.create_index('email_lower', unique=True, name='email_lower_unique', partialFilterExpression={'email_lower': {'$type': 'string'}})
    rbac.db().staff_audit_log.create_index([('at', -1)], name='at_desc')


def temporary_password(length=14):
    pools = (string.ascii_uppercase, string.ascii_lowercase, string.digits, SYMBOLS)
    chars = [secrets.choice(p) for p in pools] + [secrets.choice(''.join(pools)) for _ in range(length - len(pools))]
    secrets.SystemRandom().shuffle(chars)
    return ''.join(chars)


def password_problems(password, user=None):
    problems = []
    if len(password) < 10:
        problems.append('Use at least 10 characters.')
    if not (re.search(r'[A-Z]', password) and re.search(r'[a-z]', password) and re.search(r'\d', password) and re.search(r'[^A-Za-z0-9]', password)):
        problems.append('Include an upper-case letter, a lower-case letter, a number and a symbol.')
    if len(password) > 128:
        problems.append('Use at most 128 characters.')
    try:
        validate_password(password, user=user)
    except ValidationError as e:
        problems.extend(e.messages)
    return problems


def clean_mobile(value):
    mobile = re.sub(r'[\s\-()]', '', str(value or ''))
    if re.fullmatch(r'(\+91)?[6-9]\d{9}', mobile) or re.fullmatch(r'\+(?!91)\d{10,15}', mobile):
        return mobile
    return None


def _admin_accounts():
    return list(get_user_model().objects.all())          # boolean filters on auth_user are not supported by the Mongo driver


def email_taken(email, except_id=None):
    low = email.lower()
    return any((u.email or '').lower() == low and u.pk != except_id for u in _admin_accounts())


def _profile_fields(d, errors, current=None):
    """Whitelist + validation of the editable profile. `current` is the user being edited (None when creating)."""
    out = {}
    first, last = text(d.get('first_name'), 150), text(d.get('last_name'), 150)
    if len(first) < 2:
        errors['first_name'] = 'First name is required.'
    if not last:
        errors['last_name'] = 'Last name is required.'
    email = str(d.get('email') or '').strip()
    if not EMAIL_RE.match(email) or len(email) > 254:
        errors['email'] = 'Enter a valid e-mail address.'
    elif email_taken(email, current.pk if current else None):
        errors['email'] = 'Another admin account already uses this e-mail.'
    mobile = clean_mobile(d.get('mobile'))
    if mobile is None:
        errors['mobile'] = 'Enter a valid 10-digit mobile number (or +country code).'
    department = str(d.get('department') or '').strip()
    if department == CUSTOM:
        department = text(d.get('custom_department'), 60)
        if len(department) < 2:
            errors['custom_department'] = 'Name the department.'
    elif department not in DEPARTMENTS:
        custom = current is not None and department == rbac.profile_of(current.pk).get('department')
        if not custom:
            errors['department'] = 'Choose a department.'
    designation = text(d.get('designation'), 80)
    if len(designation) < 2:
        errors['designation'] = 'Designation is required.'
    out.update(first_name=first, last_name=last, email=email, mobile=mobile, department=department, designation=designation)
    return out


def _target(d):
    """The staff account named by the request. Superusers are never returned."""
    try:
        pk = int(str(d.get('id')))
    except (TypeError, ValueError):
        raise Refused('Staff account not found.', 404, 'not_found')
    user = get_user_model().objects.filter(pk=pk).first()
    if user is None or not user.is_staff or user.is_superuser or rbac.profile_of(pk).get('deleted_at'):
        raise Refused('Staff account not found.', 404, 'not_found')
    return user


def _end_sessions(user):
    return Token.objects.filter(user=user).delete()[0]


def _touch(request, user, **fields):
    rbac.db().staff_profiles.update_one({'_id': user.pk}, {'$set': {**fields, 'updated_by': request.user.username, 'updated_at': rbac.now()}}, upsert=True)


def row(user, profile, sessions=None, names=None):
    perms = rbac.clean_permissions(profile.get('permissions'))
    full = ' '.join(x for x in (user.first_name, user.last_name) if x).strip()
    return {'id': user.pk, 'staff_id': f'STF-{user.pk:04d}', 'username': user.username, 'first_name': user.first_name, 'last_name': user.last_name,
            'full_name': full or user.username, 'email': user.email or '', 'mobile': profile.get('mobile', ''), 'department': profile.get('department', ''),
            'designation': profile.get('designation', ''), 'role': 'Staff Admin', 'status': 'active' if user.is_active else 'blocked',
            'permissions': perms, 'permission_count': len(perms), 'permission_modules': [rbac.MODULES[m][0] for m in rbac.MODULES if any(p.startswith(m + '.') for p in perms)],
            'must_change_password': bool(profile.get('must_change_password')), 'has_active_session': (user.pk in sessions) if sessions is not None else None,
            'last_login': iso(user.last_login), 'created_at': iso(user.date_joined), 'created_by': profile.get('created_by', ''),
            'updated_at': iso(profile.get('updated_at')), 'updated_by': profile.get('updated_by', '')}


def _one(user):
    return row(get_user_model().objects.get(pk=user.pk), rbac.profile_of(user.pk), set(Token.objects.values_list('user_id', flat=True)))


def catalog():
    return [{'group': group, 'modules': [{'key': m, 'label': label, 'note': note, 'actions': [{'key': f'{m}.{a}', 'action': a, 'label': rbac.ACTION_LABELS[a]} for a in actions]}
                                         for m, label, actions, note in rows]} for group, rows in rbac.CATALOG]


# ------------------------------------------------------------------------------------------------------------------ views
class _Staff(AdminView):
    superuser_only = True


class ListView(_Staff):
    def run(self, request, d):
        profiles = {p['_id']: p for p in rbac.db().staff_profiles.find()}
        sessions = set(Token.objects.values_list('user_id', flat=True))
        everyone = [row(u, profiles.get(u.pk, {}), sessions) for u in sorted(_admin_accounts(), key=lambda u: u.pk, reverse=True)
                    if u.is_staff and not u.is_superuser and not profiles.get(u.pk, {}).get('deleted_at')]
        counts = {'total': len(everyone), 'active': sum(r['status'] == 'active' for r in everyone), 'blocked': sum(r['status'] == 'blocked' for r in everyone)}
        departments = sorted(set(DEPARTMENTS) | {r['department'] for r in everyone if r['department']})
        q, department, status = str(d.get('search') or '').strip().lower(), str(d.get('department') or ''), str(d.get('status') or '')
        rows = [r for r in everyone
                if (not q or q in f"{r['staff_id']} {r['username']} {r['full_name']} {r['email']} {r['mobile']} {r['designation']}".lower())
                and (not department or r['department'] == department) and (not status or r['status'] == status)]
        page, meta = paginate(rows, d)
        return ok('OK', staff=page, counts=counts, departments=departments, department_choices=list(DEPARTMENTS) + [CUSTOM], **meta)


class DetailView(_Staff):
    def run(self, request, d):
        user = _target(d)
        history = [{'at': iso(a['at']), 'action': a['action'], 'module': a['module'], 'by': a['actor'], 'ok': a['ok'], 'detail': a.get('detail', '')}
                   for a in rbac.db().staff_audit_log.find({'$or': [{'actor_id': str(user.pk)}, {'module': 'accounts', 'target': str(user.pk)}]}).sort('at', -1).limit(25)]
        return ok('OK', staff=_one(user), activity=history)


class PermissionsView(_Staff):
    """The catalogue of assignable permissions and, with `id`, what that account holds."""

    def run(self, request, d):
        extra = {}
        if d.get('id') is not None:
            user = _target(d)
            extra = {'staff': _one(user)}
        return ok('OK', catalog=catalog(), **extra)


class CreateView(_Staff):
    def run(self, request, d):
        errors = {}
        fields = _profile_fields(d, errors)
        username = str(d.get('username') or '').strip()
        if not USERNAME_RE.match(username):
            errors['username'] = '3-30 characters: letters, numbers, dot, dash or underscore.'
        elif any(u.username.lower() == username.lower() for u in _admin_accounts()):
            errors['username'] = 'This username is already taken.'
        User = get_user_model()
        generated = truthy(d.get('generate_password'))
        password = temporary_password() if generated else str(d.get('password') or '')
        if not generated:
            problems = password_problems(password, User(username=username, email=fields['email'], first_name=fields['first_name'], last_name=fields['last_name']))
            if problems:
                errors['password'] = ' '.join(problems)
            if password != str(d.get('confirm_password') or ''):
                errors['confirm_password'] = 'The passwords do not match.'
        status = str(d.get('status') or 'active')
        if status not in ('active', 'blocked'):
            errors['status'] = 'Choose Active or Blocked.'
        permissions = d.get('permissions') if isinstance(d.get('permissions'), list) else []
        if errors:
            raise Refused('Please correct the highlighted fields.', 400, 'validation_error', errors=errors)
        ensure_indexes()
        # created inactive, switched on only after the profile exists, so a half-created account can never sign in
        user = User(username=username, email=fields['email'], first_name=fields['first_name'], last_name=fields['last_name'], is_staff=True, is_superuser=False, is_active=False)
        user.set_password(password)
        try:
            user.save()
        except Exception:     # noqa: BLE001 - the unique username index is the last line of defence against a race
            raise Refused('This username is already taken.', 409, 'duplicate', errors={'username': 'Already taken.'})
        try:
            user = User.objects.get(username=username)
            rbac.db().staff_profiles.replace_one({'_id': user.pk}, {
                '_id': user.pk, 'email_lower': fields['email'].lower(), 'mobile': fields['mobile'], 'department': fields['department'], 'designation': fields['designation'],
                'permissions': rbac.clean_permissions(permissions), 'permission_version': 1,
                'must_change_password': True if generated else truthy(d.get('must_change_password', True)),
                'created_by': request.user.username, 'created_at': rbac.now(), 'updated_by': request.user.username, 'updated_at': rbac.now(), 'deleted_at': None}, upsert=True)
            if status == 'active':
                user.is_active = True
                user.save(update_fields=['is_active'])
        except DuplicateKeyError:
            User.objects.filter(username=username).delete()
            raise Refused('Another staff account already uses this e-mail.', 409, 'duplicate', errors={'email': 'Already used.'})
        except Exception:
            User.objects.filter(username=username).delete()
            rbac.db().staff_profiles.delete_one({'_id': getattr(user, 'pk', None)})
            raise
        stored = rbac.profile_of(user.pk)
        rbac.audit(request, 'staff_create', target=user.pk, updated={'username': username, 'department': fields['department'], 'status': status, 'permissions': stored['permissions']})
        extra = {'temporary_password': password} if generated else {}          # shown once to the Super Admin, never stored or logged
        return ok(f'Staff Admin "{username}" created.', staff=_one(user), **extra)


class UpdateView(_Staff):
    def run(self, request, d):
        user = _target(d)
        errors = {}
        fields = _profile_fields(d, errors, current=user)
        if errors:
            raise Refused('Please correct the highlighted fields.', 400, 'validation_error', errors=errors)
        profile = rbac.profile_of(user.pk)
        before = {'first_name': user.first_name, 'last_name': user.last_name, 'email': user.email, **{k: profile.get(k, '') for k in ('mobile', 'department', 'designation')}}
        changed = {k: v for k, v in fields.items() if before.get(k) != v}
        if not changed:
            return ok('Nothing to change.', staff=_one(user))
        ensure_indexes()
        try:
            _touch(request, user, email_lower=fields['email'].lower(), mobile=fields['mobile'], department=fields['department'], designation=fields['designation'])
        except DuplicateKeyError:
            raise Refused('Another staff account already uses this e-mail.', 409, 'duplicate', errors={'email': 'Already used.'})
        user.first_name, user.last_name, user.email = fields['first_name'], fields['last_name'], fields['email']
        user.save(update_fields=['first_name', 'last_name', 'email'])
        rbac.audit(request, 'staff_update', target=user.pk, previous={k: before[k] for k in changed}, updated=changed)
        return ok('Staff details saved.', staff=_one(user))


class PermissionsSaveView(_Staff):
    def run(self, request, d):
        user = _target(d)
        if not isinstance(d.get('permissions'), list):
            raise Refused('Send the list of permissions.')
        unknown = [p for p in d['permissions'] if p not in rbac.ALL_PERMISSIONS]
        if unknown:
            raise Refused('Unknown permission.', 400, 'invalid_permission')
        before = rbac.clean_permissions(rbac.profile_of(user.pk).get('permissions'))
        after = rbac.clean_permissions(d['permissions'])
        rbac.db().staff_profiles.update_one({'_id': user.pk}, {'$set': {'permissions': after, 'updated_by': request.user.username, 'updated_at': rbac.now()},
                                                               '$inc': {'permission_version': 1}}, upsert=True)
        rbac.audit(request, 'permissions_change', target=user.pk, previous=before, updated=after,
                   detail=f"{user.username}: +{len(set(after) - set(before))} / -{len(set(before) - set(after))}")
        return ok('Permissions saved. They apply from the next request.', staff=_one(user))


class ActivateView(_Staff):
    def run(self, request, d):
        user = _target(d)
        user.is_active = True
        user.save(update_fields=['is_active'])
        _touch(request, user, blocked_at=None)
        rbac.audit(request, 'staff_activate', target=user.pk, previous={'status': 'blocked'}, updated={'status': 'active'})
        return ok(f'{user.username} can sign in again.', staff=_one(user))


class BlockView(_Staff):
    def run(self, request, d):
        user = _target(d)
        user.is_active = False
        user.save(update_fields=['is_active'])
        ended = _end_sessions(user)
        _touch(request, user, blocked_at=rbac.now())
        rbac.audit(request, 'staff_block', target=user.pk, previous={'status': 'active'}, updated={'status': 'blocked', 'sessions_ended': ended}, detail=text(d.get('reason'), 200))
        return ok(f'{user.username} is blocked and signed out.', staff=_one(user))


class ResetPasswordView(_Staff):
    def run(self, request, d):
        user = _target(d)
        generated = truthy(d.get('generate_password'))
        password = temporary_password() if generated else str(d.get('password') or '')
        if not generated:
            errors = {}
            problems = password_problems(password, user)
            if problems:
                errors['password'] = ' '.join(problems)
            if password != str(d.get('confirm_password') or ''):
                errors['confirm_password'] = 'The passwords do not match.'
            if errors:
                raise Refused('Please correct the highlighted fields.', 400, 'validation_error', errors=errors)
        user.set_password(password)
        user.save(update_fields=['password'])
        _end_sessions(user)
        _touch(request, user, must_change_password=True)
        rbac.db().admin_login_throttle.delete_many({'username': user.username.lower()})
        rbac.audit(request, 'password_reset', target=user.pk, detail='temporary password; change required at next sign-in')
        extra = {'temporary_password': password} if generated else {}
        return ok('Password reset. The account must change it at the next sign-in.', staff=_one(user), **extra)


class RevokeSessionsView(_Staff):
    def run(self, request, d):
        user = _target(d)
        ended = _end_sessions(user)
        rbac.audit(request, 'sessions_revoke', target=user.pk, updated={'sessions_ended': ended})
        return ok('Signed out everywhere.' if ended else 'There was no active session.', staff=_one(user))


class DeleteView(_Staff):
    """Soft delete: the account can never sign in again, its history keeps pointing at it and the username stays reserved."""

    def run(self, request, d):
        user = _target(d)
        if str(d.get('confirm_username') or '') != user.username:
            raise Refused('Type the username to confirm.', 400, 'confirm_required', errors={'confirm_username': 'Does not match.'})
        user.is_active = False
        user.set_unusable_password()
        user.save(update_fields=['is_active', 'password'])
        _end_sessions(user)
        rbac.db().staff_profiles.update_one({'_id': user.pk}, {'$set': {'deleted_at': rbac.now(), 'deleted_by': request.user.username, 'permissions': []},
                                                               '$unset': {'email_lower': ''}}, upsert=True)
        rbac.audit(request, 'staff_delete', target=user.pk, previous={'username': user.username})
        return ok(f'{user.username} was deleted. Its activity history is kept.')


ADMIN_ROUTES = (('list', ListView), ('detail', DetailView), ('permissions', PermissionsView), ('create', CreateView), ('update', UpdateView),
                ('permissions/save', PermissionsSaveView), ('activate', ActivateView), ('block', BlockView), ('reset-password', ResetPasswordView),
                ('revoke-sessions', RevokeSessionsView), ('delete', DeleteView))
