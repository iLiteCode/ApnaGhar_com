"""Admin API for Email & Authentication Settings. Same conventions as config_manager's Razorpay / OTP endpoints:
Token authentication, server-side authorisation on every call (viewers: staff, editors: see CONFIG_EDITORS), masked secrets only,
field-name-only audit records, and "validate before replacing the working configuration"."""
import json
import re
from datetime import datetime, timedelta

from django.utils import timezone
from rest_framework import status as http
from rest_framework.response import Response

from . import auth_settings as asx
from . import config_manager as cm
from . import email_service as es
from .config_manager import ConfigError, _Editor, _Viewer, _actor, _can_edit, _err, _ok, _pub, _write_row, audit, decrypt_secrets, mask
from .models import (AuthAuditLog, ConfigurationAuditLog, EmailDeliveryLog, EmailTemplate, User, UserCredential)

PUBLIC_FIELDS = ['provider', 'host', 'port', 'username', 'auth_method', 'encryption', 'timeout', 'retry_attempts', 'retry_delay', 'sender_name',
                 'from_email', 'reply_to', 'support_email', 'no_reply_email', 'company_name', 'website_url', 'logo_url']
STATUS_FIELDS = ['enabled', 'configuration_status', 'last_connection_status', 'last_connection_test_at', 'last_successful_connection_at',
                 'last_error_code', 'sender_verified_at']
INT_LIMITS = {'port': (1, 65535), 'timeout': (3, 60), 'retry_attempts': (0, 5), 'retry_delay': (0, 60)}
STR_MAX = {'provider': 40, 'host': 253, 'username': 254, 'sender_name': 100, 'from_email': 254, 'reply_to': 254, 'support_email': 254,
           'no_reply_email': 254, 'company_name': 100, 'website_url': 300, 'logo_url': 300}


def _iso(v):
    return v.isoformat() if hasattr(v, 'isoformat') else v


def _env(request, key='environment'):
    e = request.data.get(key) if request.method == 'POST' else request.query_params.get(key)
    e = str(e or '').strip().lower() or es.active_environment()
    return e if e in es.ENVIRONMENTS else None


def _row_view(env):
    row = es._env_row(env)
    pub = {**es.EMAIL_DEFAULTS, **_pub(row)} if row else dict(es.EMAIL_DEFAULTS)
    sec = decrypt_secrets(row.secret_blob) if row else {}
    pw = sec.get('smtp_password', '')
    return row, pub, pw


def _status_label(pub, row):
    if row is None:
        return 'not_configured'
    if not pub.get('enabled'):
        return 'disabled'
    if pub.get('configuration_status') == 'invalid':
        return 'configuration_invalid'
    if pub.get('last_connection_status') == 'failed':
        return 'connection_failed'
    return 'enabled'


def _today_counts():
    start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
    q = EmailDeliveryLog.objects.filter(created_at__gte=start)
    return q.filter(delivery_status='accepted').count(), q.filter(delivery_status='failed').count()


def _overview(env):
    row, pub, pw = _row_view(env)
    enc = bool((__import__('os').environ.get('CONFIG_ENCRYPTION_KEYS') or __import__('os').environ.get('CONFIG_ENCRYPTION_KEY') or '').strip())
    sent, failed = _today_counts()
    envs = []
    for e in es.ENVIRONMENTS:
        r = es._env_row(e)
        p = {**es.EMAIL_DEFAULTS, **_pub(r)} if r else dict(es.EMAIL_DEFAULTS)
        envs.append({'environment': e, 'configured': r is not None, 'status': _status_label(p, r), 'enabled': bool(p.get('enabled'))})
    effective = None
    try:
        eff = es.get_email_config()
        effective = {'source': eff['source'], 'environment': eff['environment'], 'provider': eff['provider']} if eff else None
    except ConfigError:
        effective = None
    return {
        'environment': env, 'active_environment': es.active_environment(), 'environments': envs, 'encryption_configured': enc,
        'configured': row is not None, 'status': _status_label(pub, row), 'effective': effective,
        'bootstrap_env_present': es._bootstrap_from_env() is not None,
        'config': {k: pub.get(k) for k in PUBLIC_FIELDS + STATUS_FIELDS}, 'has_password': bool(pw), 'password_masked': mask(pw),
        'version': row.version if row else 0, 'updated_at': row.updated_at if row else None, 'updated_by': row.updated_by if row else '',
        'sent_today': sent, 'failed_today': failed,
        'providers': [{'name': k, 'label': v['label'], 'type': v['type'], 'host': v['host'], 'port': v['port'], 'encryption': v['encryption'],
                       'help': v['help'], 'username_hint': v['username_hint']} for k, v in es.PROVIDERS.items()],
        'duplicate_email_accounts': _duplicate_emails(),
    }


