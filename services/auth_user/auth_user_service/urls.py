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

from RealEstateApp_Api.email_signup import EmailSignupStartAPIView, EmailSignupResendAPIView, EmailSignupVerifyAPIView, ContactMobileAPIView, ChangeEmailStartAPIView, ChangeEmailConfirmAPIView
from RealEstateApp_Api.admin_nav import (NavMeAPIView, NavCountsAPIView, NavAccountsAPIView, NavAuditAPIView, NavDeniedAPIView)
from RealEstateApp_Api.staff_admin import ADMIN_ROUTES as STAFF_ADMIN_ROUTES
from RealEstateApp_Api.user_admin import (UserListAPIView, UserStatsAPIView, UserDetailAPIView, UserUpdateAPIView, UserBlockAPIView, UserUnblockAPIView, UserDeleteAPIView, UserRestoreAPIView, UserDuplicatesAPIView, UserDuplicateReleaseAPIView, UserPasswordResetAPIView, UserActivityAPIView, UserSettingsAPIView, UserSettingsSaveAPIView)
from RealEstateApp_Api.auth_password import (
    AuthConfigAPIView,
    EmailLoginAPIView, EmailVerifyAPIView, PasswordResetConfirmAPIView, PasswordResetRequestAPIView, PasswordResetVerifyAPIView,
    PasswordSetAPIView, PasswordValidateAPIView, WhatsappConsentAPIView,
)

Customer_router = DefaultRouter()
Customer_router.register(r'Customer', CustomerViewSet, basename='Cust')

cust_api_patterns = [
    path('register_user', UserCreateAPIView.as_view(), name='register_user'),
    path('generate-otp', GenerateOTPAPIView.as_view(), name='generate-otp'),
    path('generate-login-otp', GenerateLoginOTPAPIView.as_view(), name='generate-login-otp'),
    path('verify-otp', VerifyOTPAPIView.as_view(), name='verify-otp'),
    path('user_login', UserLoginAPIView.as_view(), name='login'),
    path('auth/email-login', EmailLoginAPIView.as_view(), name='auth_email_login'),
    path('auth/email-verify', EmailVerifyAPIView.as_view(), name='auth_email_verify'),
    path('auth/password-validate', PasswordValidateAPIView.as_view(), name='auth_password_validate'),
    path('auth/password-set', PasswordSetAPIView.as_view(), name='auth_password_set'),
    path('auth/password-reset/request', PasswordResetRequestAPIView.as_view(), name='auth_reset_request'),
    path('auth/password-reset/verify', PasswordResetVerifyAPIView.as_view(), name='auth_reset_verify'),
    path('auth/password-reset/confirm', PasswordResetConfirmAPIView.as_view(), name='auth_reset_confirm'),
    path('auth/email-signup/start', EmailSignupStartAPIView.as_view(), name='auth_email_signup_start'),
    path('auth/email-signup/resend', EmailSignupResendAPIView.as_view(), name='auth_email_signup_resend'),
    path('auth/email-signup/verify', EmailSignupVerifyAPIView.as_view(), name='auth_email_signup_verify'),
    path('auth/contact-mobile', ContactMobileAPIView.as_view(), name='auth_contact_mobile'),
    path('auth/change-email/start', ChangeEmailStartAPIView.as_view(), name='auth_change_email_start'),
    path('auth/change-email/confirm', ChangeEmailConfirmAPIView.as_view(), name='auth_change_email_confirm'),
    path('admin_nav/me', NavMeAPIView.as_view(), name='admin_nav_me'),
    path('admin_nav/counts', NavCountsAPIView.as_view(), name='admin_nav_counts'),
    path('admin_nav/accounts', NavAccountsAPIView.as_view(), name='admin_nav_accounts'),
    path('admin_nav/audit', NavAuditAPIView.as_view(), name='admin_nav_audit'),
    path('admin_nav/denied', NavDeniedAPIView.as_view(), name='admin_nav_denied'),
    path('admin_users/list', UserListAPIView.as_view(), name='admin_users_list'),
    path('admin_users/stats', UserStatsAPIView.as_view(), name='admin_users_stats'),
    path('admin_users/detail', UserDetailAPIView.as_view(), name='admin_users_detail'),
    path('admin_users/update', UserUpdateAPIView.as_view(), name='admin_users_update'),
    path('admin_users/block', UserBlockAPIView.as_view(), name='admin_users_block'),
    path('admin_users/unblock', UserUnblockAPIView.as_view(), name='admin_users_unblock'),
    path('admin_users/delete', UserDeleteAPIView.as_view(), name='admin_users_delete'),
    path('admin_users/restore', UserRestoreAPIView.as_view(), name='admin_users_restore'),
    path('admin_users/duplicates', UserDuplicatesAPIView.as_view(), name='admin_users_duplicates'),
    path('admin_users/duplicates/release', UserDuplicateReleaseAPIView.as_view(), name='admin_users_duplicates_release'),
    path('admin_users/reset-password', UserPasswordResetAPIView.as_view(), name='admin_users_reset_password'),
    path('admin_users/activity', UserActivityAPIView.as_view(), name='admin_users_activity'),
    path('admin_users/settings', UserSettingsAPIView.as_view(), name='admin_users_settings'),
    path('admin_users/settings/save', UserSettingsSaveAPIView.as_view(), name='admin_users_settings_save'),
    path('auth/config', AuthConfigAPIView.as_view(), name='auth_config'),
    path('auth/whatsapp-consent', WhatsappConsentAPIView.as_view(), name='auth_whatsapp_consent'),
    path('get_profile', GetProfileAPIView.as_view(), name='get_profile'),
    path('get_profile_by_number', GetProfileByNumberAPIView.as_view(), name='get_profile_by_number'),
    path('edit_profile', EditProfileAPIView.as_view(), name='edit_profile'),
    path('delete_user', DeleteProfileAPIView.as_view(), name='delete_user'),
    path('restore_user', RestoreProfileAPIView.as_view(), name='restore_user'),
    path('add_to_favorite', AddToFavoriteView.as_view(), name='add_to_favorite'),
    path('remove_from_favorite', RemoveFromFavoriteView.as_view(), name='remove_from_favorite'),
    path('get_favorite_properties', GetFavoritePropertiesView.as_view(), name='get_favorite_properties'),
]

cust_api_patterns += [path('admin_staff/' + route, view.as_view(), name='admin_staff_' + route.replace('/', '_')) for route, view in STAFF_ADMIN_ROUTES]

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
