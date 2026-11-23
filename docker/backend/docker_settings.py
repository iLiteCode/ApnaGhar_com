"""
Docker settings overlay. Imports the project's Admin.settings untouched and
overrides only deployment-specific values from environment variables.
Anything not set in the environment keeps the project's existing value.
"""
import copy
import os

from Admin.settings import *  # noqa: F401,F403


def _env_list(name, default):
    raw = os.environ.get(name)
    if raw is None:
        return default
    return [item.strip() for item in raw.split(',') if item.strip()]


DEBUG = os.environ.get('DEBUG', 'false').lower() in ('1', 'true', 'yes')

SECRET_KEY = os.environ.get('DJANGO_SECRET_KEY') or SECRET_KEY  # noqa: F405

ALLOWED_HOSTS = _env_list('ALLOWED_HOSTS', ['localhost', '127.0.0.1', 'backend'])
CORS_ALLOWED_ORIGINS = _env_list('CORS_ALLOWED_ORIGINS', CORS_ALLOWED_ORIGINS)  # noqa: F405
CSRF_TRUSTED_ORIGINS = _env_list('CSRF_TRUSTED_ORIGINS', CSRF_TRUSTED_ORIGINS)  # noqa: F405

DATABASES = copy.deepcopy(DATABASES)  # noqa: F405
DATABASES['default']['NAME'] = os.environ.get('MONGO_DB', DATABASES['default']['NAME'])
DATABASES['default']['CLIENT']['host'] = os.environ.get('MONGO_URI', DATABASES['default']['CLIENT']['host'])

RAZORPAY_KEY_ID = os.environ.get('RAZORPAY_KEY_ID') or RAZORPAY_KEY_ID  # noqa: F405
RAZORPAY_KEY_SECRET = os.environ.get('RAZORPAY_KEY_SECRET') or RAZORPAY_KEY_SECRET  # noqa: F405

MEDIA_ROOT = os.environ.get('MEDIA_ROOT', MEDIA_ROOT)  # noqa: F405

LOGGING = copy.deepcopy(LOGGING)  # noqa: F405
LOGGING['root']['level'] = os.environ.get('LOG_LEVEL', 'INFO')
