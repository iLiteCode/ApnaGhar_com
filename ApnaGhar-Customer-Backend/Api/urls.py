from django.urls import  include, path
from rest_framework.routers import DefaultRouter
from .views import (
  AreaViewSet, CityViewSet, CustomerViewSet, FeedbackViewSet, GenerateInvoiceView, InquiryViewSet,LoginView, 
  LogoutView, ChangePasswordView,  NotificationViewSet, 
  PropertyAddViewSet,  PropertyViewSet, PropertyViewSet3, TopPropertyViewSet, TopPropertyViewSet1, UserProfileView
)

# Subscription plan views
from .views import ( 
  AddSubscriptionPlan, GetSubscriptionPlanDetails, GetSubscriptionPlans, UpdateSubscriptionPlan, DeleteSubscriptionPlan
)

# User views
from .views import ( 
  GetUsers, UpdateUserStatus
)

# top developers views
from .views import ( 
  GetDevelopers, UpdateDeveloperStatus, UpdatePropertyStatus, UpdateProjectStatus
)

# notifications views
from .views import ( 
  GetNotifications, SendNotifications
)

# enquiry and feedback views
from .views import ( 
  GetPropertyEnquiry, GetFeedback
)

# plan history views
from .views import ( 
  GetPlanPurchasedHistory, RecentlyPostedProperty, GetActivities,RecentlyPostedProject
)

# Legal views
from .views import ( 
  AddAboutUs, AddTermCondition, AddPrivacyPolicy, AddFaqs
)


# offer views
from .views import ( 
  GetPropertyEnquiries, GetOffers, UpdateOfferStatus
)

# Dashboard
from .views import ( 
  DashboardView
)

# Dynamic Pricing Keys
from .views import ( 
  DynamicPricingKeysView, GetDynamicPricingKeysView
)


router = DefaultRouter()
router.register(r'list', PropertyViewSet, basename='Props')

Customer_router = DefaultRouter()
Customer_router.register(r'Customer',CustomerViewSet, basename='Cust')
Inquiry_router = DefaultRouter()
Inquiry_router.register(r'Inquiry',InquiryViewSet, basename='Inquiry')
Notification_router = DefaultRouter()
Notification_router.register(r'notifications', NotificationViewSet, basename='notifications')
Property_router = DefaultRouter()
Property_router.register(r'properties',   PropertyAddViewSet, basename='properties')
City_router = DefaultRouter()
City_router.register(r'cities',   CityViewSet, basename='cities')
Top_router = DefaultRouter()
Top_router.register(r'topproperty', TopPropertyViewSet, basename='topproperty')
Sold_router = DefaultRouter()
Sold_router.register(r'productsold', TopPropertyViewSet1, basename='productsold')
area_router = DefaultRouter()
area_router.register(r'area', AreaViewSet,basename='area')
feedbk_router = DefaultRouter()
feedbk_router.register(r'feedback', FeedbackViewSet,basename='feedback')
voice_router = DefaultRouter()
voice_router.register(r'voice', GenerateInvoiceView,basename='voice')
map_router = DefaultRouter()
map_router.register(r'map', PropertyViewSet3,basename='map')

urlpatterns = [
    path('api/login/', LoginView.as_view(), name='login'),
    path('api/profile/', UserProfileView.as_view(), name='profile'),
    path('api/logout/', LogoutView.as_view(), name='logout'),
    path('api/change-password/', ChangePasswordView.as_view(), name='change-password'),


    path('geo/', include(router.urls)), 
    path('', include(Customer_router.urls)), 
    path('api/', include(Inquiry_router.urls)), 
    path('api/', include(Notification_router.urls)), 
    path('api/', include(Property_router.urls)), 
    path('api/', include(City_router.urls)),
    path('api/', include(Top_router.urls)),
    path('api/', include(area_router.urls)),
    path('api/', include(Sold_router.urls)),
    path('api/', include(feedbk_router.urls)),
    path('api/', include(voice_router.urls)),
    path('api/', include(map_router.urls)),

    # Plan apis
    path('api/add_plan', AddSubscriptionPlan.as_view(), name='add-plan'),
    path('api/get_plan_details', GetSubscriptionPlanDetails.as_view(), name='get-plan'),
    path('api/get_plans', GetSubscriptionPlans.as_view(), name='get-plans'),
    path('api/update_plan', UpdateSubscriptionPlan.as_view(), name='update-plan'),
    path('api/delete_plan', DeleteSubscriptionPlan.as_view(), name='delete-plan'),

    # Customer apis
    path('api/get_users', GetUsers.as_view(), name='get-users'),
    path('api/update_user_status', UpdateUserStatus.as_view(), name='update-user-status'),
  
    # Developers apis
    path('api/top_developers', GetDevelopers.as_view(), name='top_developers'),
    path('api/update_developer_status', UpdateDeveloperStatus.as_view(), name='update_developer_status'),

    # notifications apis
    path('api/get_notifications', GetNotifications.as_view(), name='get_notifications'),
    path('api/send_notification', SendNotifications.as_view(), name='send_notification'),

    # enquiry and feedback apis
    path('api/get_property_enquiries', GetPropertyEnquiry.as_view(), name='get_property_enquiries'),
    path('api/get_feedbacks', GetFeedback.as_view(), name='get_feedbacks'),

    #plan purchased history
    path('api/plan_purchase_history', GetPlanPurchasedHistory.as_view(), name='plan_purchase_history'),
    path('api/recently_posted_properties', RecentlyPostedProperty.as_view(), name='recently_posted_properties'),
    path('api/recently_posted_project', RecentlyPostedProject.as_view(), name='recently_posted_project'),
    path('api/get_activities', GetActivities.as_view(), name='get_activities'),
    path('api/get_property_enquiry', GetPropertyEnquiries.as_view(), name='get_property_enquiry'),   
    path('api/get_offers', GetOffers.as_view(), name='get_offers'),

    # Legals apis
    path('api/add_about', AddAboutUs.as_view(), name='add-about'),
    path('api/add_term', AddTermCondition.as_view(), name='add-term'),
    path('api/add_privacy', AddPrivacyPolicy.as_view(), name='add-privacy'),
    path('api/add_faq', AddFaqs.as_view(), name='add-faq'),
    path('api/update_property_status', UpdatePropertyStatus.as_view(), name='update_property_status'),
    path('api/update_project_status', UpdateProjectStatus.as_view(), name='update_project_status'),
    path('api/update_offer_status', UpdateOfferStatus.as_view(), name='update_offer_status'),
    path('api/get_dashboard', DashboardView.as_view(), name='get_dashboard'),

    # Dynamic pricing keywords setting
    path('api/add_dynamic_pricing_keys', DynamicPricingKeysView.as_view(), name='add_dynamic_pricing_keys'),
    path('api/get_dynamic_pricing_keys', GetDynamicPricingKeysView.as_view(), name='get_dynamic_pricing_keys'),
 
]