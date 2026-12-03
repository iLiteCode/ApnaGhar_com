import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "notification_service.settings")
application = get_wsgi_application()

from RealEstateApp_Api.notify_center import start_worker  # noqa: E402  (needs Django to be set up)

start_worker()          # sends due scheduled notifications and retries; every job and recipient is claimed atomically in MongoDB
