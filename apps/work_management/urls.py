"""Work management URL routes."""

from __future__ import annotations

from django.urls import path

from apps.work_management import views

app_name = "work_management"

urlpatterns = [
    path("", views.work_order_list, name="work_order_list"),
    path("new/", views.work_order_create, name="work_order_create"),
    path("<uuid:work_order_id>/", views.work_order_detail, name="work_order_detail"),
    path(
        "<uuid:work_order_id>/assign/",
        views.work_order_assign,
        name="work_order_assign",
    ),
    path(
        "<uuid:work_order_id>/logs/",
        views.work_log_create,
        name="work_log_create",
    ),
    path(
        "<uuid:work_order_id>/complete/",
        views.work_order_complete,
        name="work_order_complete",
    ),
]
