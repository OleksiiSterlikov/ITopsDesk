"""Service Desk URL routes."""

from __future__ import annotations

from django.urls import path

from apps.service_desk import views

app_name = "service_desk"

urlpatterns = [
    path("tickets/", views.ticket_list, name="ticket_list"),
    path("tickets/new/", views.ticket_create, name="ticket_create"),
    path("tickets/check/", views.public_ticket_lookup, name="public_ticket_lookup"),
    path(
        "tickets/check/action/",
        views.public_ticket_resolution_action,
        name="public_ticket_resolution_action",
    ),
    path("tickets/<uuid:ticket_id>/", views.ticket_detail, name="ticket_detail"),
    path(
        "tickets/<uuid:ticket_id>/requester-close/",
        views.ticket_requester_close,
        name="ticket_requester_close",
    ),
    path(
        "tickets/<uuid:ticket_id>/requester-reopen/",
        views.ticket_requester_reopen,
        name="ticket_requester_reopen",
    ),
    path("tickets/<uuid:ticket_id>/assign/", views.ticket_assign, name="ticket_assign"),
    path(
        "tickets/<uuid:ticket_id>/comments/",
        views.ticket_comment,
        name="ticket_comment",
    ),
    path(
        "tickets/<uuid:ticket_id>/status/",
        views.ticket_status_change,
        name="ticket_status_change",
    ),
    path(
        "tickets/<uuid:ticket_id>/attachments/",
        views.ticket_attachment_upload,
        name="ticket_attachment_upload",
    ),
    path(
        "tickets/<uuid:ticket_id>/attachments/<uuid:attachment_id>/download/",
        views.ticket_attachment_download,
        name="ticket_attachment_download",
    ),
]
