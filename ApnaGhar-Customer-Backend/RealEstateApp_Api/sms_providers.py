"""
SMS OTP provider adapters. Provider-specific request formats and authentication live ONLY here.

Two kinds of provider:
* ApnaGhar generates the code and the provider only delivers it (MSG91, Local Mock).
* The provider generates AND checks the code (Twilio Verify): `generates_code = True`, so ApnaGhar never knows the code.

Nothing here logs or returns a credential, and nothing upgrades an account, buys credit or falls back to another provider.
"""
import logging
import os
import re

import requests

log = logging.getLogger('apiconfig')
TIMEOUT = (3, 10)


def is_development():
    """Fails closed: anything that is not explicitly a development environment is treated as production."""
    return os.environ.get('APP_ENV', '').strip().lower() in ('development', 'dev', 'local', 'test')


class _HideProviderUrls(logging.Filter):
    """2Factor puts the API key and the typed code in the URL path; HTTP library debug logs must not print them."""

    def filter(self, record):
        message = record.getMessage()
        if '/API/V1/' in message:
            record.msg, record.args = re.sub(r'(/API/V1/)[^ "]+', r'\1[redacted]', message), ()
        return True


logging.getLogger('urllib3.connectionpool').addFilter(_HideProviderUrls())


def _base(env_name, default):
    """Test hook: a mock server may replace the provider URL, in a development environment only."""
    override = (os.environ.get(env_name) or '').strip().rstrip('/')
    return override if override and is_development() else default


class SendResult:
    """`message` is safe for customers; `detail` is the explanation for the administrator. Neither contains a secret."""

    def __init__(self, ok, message='', detail='', error='', reference=''):
        self.ok, self.message, self.detail, self.error, self.reference = ok, message, detail or message, error, reference


class CheckResult:
    """outcome: approved | wrong | gone (expired / already used) | locked | error (could not ask the provider)."""

    def __init__(self, outcome, error='', reference=''):
        self.outcome, self.error, self.reference = outcome, error, reference


class OtpProviderAdapter:
    name, label, generates_code = '', '', False

    def available(self):                # may this provider be used in this environment?
        return True

    def validate(self, cfg):            # -> list of problems (strings)
        raise NotImplementedError

    def test_connection(self, cfg):     # -> (ok, message, info); must not send an SMS
        raise NotImplementedError

    def send_otp(self, cfg, country_code, mobile, otp):   # -> SendResult
        raise NotImplementedError

    def check_otp(self, cfg, country_code, mobile, otp, reference):  # -> CheckResult (only when generates_code)
        raise NotImplementedError


class Msg91FlowAdapter(OtpProviderAdapter):
    """The provider ApnaGhar already used: MSG91 Flow API v5 (same URL, auth header and payload shape as before)."""
    name, label = 'msg91', 'MSG91 (Flow API v5)'
    DEFAULT_URL = 'https://control.msg91.com/api/v5/flow/'

    def validate(self, cfg):
        problems = []
        if not cfg.get('api_key'):
            problems.append('API key (MSG91 authkey) is required.')
        if not cfg.get('template_id'):
            problems.append('Template ID (the MSG91 flow template) is required.')
        if not str(cfg.get('base_url') or self.DEFAULT_URL).startswith('https://'):
            problems.append('API base URL must start with https://')
        return problems

    def test_connection(self, cfg):
        problems = self.validate(cfg)
        if problems:
            return False, ' '.join(problems), {}
        # MSG91 documents no sending-free credential check, so an SMS-less "ping" would mean inventing an endpoint.
        return True, ('Configuration is complete and well-formed. MSG91 has no non-sending credential check, so use '
                      '"Send Test OTP" to prove the key and template end to end.'), {'live_check': False}

    def send_otp(self, cfg, country_code, mobile, otp):
        url = cfg.get('base_url') or self.DEFAULT_URL
        payload = {'template_id': cfg['template_id'],
                   'recipients': [{'mobiles': f"{str(country_code).replace('+', '')}{mobile}", cfg.get('template_variable') or 'var': otp}]}
        headers = {'authkey': cfg.get('api_key', ''), 'Content-Type': 'application/json'}
        failed = 'Failed to send OTP via MSG91'
        try:
            r = requests.post(url, json=payload, headers=headers, timeout=TIMEOUT)
        except requests.RequestException as e:
            log.warning('otp send failed: %s', type(e).__name__)
            return SendResult(False, 'The SMS provider could not be reached.', error=type(e).__name__)
        try:
            result = r.json()
        except ValueError:
            result = {}
        if not (r.status_code == 200 and (result.get('type') == 'success' or 'success' in str(result).lower())):
            log.warning('otp send rejected by provider: HTTP %s', r.status_code)
            return SendResult(False, failed, f'{failed} (HTTP {r.status_code}). Check the authkey and template.', error=f'http_{r.status_code}')
        return SendResult(True, 'OTP sent', reference=str(result.get('request_id') or result.get('message') or '')[:60])


