"""Centralised e-mail service for ApnaGhar authentication mail (verification codes, password reset, welcome, notifications).

Precedence (documented, one place):
  1. The Admin-managed configuration of the ACTIVE environment (ApiConfiguration row `email:<environment>`), when it is enabled.
  2. Only while the Admin panel has never stored any e-mail configuration: the bootstrap AUTH_EMAIL_* environment variables.
  3. Otherwise e-mail is "not configured" and nothing is sent (callers get a clean failure; no fake success).
Credentials are Fernet-encrypted at rest (config_manager), decrypted only inside this process while sending, and never logged,
returned or placed in an exception message. Settings are read through config_manager's version-checked cache, so a change made in
the Admin panel reaches every backend instance within seconds without a restart.
"""
import html
import ipaddress
import logging
import os
import re
import smtplib
import socket
import ssl
import threading
import time
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from django.utils import timezone

from . import config_manager as cm
from .models import ApiConfiguration, EmailDeliveryLog, EmailTemplate

log = logging.getLogger('emailservice')

ENVIRONMENTS = ('development', 'testing', 'production')
ALLOWED_PORTS = (25, 465, 587, 2525, 2587)

# Every preset below is delivered through the SMTP transport implemented here (and nothing else): the "type" is reported honestly.
PROVIDERS = {
    'gmail': {'label': 'Gmail SMTP', 'type': 'SMTP', 'host': 'smtp.gmail.com', 'port': 587, 'encryption': 'starttls', 'username_hint': 'your Gmail address',
              'help': 'Turn on 2-Step Verification, create an App Password in your Google Account and paste it as the password. Never use your normal Gmail password. STARTTLS: 587, SSL/TLS: 465.'},
    'google_workspace': {'label': 'Google Workspace SMTP', 'type': 'SMTP', 'host': 'smtp.gmail.com', 'port': 587, 'encryption': 'starttls', 'username_hint': 'your Workspace address',
                         'help': 'Use an App Password (or the SMTP relay of your Workspace admin). Normal account passwords are not accepted.'},
    'microsoft365': {'label': 'Microsoft 365 SMTP', 'type': 'SMTP', 'host': 'smtp.office365.com', 'port': 587, 'encryption': 'starttls', 'username_hint': 'the mailbox address',
                     'help': 'SMTP AUTH must be enabled for the mailbox in Microsoft 365. OAuth is not implemented here.'},
    'zoho': {'label': 'Zoho Mail SMTP', 'type': 'SMTP', 'host': 'smtp.zoho.in', 'port': 587, 'encryption': 'starttls', 'username_hint': 'your Zoho address',
             'help': 'Use an application-specific password. India accounts: smtp.zoho.in, global: smtp.zoho.com.'},
    'amazon_ses': {'label': 'Amazon SES (SMTP interface)', 'type': 'SMTP', 'host': 'email-smtp.ap-south-1.amazonaws.com', 'port': 587, 'encryption': 'starttls', 'username_hint': 'SES SMTP username',
                   'help': 'Use the SES SMTP credentials (not your AWS login). Change the region in the host name if needed. The sender must be verified in SES.'},
    'sendgrid': {'label': 'SendGrid (SMTP relay)', 'type': 'SMTP', 'host': 'smtp.sendgrid.net', 'port': 587, 'encryption': 'starttls', 'username_hint': 'the literal word apikey',
                 'help': 'Username is the word apikey; the password is your SendGrid API key. The Web API itself is not used.'},
    'brevo': {'label': 'Brevo (SMTP relay)', 'type': 'SMTP', 'host': 'smtp-relay.brevo.com', 'port': 587, 'encryption': 'starttls', 'username_hint': 'your Brevo login',
              'help': 'Use the SMTP key from Brevo > SMTP & API as the password.'},
    'mailgun': {'label': 'Mailgun (SMTP)', 'type': 'SMTP', 'host': 'smtp.mailgun.org', 'port': 587, 'encryption': 'starttls', 'username_hint': 'postmaster@your-domain',
                'help': 'Use the SMTP credentials of your sending domain.'},
    'custom': {'label': 'Custom SMTP', 'type': 'SMTP', 'host': '', 'port': 587, 'encryption': 'starttls', 'username_hint': 'SMTP username',
               'help': 'Any SMTP server reachable on the public internet. Private / internal addresses are refused outside the Development environment.'},
}

EMAIL_DEFAULTS = {
    'provider': 'gmail', 'host': 'smtp.gmail.com', 'port': 587, 'username': '', 'auth_method': 'login', 'encryption': 'starttls',
    'timeout': 10, 'retry_attempts': 2, 'retry_delay': 3,
    'sender_name': 'ApnaGhar', 'from_email': '', 'reply_to': '', 'support_email': '', 'no_reply_email': '',
    'company_name': 'ApnaGhar', 'website_url': '', 'logo_url': '',
    'enabled': False, 'configuration_status': 'not_configured', 'last_connection_status': '', 'last_connection_test_at': None,
    'last_successful_connection_at': None, 'last_error_code': '', 'sender_verified_at': None,
}

EMAIL_RE = re.compile(r'^[^\s@<>"]{1,64}@[A-Za-z0-9.-]{1,190}\.[A-Za-z]{2,}$')
HOST_RE = re.compile(r'^(?=.{1,253}$)([A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)*[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?$')


