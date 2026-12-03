"""search routes: the same URLs, view classes and names the monolith serves today (no view code is copied or changed).
Source of truth: docs/api_service_map.csv (proposed_service = search).

Notes
* The monolith declares four of these paths twice (search_location x3, filter_property x2, search_properties x2, get_citywise_property_count x2).
  Django only ever serves the FIRST declaration, so each path is declared once here.
* `get_home_data` is NOT here: it is the home-page aggregator over offers, projects, properties and plans. Keeping it out means a search
  outage can never degrade the home page (it stays on the monolith until the aggregation approach is decided in a later phase)."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apnaghar_common import health

# legacy admin routers (`Api` app)  - Api/urls.py lines 72-73, 78-79, 84-85 and the includes at 99, 101, 105
from Api.views import AreaViewSet, CityViewSet, PropertyViewSet3
# customer (`RealEstateApp_Api`)  - RealEstateApp_Api/urls.py (first declaration of each path)
from RealEstateApp_Api.search_options import SearchOptionsView
from RealEstateApp_Api.views import (
    AddRecentSearchPropertyAPIView, AddSaveSearchPropertyAPIView, DeleteSaveSearchPropertyAPIView, FilterPropertyView,
    GetCityPropertyCountAPIView, GetSaveSearchAPIView, PropertySearchAndFilter, SearchLocationView, SearchProperties,
    SearchSuggestionsAPIView, UserRecentSearchPropertyAPIView,
)

City_router = DefaultRouter()
City_router.register(r'cities', CityViewSet, basename='cities')
area_router = DefaultRouter()
area_router.register(r'area', AreaViewSet, basename='area')
map_router = DefaultRouter()
map_router.register(r'map', PropertyViewSet3, basename='map')

cust_api_patterns = [
    path('search_location', SearchLocationView.as_view(), name='search_location'),
    path('filter_property', FilterPropertyView.as_view(), name='filter_property'),
    path('get_citywise_property_count', GetCityPropertyCountAPIView.as_view(), name='get_citywise_property_count'),
    path('search_properties', SearchProperties.as_view(), name='search_properties'),
    path('add_recent_search_properties', AddRecentSearchPropertyAPIView.as_view(), name='add_recent_search_properties'),
    path('get_recent_search_properties', UserRecentSearchPropertyAPIView.as_view(), name='get_recent_search_properties'),
    path('add_save_search_property', AddSaveSearchPropertyAPIView.as_view(), name='add_save_search_property'),
    path('get_save_search', GetSaveSearchAPIView.as_view(), name='get_save_search'),
    path('delete_save_search', DeleteSaveSearchPropertyAPIView.as_view(), name='delete_save_search'),
    path('property_search_filter', PropertySearchAndFilter.as_view(), name='property_search_filter'),
    path('search_suggestions', SearchSuggestionsAPIView.as_view(), name='search_suggestions'),
    path('search_options', SearchOptionsView.as_view(), name='search_options'),
]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/', include(City_router.urls)),
    path('api/', include(area_router.urls)),
    path('api/', include(map_router.urls)),

    path('cust_api/', include(cust_api_patterns)),
]
