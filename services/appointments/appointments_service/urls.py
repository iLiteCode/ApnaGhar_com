"""appointments routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path

from apnaghar_common import health

from RealEstateApp_Api.offer_appointments import (
    AcceptOfferAppointmentAPIView,
    CancelOfferAppointmentAPIView,
    CompleteOfferAppointmentAPIView,
    CreateOfferAppointmentAPIView,
    GetAppointmentNotificationsAPIView,
    GetMyOfferAppointmentsAPIView,
    GetOfferAppointmentHistoryAPIView,
    GetOfferAppointmentRequestsAPIView,
    MarkAppointmentNotificationsReadAPIView,
    RejectOfferAppointmentAPIView,
    RescheduleOfferAppointmentAPIView,
    RespondOfferRescheduleAPIView,
)
from RealEstateApp_Api.tour_admin import ROUTES as TOUR_ADMIN_ROUTES
from RealEstateApp_Api.views import (
    AddVirtualTour,
    GetUserToursAPIView,
    GetVirtualTour,
    RescheduleVirtualTour,
    UpdateTourStatus,
)

cust_api_patterns = [
    path('add_virtual_tour_schedule', AddVirtualTour.as_view(), name='add_virtual_tour_schedule'),   # RealEstateApp_Api/urls.py:112
    path('get_virtual_tour_schedule', GetVirtualTour.as_view(), name='get_virtual_tour_schedule'),   # RealEstateApp_Api/urls.py:113
    path('reschedule_virtual_tour', RescheduleVirtualTour.as_view(), name='reschedule_virtual_tour'),   # RealEstateApp_Api/urls.py:114
    path('update_tour_status', UpdateTourStatus.as_view(), name='update_tour_status'),   # RealEstateApp_Api/urls.py:115
    path('get_tours_data', GetUserToursAPIView.as_view(), name='get_tours_data'),   # RealEstateApp_Api/urls.py:157
    path('create_offer_appointment', CreateOfferAppointmentAPIView.as_view(), name='create_offer_appointment'),   # RealEstateApp_Api/urls.py:211
    path('get_my_offer_appointments', GetMyOfferAppointmentsAPIView.as_view(), name='get_my_offer_appointments'),   # RealEstateApp_Api/urls.py:212
    path('get_offer_appointment_requests', GetOfferAppointmentRequestsAPIView.as_view(), name='get_offer_appointment_requests'),   # RealEstateApp_Api/urls.py:213
    path('get_offer_appointment_history', GetOfferAppointmentHistoryAPIView.as_view(), name='get_offer_appointment_history'),   # RealEstateApp_Api/urls.py:214
    path('accept_offer_appointment', AcceptOfferAppointmentAPIView.as_view(), name='accept_offer_appointment'),   # RealEstateApp_Api/urls.py:215
    path('reject_offer_appointment', RejectOfferAppointmentAPIView.as_view(), name='reject_offer_appointment'),   # RealEstateApp_Api/urls.py:216
    path('reschedule_offer_appointment', RescheduleOfferAppointmentAPIView.as_view(), name='reschedule_offer_appointment'),   # RealEstateApp_Api/urls.py:217
    path('respond_offer_reschedule', RespondOfferRescheduleAPIView.as_view(), name='respond_offer_reschedule'),   # RealEstateApp_Api/urls.py:218
    path('cancel_offer_appointment', CancelOfferAppointmentAPIView.as_view(), name='cancel_offer_appointment'),   # RealEstateApp_Api/urls.py:219
    path('complete_offer_appointment', CompleteOfferAppointmentAPIView.as_view(), name='complete_offer_appointment'),   # RealEstateApp_Api/urls.py:220
    path('get_appointment_notifications', GetAppointmentNotificationsAPIView.as_view(), name='get_appointment_notifications'),   # RealEstateApp_Api/urls.py:221
    path('mark_appointment_notifications_read', MarkAppointmentNotificationsReadAPIView.as_view(), name='mark_appointment_notifications_read'),   # RealEstateApp_Api/urls.py:222
]
# Admin > Virtual Tour Management (hand-added: registered in the monolith's urls.py from the same ROUTES table)
cust_api_patterns += [path('admin_tours/' + route, view.as_view(), name='admin_tours_' + route.replace('/', '_')) for route, view in TOUR_ADMIN_ROUTES]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),


    path('cust_api/', include(cust_api_patterns)),
]
