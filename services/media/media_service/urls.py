"""media routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path

from apnaghar_common import health

from RealEstateApp_Api.views import (
    AddProjectImagesView,
    AddPropertyImagesView,
    GetProjectImages,
    GetPropertyImages,
    RemoveProjectImageView,
    RemovePropertyImageView,
)

cust_api_patterns = [
    path('add_property_images', AddPropertyImagesView.as_view(), name='add-property-images'),   # RealEstateApp_Api/urls.py:22
    path('get_property_images', GetPropertyImages.as_view(), name='get_property_images'),   # RealEstateApp_Api/urls.py:23
    path('remove_property_image', RemovePropertyImageView.as_view(), name='remove-property-image'),   # RealEstateApp_Api/urls.py:24
    path('add_project_images', AddProjectImagesView.as_view(), name='add-project-images'),   # RealEstateApp_Api/urls.py:126
    path('get_project_images', GetProjectImages.as_view(), name='get_project_images'),   # RealEstateApp_Api/urls.py:127
    path('remove_project_image', RemoveProjectImageView.as_view(), name='remove-project-image'),   # RealEstateApp_Api/urls.py:128
]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),


    path('cust_api/', include(cust_api_patterns)),
]