# Twilio error code -> (message for the customer, explanation for the administrator)
_NOT_VERIFIED = ('This mobile number is not authorised to receive SMS from the test account.',
                 'Twilio trial accounts can send only to Verified Caller IDs. Verify this number in the Twilio Console '
                 '(Phone Numbers > Manage > Verified Caller IDs).')
_GEO = ('SMS cannot be sent to this country.',
        'Twilio blocked the destination country. Enable India in the Twilio Console geo permissions for Verify / Messaging.')
_LIMIT = ('The SMS limit of the test account has been reached. Please try again later or use e-mail login.',
          'The Twilio trial limit or balance is used up. ApnaGhar does not upgrade the account or buy credit.')
TWILIO_ERRORS = {
    20003: ('The SMS service is not available right now.', 'Twilio rejected the Account SID / Auth Token.'),
    20404: ('The SMS service is not available right now.', 'The Verify Service SID was not found in this Twilio account.'),
    20429: ('Too many requests. Please wait a minute.', 'Twilio is rate limiting this account.'),
    21408: _GEO, 60605: _GEO,
    21608: _NOT_VERIFIED,
    21610: ('This number has opted out of SMS.', 'The recipient replied STOP to this Twilio sender.'),
    20005: _LIMIT, 63038: _LIMIT,
    60200: ('Enter a valid mobile number.', 'Twilio rejected the phone number or request parameters.'),
    60203: ('Too many OTP requests for this number. Please wait 10 minutes.', 'Twilio: maximum send attempts reached (5 per 10 minutes).'),
    60410: ('SMS to this number is temporarily blocked.', 'Twilio Fraud Guard blocked this destination.'),
}


class TwilioVerifyAdapter(OtpProviderAdapter):
    name, label, generates_code = 'twilio', 'Twilio Verify', True

    @staticmethod
    def _verify_url(cfg, tail=''):
        return f"{_base('TWILIO_VERIFY_API_BASE', 'https://verify.twilio.com/v2')}/Services/{cfg['verify_service_sid']}{tail}"

    @staticmethod
    def _auth(cfg):
        return cfg.get('account_sid', ''), cfg.get('auth_token', '')

    @staticmethod
    def _json(r):
        try:
            body = r.json()
            return body if isinstance(body, dict) else {}
        except ValueError:
            return {}

    def _error(self, r):
        """-> (customer message, administrator message, error code). Reads only Twilio's numeric code."""
        try:
            code = int(self._json(r).get('code') or 0)
        except (TypeError, ValueError):
            code = 0
        if not code and r.status_code == 401:
            code = 20003
        log.warning('twilio verify error: http=%s code=%s', r.status_code, code or '-')
        generic = ('We could not send the SMS. Please try again.', f'Twilio refused the request (HTTP {r.status_code}, error {code or "unknown"}).')
        customer, admin = TWILIO_ERRORS.get(code, generic)
        return customer, f'{admin} [Twilio {code}]' if code else admin, str(code or f'http_{r.status_code}')

    def validate(self, cfg):
        problems = []
        if not re.fullmatch(r'AC[0-9a-fA-F]{32}', cfg.get('account_sid') or ''):
            problems.append('Account SID is required (starts with "AC", 34 characters).')
        if len(cfg.get('auth_token') or '') < 16:
            problems.append('Auth Token is required.')
        if not re.fullmatch(r'VA[0-9a-fA-F]{32}', cfg.get('verify_service_sid') or ''):
            problems.append('Verify Service SID is required (starts with "VA", 34 characters).')
        return problems

    def test_connection(self, cfg):
        """Reads the Verify service and the account type. Sends nothing and costs nothing."""
        problems = self.validate(cfg)
        if problems:
            return False, ' '.join(problems), {}
        try:
            r = requests.get(self._verify_url(cfg), auth=self._auth(cfg), timeout=TIMEOUT)
            if r.status_code != 200:
                return False, self._error(r)[1], {}
            service = self._json(r)
            account_type = ''
            a = requests.get(f"{_base('TWILIO_API_BASE', 'https://api.twilio.com/2010-04-01')}/Accounts/{cfg['account_sid']}.json",
                             auth=self._auth(cfg), timeout=TIMEOUT)
            if a.status_code == 200:
                account_type = str(self._json(a).get('type') or '')
        except requests.RequestException as e:
            return False, f'Could not reach Twilio ({type(e).__name__}).', {}
        info = {'live_check': True, 'service_name': str(service.get('friendly_name') or '')[:80],
                'code_length': int(service.get('code_length') or 6), 'account_type': account_type}
        kind = f'{account_type} account' if account_type else 'account'
        return True, f"Twilio accepted the credentials: {kind}, Verify service \"{info['service_name']}\", {info['code_length']}-digit codes.", info

    def send_otp(self, cfg, country_code, mobile, otp):
        try:
            r = requests.post(self._verify_url(cfg, '/Verifications'), data={'To': f'{country_code}{mobile}', 'Channel': 'sms'},
                              auth=self._auth(cfg), timeout=TIMEOUT)
        except requests.RequestException as e:
            log.warning('otp send failed: %s', type(e).__name__)
            return SendResult(False, 'The SMS provider could not be reached.', error=type(e).__name__)
        if r.status_code not in (200, 201):
            customer, admin, code = self._error(r)
            return SendResult(False, customer, admin, error=code)
        return SendResult(True, 'OTP sent', reference=str(self._json(r).get('sid') or ''))

    def check_otp(self, cfg, country_code, mobile, otp, reference):
        try:
            r = requests.post(self._verify_url(cfg, '/VerificationCheck'), data={'To': f'{country_code}{mobile}', 'Code': otp},
                              auth=self._auth(cfg), timeout=TIMEOUT)
        except requests.RequestException as e:
            return CheckResult('error', type(e).__name__)
        body = self._json(r)
        if r.status_code == 200:
            return CheckResult('approved' if body.get('status') == 'approved' else 'wrong', reference=str(body.get('sid') or ''))
        if r.status_code == 404:            # Twilio deletes a verification once it is approved, expired or exhausted
            return CheckResult('gone', '20404')
        code = self._error(r)[2]
        return CheckResult('locked' if code == '60202' else 'error', code)


