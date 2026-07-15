"""Software asset management URL routes."""

from __future__ import annotations

from django.urls import path

from apps.software_assets import views

app_name = "software_assets"

urlpatterns = [
    path("", views.product_list, name="product_list"),
    path("new/", views.product_create, name="product_create"),
    path("<uuid:product_id>/", views.product_detail, name="product_detail"),
    path("<uuid:product_id>/licenses/", views.license_create, name="license_create"),
    path(
        "<uuid:product_id>/installations/",
        views.installation_create,
        name="installation_create",
    ),
    path(
        "<uuid:product_id>/tickets/",
        views.product_ticket_link,
        name="product_ticket_link",
    ),
    path(
        "licenses/<uuid:license_id>/entitlements/",
        views.entitlement_create,
        name="entitlement_create",
    ),
    path(
        "licenses/<uuid:license_id>/secret-reference/",
        views.secret_reference_create,
        name="secret_reference_create",
    ),
    path(
        "installations/<uuid:installation_id>/verify/",
        views.installation_verify,
        name="installation_verify",
    ),
    path(
        "installations/<uuid:installation_id>/remove/",
        views.installation_remove,
        name="installation_remove",
    ),
]
