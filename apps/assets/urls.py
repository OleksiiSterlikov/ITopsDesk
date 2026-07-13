"""Asset inventory URL routes."""

from __future__ import annotations

from django.urls import path

from apps.assets import views

app_name = "assets"

urlpatterns = [
    path("", views.asset_list, name="asset_list"),
    path("new/", views.asset_create, name="asset_create"),
    path("<uuid:asset_id>/", views.asset_detail, name="asset_detail"),
    path("<uuid:asset_id>/assign/", views.asset_assign, name="asset_assign"),
    path("<uuid:asset_id>/move/", views.asset_move, name="asset_move"),
    path(
        "<uuid:asset_id>/status/", views.asset_status_change, name="asset_status_change"
    ),
    path(
        "<uuid:asset_id>/attachments/",
        views.asset_attachment_upload,
        name="asset_attachment_upload",
    ),
    path(
        "<uuid:asset_id>/attachments/<uuid:attachment_id>/download/",
        views.asset_attachment_download,
        name="asset_attachment_download",
    ),
    path(
        "<uuid:asset_id>/tickets/",
        views.asset_ticket_link,
        name="asset_ticket_link",
    ),
]