def _duplicate_emails():
    seen, dup = {}, 0
    for e in User.objects.filter(deleted_at__isnull=True).exclude(email__isnull=True).values_list('email', flat=True):
        k = str(e or '').strip().lower()
        if k:
            seen[k] = seen.get(k, 0) + 1
    for n in seen.values():
        if n > 1:
            dup += 1
    return dup


def _reauth(request):
    """Sensitive change (credentials / activation): the administrator must confirm their own password."""
    pw = request.data.get('admin_password')
    return bool(pw) and request.user.check_password(str(pw))


class EmailConfigAPIView(_Viewer):
    def get(self, request):
        env = _env(request)
        if not env:
            return _err('Unknown environment.')
        try:
            data = _overview(env)
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        es.ensure_indexes()
        return _ok('Email configuration', permissions={'can_edit': _can_edit(request)}, **data)


class EmailSaveAPIView(_Editor):
    def post(self, request):
        d = request.data
        env = _env(request)
        if not env:
            return _err('Unknown environment.')
        try:
            row, old_pub, old_pw = _row_view(env)
            pub = dict(old_pub)
            for f in PUBLIC_FIELDS:
                if d.get(f) is not None:
                    v = str(d.get(f)).strip()
                    if len(v) > STR_MAX.get(f, 100) and f not in INT_LIMITS:
                        return _err(f'{f.replace("_", " ")} is too long.')
                    pub[f] = v
            for f, (lo, hi) in INT_LIMITS.items():
                try:
                    pub[f] = int(pub.get(f))
                except (TypeError, ValueError):
                    return _err(f'{f.replace("_", " ")} must be a whole number.')
                if not lo <= pub[f] <= hi:
                    return _err(f'{f.replace("_", " ")} must be between {lo} and {hi}.')
            for f in ('from_email', 'reply_to', 'support_email', 'no_reply_email'):
                pub[f] = pub.get(f, '').lower()
            if pub['provider'] in es.PROVIDERS and pub['provider'] != 'custom' and not d.get('host'):
                pub['host'] = pub.get('host') or es.PROVIDERS[pub['provider']]['host']
            # ---- credential handling: empty = keep, explicit flag = remove
            new_pw = str(d.get('smtp_password') or '')
            remove = cm._truthy(d.get('remove_password'))
            secret_change = bool(new_pw) or remove
            if remove and new_pw:
                return _err('Either replace or remove the credential, not both.')
            if secret_change and not _reauth(request):
                audit(request, 'EMAIL_SAVE', f'email:{env}', [], False, 'reauthentication failed')
                return _err('Enter your admin password to change or remove the e-mail credential.', http.HTTP_403_FORBIDDEN, code='reauth_required')
            pw = '' if remove else (new_pw or old_pw)
            problems = es.validate_config({**pub, 'password': pw}, env)
            if problems:
                audit(request, 'EMAIL_SAVE', f'email:{env}', [], False, 'validation failed')
                return _err(' '.join(problems))
            was_enabled = bool(old_pub.get('enabled'))
            critical = [f for f in ('host', 'port', 'username', 'encryption', 'auth_method', 'from_email') if pub[f] != old_pub.get(f)] + (['password'] if secret_change else [])
            if was_enabled and critical:
                # replacing a LIVE configuration: prove the new one works first, otherwise nothing changes
                ok, err = es.test_connection({**pub, 'password': pw, 'environment': env})
                if not ok:
                    audit(request, 'EMAIL_SAVE', f'email:{env}', critical, False, err.code)
                    return _err('The new settings could not connect, so the working configuration was kept. ' + err.message, code=err.code)
                now_iso = _iso(timezone.now())
                pub.update(configuration_status='valid', last_connection_status='connected', last_connection_test_at=now_iso, last_successful_connection_at=now_iso, last_error_code='')
            elif critical or row is None:
                pub.update(configuration_status='unverified', last_connection_status='', last_error_code='')
                pub['enabled'] = was_enabled if row is not None else False
            changed = [k for k in PUBLIC_FIELDS if pub.get(k) != old_pub.get(k)] + (['smtp_password'] if secret_change else [])
            _write_row(f'email:{env}', 'email', {k: pub.get(k) for k in PUBLIC_FIELDS + STATUS_FIELDS}, {'smtp_password': pw}, _actor(request),
                       validated=pub['configuration_status'] == 'valid')
            audit(request, 'EMAIL_SAVE', f'email:{env}', changed, True, '')
            return _ok('E-mail configuration saved.', permissions={'can_edit': True}, **_overview(env))
        except ConfigError as e:
            audit(request, 'EMAIL_SAVE', f'email:{env}', [], False, str(e))
            return _err(str(e), http.HTTP_409_CONFLICT if 'someone else' in str(e) else http.HTTP_503_SERVICE_UNAVAILABLE)


