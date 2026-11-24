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

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/get_notifications', GetNotifications.as_view(), name='get_notifications'),   # Api/urls.py:123
    path('api/send_notification', SendNotifications.as_view(), name='send_notification'),   # Api/urls.py:124

    path('api/', include(Notification_router.urls)),
    path('cust_api/', include(cust_api_patterns)),
]
