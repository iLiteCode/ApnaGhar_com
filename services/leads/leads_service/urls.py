"""leads routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apnaghar_common import health

from Api.views import FeedbackViewSet, GetFeedback, GetPropertyEnquiries, GetPropertyEnquiry, InquiryViewSet
from RealEstateApp_Api.views import (
    AddContactAPIView,
    AddFeedbackAPIView,
    AddProjectEnquiryAPIView,
    AddPropertyEnquiryAPIView,
    GetContactAPIView,
    GetProjectEnquiryAPIView,
    GetPropertyEnquiryAPIView,
    GetUserLeadsAPIView,
    NRILeadCreateView,
    NRILeadDeleteView,
    NRILeadDetailView,
    NRILeadListView,
)

cust_api_patterns = [
    path('give_us_feedback', AddFeedbackAPIView.as_view(), name='give_us_feedback'),   # RealEstateApp_Api/urls.py:72
    path('add_property_enquiry', AddPropertyEnquiryAPIView.as_view(), name='add_property_enquiry'),   # RealEstateApp_Api/urls.py:80
    path('get_property_enquiry', GetPropertyEnquiryAPIView.as_view(), name='get_property_enquiry'),   # RealEstateApp_Api/urls.py:81
    path('add_contact', AddContactAPIView.as_view(), name='add_contact'),   # RealEstateApp_Api/urls.py:101
    path('get_contact', GetContactAPIView.as_view(), name='get_contact'),   # RealEstateApp_Api/urls.py:102
    path('add_project_enquiry', AddProjectEnquiryAPIView.as_view(), name='add_project_enquiry'),   # RealEstateApp_Api/urls.py:117
    path('get_project_enquiry', GetProjectEnquiryAPIView.as_view(), name='get_project_enquiry'),   # RealEstateApp_Api/urls.py:118
    path('get_leads_data', GetUserLeadsAPIView.as_view(), name='get_leads_data'),   # RealEstateApp_Api/urls.py:155
    path('add_nri_leads', NRILeadCreateView.as_view(), name='add_nri_leads'),   # RealEstateApp_Api/urls.py:162
    path('get_nri_leads', NRILeadListView.as_view(), name='get_nri_leads'),   # RealEstateApp_Api/urls.py:163
    path('get_nri_leads_details', NRILeadDetailView.as_view(), name='get_nri_leads_details'),   # RealEstateApp_Api/urls.py:164
    path('delete_nri_leads', NRILeadDeleteView.as_view(), name='delete_nri_leads'),   # RealEstateApp_Api/urls.py:165
]

# DRF routers the generator cannot read (monolith Api/urls.py:66-67,80-81,96): /api/Inquiry/ (read-only, public) and /api/feedback/ (CRUD, IsAuthenticated)
Inquiry_router = DefaultRouter()
Inquiry_router.register(r'Inquiry', InquiryViewSet, basename='Inquiry')
feedbk_router = DefaultRouter()
feedbk_router.register(r'feedback', FeedbackViewSet, basename='feedback')

# hand-added: registered in the monolith's urls.py from the same route tables
from RealEstateApp_Api.feedback_center import ADMIN_ROUTES as FEEDBACK_ADMIN_ROUTES, CUSTOMER_ROUTES as FEEDBACK_ROUTES  # noqa: E402
cust_api_patterns += [path('admin_feedback/' + route, view.as_view(), name='admin_feedback_' + route.replace('/', '_')) for route, view in FEEDBACK_ADMIN_ROUTES]
cust_api_patterns += [path(route, view.as_view(), name=route) for route, view in FEEDBACK_ROUTES]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/get_property_enquiries', GetPropertyEnquiry.as_view(), name='get_property_enquiries'),   # Api/urls.py:127
    path('api/get_feedbacks', GetFeedback.as_view(), name='get_feedbacks'),   # Api/urls.py:128
    path('api/get_property_enquiry', GetPropertyEnquiries.as_view(), name='get_property_enquiry'),   # Api/urls.py:135

    path('api/', include(Inquiry_router.urls)),
    path('api/', include(feedbk_router.urls)),
    path('cust_api/', include(cust_api_patterns)),
]