class EmailVerifyAPIView(_Editor):
    """Verify Configuration: static + DNS + destination-policy checks. No mail is sent."""

    def post(self, request):
        env = _env(request)
        if not env:
            return _err('Unknown environment.')
        try:
            row, pub, pw = _row_view(env)
            if row is None:
                return _err('Save the configuration first.', http.HTTP_404_NOT_FOUND)
            problems = es.validate_config({**pub, 'password': pw}, env)
            pub['configuration_status'] = 'invalid' if problems else 'valid'
            if problems:
                pub['last_error_code'] = 'configuration_invalid'
            _write_row(f'email:{env}', 'email', {k: pub.get(k) for k in PUBLIC_FIELDS + STATUS_FIELDS}, None, _actor(request), validated=not problems)
            audit(request, 'EMAIL_VERIFY', f'email:{env}', [], not problems, '')
            if problems:
                return _err(' '.join(problems), code='configuration_invalid', overview=_overview(env))
            return _ok('Configuration validated (fields, destination and secure-transport policy). This does not prove the server accepts your login - use Test Email Connection.', overview=_overview(env))
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)


class EmailTestConnectionAPIView(_Editor):
    """Test Email Connection: connect, secure (TLS) and authenticate against the saved settings. Sends nothing."""

    def post(self, request):
        env = _env(request)
        if not env:
            return _err('Unknown environment.')
        try:
            row, pub, pw = _row_view(env)
            if row is None:
                return _err('Save the configuration first.', http.HTTP_404_NOT_FOUND)
            problems = es.validate_config({**pub, 'password': pw}, env)
            if problems:
                return _err(' '.join(problems), code='configuration_invalid')
            ok, err = es.test_connection({**pub, 'password': pw, 'environment': env})
            now_iso = _iso(timezone.now())
            pub.update(last_connection_test_at=now_iso, last_connection_status='connected' if ok else 'failed', last_error_code='' if ok else err.code)
            if ok:
                pub.update(last_successful_connection_at=now_iso, configuration_status='valid')
            _write_row(f'email:{env}', 'email', {k: pub.get(k) for k in PUBLIC_FIELDS + STATUS_FIELDS}, None, _actor(request), validated=ok)
            audit(request, 'EMAIL_TEST_CONNECTION', f'email:{env}', [], ok, '' if ok else err.code)
            if not ok:
                return _err(err.message, code=err.code, overview=_overview(env))
            return _ok('Provider connected: the server was reached, the connection is secured as configured and the login was accepted. No e-mail was sent.', overview=_overview(env))
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)


