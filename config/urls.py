"""Root URL configuration."""

from __future__ import annotations

from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path

from config.views import health, home, readiness

urlpatterns = [
    path("", home, name="home"),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(template_name="registration/login.html"),
        name="login",
    ),
    path(
        "accounts/logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),
    path("admin/", admin.site.urls),
    path("api/v1/", include("config.api_urls")),
    path("assets/", include("apps.assets.urls")),
    path("health/", health, name="health"),
    path("health/ready/", readiness, name="readiness"),
    path("reports/", include("apps.reports.urls")),
    path("service-desk/", include("apps.service_desk.urls")),
    path("software/", include("apps.software_assets.urls")),
    path("work/", include("apps.work_management.urls")),
]
