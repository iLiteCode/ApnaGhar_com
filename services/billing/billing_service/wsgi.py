import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "billing_service.settings")
application = get_wsgi_application()

from RealEstateApp_Api.subscriptions import start_maintenance_worker  # noqa: E402  (needs Django to be set up)

start_maintenance_worker()          # ends/starts subscriptions on their dates and sends the configured reminders (each claimed once in MongoDB)
