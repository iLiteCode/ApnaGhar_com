"""analytics routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path

from apnaghar_common import health

from Api.views import DashboardView, GetActivities
from RealEstateApp_Api.views import (
    AddViewProjectAPIView,
    AddViewPropertyAPIView,
    GetUserViewsAPIView,
    GetViewProjectAPIView,
    GetViewPropertyAPIView,
)

cust_api_patterns = [
    path('add_view_project', AddViewProjectAPIView.as_view(), name='add_view_project'),   # RealEstateApp_Api/urls.py:92
    path('get_view_project', GetViewProjectAPIView.as_view(), name='get_view_project'),   # RealEstateApp_Api/urls.py:93
    path('add_view_property', AddViewPropertyAPIView.as_view(), name='add_view_property'),   # RealEstateApp_Api/urls.py:95
    path('get_view_property', GetViewPropertyAPIView.as_view(), name='get_view_property'),   # RealEstateApp_Api/urls.py:96
    path('get_views_data', GetUserViewsAPIView.as_view(), name='get_views_data'),   # RealEstateApp_Api/urls.py:156
]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/get_activities', GetActivities.as_view(), name='get_activities'),   # Api/urls.py:134
    path('api/get_dashboard', DashboardView.as_view(), name='get_dashboard'),   # Api/urls.py:146

    path('cust_api/', include(cust_api_patterns)),
]
