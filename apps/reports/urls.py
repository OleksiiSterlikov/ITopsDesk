"""Reporting URL routes."""

from __future__ import annotations

from django.urls import path

from apps.reports import views

app_name = "reports"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("reports/", views.report_list, name="report_list"),
    path("reports/<str:report_type>/", views.report_detail, name="report_detail"),
    path(
        "reports/<str:report_type>/export/",
        views.report_export,
        name="report_export",
    ),
    path("imports/preview/", views.import_preview, name="import_preview"),
    path(
        "imports/<uuid:batch_id>/",
        views.import_batch_detail,
        name="import_batch_detail",
    ),
    path(
        "imports/<uuid:batch_id>/confirm/",
        views.import_batch_confirm,
        name="import_batch_confirm",
    ),
]