class EmailSendTestAPIView(_Editor):
    def post(self, request):
        d = request.data
        env = _env(request)
        to = str(d.get('to') or '').strip().lower()
        key = str(d.get('template_key') or 'email_verification_otp')
        lang = str(d.get('language') or 'en')
        if not env or not es.valid_email(to):
            return _err('Enter a valid test recipient e-mail address.')
        if key not in es.VARS:
            return _err('Unknown template.')
        # only an address the administrator typed: never a customer. Refuse addresses that belong to a customer account.
        if User.objects.filter(email__iexact=to).exists():
            return _err('That address belongs to a customer account. Use your own or a dedicated test mailbox.')
        last = ConfigurationAuditLog.objects.filter(actor_id=str(getattr(request.user, 'pk', '') or ''), action='EMAIL_SEND_TEST').order_by('-_id').first()
        if last and (timezone.now() - last.created_at).total_seconds() < 20:
            return _err('Please wait 20 seconds between test e-mails.', http.HTTP_429_TOO_MANY_REQUESTS)
        try:
            row, pub, pw = _row_view(env)
            if row is None:
                return _err('Save the configuration first.', http.HTTP_404_NOT_FOUND)
            problems = es.validate_config({**pub, 'password': pw}, env)
            if problems:
                return _err(' '.join(problems), code='configuration_invalid')
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        cfg = {**pub, 'password': pw, 'environment': env, 'source': 'admin'}
        extra = dict(es.DUMMY)                              # dummy values only: a test never carries a real OTP
        extra['user_name'] = 'Test Recipient'
        if d.get('message'):
            extra['user_name'] = str(d.get('message'))[:60]
        ok, code = es.send_template(to, key, extra, lang, email_type='test', cfg=cfg, subject_prefix=(str(d.get('subject')).strip()[:80] + ' - ' if d.get('subject') else '[TEST] '))
        audit(request, 'EMAIL_SEND_TEST', f'email:{env}', [], ok, '' if ok else code)
        if not ok:
            return _err('The test e-mail could not be sent (' + code.replace('_', ' ') + '). See the delivery log for details.', code=code)
        return _ok('Email accepted by the provider for ' + es.mask_email(to) + '. This confirms the provider took the message; it is not proof of inbox delivery - check the mailbox.', accepted=True, delivered=False)


class EmailStateAPIView(_Editor):
    def post(self, request):
        d = request.data
        env = _env(request)
        if not env:
            return _err('Unknown environment.')
        try:
            row, pub, pw = _row_view(env)
            if d.get('make_active') is not None and cm._truthy(d.get('make_active')):
                if row is None:
                    return _err('Save and enable that environment first.')
                if not _reauth(request):
                    return _err('Enter your admin password to switch the active environment.', http.HTTP_403_FORBIDDEN, code='reauth_required')
                _write_row('email:state', 'email', {'active_environment': env}, None, _actor(request))
                audit(request, 'EMAIL_ACTIVE_ENV', 'email:state', ['active_environment'], True, env)
            if d.get('enabled') not in (None, ''):
                want = cm._truthy(d.get('enabled'))
                if row is None:
                    return _err('Save the configuration first.', http.HTTP_404_NOT_FOUND)
                if want:
                    if pub.get('configuration_status') != 'valid' or pub.get('last_connection_status') != 'connected':
                        return _err('Run Verify Configuration and a successful Test Email Connection before enabling the service.', http.HTTP_409_CONFLICT, code='not_validated')
                    if not _reauth(request):
                        return _err('Enter your admin password to enable the e-mail service.', http.HTTP_403_FORBIDDEN, code='reauth_required')
                pub['enabled'] = want
                _write_row(f'email:{env}', 'email', {k: pub.get(k) for k in PUBLIC_FIELDS + STATUS_FIELDS}, None, _actor(request))
                audit(request, 'EMAIL_ENABLE' if want else 'EMAIL_DISABLE', f'email:{env}', ['enabled'], True, '')
            return _ok('Saved.', permissions={'can_edit': True}, **_overview(env))
        except ConfigError as e:
            return _err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)


# ----- authentication settings ---------------------------------------------------------------------------------------------
def _auth_view():
    stored = asx.is_stored()
    return {'stored': stored, 'settings': asx.policy(), 'defaults': asx.AUTH_DEFAULTS, 'limits': asx.LIMITS,
            'effective_public': asx.public_flags(), 'row_version': (cm._get_row('auth:settings').version if stored else 0)}


class AuthSettingsAPIView(_Viewer):
    def get(self, request):
        return _ok('Authentication settings', permissions={'can_edit': _can_edit(request)}, **_auth_view())


def _users_without_email_login():
    ids = set(UserCredential.objects.exclude(password_hash='').filter(email_verified=1).values_list('user_id', flat=True))
    return sum(1 for u in User.objects.filter(deleted_at__isnull=True).values_list('_id', flat=True) if str(u) not in ids)


