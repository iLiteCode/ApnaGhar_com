"""
Admin API of Mobile OTP Settings. Staff may read the masked settings and logs; only a Super Admin may change, test or send.
The Auth Token and API keys are write-only: they are never part of any response.
"""
import os
import re

from rest_framework import status as http
from rest_framework.authentication import TokenAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from . import config_manager as cm
from . import sms_otp
from .sms_providers import OTP_PROVIDERS, is_development, provider_choices


class IsSuperAdmin(BasePermission):
    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.is_active and u.is_staff and u.is_superuser)


class _Viewer(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [cm.IsAdminViewer]


class _SuperAdmin(APIView):
    authentication_classes = [TokenAuthentication]
    permission_classes = [IsSuperAdmin]


def _is_super(request):
    return IsSuperAdmin().has_permission(request, None)


def _overview(request):
    row = cm._get_row('otp:main')
    sec = cm.decrypt_secrets(row.secret_blob) if row else {}
    cfg = {**cm.OTP_DEFAULTS, **cm._pub(row)}
    data = {
        'configured': row is not None,
        'config': {k: cfg[k] for k in cm.OTP_DEFAULTS},
        'secrets': {name: cm.mask(sec.get(name)) for name in ('api_key', 'api_secret', 'twilio_account_sid', 'twilio_auth_token', 'twofactor_api_key')},
        'twofactor': {'allowed': OTP_PROVIDERS['2factor'].available(), 'base_url': OTP_PROVIDERS['2factor'].BASE_URL,
                      'key_from_environment': not sec.get('twofactor_api_key') and bool(os.environ.get('TWOFACTOR_API_KEY', '').strip()),
                      'template_name': os.environ.get('TWOFACTOR_TEMPLATE_NAME', '').strip() or 'ApnaGharOTP',
                      'sender_id': os.environ.get('TWOFACTOR_SENDER_ID', '').strip() or 'APNGHR'},
        'balance': sms_otp.last_balance() if cfg['provider'] == '2factor' else None,
        'providers': provider_choices(),
        'development': is_development(),
        'encryption_configured': bool(cm.encryption_key_present()),
        'otp_lengths': list(cm.OTP_SUPPORTED_LENGTHS),
        'allowlist_only': sms_otp.allowlist_only(cfg),
        'connection': sms_otp.last_connection(cfg['provider']),
        'stats': sms_otp.stats(),
        'updated_at': row.updated_at if row else None,
        'updated_by': row.updated_by if row else '',
        'permissions': {'can_edit': _is_super(request)},
        'viewer': cm._viewer_info(request),
    }
    return data


def _test_numbers(raw, country_code):
    """'98765 43210, +919812345678' -> (['+919876543210', '+919812345678'], error)."""
    parts = raw if isinstance(raw, list) else re.split(r'[,;\n]+', str(raw))
    out = []
    for part in parts:
        text = str(part).strip()
        if not text:
            continue
        digits = re.sub(r'\D', '', text)
        number = '+' + digits if text.startswith('+') else country_code + digits
        if not re.fullmatch(r'\+91[6-9]\d{9}' if number.startswith('+91') else r'\+\d{8,15}', number):
            return None, f'"{text}" is not a valid mobile number.'
        if number not in out:
            out.append(number)
    if len(out) > 10:
        return None, 'At most 10 test numbers are allowed.'
    return out, None


def _inputs(d, old):
    """Validate the posted settings -> (public dict, error string). Unposted fields keep the stored / default value."""
    out = {k: v for k, v in {**cm.OTP_DEFAULTS, **old}.items() if k in cm.OTP_DEFAULTS}
    previous_provider = out['provider']
    for f in ('provider', 'environment', 'country_code', 'verify_service_sid', 'sender_id', 'dlt_entity_id', 'dlt_template_id',
              'template_id', 'template_variable', 'template_name', 'base_url'):
        if d.get(f) is not None:
            out[f] = str(d.get(f)).strip()[:300]
    if d.get('enabled') not in (None, ''):
        out['enabled'] = cm._truthy(d.get('enabled'))
    if out['provider'] not in OTP_PROVIDERS:
        return None, 'This SMS provider is not available yet. Choose MSG91, Twilio Verify, 2Factor or (in development) Local Mock OTP.'
    if out['provider'] == 'mock' and not is_development():
        return None, 'Local Mock OTP is disabled outside a development environment.'
    if out['provider'] == '2factor':
        if not OTP_PROVIDERS['2factor'].available():
            return None, OTP_PROVIDERS['2factor'].OFF
        out['environment'] = 'sandbox'                  # local testing: authorised numbers only
        out['template_name'] = out['template_name'] or os.environ.get('TWOFACTOR_TEMPLATE_NAME', '').strip() or 'ApnaGharOTP'
        out['sender_id'] = (out['sender_id'] or os.environ.get('TWOFACTOR_SENDER_ID', '').strip() or 'APNGHR').upper()
        if out['country_code'] != '+91':
            return None, '2Factor testing supports +91 numbers only.'
        if previous_provider != '2factor':              # saving never activates it; "Activate 2Factor" does
            out['enabled'] = False
    if out['environment'] not in ('production', 'sandbox'):
        return None, 'environment must be "production" or "sandbox".'
    if not re.fullmatch(r'\+\d{1,4}', out['country_code']):
        return None, 'Country code must look like +91.'
    for f, (lo, hi) in cm.OTP_LIMITS.items():
        if d.get(f) not in (None, ''):
            try:
                out[f] = int(d.get(f))
            except (TypeError, ValueError):
                return None, f'{f} must be a whole number.'
        if out['provider'] in ('twilio', '2factor') and f == 'expiry_seconds':
            hi = 600                                    # the provider's own code lifetime cannot be extended from here
        if out['provider'] == 'twilio' and f == 'max_attempts':
            hi = 5                                      # Twilio Verify allows 5 checks per code
        if not lo <= out[f] <= hi:
            return None, f'{f.replace("_", " ")} must be between {lo} and {hi}.'
    if out['provider'] != 'twilio':
        try:
            out['otp_length'] = int(d.get('otp_length') or out['otp_length'])
        except (TypeError, ValueError):
            return None, 'otp_length must be a whole number.'
        if out['otp_length'] not in cm.OTP_SUPPORTED_LENGTHS:
            if previous_provider == 'twilio' and d.get('otp_length') in (None, ''):
                out['otp_length'] = 6
            else:
                return None, 'OTP length must be 4 or 6 digits.'
        out['account_type'] = ''
    if d.get('test_numbers') is not None:
        numbers, error = _test_numbers(d.get('test_numbers'), out['country_code'])
        if error:
            return None, error
        out['test_numbers'] = numbers
    out['base_url'] = out['base_url'] or cm.OTP_DEFAULTS['base_url']
    if sms_otp.allowlist_only(out) and not out['test_numbers']:
        return None, 'Add at least one authorised test mobile number (Twilio trial / sandbox and Mock send only to these).'
    return out, None


class OtpConfigAPIView(_Viewer):
    def get(self, request):
        try:
            data = _overview(request)
        except cm.ConfigError as e:
            return cm._err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
        return cm._ok('Mobile OTP configuration', **data)


class OtpSaveAPIView(_SuperAdmin):
    """A Twilio configuration is checked with Twilio BEFORE it replaces the working one; a failed update changes nothing."""

    def post(self, request):
        d = request.data
        try:
            row = cm._get_row('otp:main')
            old_pub, old_sec = cm._pub(row), (cm.decrypt_secrets(row.secret_blob) if row else {})
            pub, problem = _inputs(d, old_pub)
            if problem:
                return cm._err(problem)
            posted = {'api_key': 'api_key', 'api_secret': 'api_secret', 'twilio_account_sid': 'account_sid', 'twilio_auth_token': 'auth_token',
                      'twofactor_api_key': 'twofactor_api_key'}
            sec = {stored: str(d.get(field) or '').strip() or old_sec.get(stored, '') for stored, field in posted.items()}
            adapter = OTP_PROVIDERS[pub['provider']]
            full = {**pub, **cm.provider_secrets(sec)}
            problems = adapter.validate(full)
            if problems:
                cm.audit(request, 'OTP_SAVE', 'otp:main', [], False, 'validation failed')
                return cm._err(' '.join(problems))
            connection = None
            if adapter.name == '2factor':
                ok, message, info = adapter.test_connection(full)
                if not ok:
                    cm.audit(request, 'OTP_SAVE', 'otp:main', [], False, 'rejected by 2Factor')
                    return cm._err(f'{message} Nothing was changed.')
                connection = message
                if 'balance' in info:
                    sms_otp.record_balance(info['balance'])
            if adapter.name == 'twilio':
                ok, message, info = adapter.test_connection(full)
                if not ok:
                    cm.audit(request, 'OTP_SAVE', 'otp:main', [], False, 'rejected by Twilio')
                    return cm._err(f'{message} Nothing was changed.')
                if not 4 <= info['code_length'] <= 8:
                    return cm._err(f"The Verify service uses {info['code_length']}-digit codes; set it to 4-8 digits (6 recommended). Nothing was changed.")
                pub['otp_length'], pub['account_type'] = info['code_length'], info['account_type']
                if sms_otp.allowlist_only(pub) and not pub['test_numbers']:
                    return cm._err('This is a Twilio trial account: add at least one authorised (verified) test mobile number. Nothing was changed.')
                connection = message
            changed = [k for k in pub if pub[k] != {**cm.OTP_DEFAULTS, **old_pub}.get(k)] + [k for k in sec if sec[k] != old_sec.get(k, '')]
            cm._write_row('otp:main', 'otp', pub, sec, cm._actor(request), validated=True)
            if connection:
                sms_otp.record_connection(True, connection, adapter.name)
            cm.audit(request, 'OTP_SAVE', 'otp:main', changed, True, '')
            saved = 'Mobile OTP configuration saved and active.' if pub['enabled'] else \
                f'Configuration saved. Activate the service to start using {adapter.label}.'
            return cm._ok(saved, **_overview(request))
        except cm.ConfigError as e:
            cm.audit(request, 'OTP_SAVE', 'otp:main', [], False, str(e))
            return cm._err(str(e), http.HTTP_409_CONFLICT if 'someone else' in str(e) else http.HTTP_503_SERVICE_UNAVAILABLE)


def _stored(request):
    """-> (cfg, None) or (None, error response)."""
    try:
        cfg = cm.get_otp_config()
    except cm.ConfigError as e:
        return None, cm._err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)
    if cfg is None:
        return None, cm._err('Save the OTP configuration first.', http.HTTP_404_NOT_FOUND)
    return cfg, None