def valid_email(v):
    return bool(v) and len(v) <= 254 and bool(EMAIL_RE.match(v))


def mask_email(v):
    name, _, domain = str(v or '').partition('@')
    return f"{name[:1]}{'*' * max(len(name) - 1, 2)}@{domain}" if domain else ''


# --------------------------------------------------------------------------------------------------
# configuration access
# --------------------------------------------------------------------------------------------------
def _env_row(env):
    return cm._get_row(f'email:{env}')


def active_environment():
    row = cm._get_row('email:state')
    env = cm._pub(row).get('active_environment') if row else None
    return env if env in ENVIRONMENTS else 'production'


def any_admin_config():
    return ApiConfiguration.objects.filter(config_key__startswith='email:').exclude(config_key='email:state').exists()


def _bootstrap_from_env():
    host = os.environ.get('AUTH_EMAIL_HOST', '').strip()
    if not host:
        return None
    use_ssl = os.environ.get('AUTH_EMAIL_USE_SSL', 'false').lower() in ('1', 'true', 'yes')
    use_tls = os.environ.get('AUTH_EMAIL_USE_TLS', 'true').lower() in ('1', 'true', 'yes')
    frm = os.environ.get('AUTH_EMAIL_FROM') or os.environ.get('AUTH_EMAIL_USER') or ''
    m = re.match(r'^\s*(.*?)\s*<([^>]+)>\s*$', frm)
    return {**EMAIL_DEFAULTS, 'provider': 'custom', 'host': host, 'port': int(os.environ.get('AUTH_EMAIL_PORT') or 587),
            'username': os.environ.get('AUTH_EMAIL_USER', ''), 'password': os.environ.get('AUTH_EMAIL_PASSWORD', ''),
            'auth_method': 'login' if os.environ.get('AUTH_EMAIL_USER') else 'none',
            'encryption': 'ssl' if use_ssl else ('starttls' if use_tls else 'none'),
            'from_email': (m.group(2) if m else frm) or 'no-reply@apnaghar.com', 'sender_name': (m.group(1) if m and m.group(1) else 'ApnaGhar'),
            'enabled': True, 'environment': 'development' if not use_ssl and not use_tls else 'production', 'source': 'environment'}


def _load_effective():
    env = active_environment()
    row = _env_row(env)
    if row is not None:
        pub = {**EMAIL_DEFAULTS, **cm._pub(row)}
        if not pub.get('enabled') or not pub.get('from_email'):
            return None
        sec = cm.decrypt_secrets(row.secret_blob)
        return {**pub, 'password': sec.get('smtp_password', ''), 'environment': env, 'source': 'admin'}
    if any_admin_config():
        return None                     # the admin panel manages e-mail but the active environment is not set up: do not silently fall back
    return _bootstrap_from_env()


def get_email_config():
    """INTERNAL (contains the decrypted password). None = e-mail disabled / not configured."""
    return cm._cached('email_effective', _load_effective)


def email_available():
    try:
        return get_email_config() is not None
    except cm.ConfigError:
        return False


# --------------------------------------------------------------------------------------------------
# destination safety (SSRF) + connection
# --------------------------------------------------------------------------------------------------
class MailError(Exception):
    """Carries a stable code and a message that is safe to show to an administrator."""

    def __init__(self, code, message, transient=False):
        super().__init__(message)
        self.code, self.message, self.transient = code, message, transient


