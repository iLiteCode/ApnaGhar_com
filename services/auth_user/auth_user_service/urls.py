"""auth-user routes: the same 20 URLs, view classes and names the monolith serves today (no view code is copied or changed).
Source of truth for which routes belong here: docs/api_service_map.csv (proposed_service = auth-user)."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apnaghar_common import health

# admin (legacy `Api` app, Django users + DRF Token)  - Api/urls.py lines 88-91, 115-116, 64-65, 95
from Api.views import ChangePasswordView, CustomerViewSet, GetUsers, LoginView, LogoutView, UpdateUserStatus, UserProfileView
# customer (`RealEstateApp_Api`, user_id in the request body)  - RealEstateApp_Api/urls.py lines 7-16, 42-44
from RealEstateApp_Api.views import (
    AddToFavoriteView, DeleteProfileAPIView, EditProfileAPIView, GenerateLoginOTPAPIView, GenerateOTPAPIView, GetFavoritePropertiesView,
    GetProfileAPIView, GetProfileByNumberAPIView, RemoveFromFavoriteView, RestoreProfileAPIView, UserCreateAPIView, UserLoginAPIView,
    VerifyOTPAPIView,
)

Customer_router = DefaultRouter()
Customer_router.register(r'Customer', CustomerViewSet, basename='Cust')

cust_api_patterns = [
    path('register_user', UserCreateAPIView.as_view(), name='register_user'),
    path('generate-otp', GenerateOTPAPIView.as_view(), name='generate-otp'),
    path('generate-login-otp', GenerateLoginOTPAPIView.as_view(), name='generate-login-otp'),
    path('verify-otp', VerifyOTPAPIView.as_view(), name='verify-otp'),
    path('user_login', UserLoginAPIView.as_view(), name='login'),
    path('get_profile', GetProfileAPIView.as_view(), name='get_profile'),
    path('get_profile_by_number', GetProfileByNumberAPIView.as_view(), name='get_profile_by_number'),
    path('edit_profile', EditProfileAPIView.as_view(), name='edit_profile'),
    path('delete_user', DeleteProfileAPIView.as_view(), name='delete_user'),
    path('restore_user', RestoreProfileAPIView.as_view(), name='restore_user'),
    path('add_to_favorite', AddToFavoriteView.as_view(), name='add_to_favorite'),
    path('remove_from_favorite', RemoveFromFavoriteView.as_view(), name='remove_from_favorite'),
    path('get_favorite_properties', GetFavoritePropertiesView.as_view(), name='get_favorite_properties'),
]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/login/', LoginView.as_view(), name='login'),
    path('api/profile/', UserProfileView.as_view(), name='profile'),
    path('api/logout/', LogoutView.as_view(), name='logout'),
    path('api/change-password/', ChangePasswordView.as_view(), name='change-password'),
    path('api/get_users', GetUsers.as_view(), name='get-users'),
    path('api/update_user_status', UpdateUserStatus.as_view(), name='update-user-status'),
    path('', include(Customer_router.urls)),

    path('cust_api/', include(cust_api_patterns)),
]
