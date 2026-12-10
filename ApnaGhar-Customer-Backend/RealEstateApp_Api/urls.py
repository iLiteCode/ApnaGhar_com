from django.urls import path
from .project_admin import (ProjectListAPIView, ProjectStatsAPIView, ProjectDetailAPIView, ProjectEnquiriesAPIView, ProjectActivityAPIView, ProjectAnalyticsAPIView, ProjectApproveAPIView, ProjectRejectAPIView, ProjectReopenAPIView, ProjectPublishAPIView, ProjectUnpublishAPIView, ProjectFeatureAPIView, ProjectUnfeatureAPIView, ProjectDeleteAPIView, ProjectRestoreAPIView, ProjectUpdateAPIView, ProjectSettingsAPIView, ProjectSettingsSaveAPIView)
from .property_admin import (PropertyListAPIView, PropertyStatsAPIView, PropertyDetailAPIView, PropertyEnquiriesAPIView, PropertyActivityAPIView, PropertyAmenitiesMasterAPIView, PropertyApproveAPIView, PropertyRejectAPIView, PropertyPublishAPIView, PropertyUnpublishAPIView, PropertyVerifyAPIView, PropertyUnverifyAPIView, PropertyFeatureAPIView, PropertyUnfeatureAPIView, PropertySoldAPIView, PropertyRentedAPIView, PropertyAvailableAPIView, PropertyBlockAPIView, PropertyUnblockAPIView, PropertyDeleteAPIView, PropertyRestoreAPIView, PropertyBulkAPIView, PropertyUpdateAPIView, PropertySettingsAPIView, PropertySettingsSaveAPIView)
from .views import *
from .email_signup import EmailSignupStartAPIView, EmailSignupResendAPIView, EmailSignupVerifyAPIView, ContactMobileAPIView, ChangeEmailStartAPIView, ChangeEmailConfirmAPIView
from .admin_nav import (NavMeAPIView, NavCountsAPIView, NavAccountsAPIView, NavAuditAPIView, NavDeniedAPIView)
from .user_admin import (UserListAPIView, UserStatsAPIView, UserDetailAPIView, UserUpdateAPIView, UserBlockAPIView, UserUnblockAPIView, UserDeleteAPIView, UserRestoreAPIView, UserDuplicatesAPIView, UserDuplicateReleaseAPIView, UserPasswordResetAPIView, UserActivityAPIView, UserSettingsAPIView, UserSettingsSaveAPIView)
from .email_admin import (EmailConfigAPIView, EmailSaveAPIView, EmailVerifyAPIView, EmailTestConnectionAPIView, EmailSendTestAPIView, EmailStateAPIView, AuthSettingsAPIView, AuthSettingsSaveAPIView, TemplatesAPIView, TemplateSaveAPIView, TemplatePreviewAPIView, TemplateRestoreAPIView, DeliveryLogsAPIView, DeliveryLogDetailAPIView, EmailAuditAPIView, AuthEventsAPIView)
from .auth_password import (
    AuthConfigAPIView, EmailLoginAPIView, EmailVerifyAPIView, PasswordValidateAPIView, PasswordSetAPIView, PasswordResetRequestAPIView,
    PasswordResetVerifyAPIView, PasswordResetConfirmAPIView, WhatsappConsentAPIView,
)
from django.conf import settings
from django.conf.urls.static import static
from RealEstateApp_Api.sms_otp_admin import (OtpConfigAPIView, OtpSaveAPIView, OtpTestAPIView, OtpSendTestAPIView, OtpStateAPIView, OtpVerifyConfigAPIView, OtpVerifyTestAPIView, OtpLogsAPIView, OtpBalanceAPIView)