def check_destination(host, port, environment, encryption):
    host = str(host or '').strip().lower()
    if not HOST_RE.match(host):
        raise MailError('invalid_host', 'SMTP host name is not valid.')
    if environment != 'development':
        if encryption == 'none':
            raise MailError('insecure_transport', 'Unencrypted SMTP is only allowed in the Development environment.')
        if port not in ALLOWED_PORTS:
            raise MailError('invalid_port', f'SMTP port must be one of {", ".join(map(str, ALLOWED_PORTS))}.')
    elif not (1 <= int(port) <= 65535):
        raise MailError('invalid_port', 'SMTP port must be between 1 and 65535.')
    try:
        infos = socket.getaddrinfo(host, int(port), type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise MailError('dns_failed', 'The SMTP host name could not be resolved.')
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified:
            raise MailError('blocked_destination', 'That SMTP address is not allowed.')
        if (ip.is_private or ip.is_loopback or ip.is_reserved) and environment != 'development':
            raise MailError('blocked_destination', 'Internal / private network addresses are only allowed in the Development environment.')
    return [i[4][0] for i in infos]


def _smtp_open(cfg):
    """Opens, secures and authenticates a connection. Raises MailError only (no credential ever in the message)."""
    host, port, enc = cfg['host'], int(cfg['port']), cfg['encryption']
    check_destination(host, port, cfg.get('environment', 'production'), enc)
    timeout = max(3, min(int(cfg.get('timeout') or 10), 60))
    ctx = ssl.create_default_context()
    s = None
    try:
        s = smtplib.SMTP_SSL(host, port, timeout=timeout, context=ctx) if enc == 'ssl' else smtplib.SMTP(host, port, timeout=timeout)
        s.ehlo()
        if enc == 'starttls':
            if not s.has_extn('starttls'):
                raise MailError('tls_unsupported', 'The server does not offer STARTTLS.')
            s.starttls(context=ctx)
            s.ehlo()
        if cfg.get('auth_method') == 'login' and cfg.get('username'):
            s.login(cfg['username'], cfg.get('password', ''))
        return s
    except MailError:
        _quit(s)
        raise
    except Exception as e:     # noqa: BLE001 - mapped to a stable, sanitised code
        _quit(s)
        raise _map_error(e)


def _quit(s):
    try:
        if s:
            s.quit()
    except Exception:     # noqa: BLE001
        try:
            s.close()
        except Exception:     # noqa: BLE001
            pass


def _map_error(e):
    if isinstance(e, MailError):
        return e
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return MailError('auth_failed', 'The SMTP server rejected the username or password (or the app password / API key has expired).')
    if isinstance(e, ssl.SSLError) or isinstance(e, ssl.CertificateError):
        return MailError('tls_failed', 'A secure TLS connection could not be established.')
    if isinstance(e, (socket.timeout, TimeoutError)):
        return MailError('timeout', 'The SMTP server did not respond in time.', transient=True)
    if isinstance(e, socket.gaierror):
        return MailError('dns_failed', 'The SMTP host name could not be resolved.')
    if isinstance(e, smtplib.SMTPSenderRefused):
        return MailError('sender_not_verified', 'The provider refused the sender address. Verify it with your provider first.')
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return MailError('recipient_rejected', 'The provider rejected the recipient address.')
    if isinstance(e, smtplib.SMTPResponseException):
        c = int(getattr(e, 'smtp_code', 0) or 0)
        if c in (421, 450, 451, 452):
            return MailError('rate_limited', 'The provider is rate limiting or temporarily refusing mail.', transient=True)
        if c == 552:
            return MailError('quota_exceeded', 'The provider reports that the sending quota was exceeded.')
        return MailError('provider_rejected', f'The provider rejected the request (code {c}).')
    if isinstance(e, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, ConnectionError, OSError)):
        return MailError('connection_failed', 'Could not connect to the SMTP server.', transient=True)
    return MailError('send_failed', 'The e-mail could not be sent.')


def test_connection(cfg):
    """Connect + secure + authenticate, send nothing. -> (ok, MailError|None)."""
    s = None
    try:
        s = _smtp_open(cfg)
        return True, None
    except MailError as e:
        return False, e
    finally:
        _quit(s)


def validate_config(cfg, environment):
    """Static checks only (no network except DNS). -> list of problems safe to show."""
    p = []
    if cfg.get('provider') not in PROVIDERS:
        p.append('Select a supported e-mail provider.')
    if not valid_email(cfg.get('from_email')):
        p.append('From Email Address is required and must be a valid address.')
    for k, label in (('reply_to', 'Reply-To'), ('support_email', 'Support'), ('no_reply_email', 'No-Reply')):
        if cfg.get(k) and not valid_email(cfg[k]):
            p.append(f'{label} Email Address is not valid.')
    if cfg.get('encryption') not in ('starttls', 'ssl', 'none'):
        p.append('Encryption must be STARTTLS, SSL/TLS or None.')
    if cfg.get('auth_method') not in ('login', 'none'):
        p.append('Authentication method must be Login or None.')
    if cfg.get('auth_method') == 'login' and not cfg.get('username'):
        p.append('SMTP username is required when authentication is enabled.')
    if cfg.get('auth_method') == 'login' and not cfg.get('password'):
        p.append('SMTP password / app password is required when authentication is enabled.')
    for k in ('website_url', 'logo_url'):
        if cfg.get(k) and not re.match(r'^https?://[^\s]+$', cfg[k]):
            p.append(f'{"Website URL" if k == "website_url" else "Company Logo URL"} must start with http:// or https://')
    if environment == 'production' and cfg.get('website_url') and not cfg['website_url'].startswith('https://'):
        p.append('Website URL must use https:// in the Production environment.')
    if not p:
        try:
            check_destination(cfg.get('host'), int(cfg.get('port') or 0), environment, cfg.get('encryption'))
        except MailError as e:
            p.append(e.message)
        except (TypeError, ValueError):
            p.append('SMTP port must be a number.')
    return p


# --------------------------------------------------------------------------------------------------
# templates
# --------------------------------------------------------------------------------------------------
LANGS = ('en', 'mr', 'hi')
VARS = {
    'welcome': ['user_name', 'website_url', 'support_email', 'company_name'],
    'email_verification_otp': ['user_name', 'otp', 'expiry_minutes', 'support_email', 'company_name'],
    'forgot_password_otp': ['user_name', 'otp', 'expiry_minutes', 'support_email', 'company_name'],
    'password_changed': ['user_name', 'website_url', 'support_email', 'company_name'],
    'security_notification': ['user_name', 'website_url', 'support_email', 'company_name'],
    'broadcast_notification': ['user_name', 'title', 'message', 'action_line', 'website_url', 'support_email', 'company_name'],
    'offer_update': ['user_name', 'event_title', 'event_message', 'offer_name', 'coupon_code', 'valid_until', 'website_url', 'support_email', 'company_name'],
    'subscription_update': ['user_name', 'event_title', 'event_message', 'plan_name', 'amount', 'valid_until', 'website_url', 'support_email', 'company_name'],
    'virtual_tour_update': ['user_name', 'event_title', 'event_message', 'property_name', 'tour_date', 'tour_time', 'platform', 'join_info', 'instructions',
                            'website_url', 'support_email', 'company_name'],
}
REQUIRED_VARS = {'email_verification_otp': ['otp'], 'forgot_password_otp': ['otp']}      # security-critical: must keep the code
NAMES = {'welcome': 'Welcome Email', 'email_verification_otp': 'Email Verification OTP', 'forgot_password_otp': 'Forgot Password Email (OTP)',
         'password_changed': 'Password Changed Notification', 'security_notification': 'Account Security Notification',
         'virtual_tour_update': 'Virtual Tour Notification', 'subscription_update': 'Subscription Notification', 'offer_update': 'Offer Notification', 'broadcast_notification': 'Customer Notification'}
