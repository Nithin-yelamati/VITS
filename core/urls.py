from django.urls import path

from . import views

urlpatterns = [
    path("", views.login_view, name="login"),
    path("login/", views.login_view, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("face-login/", views.face_login, name="face_login"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("global-search/", views.global_search, name="global_search"),
    path("announcements/", views.announcements, name="announcements"),
    path("attendance-register/", views.attendance_register, name="attendance_register"),
    path("attendance-analytics/", views.attendance_analytics, name="attendance_analytics"),
    path("timetable-grid/", views.timetable_grid, name="timetable_grid"),
    path("fees-management/", views.fees_management, name="fees_management"),
    path("leave-management/", views.leave_management, name="leave_management"),
    path("gradebook/", views.gradebook, name="gradebook"),
    path("face-register/", views.register_face, name="face_register"),
    path("module/<slug:module_slug>/", views.module_list, name="module_list"),
    path("module/<slug:module_slug>/create/", views.module_create, name="module_create"),
    path("module/<slug:module_slug>/<int:pk>/update/", views.module_update, name="module_update"),
    path("module/<slug:module_slug>/<int:pk>/delete/", views.module_delete, name="module_delete"),
    path("reports/students-csv/", views.export_students_csv, name="students_csv"),
    path("reports/attendance-pdf/", views.attendance_pdf_report, name="attendance_pdf"),
    path("test-email/", views.test_email, name="test_email"),
]