urlpatterns = [
    # user...........................................................................................................................................
    path('register_user', UserCreateAPIView.as_view(), name='register_user'),
    path('generate-otp', GenerateOTPAPIView.as_view(), name='generate-otp'),
    path('generate-login-otp', GenerateLoginOTPAPIView.as_view(), name='generate-login-otp'),
    path('verify-otp', VerifyOTPAPIView.as_view(), name='verify-otp'),
    path('user_login', UserLoginAPIView.as_view(), name='login'),
    # e-mail + password sign-in, password creation and recovery (RealEstateApp_Api/auth_password.py)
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
   

    # Property related.................................................................................................................................
    path('post_property', PostPropertyView.as_view(), name='post-property'),
    path('edit_property', UpdatePropertyView.as_view(), name='update-property'),
    path('add_property_images', AddPropertyImagesView.as_view(), name='add-property-images'),
    path('get_property_images', GetPropertyImages.as_view(), name='get_property_images'),
    path('remove_property_image', RemovePropertyImageView.as_view(), name='remove-property-image'),
    path('add_property_amenities', AddPropertyAmenitiesView.as_view(), name='add-property-amenities'),
    path('get_amenities', GetAminitiesAPIView.as_view(), name='get_amenities'),
    path('remove_property_amenity', RemovePropertyAmenityView.as_view(), name='remove-property-amenity'),
    path('get_property_list', GetPropertyListView.as_view(), name='property-list'),
    path(
    'get_property_details',
    GetPropertyDetailsView.as_view(),
    name='property-details'
),

path(
    'get_project_details',
    GetProjectDetailsView.as_view(),
    name='project-details'
),

    # favorite
    path('add_to_favorite', AddToFavoriteView.as_view(), name='add_to_favorite'),
    path('remove_from_favorite', RemoveFromFavoriteView.as_view(), name='remove_from_favorite'),
    path('get_favorite_properties', GetFavoritePropertiesView.as_view(), name='get_favorite_properties'),

    path('add_favorite_project', AddFavoriteProjectView.as_view(), name='add_favorite_project'),
    path('remove_favorite_project', RemoveFavoriteProjectView.as_view(), name='remove_favorite_project'),
    path('get_favorite_projects', GetFavoriteProjectsView.as_view(), name='get_favorite_projects'),


    path('get-listing-properties', PropertyListView.as_view(), name='get-listing-properties'),
    path('get-listing-properties-admin', PropertyListAdminView.as_view(), name='get-listing-properties-admin'),
    path('admin_properties/list', PropertyListAPIView.as_view(), name='admin_properties_list'),
    path('admin_properties/stats', PropertyStatsAPIView.as_view(), name='admin_properties_stats'),
    path('admin_properties/detail', PropertyDetailAPIView.as_view(), name='admin_properties_detail'),
    path('admin_properties/enquiries', PropertyEnquiriesAPIView.as_view(), name='admin_properties_enquiries'),
    path('admin_properties/activity', PropertyActivityAPIView.as_view(), name='admin_properties_activity'),
    path('admin_properties/amenities', PropertyAmenitiesMasterAPIView.as_view(), name='admin_properties_amenities'),
    path('admin_properties/approve', PropertyApproveAPIView.as_view(), name='admin_properties_approve'),
    path('admin_properties/reject', PropertyRejectAPIView.as_view(), name='admin_properties_reject'),
    path('admin_properties/publish', PropertyPublishAPIView.as_view(), name='admin_properties_publish'),
    path('admin_properties/unpublish', PropertyUnpublishAPIView.as_view(), name='admin_properties_unpublish'),
    path('admin_properties/verify', PropertyVerifyAPIView.as_view(), name='admin_properties_verify'),
    path('admin_properties/unverify', PropertyUnverifyAPIView.as_view(), name='admin_properties_unverify'),
    path('admin_properties/feature', PropertyFeatureAPIView.as_view(), name='admin_properties_feature'),
    path('admin_properties/unfeature', PropertyUnfeatureAPIView.as_view(), name='admin_properties_unfeature'),
    path('admin_properties/sold', PropertySoldAPIView.as_view(), name='admin_properties_sold'),
    path('admin_properties/rented', PropertyRentedAPIView.as_view(), name='admin_properties_rented'),
    path('admin_properties/available', PropertyAvailableAPIView.as_view(), name='admin_properties_available'),
    path('admin_properties/block', PropertyBlockAPIView.as_view(), name='admin_properties_block'),
    path('admin_properties/unblock', PropertyUnblockAPIView.as_view(), name='admin_properties_unblock'),
    path('admin_properties/delete', PropertyDeleteAPIView.as_view(), name='admin_properties_delete'),
    path('admin_properties/restore', PropertyRestoreAPIView.as_view(), name='admin_properties_restore'),
    path('admin_properties/bulk', PropertyBulkAPIView.as_view(), name='admin_properties_bulk'),
    path('admin_properties/update', PropertyUpdateAPIView.as_view(), name='admin_properties_update'),
    path('admin_properties/settings', PropertySettingsAPIView.as_view(), name='admin_properties_settings'),
    path('admin_properties/settings/save', PropertySettingsSaveAPIView.as_view(), name='admin_properties_settings_save'),
    path('delete_listing_property', DeletePropertyView.as_view(), name='delete-property'),
    path('get-properties-by-category-type', GetPropertiesByCategoryTypeView.as_view(), name='get-properties-by-category-type'),
    path('search_location', SearchLocationView.as_view(), name='search_location'),
    path('filter_property', FilterPropertyView.as_view(), name='filter_property'),
    path('get_citywise_property_count', GetCityPropertyCountAPIView.as_view(), name='get_citywise_property_count'),
#   search properties via query................................................................................................................  
    path('search_properties', SearchProperties.as_view(), name='search_properties'),
    path('add_recent_search_properties', AddRecentSearchPropertyAPIView.as_view(), name='add_recent_search_properties'),
    path('get_recent_search_properties', UserRecentSearchPropertyAPIView.as_view(), name='get_recent_search'),
    path('add_save_search_property', AddSaveSearchPropertyAPIView.as_view(), name='add_save_search_property'),
    path('get_save_search', GetSaveSearchAPIView.as_view(), name='get_save_search'),
    path('delete_save_search', DeleteSaveSearchPropertyAPIView.as_view(), name='delete_save_search'),
    path('get_recommended_properties', RecommendedPropertiesView.as_view(), name='get-recommended-properties'),
    path('property_search_filter', PropertySearchAndFilter.as_view(), name='property_search_filter'),
    # faq,privacy-policy,about-us,terms-conditions,feedback.............................................................................................. 
    path('get-faqs', FAQRetrieveAPIView.as_view(), name='get_faq'),
    path('get-privacy-policy', PrivacyPolicyRetrieveAPIView.as_view(), name='privacy-policy-get'),
    path('get-about-us', AboutUsRetrieveAPIView.as_view(), name='about-us-get'),
    path('get-term-conditions', TermConditionRetrieveAPIView.as_view(), name='get_term_conditions'),
    path('give_us_feedback', AddFeedbackAPIView.as_view(), name='give_us_feedback'),
    # offer.......................................................................................................................................
    path('add_offer', AddOfferAPIView.as_view(), name='add_offer'),
    path('get_offer', GetOfferAPIView.as_view(), name='get_offer'),
    path('delete_offer', DeleteOfferAPIView.as_view(), name='delete_offer'),
    path('update_offer', UpdateOfferAPIView.as_view(), name='update_offer'),
    path('check_offer_property', CheckOfferPropertyAPIView.as_view(), name='check_offer_property'),
    # Property Enquiry............................................................................................................................
    path('add_property_enquiry', AddPropertyEnquiryAPIView.as_view(), name='add_property_enquiry'),
    path('get_property_enquiry', GetPropertyEnquiryAPIView.as_view(), name='get_property_enquiry'),
    # plans related........................................................................................................................
    path('purchase_plan', PlanPurchaseAPIView.as_view(), name='purchase_plan'),
    path('Plan_purchased_History', GetPlanPurchasedHistoryAPIView.as_view(), name='Plan_purchased_History'),
    path('get_subscription_plans', GetSubscriptionPlanAPIView.as_view(), name='get_subscription_plans'),
    path('update_plan_status', UpdatePlanStatusAPIView.as_view(), name='update_plan_status'),

    # Payment Gateway.......................................................................................
    path('create_razorpay_order', CreateRazorpayOrderAPIView.as_view(), name='create_razorpay_order'),
    path('verify_payment', VerifyPaymentAPIView.as_view(), name='verify_payment'),
    # ........................................................................................................................................
    path('add_view_project', AddViewProjectAPIView.as_view(), name='add_view_project'),
    path('get_view_project', GetViewProjectAPIView.as_view(), name='get_view_project'), 
    # ........................................................................................................................................
    path('add_view_property', AddViewPropertyAPIView.as_view(), name='add_view_property'),
    path('get_view_property', GetViewPropertyAPIView.as_view(), name='get_view_property'),
    # .................................................................................................................................
    path('get_featured_property', GetFeaturedPropertyAPIView.as_view(), name='get_featured_property'),
    path('get_offered_property', GetOfferPropertyAPIView.as_view(), name='get_offered_property'),
    # ..................................................................................................................................
    path('add_contact', AddContactAPIView.as_view(), name='add_contact'),
    path('get_contact', GetContactAPIView.as_view(), name='get_contact'),
    # settings...............................................................................................................................
    path('add_setting', AddSettingAPIView.as_view(), name='add_setting'),
    path('get_setting', GetSettingAPIView.as_view(), name='get_setting'),
    path('add_count', AddCountsAPIView.as_view(), name='add_count'),
    # property description suggestions settings(admin )...........................................................................................
    path('add_description', AddDescription.as_view(), name='add_description'),
    path('get_descriptions', GetDescriptions.as_view(), name='get_descriptions'),
    path('delete_description', DeleteDescription.as_view(), name='delete_description'),
    # virtual tour...........................................................................................................................
    path('add_virtual_tour_schedule', AddVirtualTour.as_view(), name='add_virtual_tour_schedule'),
    path('get_virtual_tour_schedule', GetVirtualTour.as_view(), name='get_virtual_tour_schedule'),
    path('reschedule_virtual_tour', RescheduleVirtualTour.as_view(), name='reschedule_virtual_tour'),
    path('update_tour_status', UpdateTourStatus.as_view(), name='update_tour_status'),
    # Project Enquiry.............................................................................................................................
    path('add_project_enquiry', AddProjectEnquiryAPIView.as_view(), name='add_project_enquiry'),
    path('get_project_enquiry', GetProjectEnquiryAPIView.as_view(), name='get_project_enquiry'),
    # projects..........................................................................................................................
    path('post_project', PostProjectView.as_view(), name='post-project'),
    path('edit_project', UpdateProjectView.as_view(), name='update-project'),
    path('delete_project', DeleteProjectView.as_view(), name='delete-project'),
    path('get_project_list', GetProjectListView.as_view(), name='project-list'),
    path('get_project_list_admin', GetProjectListAdminView.as_view(), name='project-list'),
    path('admin_projects/list', ProjectListAPIView.as_view(), name='admin_projects_list'),
    path('admin_projects/stats', ProjectStatsAPIView.as_view(), name='admin_projects_stats'),
    path('admin_projects/detail', ProjectDetailAPIView.as_view(), name='admin_projects_detail'),
    path('admin_projects/enquiries', ProjectEnquiriesAPIView.as_view(), name='admin_projects_enquiries'),
    path('admin_projects/activity', ProjectActivityAPIView.as_view(), name='admin_projects_activity'),
    path('admin_projects/analytics', ProjectAnalyticsAPIView.as_view(), name='admin_projects_analytics'),
    path('admin_projects/approve', ProjectApproveAPIView.as_view(), name='admin_projects_approve'),
    path('admin_projects/reject', ProjectRejectAPIView.as_view(), name='admin_projects_reject'),
    path('admin_projects/reopen', ProjectReopenAPIView.as_view(), name='admin_projects_reopen'),
    path('admin_projects/publish', ProjectPublishAPIView.as_view(), name='admin_projects_publish'),
    path('admin_projects/unpublish', ProjectUnpublishAPIView.as_view(), name='admin_projects_unpublish'),
    path('admin_projects/feature', ProjectFeatureAPIView.as_view(), name='admin_projects_feature'),
    path('admin_projects/unfeature', ProjectUnfeatureAPIView.as_view(), name='admin_projects_unfeature'),
    path('admin_projects/delete', ProjectDeleteAPIView.as_view(), name='admin_projects_delete'),
    path('admin_projects/restore', ProjectRestoreAPIView.as_view(), name='admin_projects_restore'),
    path('admin_projects/update', ProjectUpdateAPIView.as_view(), name='admin_projects_update'),
    path('admin_projects/settings', ProjectSettingsAPIView.as_view(), name='admin_projects_settings'),
    path('admin_projects/settings/save', ProjectSettingsSaveAPIView.as_view(), name='admin_projects_settings_save'),
    path('all_project_list', AllProjectListView.as_view(), name='all-project-list'),
    path('add_project_images', AddProjectImagesView.as_view(), name='add-project-images'),
    path('get_project_images', GetProjectImages.as_view(), name='get_project_images'),
    path('remove_project_image', RemoveProjectImageView.as_view(), name='remove-project-image'),
    path('add_project_property', AddProjectPropertiesView.as_view(), name='add-project-property'),
    path('remove_project_property', DeleteProjectPropertyView.as_view(), name='remove-project-property'),
    path('get_project_property', GetProjectProperty.as_view(), name='get_project_property'),
    # My properties (dashbosard)...........................................................................................................
    path('my_properties_search', MyPropertiesSearch.as_view(), name='my_properties_search'),
    path('my_properties_filter', MyPropertiesFilter.as_view(), name='my_properties_filter'),
    path('my_properties_search_filter', MyPropertiesSearchFilter.as_view(), name='my_properties_filter'),
    path('my_properties_search_filter_admin', MyPropertiesSearchFilterAdmin.as_view(), name='my_properties_filter_admin'),
    # My Projects(dashboard).....................................................................................................................
    path('my_project_search', MyProjectSearch.as_view(), name='my_project_search'),
    path('my_project_filter', MyProjectFilter.as_view(), name='my_project_filter'),
    path('my_project_search_filter', MyProjectSearchFilter.as_view(), name='my_project_filter'),
    path('my_project_search_filter_admin', MyProjectSearchFilterAdmin.as_view(), name='my_project_filter_admin'),
    # Advertisement....................................................................................................................................
    path('add_advertisement', AddAdvertisementAPIView.as_view(), name='add_advertisement'),
    path('get_advertisement', GetAdvertisementAPIView.as_view(), name='get_advertisement'),
    path('update_advertisement', UpdateAdvertisementAPIView.as_view(), name='update_advertisement'),
    path('delete_advertisement', DeleteAdvertisementAPIView.as_view(), name='delete_advertisement'),
    #Property Status............................................................................................................................
    path('change_property_status', ChangePropertyStatus.as_view(), name='change_property_status'),
    path('change_project_status', ChangeProjectStatus.as_view(), name='change_project_status'),
    #Agent profile............................................................................................................................
    path('agent_project_list', GetAgentProjectListView.as_view(), name='agent_project_list'),
    path('agent_property_list', GetAgentPropertyListView.as_view(), name='agent_property_list'),
    path('get_user_property_count', GetUserPropertyCountAPIView.as_view(), name='get_user_property_count'),
    #User statistics............................................................................................................................
    path('get_leads_data', GetUserLeadsAPIView.as_view(), name='get_leads_data'),
    path('get_views_data', GetUserViewsAPIView.as_view(), name='get_views_data'),
    path('get_tours_data', GetUserToursAPIView.as_view(), name='get_tours_data'),

    #CombineHomeComponentsCall
    path('get_home_data', GetDashboardCombinedAPIView.as_view(), name='get_home_data'),

    path('add_nri_leads', NRILeadCreateView.as_view(), name='add_nri_leads'),
    path('get_nri_leads', NRILeadListView.as_view(), name='get_nri_leads'),
    path('get_nri_leads_details', NRILeadDetailView.as_view(), name='get_nri_leads_details'),
    path('delete_nri_leads', NRILeadDeleteView.as_view(), name='delete_nri_leads'),
#    
path('search_location', SearchLocationView.as_view(), name='search_location'),
path(
    'search_location',
    SearchLocationView.as_view(),
    name='search_location'
),

path(
    'search_suggestions',
    SearchSuggestionsAPIView.as_view(),
    name='search_suggestions'
),

path(
    'filter_property',
    FilterPropertyView.as_view(),
    name='filter_property'
),

path(
    'get_citywise_property_count',
    GetCityPropertyCountAPIView.as_view(),
    name='get_citywise_property_count'
),

path(
    'search_properties',
    SearchProperties.as_view(),
    name='search_properties'
),
]   
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Offer appointments (Hot Deals & Exclusive Offers -> Book Now) ..............................................
from .offer_appointments import (
    CreateOfferAppointmentAPIView, GetMyOfferAppointmentsAPIView, GetOfferAppointmentRequestsAPIView,
    GetOfferAppointmentHistoryAPIView, AcceptOfferAppointmentAPIView, RejectOfferAppointmentAPIView,
    RescheduleOfferAppointmentAPIView, RespondOfferRescheduleAPIView, CancelOfferAppointmentAPIView,
    CompleteOfferAppointmentAPIView, GetAppointmentNotificationsAPIView, MarkAppointmentNotificationsReadAPIView,
    GetOfferBookingInfoAPIView,
)
urlpatterns += [
    path('get_offer_booking_info', GetOfferBookingInfoAPIView.as_view(), name='get_offer_booking_info'),
    path('create_offer_appointment', CreateOfferAppointmentAPIView.as_view(), name='create_offer_appointment'),
    path('get_my_offer_appointments', GetMyOfferAppointmentsAPIView.as_view(), name='get_my_offer_appointments'),
    path('get_offer_appointment_requests', GetOfferAppointmentRequestsAPIView.as_view(), name='get_offer_appointment_requests'),
    path('get_offer_appointment_history', GetOfferAppointmentHistoryAPIView.as_view(), name='get_offer_appointment_history'),
    path('accept_offer_appointment', AcceptOfferAppointmentAPIView.as_view(), name='accept_offer_appointment'),
    path('reject_offer_appointment', RejectOfferAppointmentAPIView.as_view(), name='reject_offer_appointment'),
    path('reschedule_offer_appointment', RescheduleOfferAppointmentAPIView.as_view(), name='reschedule_offer_appointment'),
    path('respond_offer_reschedule', RespondOfferRescheduleAPIView.as_view(), name='respond_offer_reschedule'),
    path('cancel_offer_appointment', CancelOfferAppointmentAPIView.as_view(), name='cancel_offer_appointment'),
    path('complete_offer_appointment', CompleteOfferAppointmentAPIView.as_view(), name='complete_offer_appointment'),
    path('get_appointment_notifications', GetAppointmentNotificationsAPIView.as_view(), name='get_appointment_notifications'),
    path('mark_appointment_notifications_read', MarkAppointmentNotificationsReadAPIView.as_view(), name='mark_appointment_notifications_read'),
]

