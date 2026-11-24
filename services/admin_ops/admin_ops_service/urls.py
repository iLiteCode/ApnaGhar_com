"""admin-ops routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path

from apnaghar_common import health

from Api.views import AddAboutUs, AddFaqs, AddPrivacyPolicy, AddTermCondition
from RealEstateApp_Api.config_manager import (
    AiConfigAPIView,
    AiSaveAPIView,
    AiStateAPIView,
    AiTestAPIView,
    AiVerifyAPIView,
    ConfigAuditAPIView,
    GeneratePropertyDescriptionAPIView,
    OtpConfigAPIView,
    OtpSaveAPIView,
    OtpSendTestAPIView,
    OtpStateAPIView,
    OtpTestAPIView,
    RazorpayConfigAPIView,
    RazorpaySaveAPIView,
    RazorpayStateAPIView,
    RazorpayTestAPIView,
    RazorpayVerifyAPIView,
)
from RealEstateApp_Api.views import (
    AboutUsRetrieveAPIView,
    AddDescription,
    AddSettingAPIView,
    DeleteDescription,
    FAQRetrieveAPIView,
    GetDescriptions,
    GetSettingAPIView,
    PrivacyPolicyRetrieveAPIView,
    TermConditionRetrieveAPIView,
)

cust_api_patterns = [
    path('get-faqs', FAQRetrieveAPIView.as_view(), name='get_faq'),   # RealEstateApp_Api/urls.py:68
    path('get-privacy-policy', PrivacyPolicyRetrieveAPIView.as_view(), name='privacy-policy-get'),   # RealEstateApp_Api/urls.py:69
    path('get-about-us', AboutUsRetrieveAPIView.as_view(), name='about-us-get'),   # RealEstateApp_Api/urls.py:70
    path('get-term-conditions', TermConditionRetrieveAPIView.as_view(), name='get_term_conditions'),   # RealEstateApp_Api/urls.py:71
    path('add_setting', AddSettingAPIView.as_view(), name='add_setting'),   # RealEstateApp_Api/urls.py:104
    path('get_setting', GetSettingAPIView.as_view(), name='get_setting'),   # RealEstateApp_Api/urls.py:105
    path('add_description', AddDescription.as_view(), name='add_description'),   # RealEstateApp_Api/urls.py:108
    path('get_descriptions', GetDescriptions.as_view(), name='get_descriptions'),   # RealEstateApp_Api/urls.py:109
    path('delete_description', DeleteDescription.as_view(), name='delete_description'),   # RealEstateApp_Api/urls.py:110
    path('admin_config/razorpay', RazorpayConfigAPIView.as_view(), name='admin_config_razorpay'),   # RealEstateApp_Api/urls.py:237
    path('admin_config/razorpay/save', RazorpaySaveAPIView.as_view(), name='admin_config_razorpay_save'),   # RealEstateApp_Api/urls.py:238
    path('admin_config/razorpay/test', RazorpayTestAPIView.as_view(), name='admin_config_razorpay_test'),   # RealEstateApp_Api/urls.py:239
    path('admin_config/razorpay/state', RazorpayStateAPIView.as_view(), name='admin_config_razorpay_state'),   # RealEstateApp_Api/urls.py:240
    path('admin_config/razorpay/verify', RazorpayVerifyAPIView.as_view(), name='admin_config_razorpay_verify'),   # RealEstateApp_Api/urls.py:241
    path('admin_config/otp', OtpConfigAPIView.as_view(), name='admin_config_otp'),   # RealEstateApp_Api/urls.py:243
    path('admin_config/otp/save', OtpSaveAPIView.as_view(), name='admin_config_otp_save'),   # RealEstateApp_Api/urls.py:244
    path('admin_config/otp/test', OtpTestAPIView.as_view(), name='admin_config_otp_test'),   # RealEstateApp_Api/urls.py:245
    path('admin_config/otp/send_test', OtpSendTestAPIView.as_view(), name='admin_config_otp_send_test'),   # RealEstateApp_Api/urls.py:246
    path('admin_config/otp/state', OtpStateAPIView.as_view(), name='admin_config_otp_state'),   # RealEstateApp_Api/urls.py:247
    path('admin_config/audit', ConfigAuditAPIView.as_view(), name='admin_config_audit'),   # RealEstateApp_Api/urls.py:248
    path('admin_config/ai', AiConfigAPIView.as_view(), name='admin_config_ai'),   # RealEstateApp_Api/urls.py:256
    path('admin_config/ai/save', AiSaveAPIView.as_view(), name='admin_config_ai_save'),   # RealEstateApp_Api/urls.py:257
    path('admin_config/ai/verify', AiVerifyAPIView.as_view(), name='admin_config_ai_verify'),   # RealEstateApp_Api/urls.py:258
    path('admin_config/ai/test', AiTestAPIView.as_view(), name='admin_config_ai_test'),   # RealEstateApp_Api/urls.py:259
    path('admin_config/ai/state', AiStateAPIView.as_view(), name='admin_config_ai_state'),   # RealEstateApp_Api/urls.py:260
    path('generate_property_description', GeneratePropertyDescriptionAPIView.as_view(), name='generate_property_description'),   # RealEstateApp_Api/urls.py:261
]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/add_about', AddAboutUs.as_view(), name='add-about'),   # Api/urls.py:139
    path('api/add_term', AddTermCondition.as_view(), name='add-term'),   # Api/urls.py:140
    path('api/add_privacy', AddPrivacyPolicy.as_view(), name='add-privacy'),   # Api/urls.py:141
    path('api/add_faq', AddFaqs.as_view(), name='add-faq'),   # Api/urls.py:142

    path('cust_api/', include(cust_api_patterns)),
]