class TwoFactorAdapter(OtpProviderAdapter):
    """2Factor.in SMS OTP, LOCAL TESTING ONLY (real SMS to authorised numbers). Endpoints as published in 2Factor's API collection:
    send   GET /API/V1/{key}/SMS/{phone}/AUTOGEN/{template}   (6 digits; AUTOGEN3 = 4 digits) -> Details = session id
    verify GET /API/V1/{key}/SMS/VERIFY/{session id}/{otp}    -> "OTP Matched" | "OTP Mismatch" | "OTP Expired"
    The balance read is not part of that collection, so it is treated as optional. AUTOGEN2 (returns the code) is never used."""
    name, label, generates_code = '2factor', '2Factor SMS OTP', True
    BASE_URL = 'https://2factor.in/API/V1'
    OFF = '2Factor is for local testing only and is not enabled here (needs APP_ENV=local and ENABLE_2FACTOR_TEST_SMS=true).'

    def available(self):
        return is_development() and os.environ.get('ENABLE_2FACTOR_TEST_SMS', '').strip().lower() == 'true'

    def _get(self, cfg, tail):
        """-> (status, details, http status). Redirects are refused so the key never leaves the official host."""
        url = f"{_base('TWOFACTOR_API_BASE', self.BASE_URL)}/{cfg['twofactor_api_key']}/{tail}"
        r = requests.get(url, timeout=TIMEOUT, allow_redirects=False)
        try:
            body = r.json()
            return str(body.get('Status') or ''), str(body.get('Details') or ''), r.status_code
        except (ValueError, AttributeError):
            return '', '', r.status_code

    @staticmethod
    def _explain(details, http_status):
        """-> (customer message, administrator message, short error code)."""
        low = details.lower()
        unavailable = 'The SMS service is not available right now.'
        if 'api key' in low or 'apikey' in low or http_status == 401:
            return unavailable, '2Factor rejected the API key.', 'invalid_api_key'
        if 'balance' in low or 'credit' in low:
            return 'The SMS test balance is used up. Please use e-mail login.', '2Factor reports no SMS balance. ApnaGhar does not buy credits.', 'no_balance'
        if 'template' in low or 'sender' in low:
            return unavailable, '2Factor rejected the template / sender. Check the template name in your 2Factor account.', 'invalid_template'
        if 'phone' in low or 'mobile' in low:
            return 'Enter a valid mobile number.', '2Factor rejected the phone number.', 'invalid_number'
        safe = re.sub(r'[^A-Za-z0-9 .,:()/_-]', '', details)[:80]
        return 'We could not send the SMS. Please try again.', f'2Factor refused the request (HTTP {http_status}{": " + safe if safe else ""}).', f'http_{http_status}'

    def validate(self, cfg):
        if not self.available():
            return [self.OFF]
        problems = []
        if not re.fullmatch(r'[A-Za-z0-9-]{16,64}', cfg.get('twofactor_api_key') or ''):
            problems.append('A 2Factor API key is required (letters, digits and dashes).')
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,60}', cfg.get('template_name') or ''):
            problems.append('Template name is required (the approved 2Factor OTP template).')
        if not re.fullmatch(r'[A-Za-z]{6}', cfg.get('sender_id') or ''):
            problems.append('Sender ID must be the approved 6-letter header.')
        return problems

    def balance(self, cfg):
        """-> (outcome, value) with outcome ok | invalid_key | unreachable | unsupported. Sends nothing."""
        try:
            state, details, http_status = self._get(cfg, 'BAL/SMS')
        except requests.RequestException as e:
            return 'unreachable', type(e).__name__
        if state == 'Success':
            return 'ok', re.sub(r'[^0-9.]', '', details)[:12]
        if self._explain(details, http_status)[2] == 'invalid_api_key':
            return 'invalid_key', ''
        return 'unsupported', ''

    def test_connection(self, cfg):
        problems = self.validate(cfg)
        if problems:
            return False, ' '.join(problems), {}
        outcome, value = self.balance(cfg)
        if outcome == 'invalid_key':
            return False, '2Factor rejected the API key.', {}
        if outcome == 'unreachable':
            return False, f'Could not reach 2Factor ({value}).', {}
        if outcome == 'ok':
            return True, f'2Factor accepted the API key. SMS balance: {value}.', {'live_check': True, 'balance': value}
        return True, 'Configuration is complete, but 2Factor did not answer the balance check; use "Send Test OTP" to prove the key.', {'live_check': False}

    def send_otp(self, cfg, country_code, mobile, otp):
        if not self.available():
            return SendResult(False, 'Mobile OTP is currently unavailable.', self.OFF, error='disabled_here')
        mode = 'AUTOGEN3' if int(cfg.get('otp_length') or 6) == 4 else 'AUTOGEN'
        try:
            state, details, http_status = self._get(cfg, f"SMS/{country_code}{mobile}/{mode}/{cfg['template_name']}")
        except requests.RequestException as e:          # only the type: the message of a requests error contains the URL
            log.warning('otp send failed: %s', type(e).__name__)
            return SendResult(False, 'The SMS provider could not be reached.', error=type(e).__name__)
        if state != 'Success' or not re.fullmatch(r'[A-Za-z0-9-]{6,80}', details):
            customer, admin, code = self._explain(details, http_status)
            log.warning('2factor send refused: http=%s reason=%s', http_status, code)
            return SendResult(False, customer, admin, error=code)
        return SendResult(True, 'OTP sent', reference=details)

    def check_otp(self, cfg, country_code, mobile, otp, reference):
        if not self.available() or not re.fullmatch(r'[A-Za-z0-9-]{6,80}', reference or ''):
            return CheckResult('error', 'no_session')
        try:
            state, details, http_status = self._get(cfg, f'SMS/VERIFY/{reference}/{otp}')
        except requests.RequestException as e:
            return CheckResult('error', type(e).__name__)
        low = details.lower()
        if state == 'Success' and low == 'otp matched':
            return CheckResult('approved')
        if 'mismatch' in low:
            return CheckResult('wrong')
        if 'expired' in low or 'no entry' in low:
            return CheckResult('gone')
        return CheckResult('error', self._explain(details, http_status)[2])


