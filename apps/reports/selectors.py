"""Report selectors built on permission-filtered source querysets."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any, cast

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db.models import Count, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.assets.models import AssetLifecycleStatus
from apps.assets.selectors import assets_visible_to_user
from apps.reports.models import ReportType
from apps.service_desk.selectors import tickets_visible_to_user
from apps.software_assets.models import SoftwareLicenseStatus
from apps.software_assets.selectors import (
    license_compliance_rows,
    licenses_visible_to_user,
)
from apps.ui_labels import display_label
from apps.work_management.models import WorkOrderStatus
from apps.work_management.selectors import (
    technician_workload_rows,
    work_orders_visible_to_user,
)

ReportRow = dict[str, str | int]


@dataclass(frozen=True)
class DashboardSummary:
    """Dashboard counters visible to the current user."""

    open_tickets: int
    overdue_tickets: int
    visible_assets: int
    assets_in_use: int
    expiring_warranties: int
    visible_software_licenses: int
    expiring_software_licenses: int
    active_work_orders: int


class ReportFieldSensitivity:
    """Stable sensitivity labels for report export policy decisions."""

    STANDARD = "STANDARD"
    PERSONAL = "PERSONAL"
    FINANCIAL = "FINANCIAL"
    CONTRACT = "CONTRACT"
    SECRET_REFERENCE = "SECRET_REFERENCE"
    LABOR_TIME = "LABOR_TIME"


@dataclass(frozen=True)
class ReportFieldDefinition:
    """Describe one report field and its export sensitivity."""

    key: str
    label: str
    sensitivity: str = ReportFieldSensitivity.STANDARD


REPORT_FIELD_DEFINITIONS: dict[str, list[ReportFieldDefinition]] = {
    ReportType.DASHBOARD_SUMMARY: [
        ReportFieldDefinition("metric", "metric"),
        ReportFieldDefinition("value", "value"),
    ],
    ReportType.TICKETS_BY_STATUS: [
        ReportFieldDefinition("status", "status"),
        ReportFieldDefinition("count", "count"),
    ],
    ReportType.ASSETS_BY_STATUS: [
        ReportFieldDefinition("status", "status"),
        ReportFieldDefinition("count", "count"),
    ],
    ReportType.SOFTWARE_LICENSE_COMPLIANCE: [
        ReportFieldDefinition(
            "license_identifier",
            "license_identifier",
            ReportFieldSensitivity.CONTRACT,
        ),
        ReportFieldDefinition("product", "product"),
        ReportFieldDefinition("entitled_quantity", "entitled_quantity"),
        ReportFieldDefinition("allocated_quantity", "allocated_quantity"),
        ReportFieldDefinition(
            "active_installation_count",
            "active_installation_count",
        ),
        ReportFieldDefinition("available_quantity", "available_quantity"),
    ],
    ReportType.WORK_ORDERS_BY_STATUS: [
        ReportFieldDefinition("status", "status"),
        ReportFieldDefinition("count", "count"),
    ],
    ReportType.TECHNICIAN_WORKLOAD: [
        ReportFieldDefinition(
            "technician",
            "technician",
            ReportFieldSensitivity.PERSONAL,
        ),
        ReportFieldDefinition(
            "active_work_order_count",
            "active_work_order_count",
        ),
    ],
}


def available_report_types() -> list[tuple[str, str]]:
    """Return report types exposed in the UI."""
    return [(value, display_label(label)) for value, label in ReportType.choices]


def dashboard_summary(user: User | AnonymousUser) -> DashboardSummary:
    """Return permission-filtered dashboard counters."""
    now = timezone.now()
    warranty_until = timezone.localdate() + timedelta(days=30)
    license_until = timezone.localdate() + timedelta(days=30)

    visible_tickets = tickets_visible_to_user(user)
    visible_assets = assets_visible_to_user(user)
    visible_licenses = licenses_visible_to_user(user)
    visible_work_orders = work_orders_visible_to_user(user)

    return DashboardSummary(
        open_tickets=visible_tickets.filter(status__is_terminal=False).count(),
        overdue_tickets=visible_tickets.filter(
            status__is_terminal=False,
            resolution_due_at__isnull=False,
            resolution_due_at__lt=now,
        ).count(),
        visible_assets=visible_assets.count(),
        assets_in_use=visible_assets.filter(
            lifecycle_status=AssetLifecycleStatus.IN_USE,
        ).count(),
        expiring_warranties=visible_assets.filter(
            warranty_end_date__isnull=False,
            warranty_end_date__lte=warranty_until,
            warranty_end_date__gte=timezone.localdate(),
        ).count(),
        visible_software_licenses=visible_licenses.count(),
        expiring_software_licenses=visible_licenses.filter(
            status__in=[
                SoftwareLicenseStatus.ACTIVE,
                SoftwareLicenseStatus.EXPIRING,
            ],
            valid_until__isnull=False,
            valid_until__lte=license_until,
            valid_until__gte=timezone.localdate(),
        ).count(),
        active_work_orders=visible_work_orders.exclude(
            status__in=[WorkOrderStatus.COMPLETED, WorkOrderStatus.CANCELLED],
        ).count(),
    )


def report_rows(user: User | AnonymousUser, report_type: str) -> list[ReportRow]:
    """Return rows for a report type using permission-filtered source selectors."""
    if report_type == ReportType.DASHBOARD_SUMMARY:
        summary = dashboard_summary(user)
        return [
            {"metric": display_label(_("Open tickets")), "value": summary.open_tickets},
            {
                "metric": display_label(_("Overdue tickets")),
                "value": summary.overdue_tickets,
            },
            {
                "metric": display_label(_("Visible assets")),
                "value": summary.visible_assets,
            },
            {
                "metric": display_label(_("Assets in use")),
                "value": summary.assets_in_use,
            },
            {
                "metric": display_label(_("Expiring warranties")),
                "value": summary.expiring_warranties,
            },
            {
                "metric": display_label(_("Visible software licenses")),
                "value": summary.visible_software_licenses,
            },
            {
                "metric": display_label(_("Expiring software licenses")),
                "value": summary.expiring_software_licenses,
            },
            {
                "metric": display_label(_("Active work orders")),
                "value": summary.active_work_orders,
            },
        ]
    if report_type == ReportType.TICKETS_BY_STATUS:
        return _status_rows(
            tickets_visible_to_user(user)
            .values("status__name")
            .annotate(
                count=Count("id"),
            ),
            label_key="status__name",
        )
    if report_type == ReportType.ASSETS_BY_STATUS:
        status_labels = dict(AssetLifecycleStatus.choices)
        return [
            {
                "status": display_label(
                    status_labels.get(row["lifecycle_status"], row["lifecycle_status"])
                ),
                "count": row["count"],
            }
            for row in assets_visible_to_user(user)
            .values("lifecycle_status")
            .annotate(count=Count("id"))
            .order_by("lifecycle_status")
        ]
    if report_type == ReportType.SOFTWARE_LICENSE_COMPLIANCE:
        return _software_license_compliance_rows(user)
    if report_type == ReportType.WORK_ORDERS_BY_STATUS:
        status_labels = dict(WorkOrderStatus.choices)
        return [
            {
                "status": display_label(
                    status_labels.get(row["status"], row["status"])
                ),
                "count": row["count"],
            }
            for row in work_orders_visible_to_user(user)
            .values("status")
            .annotate(count=Count("id"))
            .order_by("status")
        ]
    if report_type == ReportType.TECHNICIAN_WORKLOAD:
        return [
            {
                "technician": row["assignments__assigned_to__username"]
                or display_label(_("Unassigned")),
                "active_work_order_count": row["active_work_order_count"],
            }
            for row in technician_workload_rows(user)
        ]
    raise ValidationError(_("Unsupported report type."))


def report_field_names(report_type: str) -> list[str]:
    """Return stable CSV field order for a report type."""
    definitions = report_field_definitions(report_type)
    return [field.key for field in definitions]


def report_field_definitions(report_type: str) -> list[ReportFieldDefinition]:
    """Return export field definitions for a report type."""
    fields = REPORT_FIELD_DEFINITIONS.get(report_type)
    if fields is None:
        raise ValidationError(_("Unsupported report type."))
    return fields


def report_field_sensitivity(report_type: str, field_name: str) -> str | None:
    """Return sensitivity for a field or None when the field is not registered."""
    for field in report_field_definitions(report_type):
        if field.key == field_name:
            return field.sensitivity
    return None


def report_title(report_type: str) -> str:
    """Return display title for a report type."""
    report_labels = dict(ReportType.choices)
    label = report_labels.get(report_type)
    if label is None:
        raise ValidationError(_("Unsupported report type."))
    return display_label(label)


def _status_rows(
    queryset: QuerySet[Any],
    *,
    label_key: str,
) -> list[ReportRow]:
    return [
        {"status": display_label(row[label_key] or _("Unknown")), "count": row["count"]}
        for row in queryset.order_by(label_key)
    ]


def _software_license_compliance_rows(user: User | AnonymousUser) -> list[ReportRow]:
    rows: list[ReportRow] = []
    for entitlement in license_compliance_rows(user).select_related(
        "license",
        "license__product",
        "license__product__vendor",
    ):
        compliance_row = cast(Any, entitlement)
        allocated_quantity = compliance_row.allocated_quantity or 0
        active_installation_count = compliance_row.active_installation_count or 0
        rows.append(
            {
                "license_identifier": entitlement.license.license_identifier,
                "product": str(entitlement.license.product),
                "entitled_quantity": entitlement.quantity,
                "allocated_quantity": allocated_quantity,
                "active_installation_count": active_installation_count,
                "available_quantity": entitlement.quantity - allocated_quantity,
            }
        )
    return rows
