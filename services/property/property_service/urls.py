"""property routes: the same 26 URLs, view classes and names the monolith serves today (no view code is copied or changed).
Source of truth for which routes belong here: docs/api_service_map.csv (proposed_service = property)."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apnaghar_common import health

# admin (legacy `Api` app, Django users + DRF Token)  - Api/urls.py lines 132, 143 and the four property routers (lines 60-61, 68-69, 74-75, 76-77)
from Api.views import (
    PropertyAddViewSet, PropertyViewSet, RecentlyPostedProperty, TopPropertyViewSet, TopPropertyViewSet1, UpdatePropertyStatus,
)
# customer (`RealEstateApp_Api`)  - RealEstateApp_Api/urls.py lines 20-21, 25-28, 29-32, 51-54, 65, 98, 133-136, 148, 152, 228
from RealEstateApp_Api.nearby_places import GetNearbyPlacesAPIView
from RealEstateApp_Api.views import (
    AddPropertyAmenitiesView, ChangePropertyStatus, DeletePropertyView, GetAgentPropertyListView, GetAminitiesAPIView,
    GetFeaturedPropertyAPIView, GetPropertiesByCategoryTypeView, GetPropertyDetailsView, GetPropertyListView, MyPropertiesFilter,
    MyPropertiesSearch, MyPropertiesSearchFilter, MyPropertiesSearchFilterAdmin, PostPropertyView, PropertyListAdminView,
    PropertyListView, RecommendedPropertiesView, RemovePropertyAmenityView, UpdatePropertyView,
)

router = DefaultRouter()
router.register(r'list', PropertyViewSet, basename='Props')
Property_router = DefaultRouter()
Property_router.register(r'properties', PropertyAddViewSet, basename='properties')
Top_router = DefaultRouter()
Top_router.register(r'topproperty', TopPropertyViewSet, basename='topproperty')
Sold_router = DefaultRouter()
Sold_router.register(r'productsold', TopPropertyViewSet1, basename='productsold')

cust_api_patterns = [
    path('post_property', PostPropertyView.as_view(), name='post-property'),
    path('edit_property', UpdatePropertyView.as_view(), name='update-property'),
    path('add_property_amenities', AddPropertyAmenitiesView.as_view(), name='add-property-amenities'),
    path('get_amenities', GetAminitiesAPIView.as_view(), name='get_amenities'),
    path('remove_property_amenity', RemovePropertyAmenityView.as_view(), name='remove-property-amenity'),
    path('get_property_list', GetPropertyListView.as_view(), name='property-list'),
    path('get_property_details', GetPropertyDetailsView.as_view(), name='property-details'),
    path('get-listing-properties', PropertyListView.as_view(), name='get-listing-properties'),
    path('get-listing-properties-admin', PropertyListAdminView.as_view(), name='get-listing-properties-admin'),
    path('delete_listing_property', DeletePropertyView.as_view(), name='delete-property'),
    path('get-properties-by-category-type', GetPropertiesByCategoryTypeView.as_view(), name='get-properties-by-category-type'),
    path('get_recommended_properties', RecommendedPropertiesView.as_view(), name='get-recommended-properties'),
    path('get_featured_property', GetFeaturedPropertyAPIView.as_view(), name='get_featured_property'),
    path('my_properties_search', MyPropertiesSearch.as_view(), name='my_properties_search'),
    path('my_properties_filter', MyPropertiesFilter.as_view(), name='my_properties_filter'),
    path('my_properties_search_filter', MyPropertiesSearchFilter.as_view(), name='my_properties_filter'),
    path('my_properties_search_filter_admin', MyPropertiesSearchFilterAdmin.as_view(), name='my_properties_filter_admin'),
    path('change_property_status', ChangePropertyStatus.as_view(), name='change_property_status'),
    path('agent_property_list', GetAgentPropertyListView.as_view(), name='agent_property_list'),
    path('get_nearby_places', GetNearbyPlacesAPIView.as_view(), name='get_nearby_places'),
]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/recently_posted_properties', RecentlyPostedProperty.as_view(), name='recently_posted_properties'),
    path('api/update_property_status', UpdatePropertyStatus.as_view(), name='update_property_status'),
    path('geo/', include(router.urls)),
    path('api/', include(Property_router.urls)),
    path('api/', include(Top_router.urls)),
    path('api/', include(Sold_router.urls)),

    path('cust_api/', include(cust_api_patterns)),
]