class OtpTestAPIView(_SuperAdmin):
    """Test SMS Connection: asks the provider about the stored credentials. Sends nothing."""

    def post(self, request):
        cfg, error = _stored(request)
        if error:
            return error
        ok, message, info = OTP_PROVIDERS[cfg['provider']].test_connection(cfg)
        sms_otp.record_connection(ok, message, cfg['provider'])
        if 'balance' in info:
            sms_otp.record_balance(info['balance'])
        cm.audit(request, 'OTP_TEST', 'otp:main', [], ok, '')
        return Response({'status': 1 if ok else 0, 'valid': ok, 'message': message}, status=200 if ok else 400)


class OtpVerifyConfigAPIView(_SuperAdmin):
    """Verify Configuration: a checklist of everything a customer OTP needs."""

    def post(self, request):
        cfg, error = _stored(request)
        if error:
            return error
        adapter = OTP_PROVIDERS[cfg['provider']]
        problems = adapter.validate(cfg)
        ok, message, info = adapter.test_connection(cfg)
        sms_otp.record_connection(ok, message, cfg['provider'])
        checks = [('Credentials and required fields', not problems), ('Provider connection', ok), ('OTP service enabled', bool(cfg['enabled']))]
        if adapter.name == 'twilio' and ok:
            checks.append((f"OTP length matches the Verify service ({info['code_length']} digits)", info['code_length'] == cfg['otp_length']))
        if sms_otp.allowlist_only(cfg):
            checks.append((f"Authorised test numbers ({len(cfg['test_numbers'])})", bool(cfg['test_numbers'])))
        if adapter.name == 'mock':
            checks.append(('Development environment', is_development()))
        if adapter.name == '2factor':
            checks.append(('Local testing mode (blocked in production and staging)', adapter.available()))
            checks.append((f"Template {cfg['template_name']} and sender {cfg['sender_id']} set", bool(cfg['template_name'] and cfg['sender_id'])))
        cm.audit(request, 'OTP_VERIFY_CONFIG', 'otp:main', [], all(v for _, v in checks), '')
        return cm._ok('Verification finished.', checks=[{'name': n, 'ok': bool(v)} for n, v in checks], all_ok=all(v for _, v in checks), detail=message)