# Nearby Connectivity (Property Details page) ................................................................
from .amenity_catalog import AmenityCatalogView, AmenitySaveView, AmenityStatusView, AmenityDeleteView
urlpatterns += [
    path('amenity_catalog', AmenityCatalogView.as_view(), name='amenity_catalog'),
    path('amenity_save', AmenitySaveView.as_view(), name='amenity_save'),
    path('amenity_status', AmenityStatusView.as_view(), name='amenity_status'),
    path('amenity_delete', AmenityDeleteView.as_view(), name='amenity_delete'),
]

from .nearby_places import GetNearbyPlacesAPIView, ProjectNearbyAPIView
from .places_config import PlacesConfigAPIView, PlacesSaveAPIView, PlacesTestAPIView
urlpatterns += [
    path('projects/<str:project_id>/nearby-connectivity/', ProjectNearbyAPIView.as_view(), name='project_nearby_connectivity'),
    path('get_project_nearby_places', ProjectNearbyAPIView.as_view(), name='get_project_nearby_places'),
    path('get_nearby_places', GetNearbyPlacesAPIView.as_view(), name='get_nearby_places'),
]

# Dynamic API configuration: Razorpay + Mobile OTP (Admin panel) ..............................................
from .config_manager import (
    RazorpayConfigAPIView, RazorpaySaveAPIView, RazorpayTestAPIView, RazorpayStateAPIView, RazorpayVerifyAPIView,
    RazorpayWebhookAPIView, ConfigAuditAPIView,
)
urlpatterns += [
    path('admin_config/places', PlacesConfigAPIView.as_view(), name='admin_config_places'),
    path('admin_config/places/save', PlacesSaveAPIView.as_view(), name='admin_config_places_save'),
    path('admin_config/places/test', PlacesTestAPIView.as_view(), name='admin_config_places_test'),
    path('admin_config/razorpay', RazorpayConfigAPIView.as_view(), name='admin_config_razorpay'),
    path('admin_config/razorpay/save', RazorpaySaveAPIView.as_view(), name='admin_config_razorpay_save'),
    path('admin_config/razorpay/test', RazorpayTestAPIView.as_view(), name='admin_config_razorpay_test'),
    path('admin_config/razorpay/state', RazorpayStateAPIView.as_view(), name='admin_config_razorpay_state'),
    path('admin_config/razorpay/verify', RazorpayVerifyAPIView.as_view(), name='admin_config_razorpay_verify'),
    path('razorpay_webhook', RazorpayWebhookAPIView.as_view(), name='razorpay_webhook'),
    path('admin_config/email', EmailConfigAPIView.as_view(), name='admin_config_email'),
    path('admin_config/email/save', EmailSaveAPIView.as_view(), name='admin_config_email_save'),
    path('admin_config/email/verify', EmailVerifyAPIView.as_view(), name='admin_config_email_verify'),
    path('admin_config/email/test-connection', EmailTestConnectionAPIView.as_view(), name='admin_config_email_test_connection'),
    path('admin_config/email/send-test', EmailSendTestAPIView.as_view(), name='admin_config_email_send_test'),
    path('admin_config/email/state', EmailStateAPIView.as_view(), name='admin_config_email_state'),
    path('admin_config/email/auth-settings', AuthSettingsAPIView.as_view(), name='admin_config_email_auth_settings'),
    path('admin_config/email/auth-settings/save', AuthSettingsSaveAPIView.as_view(), name='admin_config_email_auth_settings_save'),
    path('admin_config/email/templates', TemplatesAPIView.as_view(), name='admin_config_email_templates'),
    path('admin_config/email/templates/save', TemplateSaveAPIView.as_view(), name='admin_config_email_templates_save'),
    path('admin_config/email/templates/preview', TemplatePreviewAPIView.as_view(), name='admin_config_email_templates_preview'),
    path('admin_config/email/templates/restore', TemplateRestoreAPIView.as_view(), name='admin_config_email_templates_restore'),
    path('admin_config/email/logs', DeliveryLogsAPIView.as_view(), name='admin_config_email_logs'),
    path('admin_config/email/logs/detail', DeliveryLogDetailAPIView.as_view(), name='admin_config_email_logs_detail'),
    path('admin_config/email/audit', EmailAuditAPIView.as_view(), name='admin_config_email_audit'),
    path('admin_config/email/auth-events', AuthEventsAPIView.as_view(), name='admin_config_email_auth_events'),
    path('admin_config/otp', OtpConfigAPIView.as_view(), name='admin_config_otp'),
    path('admin_config/otp/save', OtpSaveAPIView.as_view(), name='admin_config_otp_save'),
    path('admin_config/otp/test', OtpTestAPIView.as_view(), name='admin_config_otp_test'),
    path('admin_config/otp/send_test', OtpSendTestAPIView.as_view(), name='admin_config_otp_send_test'),
    path('admin_config/otp/state', OtpStateAPIView.as_view(), name='admin_config_otp_state'),
    path('admin_config/otp/verify_config', OtpVerifyConfigAPIView.as_view(), name='admin_config_otp_verify_config'),
    path('admin_config/otp/verify_test', OtpVerifyTestAPIView.as_view(), name='admin_config_otp_verify_test'),
    path('admin_config/otp/logs', OtpLogsAPIView.as_view(), name='admin_config_otp_logs'),
    path('admin_config/otp/balance', OtpBalanceAPIView.as_view(), name='admin_config_otp_balance'),
    path('admin_config/audit', ConfigAuditAPIView.as_view(), name='admin_config_audit'),
]