CATEGORY = {'welcome': 'account', 'email_verification_otp': 'verification', 'forgot_password_otp': 'recovery',
            'password_changed': 'security', 'security_notification': 'security', 'virtual_tour_update': 'virtual_tour', 'subscription_update': 'subscription', 'offer_update': 'offer', 'broadcast_notification': 'notification'}
CAN_DISABLE = {'welcome': True, 'broadcast_notification': True, 'offer_update': True, 'virtual_tour_update': True, 'subscription_update': True, 'password_changed': False, 'security_notification': False, 'email_verification_otp': False, 'forgot_password_otp': False}
DUMMY = {'user_name': 'Asha Patil', 'otp': '123456', 'expiry_minutes': '5', 'support_email': 'support@example.com',
         'website_url': 'https://www.example.com', 'company_name': 'ApnaGhar',
         'title': 'Maintenance tonight', 'message': 'The website will be briefly unavailable.', 'action_line': '',
         'offer_name': 'Festive Offer', 'coupon_code': 'APNA10',
         'plan_name': 'ApnaGhar Basic Plan', 'amount': 'INR 424.15', 'valid_until': '05 January 2026',
         'event_title': 'Virtual tour confirmed', 'event_message': 'Your virtual tour is confirmed.', 'property_name': 'Green Residency',
         'tour_date': 'Monday, 05 January 2026', 'tour_time': '11:00 AM IST', 'platform': 'Google Meet', 'join_info': 'https://meet.google.com/abc-defg-hij',
         'instructions': 'Please open the meeting link a few minutes early.'}