class OtpSendTestAPIView(_SuperAdmin):
    """Sends one OTP through the saved provider to the number typed by the Super Admin (same limits as customers)."""

    def post(self, request):
        cfg, error = _stored(request)
        if error:
            return error
        cc, mobile = sms_otp.normalise(request.data.get('country_code') or cfg['country_code'], request.data.get('mobile_number'))
        res = sms_otp.send(cc, mobile, 'admin_test', actor=cm._actor(request))
        cm.audit(request, 'OTP_SEND_TEST', 'otp:main', [], res['ok'], f'to ***{mobile[-4:]}')
        if not res['ok']:
            return Response({'status': 0, 'sent': False, 'message': res['detail']}, status=res['http'])
        accepted = ('Mock code created: read it in the delivery log below. No SMS was sent.' if cfg['provider'] == 'mock' else
                    f'{OTP_PROVIDERS[cfg["provider"]].label} accepted the request for ***{mobile[-4:]}. Check that the SMS actually arrives, then enter the code.')
        if cfg['provider'] == '2factor':
            accepted += (f" It should be a text message from {cfg['sender_id']} with the {cfg['template_name']} wording "
                         f"and a {res['otp_length']}-digit code.")
        return Response({'status': 1, 'sent': True, 'message': accepted, 'otp_length': res['otp_length']})