# AI API key (Admin panel) + "Generate with AI" for Add New Property ........................................
from .config_manager import (
    AiConfigAPIView, AiSaveAPIView, AiVerifyAPIView, AiTestAPIView, AiStateAPIView, GeneratePropertyDescriptionAPIView,
)
urlpatterns += [
    path('admin_config/ai', AiConfigAPIView.as_view(), name='admin_config_ai'),
    path('admin_config/ai/save', AiSaveAPIView.as_view(), name='admin_config_ai_save'),
    path('admin_config/ai/verify', AiVerifyAPIView.as_view(), name='admin_config_ai_verify'),
    path('admin_config/ai/test', AiTestAPIView.as_view(), name='admin_config_ai_test'),
    path('admin_config/ai/state', AiStateAPIView.as_view(), name='admin_config_ai_state'),
    path('generate_property_description', GeneratePropertyDescriptionAPIView.as_view(), name='generate_property_description'),
]

# Virtual Tour Management (Admin panel) .......................................................................
from .tour_admin import ROUTES as TOUR_ADMIN_ROUTES
urlpatterns += [path('admin_tours/' + route, view.as_view(), name='admin_tours_' + route.replace('/', '_')) for route, view in TOUR_ADMIN_ROUTES]

# Subscription Plan Management (Admin panel) ..................................................................
from .subscriptions import ROUTES as PLAN_ADMIN_ROUTES
urlpatterns += [path('admin_plans/' + route, view.as_view(), name='admin_plans_' + route.replace('/', '_')) for route, view in PLAN_ADMIN_ROUTES]