# (subject, heading, intro, footer)  per key per language
_T = {
    'welcome': {
        'en': ('Welcome to {{company_name}}', 'Welcome, {{user_name}}!', 'Your {{company_name}} account is ready. Find, buy, rent and manage properties with confidence.', 'Need help? Write to {{support_email}}.'),
        'mr': ('{{company_name}} मध्ये आपले स्वागत आहे', 'स्वागत आहे, {{user_name}}!', 'तुमचे {{company_name}} खाते तयार आहे. मालमत्ता शोधा, खरेदी करा, भाड्याने घ्या आणि व्यवस्थापित करा.', 'मदत हवी आहे? {{support_email}} वर लिहा.'),
        'hi': ('{{company_name}} में आपका स्वागत है', 'स्वागत है, {{user_name}}!', 'आपका {{company_name}} खाता तैयार है। प्रॉपर्टी खोजें, खरीदें, किराए पर लें और प्रबंधित करें।', 'मदद चाहिए? {{support_email}} पर लिखें।'),
    },
    'email_verification_otp': {
        'en': ('{{company_name}} — Verify Your Email Address', 'Verify your email address', 'Hello, thank you for registering with {{company_name}}. Your email verification code is below. Please do not share this code with anyone.', "If you did not request this verification, please ignore this email. Thank you, {{company_name}} Team"),
        'mr': ('{{company_name}} साठी तुमचा ईमेल सत्यापित करा', 'तुमचा ईमेल पत्ता सत्यापित करा', 'नमस्कार {{user_name}}, हा ईमेल तुमचा असल्याची खात्री करण्यासाठी आणि साइन इन पूर्ण करण्यासाठी हा कोड वापरा.', 'तुम्ही साइन इन करण्याचा प्रयत्न केला नसल्यास हा ईमेल दुर्लक्षित करा.'),
        'hi': ('{{company_name}} के लिए अपना ईमेल सत्यापित करें', 'अपना ईमेल पता सत्यापित करें', 'नमस्ते {{user_name}}, यह ईमेल आपका है इसकी पुष्टि करने और साइन इन पूरा करने के लिए इस कोड का उपयोग करें।', 'यदि आपने साइन इन का प्रयास नहीं किया, तो इस ईमेल को अनदेखा करें।'),
    },
    'forgot_password_otp': {
        'en': ('Your {{company_name}} password reset code', 'Reset your password', 'Hi {{user_name}}, use this code to reset the password of your {{company_name}} account.', "If you didn't request this, ignore this email - your password will not change. We will never ask for your password."),
        'mr': ('तुमचा {{company_name}} पासवर्ड रीसेट कोड', 'तुमचा पासवर्ड रीसेट करा', 'नमस्कार {{user_name}}, तुमच्या {{company_name}} खात्याचा पासवर्ड रीसेट करण्यासाठी हा कोड वापरा.', 'तुम्ही हे मागितले नसल्यास हा ईमेल दुर्लक्षित करा - तुमचा पासवर्ड बदलणार नाही. आम्ही तुमचा पासवर्ड कधीही विचारणार नाही.'),
        'hi': ('आपका {{company_name}} पासवर्ड रीसेट कोड', 'अपना पासवर्ड रीसेट करें', 'नमस्ते {{user_name}}, अपने {{company_name}} खाते का पासवर्ड रीसेट करने के लिए इस कोड का उपयोग करें।', 'यदि आपने यह नहीं मांगा तो इस ईमेल को अनदेखा करें - आपका पासवर्ड नहीं बदलेगा। हम कभी आपका पासवर्ड नहीं पूछेंगे।'),
    },
    'password_changed': {
        'en': ('Your {{company_name}} password was changed', 'Your password was changed', "Hi {{user_name}}, the password of your {{company_name}} account was just changed. If this was you, no action is needed.", "If you didn't do this, reset your password immediately and contact {{support_email}}."),
        'mr': ('तुमचा {{company_name}} पासवर्ड बदलला गेला', 'तुमचा पासवर्ड बदलला गेला', 'नमस्कार {{user_name}}, तुमच्या {{company_name}} खात्याचा पासवर्ड नुकताच बदलला गेला. हे तुम्हीच केले असल्यास काही करण्याची गरज नाही.', 'हे तुम्ही केले नसल्यास लगेच पासवर्ड रीसेट करा आणि {{support_email}} शी संपर्क साधा.'),
        'hi': ('आपका {{company_name}} पासवर्ड बदल दिया गया', 'आपका पासवर्ड बदल दिया गया', 'नमस्ते {{user_name}}, आपके {{company_name}} खाते का पासवर्ड अभी बदला गया है। यदि यह आपने किया है तो कुछ करने की आवश्यकता नहीं है।', 'यदि यह आपने नहीं किया, तो तुरंत पासवर्ड रीसेट करें और {{support_email}} से संपर्क करें।'),
    },
    'security_notification': {
        'en': ('Security alert for your {{company_name}} account', 'Security alert', 'Hi {{user_name}}, we blocked several unsuccessful sign-in attempts on your {{company_name}} account. Sign-in is paused for a short while.', "If this wasn't you, we recommend resetting your password. Questions? {{support_email}}."),
        'mr': ('तुमच्या {{company_name}} खात्यासाठी सुरक्षा सूचना', 'सुरक्षा सूचना', 'नमस्कार {{user_name}}, तुमच्या {{company_name}} खात्यावरील अनेक अयशस्वी साइन-इन प्रयत्न आम्ही रोखले. साइन-इन थोड्या वेळासाठी थांबवले आहे.', 'हे तुम्ही नसल्यास पासवर्ड रीसेट करण्याची शिफारस करतो. प्रश्न? {{support_email}}.'),
        'hi': ('आपके {{company_name}} खाते के लिए सुरक्षा अलर्ट', 'सुरक्षा अलर्ट', 'नमस्ते {{user_name}}, हमने आपके {{company_name}} खाते पर कई असफल साइन-इन प्रयासों को रोका है। साइन-इन कुछ समय के लिए रोका गया है।', 'यदि यह आप नहीं थे, तो हम पासवर्ड रीसेट करने की सलाह देते हैं। प्रश्न? {{support_email}}।'),
    },
    'broadcast_notification': {
        'en': ('{{company_name}} — {{title}}', '{{title}}', 'Hello {{user_name}}, {{message}}', 'Questions? Write to {{support_email}}.'),
        'mr': ('{{company_name}} — {{title}}', '{{title}}', 'नमस्कार {{user_name}}, {{message}}', 'प्रश्न? {{support_email}} वर लिहा.'),
        'hi': ('{{company_name}} — {{title}}', '{{title}}', 'नमस्ते {{user_name}}, {{message}}', 'प्रश्न? {{support_email}} पर लिखें।'),
    },
    'offer_update': {
        'en': ('{{company_name}} — {{event_title}}', '{{event_title}}', 'Hello {{user_name}}, {{event_message}}', 'Questions? Write to {{support_email}}.'),
        'mr': ('{{company_name}} — {{event_title}}', '{{event_title}}', 'नमस्कार {{user_name}}, {{event_message}}', 'प्रश्न? {{support_email}} वर लिहा.'),
        'hi': ('{{company_name}} — {{event_title}}', '{{event_title}}', 'नमस्ते {{user_name}}, {{event_message}}', 'प्रश्न? {{support_email}} पर लिखें।'),
    },
    'subscription_update': {
        'en': ('{{company_name}} — {{event_title}}', '{{event_title}}', 'Hello {{user_name}}, {{event_message}}', 'Questions? Write to {{support_email}}.'),
        'mr': ('{{company_name}} — {{event_title}}', '{{event_title}}', 'नमस्कार {{user_name}}, {{event_message}}', 'प्रश्न? {{support_email}} वर लिहा.'),
        'hi': ('{{company_name}} — {{event_title}}', '{{event_title}}', 'नमस्ते {{user_name}}, {{event_message}}', 'प्रश्न? {{support_email}} पर लिखें।'),
    },
    'virtual_tour_update': {
        'en': ('{{company_name}} — {{event_title}}: {{property_name}}', '{{event_title}}', 'Hello {{user_name}}, {{event_message}}', 'Questions? Write to {{support_email}}.'),
        'mr': ('{{company_name}} — {{event_title}}: {{property_name}}', '{{event_title}}', 'नमस्कार {{user_name}}, {{event_message}}', 'प्रश्न? {{support_email}} वर लिहा.'),
        'hi': ('{{company_name}} — {{event_title}}: {{property_name}}', '{{event_title}}', 'नमस्ते {{user_name}}, {{event_message}}', 'प्रश्न? {{support_email}} पर लिखें।'),
    },
}
_TOUR_FIELDS = {'en': ('Property', 'Date', 'Time', 'Platform', 'Join'), 'mr': ('मालमत्ता', 'तारीख', 'वेळ', 'माध्यम', 'सहभागी व्हा'),
                'hi': ('प्रॉपर्टी', 'तारीख', 'समय', 'माध्यम', 'जुड़ें')}