class AuthSettingsSaveAPIView(_Editor):
    def post(self, request):
        try:
            row = cm._get_row('auth:settings')
            old = {**asx.AUTH_DEFAULTS, **_pub(row)}
            new, problem = asx.validate(request.data, old)
            if problem:
                audit(request, 'AUTH_SETTINGS_SAVE', 'auth:settings', [], False, 'validation failed')
                return _err(problem)
            if old['mobile_otp_login_enabled'] and not new['mobile_otp_login_enabled']:
                n = _users_without_email_login()
                if n:
                    return _err(f'{n} existing account(s) can only log in with Mobile OTP (no verified e-mail + password yet). Switching Mobile OTP login off would lock them out.', http.HTTP_409_CONFLICT, code='would_lock_out')
            changed = [k for k in new if new[k] != old.get(k)]
            if not changed and row is not None:
                return _ok('No changes to save.', permissions={'can_edit': True}, **_auth_view())
            _write_row('auth:settings', 'auth', new, None, _actor(request), validated=True)
            audit(request, 'AUTH_SETTINGS_SAVE', 'auth:settings', changed, True, json.dumps({k: new[k] for k in changed})[:290])
            return _ok('Authentication settings saved. They apply to the customer website immediately.', permissions={'can_edit': True}, **_auth_view())
        except ConfigError as e:
            return _err(str(e), http.HTTP_409_CONFLICT if 'someone else' in str(e) else http.HTTP_503_SERVICE_UNAVAILABLE)


# ----- templates -----------------------------------------------------------------------------------------------------------
class TemplatesAPIView(_Viewer):
    def get(self, request):
        out = []
        for key in es.VARS:
            for lang in es.LANGS:
                t = es.get_template(key, lang)
                out.append({k: (_iso(v) if k == 'updated_at' else v) for k, v in t.items()})
        return _ok('Templates', permissions={'can_edit': _can_edit(request)}, data=out, languages=list(es.LANGS))


def _tpl_args(d):
    key, lang = str(d.get('template_key') or ''), str(d.get('language') or '')
    if key not in es.VARS or lang not in es.LANGS:
        return None, None
    return key, lang


class TemplateSaveAPIView(_Editor):
    def post(self, request):
        d = request.data
        key, lang = _tpl_args(d)
        if not key:
            return _err('Unknown template or language.')
        subject, html_body, text_body = str(d.get('subject') or ''), str(d.get('html_body') or ''), str(d.get('text_body') or '')
        problems = es.validate_template(key, subject, html_body, text_body)
        if problems:
            audit(request, 'TEMPLATE_SAVE', f'template:{key}:{lang}', [], False, 'validation failed')
            return _err(' '.join(problems))
        enabled = 1 if cm._truthy(d.get('is_enabled', True)) else 0
        if not enabled and not es.CAN_DISABLE[key]:
            return _err('This template is security-critical and cannot be disabled.')
        row = EmailTemplate.objects.filter(template_key=key, language=lang).first()
        name = es.NAMES[key]
        if row:
            if EmailTemplate.objects.filter(_id=row._id, version=row.version).update(subject=subject, html_body=html_body, text_body=text_body, is_enabled=enabled,
                                                                                    version=row.version + 1, updated_by=_actor(request), updated_at=timezone.now()) != 1:
                return _err('The template was changed by someone else just now. Reload and try again.', http.HTTP_409_CONFLICT)
        else:
            EmailTemplate.objects.create(template_key=key, language=lang, template_name=name, subject=subject, html_body=html_body, text_body=text_body,
                                         is_enabled=enabled, updated_by=_actor(request))
        audit(request, 'TEMPLATE_SAVE', f'template:{key}:{lang}', ['subject', 'html_body', 'text_body'], True, '')
        t = es.get_template(key, lang)
        return _ok('Template saved.', template={k: (_iso(v) if k == 'updated_at' else v) for k, v in t.items()})


class TemplatePreviewAPIView(_Viewer):
    """Renders with DUMMY values only (never a real OTP). The HTML is returned for display in a sandboxed iframe."""

    def post(self, request):
        d = request.data
        key, lang = _tpl_args(d)
        if not key:
            return _err('Unknown template or language.')
        tpl = es.get_template(key, lang)
        if d.get('html_body') is not None:
            problems = es.validate_template(key, str(d.get('subject') or ''), str(d.get('html_body') or ''), str(d.get('text_body') or ''))
            if problems:
                return _err(' '.join(problems))
            tpl = {**tpl, 'subject': str(d.get('subject')), 'html_body': str(d.get('html_body')), 'text_body': str(d.get('text_body') or '')}
        subject, html_body, text_body = es.render(tpl, es.DUMMY)
        return _ok('Preview (dummy values)', subject=subject, html=html_body, text=text_body)


