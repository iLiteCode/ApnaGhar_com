import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "billing_service.settings")
application = get_wsgi_application()

from RealEstateApp_Api.receipts import start_outbox_worker  # noqa: E402
from RealEstateApp_Api.subscriptions import start_maintenance_worker  # noqa: E402  (needs Django to be set up)

start_maintenance_worker()          # ends/starts subscriptions on their dates and sends the configured reminders (each claimed once in MongoDB)
start_outbox_worker()               # unfinished receipts, receipt e-mail retries and pending payments (each claimed once in MongoDB)