_TOUR_VARS = ('property_name', 'tour_date', 'tour_time', 'platform', 'join_info')
_OFFER_FIELDS = {'en': ('Offer', 'Code', 'Valid until'), 'mr': ('ऑफर', 'कोड', 'वैधता'), 'hi': ('ऑफर', 'कोड', 'वैधता')}
_PLAN_FIELDS = {'en': ('Plan', 'Amount', 'Valid until'), 'mr': ('प्लॅन', 'रक्कम', 'वैधता'), 'hi': ('प्लान', 'राशि', 'वैधता')}
_CODE_LABEL = {'en': 'This code expires in {{expiry_minutes}} minutes and can be used only once.', 'mr': 'हा कोड {{expiry_minutes}} मिनिटांत कालबाह्य होतो आणि फक्त एकदाच वापरता येतो.',
               'hi': 'यह कोड {{expiry_minutes}} मिनट में समाप्त हो जाता है और केवल एक बार उपयोग हो सकता है।'}


def _html(heading, intro, code, footer, extra=''):
    box = ('<div style="text-align:center;margin:0 0 20px"><span style="display:inline-block;padding:14px 26px;border-radius:12px;background:#fce7ec;'
           'color:#d71946;font-size:30px;font-weight:700;letter-spacing:8px">{{otp}}</span></div>') if code else ''
    return ('<!doctype html><html><body style="margin:0;background:#fff5f7;font-family:Segoe UI,Arial,sans-serif;color:#0f172a">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:28px 12px">'
            '<table role="presentation" width="480" cellpadding="0" cellspacing="0" style="max-width:480px;background:#fff;border-radius:18px;overflow:hidden">'
            '<tr><td style="background:linear-gradient(90deg,#e51b48,#be123c);background-color:#d71946;padding:22px 28px;color:#fff;font-size:22px;font-weight:700">{{company_name}}</td></tr>'
            f'<tr><td style="padding:28px"><h1 style="margin:0 0 10px;font-size:20px">{heading}</h1>'
            f'<p style="margin:0 0 20px;font-size:14.5px;line-height:1.55;color:#475569">{intro}</p>{box}'
            f'{extra}<p style="margin:0;font-size:13px;color:#64748b">{footer}</p></td></tr></table>'
            '<p style="margin:14px 0 0;font-size:12px;color:#94a3b8">{{company_name}} - automated message, please do not reply.</p>'
            '</td></tr></table></body></html>')


def default_template(key, lang):
    subject, heading, intro, footer = _T[key][lang]
    has_code = key in REQUIRED_VARS
    extra = f'<p style="margin:0 0 12px;font-size:13px;color:#64748b">{_CODE_LABEL[lang]}</p>' if has_code else ''
    text = f'{heading}\n\n{intro}\n\n' + ('{{otp}}\n' + _CODE_LABEL[lang] + '\n\n' if has_code else '') + footer + '\n\n- {{company_name}}'
    if key == 'virtual_tour_update':
        rows = ''.join(f'<tr><td style="padding:6px 14px 6px 0;color:#64748b">{label}</td><td style="padding:6px 0;font-weight:600;word-break:break-all">{{{{{var}}}}}</td></tr>'
                       for label, var in zip(_TOUR_FIELDS[lang], _TOUR_VARS))
        extra = f'<table role="presentation" style="font-size:14px;margin:0 0 18px">{rows}</table><p style="margin:0 0 16px;font-size:13.5px;color:#475569">{{{{instructions}}}}</p>'
        text = f'{heading}\n\n{intro}\n\n' + '\n'.join(f'{label}: {{{{{var}}}}}' for label, var in zip(_TOUR_FIELDS[lang], _TOUR_VARS)) + f'\n\n{{{{instructions}}}}\n\n{footer}\n\n- {{{{company_name}}}}'
    if key == 'broadcast_notification':
        extra = '<p style="margin:0 0 16px;font-size:13.5px;color:#475569;word-break:break-all">{{action_line}}</p>'
        text = f'{heading}\n\n{intro}\n\n{{{{action_line}}}}\n\n{footer}\n\n- {{{{company_name}}}}'
    if key in ('subscription_update', 'offer_update'):
        pairs = list(zip(_PLAN_FIELDS[lang], ('plan_name', 'amount', 'valid_until'))) if key == 'subscription_update' else list(zip(_OFFER_FIELDS[lang], ('offer_name', 'coupon_code', 'valid_until')))
        extra = '<table role="presentation" style="font-size:14px;margin:0 0 18px">' + ''.join(
            f'<tr><td style="padding:6px 14px 6px 0;color:#64748b">{label}</td><td style="padding:6px 0;font-weight:600">{{{{{var}}}}}</td></tr>' for label, var in pairs) + '</table>'
        text = f'{heading}\n\n{intro}\n\n' + '\n'.join(f'{label}: {{{{{var}}}}}' for label, var in pairs) + f'\n\n{footer}\n\n- {{{{company_name}}}}'
    return {'template_key': key, 'language': lang, 'template_name': NAMES[key], 'category': CATEGORY[key], 'subject': subject,
            'html_body': _html(heading, intro, has_code, footer, extra), 'text_body': text, 'allowed_variables': VARS[key],
            'is_enabled': True, 'is_customized': False, 'can_disable': CAN_DISABLE[key], 'version': 0}


