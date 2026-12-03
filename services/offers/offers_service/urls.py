"""offers routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path

from apnaghar_common import health

from Api.views import GetOffers, UpdateOfferStatus
from RealEstateApp_Api.offer_appointments import GetOfferBookingInfoAPIView
from RealEstateApp_Api.views import (
    AddOfferAPIView,
    CheckOfferPropertyAPIView,
    DeleteOfferAPIView,
    GetOfferAPIView,
    GetOfferPropertyAPIView,
    UpdateOfferAPIView,
)

cust_api_patterns = [
    path('add_offer', AddOfferAPIView.as_view(), name='add_offer'),   # RealEstateApp_Api/urls.py:74
    path('get_offer', GetOfferAPIView.as_view(), name='get_offer'),   # RealEstateApp_Api/urls.py:75
    path('delete_offer', DeleteOfferAPIView.as_view(), name='delete_offer'),   # RealEstateApp_Api/urls.py:76
    path('update_offer', UpdateOfferAPIView.as_view(), name='update_offer'),   # RealEstateApp_Api/urls.py:77
    path('check_offer_property', CheckOfferPropertyAPIView.as_view(), name='check_offer_property'),   # RealEstateApp_Api/urls.py:78
    path('get_offered_property', GetOfferPropertyAPIView.as_view(), name='get_offered_property'),   # RealEstateApp_Api/urls.py:99
    path('get_offer_booking_info', GetOfferBookingInfoAPIView.as_view(), name='get_offer_booking_info'),   # RealEstateApp_Api/urls.py:210
]

# Offers & Coupons (hand-added: registered in the monolith's urls.py from the same tables)
from RealEstateApp_Api.promotions import ADMIN_ROUTES as OFFER_ADMIN_ROUTES, OFFER_PUBLIC_ROUTES  # noqa: E402
cust_api_patterns += [path('admin_offers/' + route, view.as_view(), name='admin_offers_' + route.replace('/', '_')) for route, view in OFFER_ADMIN_ROUTES]
cust_api_patterns += [path(route, view.as_view(), name=route) for route, view in OFFER_PUBLIC_ROUTES]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/get_offers', GetOffers.as_view(), name='get_offers'),   # Api/urls.py:136
    path('api/update_offer_status', UpdateOfferStatus.as_view(), name='update_offer_status'),   # Api/urls.py:145

    path('cust_api/', include(cust_api_patterns)),
]
