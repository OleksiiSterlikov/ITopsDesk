"""Internal API URL configuration."""

from __future__ import annotations

from django.urls import path

from apps.assets import api as assets_api
from apps.reports import api as reports_api
from apps.service_desk import api as service_desk_api
from apps.software_assets import api as software_api
from apps.work_management import api as work_api

app_name = "api"

urlpatterns = [
    path("service-desk/tickets/", service_desk_api.TicketListCreateApiView.as_view()),
    path(
        "service-desk/tickets/<uuid:ticket_id>/",
        service_desk_api.TicketDetailApiView.as_view(),
    ),
    path(
        "service-desk/tickets/<uuid:ticket_id>/assign/",
        service_desk_api.TicketAssignApiView.as_view(),
    ),
    path(
        "service-desk/tickets/<uuid:ticket_id>/comments/",
        service_desk_api.TicketCommentApiView.as_view(),
    ),
    path(
        "service-desk/tickets/<uuid:ticket_id>/status/",
        service_desk_api.TicketStatusApiView.as_view(),
    ),
    path("assets/", assets_api.AssetListCreateApiView.as_view()),
    path("assets/<uuid:asset_id>/", assets_api.AssetDetailApiView.as_view()),
    path("assets/<uuid:asset_id>/assign/", assets_api.AssetAssignApiView.as_view()),
    path("assets/<uuid:asset_id>/move/", assets_api.AssetMoveApiView.as_view()),
    path("assets/<uuid:asset_id>/status/", assets_api.AssetStatusApiView.as_view()),
    path("software/products/", software_api.ProductListCreateApiView.as_view()),
    path(
        "software/products/<uuid:product_id>/",
        software_api.ProductDetailApiView.as_view(),
    ),
    path(
        "software/installations/",
        software_api.InstallationListCreateApiView.as_view(),
    ),
    path(
        "software/installations/<uuid:installation_id>/verify/",
        software_api.InstallationVerifyApiView.as_view(),
    ),
    path(
        "software/installations/<uuid:installation_id>/remove/",
        software_api.InstallationRemoveApiView.as_view(),
    ),
    path("work/orders/", work_api.WorkOrderListCreateApiView.as_view()),
    path(
        "work/orders/<uuid:work_order_id>/", work_api.WorkOrderDetailApiView.as_view()
    ),
    path(
        "work/orders/<uuid:work_order_id>/assign/",
        work_api.WorkOrderAssignApiView.as_view(),
    ),
    path(
        "work/orders/<uuid:work_order_id>/logs/",
        work_api.WorkLogCreateApiView.as_view(),
    ),
    path(
        "work/orders/<uuid:work_order_id>/complete/",
        work_api.WorkOrderCompleteApiView.as_view(),
    ),
    path("reports/dashboard/", reports_api.DashboardApiView.as_view()),
    path("reports/<str:report_type>/rows/", reports_api.ReportRowsApiView.as_view()),
    path(
        "reports/<str:report_type>/export/", reports_api.ReportExportApiView.as_view()
    ),
    path("reports/imports/preview/", reports_api.ImportPreviewApiView.as_view()),
]