_BAD_HTML = re.compile(r'<\s*(script|iframe|object|embed|form|link|meta|base|style\b[^>]*@import)|\son\w+\s*=|javascript\s*:|data\s*:\s*text/html|<!\[CDATA|\{%|<%', re.I)
_VAR_RE = re.compile(r'\{\{\s*([a-z_]+)\s*\}\}')


def validate_template(key, subject, html_body, text_body):
    p = []
    if not subject.strip() or len(subject) > 300 or re.search(r'[\r\n]', subject):
        p.append('Subject is required (single line, up to 300 characters).')
    if not html_body.strip() or len(html_body) > 60000:
        p.append('HTML content is required (up to 60,000 characters).')
    if not text_body.strip() or len(text_body) > 20000:
        p.append('Plain text content is required.')
    if _BAD_HTML.search(html_body):
        p.append('HTML contains something that is not allowed (scripts, forms, iframes, event handlers or javascript: links).')
    allowed = set(VARS[key])
    for where, body in (('subject', subject), ('HTML', html_body), ('text', text_body)):
        bad = sorted(set(_VAR_RE.findall(body)) - allowed)
        if bad:
            p.append(f'Unknown variable(s) in {where}: {", ".join(bad)}. Allowed: {", ".join(sorted(allowed))}.')
    for var in REQUIRED_VARS.get(key, []):
        for where, body in (('HTML', html_body), ('text', text_body)):
            if not re.search(r'\{\{\s*' + var + r'\s*\}\}', body):
                p.append(f'The {where} content must contain {{{{{var}}}}} - without it the e-mail would be useless and unsafe.')
    return p


def get_template(key, lang):
    lang = lang if lang in LANGS else 'en'
    row = EmailTemplate.objects.filter(template_key=key, language=lang).first()
    if row:
        d = default_template(key, lang)
        d.update(subject=row.subject, html_body=row.html_body, text_body=row.text_body, template_name=row.template_name or d['template_name'],
                 is_enabled=bool(row.is_enabled), is_customized=True, version=row.version, updated_by=row.updated_by, updated_at=row.updated_at)
        return d
    return default_template(key, lang)


def render(tpl, values):
    """Plain substitution of {{allowed_variable}} only: no expressions, no code. Values are HTML-escaped in the HTML body."""
    vals = {k: str(values.get(k, '') or '') for k in VARS[tpl['template_key']]}

    def sub(text, esc):
        return _VAR_RE.sub(lambda m: (html.escape(vals.get(m.group(1), '')) if esc else vals.get(m.group(1), '')), text)
    subject = re.sub(r'[\r\n]+', ' ', sub(tpl['subject'], False))[:300]
    return subject, sub(tpl['html_body'], True), sub(tpl['text_body'], False)


# --------------------------------------------------------------------------------------------------
# sending + delivery log
# --------------------------------------------------------------------------------------------------
_last_cleanup = {'t': 0}
LOG_RETENTION_DAYS = 90


def _cleanup_logs():
    if time.time() - _last_cleanup['t'] < 3600:
        return
    _last_cleanup['t'] = time.time()
    try:
        EmailDeliveryLog.objects.filter(created_at__lt=timezone.now() - timedelta(days=LOG_RETENTION_DAYS)).delete()
    except Exception as e:     # noqa: BLE001
        log.warning('log cleanup failed: %s', type(e).__name__)


def _log(**kw):
    try:
        _cleanup_logs()
        return EmailDeliveryLog.objects.create(**kw)
    except Exception as e:     # noqa: BLE001 - logging must never break sending
        log.error('delivery log write failed: %s', type(e).__name__)
        return None


def _build(cfg, to, subject, html_body, text_body):
    msg = EmailMessage()
    msg['Subject'] = subject
    msg['From'] = formataddr((cfg.get('sender_name') or 'ApnaGhar', cfg['from_email']))
    msg['To'] = to
    if cfg.get('reply_to'):
        msg['Reply-To'] = cfg['reply_to']
    domain = cfg['from_email'].split('@')[-1]
    msg['Message-ID'] = make_msgid(domain=domain)
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype='html')
    return msg


