from django.urls import path
from . import views
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("profile/", views.profile_view, name="profile"),
    path("update-profile/", views.update_profile, name="update_profile"),
    path("companies/", views.company_list, name="company_list"),
    path("apply/<int:company_id>/", views.apply_company, name="apply_company"),
    path("notifications/", views.notifications_view, name="notifications"),
    path("notifications/read/", views.mark_notifications_read, name="mark_notifications_read"),
    path("staff/applications/", views.admin_applications, name="admin_applications"),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)