class MockAdapter(OtpProviderAdapter):
    """Development only. Never contacts anyone; the code is readable only by a Super Admin in the delivery log."""
    name, label = 'mock', 'Local Mock OTP (development only)'

    def available(self):
        return is_development()

    def validate(self, cfg):
        return [] if is_development() else ['Local Mock OTP is disabled outside a development environment.']

    def test_connection(self, cfg):
        problems = self.validate(cfg)
        return not problems, ' '.join(problems) or 'Mock provider ready. No SMS is ever sent.', {'live_check': False}

    def send_otp(self, cfg, country_code, mobile, otp):
        if not is_development():
            return SendResult(False, 'Mobile OTP is currently unavailable.', 'Mock OTP is disabled in production.', error='mock_in_production')
        return SendResult(True, 'OTP sent', reference='mock')


OTP_PROVIDERS = {a.name: a for a in (Msg91FlowAdapter(), TwilioVerifyAdapter(), TwoFactorAdapter(), MockAdapter())}
PLANNED_PROVIDERS = {'fast2sms': 'Fast2SMS'}        # listed in the Admin panel as not yet available


def provider_choices():
    rows = [{'name': a.name, 'label': a.label if a.available() else f'{a.label} (local testing only)', 'available': a.available()}
            for a in OTP_PROVIDERS.values() if a.name != 'mock' or a.available()]
    return rows + [{'name': n, 'label': f'{label} (not yet available)', 'available': False} for n, label in PLANNED_PROVIDERS.items()]
