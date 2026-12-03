"""project routes, GENERATED from the monolith's urls.py by services/tools/gen_service_urls.py (docs/api_service_map.csv decides membership).
No view code is copied: every view is imported from the module the monolith imports it from."""
from django.urls import include, path

from apnaghar_common import health

from RealEstateApp_Api.project_admin import (ProjectListAPIView, ProjectStatsAPIView, ProjectDetailAPIView, ProjectEnquiriesAPIView, ProjectActivityAPIView, ProjectAnalyticsAPIView, ProjectApproveAPIView, ProjectRejectAPIView, ProjectReopenAPIView, ProjectPublishAPIView, ProjectUnpublishAPIView, ProjectFeatureAPIView, ProjectUnfeatureAPIView, ProjectDeleteAPIView, ProjectRestoreAPIView, ProjectUpdateAPIView, ProjectSettingsAPIView, ProjectSettingsSaveAPIView)
from Api.views import (
    GetDevelopers,
    RecentlyPostedProject,
    UpdateDeveloperStatus,
    UpdateProjectStatus,
)
from RealEstateApp_Api.views import (
    AddAdvertisementAPIView,
    AddFavoriteProjectView,
    AddProjectPropertiesView,
    AllProjectListView,
    ChangeProjectStatus,
    DeleteAdvertisementAPIView,
    DeleteProjectPropertyView,
    DeleteProjectView,
    GetAdvertisementAPIView,
    GetAgentProjectListView,
    GetFavoriteProjectsView,
    GetProjectDetailsView,
    GetProjectListAdminView,
    GetProjectListView,
    GetProjectProperty,
    MyProjectFilter,
    MyProjectSearch,
    MyProjectSearchFilter,
    MyProjectSearchFilterAdmin,
    PostProjectView,
    RemoveFavoriteProjectView,
    UpdateAdvertisementAPIView,
    UpdateProjectView,
)

cust_api_patterns = [
    path('get_project_details', GetProjectDetailsView.as_view(), name='project-details'),   # RealEstateApp_Api/urls.py:35
    path('add_favorite_project', AddFavoriteProjectView.as_view(), name='add_favorite_project'),   # RealEstateApp_Api/urls.py:46
    path('remove_favorite_project', RemoveFavoriteProjectView.as_view(), name='remove_favorite_project'),   # RealEstateApp_Api/urls.py:47
    path('get_favorite_projects', GetFavoriteProjectsView.as_view(), name='get_favorite_projects'),   # RealEstateApp_Api/urls.py:48
    path('post_project', PostProjectView.as_view(), name='post-project'),   # RealEstateApp_Api/urls.py:120
    path('edit_project', UpdateProjectView.as_view(), name='update-project'),   # RealEstateApp_Api/urls.py:121
    path('delete_project', DeleteProjectView.as_view(), name='delete-project'),   # RealEstateApp_Api/urls.py:122
    path('get_project_list', GetProjectListView.as_view(), name='project-list'),   # RealEstateApp_Api/urls.py:123
    path('get_project_list_admin', GetProjectListAdminView.as_view(), name='project-list'),   # RealEstateApp_Api/urls.py:124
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
    path('all_project_list', AllProjectListView.as_view(), name='all-project-list'),   # RealEstateApp_Api/urls.py:125
    path('add_project_property', AddProjectPropertiesView.as_view(), name='add-project-property'),   # RealEstateApp_Api/urls.py:129
    path('remove_project_property', DeleteProjectPropertyView.as_view(), name='remove-project-property'),   # RealEstateApp_Api/urls.py:130
    path('get_project_property', GetProjectProperty.as_view(), name='get_project_property'),   # RealEstateApp_Api/urls.py:131
    path('my_project_search', MyProjectSearch.as_view(), name='my_project_search'),   # RealEstateApp_Api/urls.py:138
    path('my_project_filter', MyProjectFilter.as_view(), name='my_project_filter'),   # RealEstateApp_Api/urls.py:139
    path('my_project_search_filter', MyProjectSearchFilter.as_view(), name='my_project_filter'),   # RealEstateApp_Api/urls.py:140
    path('my_project_search_filter_admin', MyProjectSearchFilterAdmin.as_view(), name='my_project_filter_admin'),   # RealEstateApp_Api/urls.py:141
    path('add_advertisement', AddAdvertisementAPIView.as_view(), name='add_advertisement'),   # RealEstateApp_Api/urls.py:143
    path('get_advertisement', GetAdvertisementAPIView.as_view(), name='get_advertisement'),   # RealEstateApp_Api/urls.py:144
    path('update_advertisement', UpdateAdvertisementAPIView.as_view(), name='update_advertisement'),   # RealEstateApp_Api/urls.py:145
    path('delete_advertisement', DeleteAdvertisementAPIView.as_view(), name='delete_advertisement'),   # RealEstateApp_Api/urls.py:146
    path('change_project_status', ChangeProjectStatus.as_view(), name='change_project_status'),   # RealEstateApp_Api/urls.py:149
    path('agent_project_list', GetAgentProjectListView.as_view(), name='agent_project_list'),   # RealEstateApp_Api/urls.py:151
]

urlpatterns = [
    path('health/live', health.live),
    path('health/ready', health.ready),

    path('api/top_developers', GetDevelopers.as_view(), name='top_developers'),   # Api/urls.py:119
    path('api/update_developer_status', UpdateDeveloperStatus.as_view(), name='update_developer_status'),   # Api/urls.py:120
    path('api/recently_posted_project', RecentlyPostedProject.as_view(), name='recently_posted_project'),   # Api/urls.py:133
    path('api/update_project_status', UpdateProjectStatus.as_view(), name='update_project_status'),   # Api/urls.py:144

    path('cust_api/', include(cust_api_patterns)),
]