# Payments, receipts and Receipt & Invoice Settings (customer routes need the signed session token) ............
from .payments import ADMIN_ROUTES as PAYMENT_ADMIN_ROUTES, CUSTOMER_ROUTES as PAYMENT_CUSTOMER_ROUTES
urlpatterns += [path('admin_plans/' + route, view.as_view(), name='admin_plans_' + route.replace('/', '_')) for route, view in PAYMENT_ADMIN_ROUTES]
urlpatterns += [path(route, view.as_view(), name=route) for route, view in PAYMENT_CUSTOMER_ROUTES]

# Offers & Coupons (Admin panel, website events, checkout) .....................................................
from .promotions import ADMIN_ROUTES as OFFER_ADMIN_ROUTES, CHECKOUT_ROUTES, OFFER_PUBLIC_ROUTES
urlpatterns += [path('admin_offers/' + route, view.as_view(), name='admin_offers_' + route.replace('/', '_')) for route, view in OFFER_ADMIN_ROUTES]
urlpatterns += [path(route, view.as_view(), name=route) for route, view in OFFER_PUBLIC_ROUTES + CHECKOUT_ROUTES]

# General Settings, Customer Feedback, Notification Management ..................................................
from .site_config import ADMIN_ROUTES as GENERAL_ADMIN_ROUTES, SiteConfigView
from .feedback_center import ADMIN_ROUTES as FEEDBACK_ADMIN_ROUTES, CUSTOMER_ROUTES as FEEDBACK_ROUTES
from .notify_center import ADMIN_ROUTES as NOTIFY_ADMIN_ROUTES, CUSTOMER_ROUTES as NOTIFY_ROUTES
for _prefix, _table in (('admin_general', GENERAL_ADMIN_ROUTES), ('admin_feedback', FEEDBACK_ADMIN_ROUTES), ('admin_notifications', NOTIFY_ADMIN_ROUTES)):
    urlpatterns += [path(_prefix + '/' + route, view.as_view(), name=_prefix + '_' + route.replace('/', '_')) for route, view in _table]
