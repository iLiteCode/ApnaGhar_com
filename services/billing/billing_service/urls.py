"""billing routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apnaghar_common import health

from Api.views import (
    AddSubscriptionPlan,
    DeleteSubscriptionPlan,
    DynamicPricingKeysView,
    GenerateInvoiceView,
    GetDynamicPricingKeysView,
    GetPlanPurchasedHistory,
    GetSubscriptionPlanDetails,
    GetSubscriptionPlans,
    UpdateSubscriptionPlan,
)
from RealEstateApp_Api.config_manager import RazorpayWebhookAPIView
from RealEstateApp_Api.views import (
    AddCountsAPIView,
    CreateRazorpayOrderAPIView,
    GetPlanPurchasedHistoryAPIView,
    GetSubscriptionPlanAPIView,
    GetUserPropertyCountAPIView,
    PlanPurchaseAPIView,
    UpdatePlanStatusAPIView,
    VerifyPaymentAPIView,
)

# HAND-ADDED (the generator does not emit DRF routers): Api/urls.py lines 82-83 and 104
voice_router = DefaultRouter()
voice_router.register(r'voice', GenerateInvoiceView, basename='voice')

cust_api_patterns = [
    path('purchase_plan', PlanPurchaseAPIView.as_view(), name='purchase_plan'),   # RealEstateApp_Api/urls.py:83
    path('Plan_purchased_History', GetPlanPurchasedHistoryAPIView.as_view(), name='Plan_purchased_History'),   # RealEstateApp_Api/urls.py:84
    path('get_subscription_plans', GetSubscriptionPlanAPIView.as_view(), name='get_subscription_plans'),   # RealEstateApp_Api/urls.py:85
    path('update_plan_status', UpdatePlanStatusAPIView.as_view(), name='update_plan_status'),   # RealEstateApp_Api/urls.py:86
    path('create_razorpay_order', CreateRazorpayOrderAPIView.as_view(), name='create_razorpay_order'),   # RealEstateApp_Api/urls.py:89
    path('verify_payment', VerifyPaymentAPIView.as_view(), name='verify_payment'),   # RealEstateApp_Api/urls.py:90
    path('add_count', AddCountsAPIView.as_view(), name='add_count'),   # RealEstateApp_Api/urls.py:106
    path('get_user_property_count', GetUserPropertyCountAPIView.as_view(), name='get_user_property_count'),   # RealEstateApp_Api/urls.py:153
    path('razorpay_webhook', RazorpayWebhookAPIView.as_view(), name='razorpay_webhook'),   # RealEstateApp_Api/urls.py:242
]

# Admin > Subscription Plan Management (hand-added: registered in the monolith's urls.py from the same ROUTES table)
from RealEstateApp_Api.subscriptions import ROUTES as PLAN_ADMIN_ROUTES  # noqa: E402
cust_api_patterns += [path('admin_plans/' + route, view.as_view(), name='admin_plans_' + route.replace('/', '_')) for route, view in PLAN_ADMIN_ROUTES]

# Offers & Coupons (hand-added: registered in the monolith's urls.py from the same tables)
from RealEstateApp_Api.promotions import CHECKOUT_ROUTES  # noqa: E402
cust_api_patterns += [path(route, view.as_view(), name=route) for route, view in CHECKOUT_ROUTES]
from RealEstateApp_Api.payments import ADMIN_ROUTES as PAYMENT_ADMIN_ROUTES, CUSTOMER_ROUTES as PAYMENT_CUSTOMER_ROUTES  # noqa: E402
cust_api_patterns += [path('admin_plans/' + route, view.as_view(), name='admin_plans_' + route.replace('/', '_')) for route, view in PAYMENT_ADMIN_ROUTES]
cust_api_patterns += [path(route, view.as_view(), name=route) for route, view in PAYMENT_CUSTOMER_ROUTES]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/add_plan', AddSubscriptionPlan.as_view(), name='add-plan'),   # Api/urls.py:108
    path('api/get_plan_details', GetSubscriptionPlanDetails.as_view(), name='get-plan'),   # Api/urls.py:109
    path('api/get_plans', GetSubscriptionPlans.as_view(), name='get-plans'),   # Api/urls.py:110
    path('api/update_plan', UpdateSubscriptionPlan.as_view(), name='update-plan'),   # Api/urls.py:111
    path('api/delete_plan', DeleteSubscriptionPlan.as_view(), name='delete-plan'),   # Api/urls.py:112
    path('api/plan_purchase_history', GetPlanPurchasedHistory.as_view(), name='plan_purchase_history'),   # Api/urls.py:131
    path('api/add_dynamic_pricing_keys', DynamicPricingKeysView.as_view(), name='add_dynamic_pricing_keys'),   # Api/urls.py:149
    path('api/get_dynamic_pricing_keys', GetDynamicPricingKeysView.as_view(), name='get_dynamic_pricing_keys'),   # Api/urls.py:150

    path('api/', include(voice_router.urls)),   # HAND-ADDED router

    path('cust_api/', include(cust_api_patterns)),
]
