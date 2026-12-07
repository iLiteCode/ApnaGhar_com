"""Authentication controls managed from Admin -> Settings -> Email & Authentication Settings.

Stored as ApiConfiguration row `auth:settings` (public JSON only; there is nothing secret in it). The Mobile-OTP provider
settings stay exclusively in `otp:main` (config_manager) - this module only adds the on/off switches around them.
`policy()` is what the customer authentication code consults on every request (cached, shared across replicas).
"""
from . import config_manager as cm

AUTH_DEFAULTS = {
    'mobile_otp_login_enabled': True, 'email_password_login_enabled': True, 'email_verification_enabled': True,
    'email_otp_enabled': True, 'forgot_password_enabled': True, 'password_reset_enabled': True, 'welcome_email_enabled': True,
    'password_changed_notification_enabled': True, 'security_notification_enabled': True, 'default_login_method': 'mobile',
    'email_otp_length': 6, 'email_otp_expiry_seconds': 300, 'maximum_otp_attempts': 5, 'otp_resend_cooldown': 60,
    'maximum_otp_resends': 3, 'hourly_otp_request_limit': 5,
    'password_reset_method': 'email_otp', 'password_reset_expiry_seconds': 900, 'password_reset_request_limit': 5,
    'password_reset_cooldown': 60, 'minimum_password_length': 8,
    # Customer sessions are an id kept in the browser (no server-side session or token), so there is nothing to revoke.
    'invalidate_sessions_after_reset': False,
}
BOOLS = ['mobile_otp_login_enabled', 'email_password_login_enabled', 'email_verification_enabled', 'email_otp_enabled', 'forgot_password_enabled',
         'password_reset_enabled', 'welcome_email_enabled', 'password_changed_notification_enabled', 'security_notification_enabled']
LIMITS = {
    'email_otp_length': (4, 8), 'email_otp_expiry_seconds': (60, 1800), 'maximum_otp_attempts': (1, 10), 'otp_resend_cooldown': (0, 600),
    'maximum_otp_resends': (0, 10), 'hourly_otp_request_limit': (1, 50), 'password_reset_expiry_seconds': (300, 3600),
    'password_reset_request_limit': (1, 50), 'password_reset_cooldown': (0, 600), 'minimum_password_length': (8, 64),
}
ESSENTIAL_NOTIFICATIONS = ('password_changed_notification_enabled', 'security_notification_enabled')


def _load():
    row = cm._get_row('auth:settings')
    return {**AUTH_DEFAULTS, **cm._pub(row)} if row else dict(AUTH_DEFAULTS)


def policy():
    try:
        return cm._cached('auth_settings', _load)
    except Exception:     # noqa: BLE001 - never lock customers out because the settings store hiccuped: fall back to defaults
        return dict(AUTH_DEFAULTS)


def is_stored():
    return cm._get_row('auth:settings') is not None


def public_flags():
    """Safe, customer-facing capability flags (no secrets, no internal provider details)."""
    from . import email_service as es
    from .sms_providers import OTP_PROVIDERS
    p = policy()
    mobile = bool(p['mobile_otp_login_enabled'])
    try:                                                        # the SMS service switch lives in the Mobile OTP settings (authoritative)
        otp = cm.get_otp_config()
        provider = OTP_PROVIDERS.get((otp or {}).get('provider'))
        if otp is not None and (not otp.get('enabled') or provider is None or not provider.available()):
            mobile = False
    except Exception:     # noqa: BLE001
        pass
    mail = es.email_available()
    email_login = bool(p['email_password_login_enabled'])
    default = p['default_login_method']
    if default == 'email' and not email_login:
        default = 'mobile'
    if default == 'mobile' and not mobile and email_login:
        default = 'email'
    return {
        'mobile_otp_login_enabled': mobile, 'email_password_login_enabled': email_login,
        'email_otp_enabled': bool(p['email_otp_enabled']) and mail,
        'forgot_password_enabled': bool(p['forgot_password_enabled'] and p['password_reset_enabled'] and p['email_otp_enabled']) and mail,
        'email_service_available': mail, 'default_login_method': default, 'minimum_password_length': int(p['minimum_password_length']),
    }


def validate(posted, old):
    """-> (settings dict, problem string or None). Unposted keys keep their stored value."""
    out = {**AUTH_DEFAULTS, **old}
    for k in BOOLS:
        if k in posted and posted[k] not in (None, ''):
            out[k] = cm._truthy(posted[k])
    for k, (lo, hi) in LIMITS.items():
        if posted.get(k) not in (None, ''):
            try:
                v = int(posted[k])
            except (TypeError, ValueError):
                return None, f'{k.replace("_", " ")} must be a whole number.'
            if not lo <= v <= hi:
                return None, f'{k.replace("_", " ")} must be between {lo} and {hi}.'
            out[k] = v
    if posted.get('default_login_method') not in (None, ''):
        if posted['default_login_method'] not in ('mobile', 'email'):
            return None, 'Default login method must be Mobile Number or Email Address.'
        out['default_login_method'] = posted['default_login_method']
    if posted.get('password_reset_method') not in (None, ''):
        if posted['password_reset_method'] != 'email_otp':
            return None, 'Only "Email OTP Verification" is implemented as a reset method; the e-mailed reset link is not available yet.'
    out['password_reset_method'] = 'email_otp'
    out['invalidate_sessions_after_reset'] = False
    # ---- safety rules -----------------------------------------------------------------------------------------------
    if not (out['mobile_otp_login_enabled'] or out['email_password_login_enabled']):
        return None, 'At least one login method (Mobile OTP or Email and Password) must stay enabled, otherwise nobody could log in.'
    if out['email_password_login_enabled'] and not (out['email_verification_enabled'] and out['email_otp_enabled']):
        return None, ('Email and Password login needs Email Verification and Email OTP: an unverified e-mail address must never be able to log in, '
                      'so verification cannot be switched off while e-mail login is on.')
    if out['forgot_password_enabled'] and not out['password_reset_enabled']:
        return None, 'Forgot Password needs Reset Password to be enabled as well.'
    if (out['forgot_password_enabled'] or out['password_reset_enabled']) and not out['email_otp_enabled']:
        return None, 'Password recovery uses Email OTP, so Email OTP must be enabled.'
    for k in ESSENTIAL_NOTIFICATIONS:
        if not out[k]:
            return None, 'Password-changed and account-security notifications are essential safety messages and cannot be switched off.'
    return out, None
