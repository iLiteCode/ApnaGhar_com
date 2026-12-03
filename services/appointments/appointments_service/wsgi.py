import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "appointments_service.settings")
application = get_wsgi_application()

from RealEstateApp_Api.tour_admin import start_reminder_worker  # noqa: E402  (needs Django to be set up)

start_reminder_worker()          # automatic virtual-tour reminders (Admin > Virtual Tour Settings); each reminder is claimed once in MongoDB
