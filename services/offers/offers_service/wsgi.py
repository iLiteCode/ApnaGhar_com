import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "offers_service.settings")
application = get_wsgi_application()

from RealEstateApp_Api.promotions import start_maintenance_worker  # noqa: E402  (needs Django to be set up)

start_maintenance_worker()          # frees lapsed coupon reservations; offer-expiry notices when switched on
