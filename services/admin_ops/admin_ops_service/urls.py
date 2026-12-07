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
    RazorpayConfigAPIView,
    RazorpaySaveAPIView,
    RazorpayStateAPIView,
    RazorpayTestAPIView,
    RazorpayVerifyAPIView,
)
from RealEstateApp_Api.email_admin import (EmailConfigAPIView, EmailSaveAPIView, EmailVerifyAPIView, EmailTestConnectionAPIView, EmailSendTestAPIView, EmailStateAPIView, AuthSettingsAPIView, AuthSettingsSaveAPIView, TemplatesAPIView, TemplateSaveAPIView, TemplatePreviewAPIView, TemplateRestoreAPIView, DeliveryLogsAPIView, DeliveryLogDetailAPIView, EmailAuditAPIView, AuthEventsAPIView)
from RealEstateApp_Api.sms_otp_admin import (OtpConfigAPIView, OtpSaveAPIView, OtpTestAPIView, OtpSendTestAPIView, OtpStateAPIView, OtpVerifyConfigAPIView, OtpVerifyTestAPIView, OtpLogsAPIView, OtpBalanceAPIView)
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
    path('admin_config/otp', OtpConfigAPIView.as_view(), name='admin_config_otp'),   # RealEstateApp_Api/urls.py:243
    path('admin_config/otp/save', OtpSaveAPIView.as_view(), name='admin_config_otp_save'),   # RealEstateApp_Api/urls.py:244
    path('admin_config/otp/test', OtpTestAPIView.as_view(), name='admin_config_otp_test'),   # RealEstateApp_Api/urls.py:245
    path('admin_config/otp/send_test', OtpSendTestAPIView.as_view(), name='admin_config_otp_send_test'),   # RealEstateApp_Api/urls.py:246
    path('admin_config/otp/state', OtpStateAPIView.as_view(), name='admin_config_otp_state'),   # RealEstateApp_Api/urls.py:247
    path('admin_config/otp/verify_config', OtpVerifyConfigAPIView.as_view(), name='admin_config_otp_verify_config'),
    path('admin_config/otp/verify_test', OtpVerifyTestAPIView.as_view(), name='admin_config_otp_verify_test'),
    path('admin_config/otp/logs', OtpLogsAPIView.as_view(), name='admin_config_otp_logs'),
    path('admin_config/otp/balance', OtpBalanceAPIView.as_view(), name='admin_config_otp_balance'),
    path('admin_config/audit', ConfigAuditAPIView.as_view(), name='admin_config_audit'),   # RealEstateApp_Api/urls.py:248
    path('admin_config/ai', AiConfigAPIView.as_view(), name='admin_config_ai'),   # RealEstateApp_Api/urls.py:256
    path('admin_config/ai/save', AiSaveAPIView.as_view(), name='admin_config_ai_save'),   # RealEstateApp_Api/urls.py:257
    path('admin_config/ai/verify', AiVerifyAPIView.as_view(), name='admin_config_ai_verify'),   # RealEstateApp_Api/urls.py:258
    path('admin_config/ai/test', AiTestAPIView.as_view(), name='admin_config_ai_test'),   # RealEstateApp_Api/urls.py:259
    path('admin_config/ai/state', AiStateAPIView.as_view(), name='admin_config_ai_state'),   # RealEstateApp_Api/urls.py:260
    path('generate_property_description', GeneratePropertyDescriptionAPIView.as_view(), name='generate_property_description'),   # RealEstateApp_Api/urls.py:261
]

# hand-added: registered in the monolith's urls.py from the same route tables
from RealEstateApp_Api.site_config import ADMIN_ROUTES as GENERAL_ADMIN_ROUTES, SiteConfigView  # noqa: E402
cust_api_patterns += [path('admin_general/' + route, view.as_view(), name='admin_general_' + route) for route, view in GENERAL_ADMIN_ROUTES]
cust_api_patterns += [path('site_config', SiteConfigView.as_view(), name='site_config')]
from RealEstateApp_Api.app_download import ADMIN_ROUTES as APP_ADMIN_ROUTES, PUBLIC_ROUTES as APP_ROUTES  # noqa: E402
cust_api_patterns += [path(route, view.as_view(), name=route.replace('/', '_')) for route, view in APP_ROUTES]
cust_api_patterns += [path('admin_app_launch/' + route, view.as_view(), name='admin_app_launch_' + route) for route, view in APP_ADMIN_ROUTES]

from RealEstateApp_Api.legal_center import ADMIN_ROUTES as LEGAL_ADMIN_ROUTES, PUBLIC_ROUTES as LEGAL_ROUTES  # noqa: E402
cust_api_patterns += [path('admin_legal/' + route, view.as_view(), name='admin_legal_' + route) for route, view in LEGAL_ADMIN_ROUTES]
cust_api_patterns += [path(route, view.as_view(), name=route.replace('/', '_')) for route, view in LEGAL_ROUTES]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/add_about', AddAboutUs.as_view(), name='add-about'),   # Api/urls.py:139
    path('api/add_term', AddTermCondition.as_view(), name='add-term'),   # Api/urls.py:140
    path('api/add_privacy', AddPrivacyPolicy.as_view(), name='add-privacy'),   # Api/urls.py:141
    path('api/add_faq', AddFaqs.as_view(), name='add-faq'),   # Api/urls.py:142

    path('cust_api/', include(cust_api_patterns)),
]
