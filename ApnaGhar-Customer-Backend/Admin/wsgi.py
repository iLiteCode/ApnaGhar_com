"""
WSGI config for Property project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.0/howto/deployment/wsgi/
"""
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'Admin.settings')

application = get_wsgi_application()

from RealEstateApp_Api.receipts import start_outbox_worker  # noqa: E402  (needs Django to be set up)

start_outbox_worker()       # receipt retries when the monolith serves payments; every job is claimed atomically, so extra workers are harmless