urlpatterns += [path(route, view.as_view(), name=route.replace('/', '_')) for route, view in FEEDBACK_ROUTES + NOTIFY_ROUTES]
urlpatterns += [path('site_config', SiteConfigView.as_view(), name='site_config')]

# Download App page (public) and its launch registrations (Admin panel) ........................................
from .app_download import ADMIN_ROUTES as APP_ADMIN_ROUTES, PUBLIC_ROUTES as APP_ROUTES
urlpatterns += [path(route, view.as_view(), name=route.replace('/', '_')) for route, view in APP_ROUTES]
urlpatterns += [path('admin_app_launch/' + route, view.as_view(), name='admin_app_launch_' + route) for route, view in APP_ADMIN_ROUTES]

# Homepage search: cities, localities and typed suggestions ....................................................
from .search_options import SearchOptionsView
urlpatterns += [path('search_options', SearchOptionsView.as_view(), name='search_options')]

# Legal Management (legal_center.py)
from .legal_center import ADMIN_ROUTES as LEGAL_ADMIN_ROUTES, PUBLIC_ROUTES as LEGAL_ROUTES
urlpatterns += [path('admin_legal/' + route, view.as_view(), name='admin_legal_' + route) for route, view in LEGAL_ADMIN_ROUTES]
urlpatterns += [path(route, view.as_view(), name=route.replace('/', '_')) for route, view in LEGAL_ROUTES]

# Enquiries & Leads (Admin panel) ...........................................................................
from .enquiry_center import ADMIN_ROUTES as ENQUIRY_ADMIN_ROUTES
urlpatterns += [path('admin_enquiries/' + route, view.as_view(), name='admin_enquiries_' + route.replace('/', '_')) for route, view in ENQUIRY_ADMIN_ROUTES]

# Contact / WhatsApp / Call: the one way a customer gets an owner's or builder's number (contact_access.py) ..................
from .contact_access import ContactRevealAPIView
urlpatterns += [path('contact_access/reveal', ContactRevealAPIView.as_view(), name='contact_access_reveal')]

# Staff Admin accounts and permissions (Super Admin only) ....................................................
from .staff_admin import ADMIN_ROUTES as STAFF_ADMIN_ROUTES
urlpatterns += [path('admin_staff/' + route, view.as_view(), name='admin_staff_' + route.replace('/', '_')) for route, view in STAFF_ADMIN_ROUTES]