def send_prepared(cfg, to, subject, html_body, text_body, attachments=(), email_type='message', user_id=''):
    """One attempt at an already rendered message with attachments [(filename, bytes, maintype, subtype)] -> (ok, error_code).
    "ok" means the mail server accepted it. Retrying is the caller's job (see receipts.run_outbox). Always writes a delivery-log row."""
    base = dict(user_id=str(user_id or ''), recipient_masked=mask_email(to), template_key=email_type, email_type=email_type, requested_at=timezone.now(),
                provider_name=cfg.get('provider', ''), environment=cfg.get('environment', ''))
    s = None
    try:
        msg = _build(cfg, to, subject, html_body, text_body)
        for filename, content, maintype, subtype in attachments:
            msg.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)
        s = _smtp_open(cfg)
        s.send_message(msg)
        _log(delivery_status='accepted', message_id=str(msg['Message-ID'])[:200], sent_at=timezone.now(), **base)
        return True, ''
    except Exception as e:     # noqa: BLE001
        err = _map_error(e)
        log.warning('e-mail send failed: %s', err.code)
        _log(delivery_status='failed', error_code=err.code, error_message=err.message[:300], failed_at=timezone.now(), **base)
        return False, err.code
    finally:
        _quit(s)


def template_values(cfg, extra):
    v = {'company_name': cfg.get('company_name') or 'ApnaGhar', 'website_url': cfg.get('website_url') or '',
         'support_email': cfg.get('support_email') or cfg.get('reply_to') or cfg.get('from_email') or ''}
    v.update({k: x for k, x in extra.items() if x is not None})
    return v


def send_template(to, template_key, extra_vars, lang='en', email_type=None, user_id='', cfg=None, subject_prefix=''):
    """Render + send one template. Returns (ok, error_code). Always writes a sanitised delivery-log row."""
    requested = timezone.now()
    email_type = email_type or template_key
    base = dict(user_id=str(user_id or ''), recipient_masked=mask_email(to), template_key=template_key, email_type=email_type, requested_at=requested)
    try:
        cfg = cfg or get_email_config()
    except cm.ConfigError:
        cfg = None
    if cfg is None:
        _log(provider_name='', delivery_status='failed', error_code='service_disabled', error_message='E-mail service is disabled or not configured.', failed_at=requested, **base)
        return False, 'service_disabled'
    base.update(provider_name=cfg.get('provider', ''), environment=cfg.get('environment', ''))
    tpl = get_template(template_key, lang)
    if not tpl['is_enabled']:
        _log(delivery_status='failed', error_code='template_disabled', error_message='Template is disabled.', failed_at=requested, **base)
        return False, 'template_disabled'
    subject, html_body, text_body = render(tpl, template_values(cfg, extra_vars))
    msg = _build(cfg, to, subject_prefix + subject, html_body, text_body)
    attempts = 1 + max(0, min(int(cfg.get('retry_attempts') or 0), 5))
    delay = max(0, min(int(cfg.get('retry_delay') or 0), 60))
    last = None
    for n in range(attempts):
        s = None
        try:
            s = _smtp_open(cfg)
            s.send_message(msg)
            _log(delivery_status='accepted', message_id=str(msg['Message-ID'])[:200], retry_count=n, sent_at=timezone.now(), **base)
            return True, ''
        except Exception as e:     # noqa: BLE001
            last = _map_error(e)
            if not last.transient or n == attempts - 1:
                break
            time.sleep(delay)
        finally:
            _quit(s)
    log.warning('e-mail send failed: %s', last.code)
    _log(delivery_status='failed', retry_count=min(attempts - 1, n), error_code=last.code, error_message=last.message[:300], failed_at=timezone.now(), **base)
    return False, last.code


def send_template_async(*a, **kw):
    """Fire-and-forget (keeps the HTTP answer's timing identical for known and unknown accounts)."""
    threading.Thread(target=send_template, args=a, kwargs=kw, daemon=True).start()


# --------------------------------------------------------------------------------------------------
# indexes (idempotent; created lazily once per process)
# --------------------------------------------------------------------------------------------------
_idx = {'done': False}


def ensure_indexes():
    if _idx['done']:
        return
    _idx['done'] = True
    try:
        from django.db import connection
        connection.ensure_connection()
        db = connection.connection
        db['user_credentials'].create_index('user_id', unique=True, name='uq_user_credentials_user')
        db['auth_challenges'].create_index([('email', 1), ('purpose', 1), ('created_at', -1)], name='ix_challenge_email_purpose')
        db['auth_challenges'].create_index('expires_at', expireAfterSeconds=86400, name='ttl_challenge_expiry')
        db['auth_throttle'].create_index('key', unique=True, name='uq_throttle_key')
        db['email_templates'].create_index([('template_key', 1), ('language', 1)], unique=True, name='uq_template_key_lang')
        db['email_delivery_logs'].create_index([('created_at', -1)], name='ix_maillog_created')
        db['email_delivery_logs'].create_index([('delivery_status', 1), ('created_at', -1)], name='ix_maillog_status')
        db['authentication_audit_logs'].create_index([('created_at', -1)], name='ix_authaudit_created')
        db['configuration_audit_log'].create_index([('created_at', -1)], name='ix_cfgaudit_created')
        db['api_configurations'].create_index('config_key', unique=True, name='uq_apiconfig_key') if 'api_configurations' in db.list_collection_names() else None
    except Exception as e:     # noqa: BLE001
        _idx['done'] = False
        log.warning('index creation skipped: %s', type(e).__name__)