class OtpVerifyTestAPIView(_SuperAdmin):
    def post(self, request):
        cfg, error = _stored(request)
        if error:
            return error
        cc, mobile = sms_otp.normalise(request.data.get('country_code') or cfg['country_code'], request.data.get('mobile_number'))
        ok, why = sms_otp.verify(cc, mobile, request.data.get('otp'), 'admin_test')
        cm.audit(request, 'OTP_VERIFY_TEST', 'otp:main', [], ok, f'to ***{mobile[-4:]}')
        return Response({'status': 1 if ok else 0, 'message': 'Code verified. The round trip works.' if ok else why or 'Incorrect OTP.'},
                        status=200 if ok else 400)


class OtpStateAPIView(_SuperAdmin):
    def post(self, request):
        enabled = request.data.get('enabled')
        if enabled in (None, ''):
            return cm._err('enabled (true/false) is required.')
        try:
            row = cm._get_row('otp:main')
            if not row:
                return cm._err('Save the OTP configuration first.', http.HTTP_404_NOT_FOUND)
            pub = cm._pub(row)
            pub['enabled'] = cm._truthy(enabled)
            if pub['enabled'] and pub.get('provider') == '2factor':
                full = {**cm.OTP_DEFAULTS, **pub, **cm.provider_secrets(cm.decrypt_secrets(row.secret_blob))}
                ok, message, _info = OTP_PROVIDERS['2factor'].test_connection(full)
                if not ok:
                    cm.audit(request, 'OTP_ENABLE', 'otp:main', [], False, 'provider check failed')
                    return cm._err(f'{message} 2Factor was not activated.')
            cm._write_row('otp:main', 'otp', pub, None, cm._actor(request))
            cm.audit(request, 'OTP_ENABLE' if pub['enabled'] else 'OTP_DISABLE', 'otp:main', ['enabled'], True, '')
            return cm._ok('OTP service ' + ('enabled.' if pub['enabled'] else 'disabled.'), **_overview(request))
        except cm.ConfigError as e:
            return cm._err(str(e), http.HTTP_503_SERVICE_UNAVAILABLE)


class OtpBalanceAPIView(_SuperAdmin):
    def post(self, request):
        cfg, error = _stored(request)
        if error:
            return error
        adapter = OTP_PROVIDERS[cfg['provider']]
        if adapter.name != '2factor' or not adapter.available():
            return cm._err('The balance can be read only for 2Factor in local testing.')
        outcome, value = adapter.balance(cfg)
        if outcome != 'ok':
            return cm._err({'invalid_key': '2Factor rejected the API key.', 'unreachable': 'Could not reach 2Factor.'}.get(
                outcome, '2Factor did not return a balance. Check it in your 2Factor dashboard.'))
        sms_otp.record_balance(value)
        return cm._ok(f'SMS balance: {value}', balance=sms_otp.last_balance())


class OtpLogsAPIView(_Viewer):
    def get(self, request):
        try:
            page = max(1, int(request.query_params.get('page') or 1))
        except ValueError:
            page = 1
        rows, total = sms_otp.logs(page, 15, include_mock_codes=_is_super(request))
        return cm._ok('OTP delivery log', data=rows, total=total, page=page, page_size=15, stats=sms_otp.stats())