class TemplateRestoreAPIView(_Editor):
    def post(self, request):
        key, lang = _tpl_args(request.data)
        if not key:
            return _err('Unknown template or language.')
        EmailTemplate.objects.filter(template_key=key, language=lang).delete()
        audit(request, 'TEMPLATE_RESTORE', f'template:{key}:{lang}', [], True, '')
        t = es.get_template(key, lang)
        return _ok('Default template restored.', template={k: (_iso(v) if k == 'updated_at' else v) for k, v in t.items()})


# ----- logs ----------------------------------------------------------------------------------------------------------------
def _log_dict(r, full=False):
    d = {'id': str(r._id), 'created_at': r.created_at, 'recipient': r.recipient_masked, 'email_type': r.email_type, 'provider': r.provider_name,
         'status': r.delivery_status, 'retry_count': r.retry_count}
    if full:
        d.update(environment=r.environment, template_key=r.template_key, error_code=r.error_code, error_message=r.error_message, message_id=r.message_id,
                 requested_at=r.requested_at, sent_at=r.sent_at, failed_at=r.failed_at, user_id=r.user_id,
                 note='"accepted" means the provider took the message. Inbox delivery is not confirmed by SMTP.')
    return d


class DeliveryLogsAPIView(_Viewer):
    def get(self, request):
        q = request.query_params
        qs = EmailDeliveryLog.objects.all()
        if q.get('status'):
            qs = qs.filter(delivery_status=q['status'])
        if q.get('email_type'):
            qs = qs.filter(email_type=q['email_type'])
        if q.get('provider'):
            qs = qs.filter(provider_name=q['provider'])
        for key, op in (('date_from', 'gte'), ('date_to', 'lte')):
            if q.get(key):
                try:
                    dt = datetime.strptime(q[key], '%Y-%m-%d')
                    if key == 'date_to':
                        dt += timedelta(days=1) - timedelta(seconds=1)
                    qs = qs.filter(**{f'created_at__{op}': timezone.make_aware(dt)})
                except ValueError:
                    return _err('Dates must be YYYY-MM-DD.')
        if q.get('q'):
            qs = qs.filter(recipient_masked__icontains=re.sub(r'[^\w@.*+-]', '', q['q'])[:60])
        page, size = max(1, int(q.get('page') or 1)), min(100, max(5, int(q.get('page_size') or 20)))
        total = qs.count()
        rows = list(qs.order_by('-created_at')[(page - 1) * size: page * size])
        return _ok('Delivery logs', total=total, page=page, page_size=size, data=[_log_dict(r) for r in rows],
                   retention_days=es.LOG_RETENTION_DAYS)


class DeliveryLogDetailAPIView(_Viewer):
    def get(self, request):
        from bson import ObjectId
        try:
            r = EmailDeliveryLog.objects.filter(_id=ObjectId(request.query_params.get('id', ''))).first()
        except Exception:     # noqa: BLE001
            r = None
        if not r:
            return _err('Log entry not found.', http.HTTP_404_NOT_FOUND)
        return _ok('Log entry', data=_log_dict(r, True))


class EmailAuditAPIView(_Editor):
    def get(self, request):
        rows = ConfigurationAuditLog.objects.filter(target__startswith='email:').order_by('-_id')[:50]
        rows2 = ConfigurationAuditLog.objects.filter(target__startswith='auth:').order_by('-_id')[:25]
        rows3 = ConfigurationAuditLog.objects.filter(target__startswith='template:').order_by('-_id')[:25]
        data = sorted([*rows, *rows2, *rows3], key=lambda r: r.created_at, reverse=True)[:80]
        return _ok('Audit', data=[{'when': r.created_at, 'actor': r.actor_username, 'action': r.action, 'target': r.target,
                                   'changed_fields': json.loads(r.changed_fields or '[]'), 'ok': bool(r.ok), 'detail': r.detail} for r in data])


class AuthEventsAPIView(_Editor):
    def get(self, request):
        rows = AuthAuditLog.objects.order_by('-created_at')[:100]
        return _ok('Authentication events', data=[{'when': r.created_at, 'event': r.event_type, 'method': r.authentication_method, 'result': r.result,
                                                   'reason': r.reason, 'user_id': r.user_id} for r in rows])
