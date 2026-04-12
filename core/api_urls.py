from django.urls import path

from . import api_views

urlpatterns = [
    path("health/", api_views.api_health, name="api_health"),
    path("dashboard/", api_views.dashboard_data, name="api_dashboard"),
    path("mark-attendance/", api_views.mark_attendance_api, name="api_mark_attendance"),
    path("get-attendance/", api_views.get_attendance_api, name="api_get_attendance"),
    path("generate-report/", api_views.generate_report_api, name="api_generate_report"),
]
