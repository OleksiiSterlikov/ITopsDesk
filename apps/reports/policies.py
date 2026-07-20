"""Reporting and controlled exchange authorization policy helpers."""

from __future__ import annotations

from collections.abc import Sequence

from django.contrib.auth.models import AnonymousUser

from apps.accounts.models import User
from apps.organizations.models import RoleAssignment
from apps.organizations.policies import has_business_role
from apps.reports.models import ImportType, ReportType
from apps.reports.selectors import ReportFieldSensitivity, report_field_sensitivity

REPORT_VIEW_ROLES: list[str] = [
    str(RoleAssignment.BusinessRole.TEAM_LEAD),
    str(RoleAssignment.BusinessRole.ASSET_MANAGER),
    str(RoleAssignment.BusinessRole.SOFTWARE_MANAGER),
    str(RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER),
    str(RoleAssignment.BusinessRole.AUDITOR),
    str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
]

REPORT_EXPORT_ROLES_BY_TYPE: dict[str, list[str]] = {
    str(ReportType.DASHBOARD_SUMMARY): REPORT_VIEW_ROLES,
    str(ReportType.TICKETS_BY_STATUS): [
        str(RoleAssignment.BusinessRole.TEAM_LEAD),
        str(RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    str(ReportType.ASSETS_BY_STATUS): [
        str(RoleAssignment.BusinessRole.ASSET_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    str(ReportType.SOFTWARE_LICENSE_COMPLIANCE): [
        str(RoleAssignment.BusinessRole.SOFTWARE_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    str(ReportType.WORK_ORDERS_BY_STATUS): [
        str(RoleAssignment.BusinessRole.TEAM_LEAD),
        str(RoleAssignment.BusinessRole.ASSET_MANAGER),
        str(RoleAssignment.BusinessRole.SOFTWARE_MANAGER),
        str(RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    str(ReportType.TECHNICIAN_WORKLOAD): [
        str(RoleAssignment.BusinessRole.TEAM_LEAD),
        str(RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
}

REPORT_FIELD_EXPORT_ROLES_BY_SENSITIVITY: dict[str, list[str]] = {
    ReportFieldSensitivity.STANDARD: REPORT_VIEW_ROLES,
    ReportFieldSensitivity.PERSONAL: [
        str(RoleAssignment.BusinessRole.TEAM_LEAD),
        str(RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    ReportFieldSensitivity.FINANCIAL: [
        str(RoleAssignment.BusinessRole.ASSET_MANAGER),
        str(RoleAssignment.BusinessRole.SOFTWARE_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    ReportFieldSensitivity.CONTRACT: [
        str(RoleAssignment.BusinessRole.SOFTWARE_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    ReportFieldSensitivity.SECRET_REFERENCE: [
        str(RoleAssignment.BusinessRole.SOFTWARE_MANAGER),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
    ReportFieldSensitivity.LABOR_TIME: [
        str(RoleAssignment.BusinessRole.TEAM_LEAD),
        str(RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER),
        str(RoleAssignment.BusinessRole.AUDITOR),
        str(RoleAssignment.BusinessRole.SYSTEM_ADMIN),
    ],
}


def can_view_reports(user: User | AnonymousUser) -> bool:
    """Return whether a user can view dashboard and report screens."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return any(has_business_role(user, role) for role in REPORT_VIEW_ROLES)


def can_export_report(
    user: User | AnonymousUser,
    report_type: str | None = None,
) -> bool:
    """Return whether a user can export controlled report data."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if report_type is None:
        return any(has_business_role(user, role) for role in REPORT_VIEW_ROLES)
    return _has_any_business_role(
        user,
        REPORT_EXPORT_ROLES_BY_TYPE.get(report_type, []),
    )


def can_export_report_field(
    user: User | AnonymousUser,
    *,
    report_type: str,
    field_name: str,
) -> bool:
    """Return whether a report field may be included in an export."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if not can_export_report(user, report_type):
        return False
    sensitivity = report_field_sensitivity(report_type, field_name)
    if sensitivity is None:
        return False
    return _has_any_business_role(
        user,
        REPORT_FIELD_EXPORT_ROLES_BY_SENSITIVITY.get(sensitivity, []),
    )


def can_preview_import(user: User | AnonymousUser, import_type: str) -> bool:
    """Return whether a user can create an import preview for a domain."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True
    if import_type == ImportType.ASSETS:
        return has_business_role(user, RoleAssignment.BusinessRole.ASSET_MANAGER)
    if import_type == ImportType.SOFTWARE_INSTALLATIONS:
        return has_business_role(user, RoleAssignment.BusinessRole.SOFTWARE_MANAGER)
    if import_type == ImportType.WORK_LOGS:
        return has_business_role(user, RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER)
    return False


def can_confirm_import(user: User | AnonymousUser, import_type: str) -> bool:
    """Return whether a user can confirm a previewed import for a domain."""
    return can_preview_import(user, import_type)


def can_preview_any_import(user: User | AnonymousUser) -> bool:
    """Return whether a user can access the import preview workflow."""
    return any(
        can_preview_import(user, import_type)
        for import_type, _label in ImportType.choices
    )


def _has_any_business_role(user: User, roles: Sequence[str]) -> bool:
    return any(has_business_role(user, role) for role in roles)
