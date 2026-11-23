from django.urls import path
from .views import *
from django.conf import settings
from django.conf.urls.static import static
urlpatterns = [
    # user...........................................................................................................................................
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
from .nearby_places import GetNearbyPlacesAPIView
urlpatterns += [
    path('get_nearby_places', GetNearbyPlacesAPIView.as_view(), name='get_nearby_places'),
]

# Dynamic API configuration: Razorpay + Mobile OTP (Admin panel) ..............................................
from .config_manager import (
    RazorpayConfigAPIView, RazorpaySaveAPIView, RazorpayTestAPIView, RazorpayStateAPIView, RazorpayVerifyAPIView,
    RazorpayWebhookAPIView, OtpConfigAPIView, OtpSaveAPIView, OtpTestAPIView, OtpSendTestAPIView, OtpStateAPIView, ConfigAuditAPIView,
)
urlpatterns += [
    path('admin_config/razorpay', RazorpayConfigAPIView.as_view(), name='admin_config_razorpay'),
    path('admin_config/razorpay/save', RazorpaySaveAPIView.as_view(), name='admin_config_razorpay_save'),
    path('admin_config/razorpay/test', RazorpayTestAPIView.as_view(), name='admin_config_razorpay_test'),
    path('admin_config/razorpay/state', RazorpayStateAPIView.as_view(), name='admin_config_razorpay_state'),
    path('admin_config/razorpay/verify', RazorpayVerifyAPIView.as_view(), name='admin_config_razorpay_verify'),
    path('razorpay_webhook', RazorpayWebhookAPIView.as_view(), name='razorpay_webhook'),
    path('admin_config/otp', OtpConfigAPIView.as_view(), name='admin_config_otp'),
    path('admin_config/otp/save', OtpSaveAPIView.as_view(), name='admin_config_otp_save'),
    path('admin_config/otp/test', OtpTestAPIView.as_view(), name='admin_config_otp_test'),
    path('admin_config/otp/send_test', OtpSendTestAPIView.as_view(), name='admin_config_otp_send_test'),
    path('admin_config/otp/state', OtpStateAPIView.as_view(), name='admin_config_otp_state'),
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
