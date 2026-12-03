"""notification routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apnaghar_common import health

from Api.views import GetNotifications, NotificationViewSet, SendNotifications

cust_api_patterns = [
]

# DRF router that the generator cannot read (monolith Api/urls.py:68-69,97): /api/notifications/ full CRUD, IsAuthenticated
Notification_router = DefaultRouter()
Notification_router.register(r'notifications', NotificationViewSet, basename='notifications')

# hand-added: registered in the monolith's urls.py from the same route tables
from RealEstateApp_Api.notify_center import ADMIN_ROUTES as NOTIFY_ADMIN_ROUTES, CUSTOMER_ROUTES as NOTIFY_ROUTES  # noqa: E402
cust_api_patterns += [path('admin_notifications/' + route, view.as_view(), name='admin_notifications_' + route.replace('/', '_')) for route, view in NOTIFY_ADMIN_ROUTES]
cust_api_patterns += [path(route, view.as_view(), name=route.replace('/', '_')) for route, view in NOTIFY_ROUTES]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/get_notifications', GetNotifications.as_view(), name='get_notifications'),   # Api/urls.py:123
    path('api/send_notification', SendNotifications.as_view(), name='send_notification'),   # Api/urls.py:124

    path('api/', include(Notification_router.urls)),
    path('cust_api/', include(cust_api_patterns)),
]
