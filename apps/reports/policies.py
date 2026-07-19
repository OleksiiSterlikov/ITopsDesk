"""Reporting and controlled exchange authorization policy helpers."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser

from apps.accounts.models import User
from apps.organizations.models import RoleAssignment
from apps.organizations.policies import has_business_role
from apps.reports.models import ImportType

REPORT_VIEW_ROLES = [
    RoleAssignment.BusinessRole.TEAM_LEAD,
    RoleAssignment.BusinessRole.ASSET_MANAGER,
    RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
    RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
    RoleAssignment.BusinessRole.AUDITOR,
    RoleAssignment.BusinessRole.SYSTEM_ADMIN,
]


def can_view_reports(user: User | AnonymousUser) -> bool:
    """Return whether a user can view dashboard and report screens."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return any(has_business_role(user, role) for role in REPORT_VIEW_ROLES)


def can_export_report(user: User | AnonymousUser) -> bool:
    """Return whether a user can export controlled report data."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return any(
        has_business_role(user, role)
        for role in [
            RoleAssignment.BusinessRole.TEAM_LEAD,
            RoleAssignment.BusinessRole.ASSET_MANAGER,
            RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
            RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
            RoleAssignment.BusinessRole.AUDITOR,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
        ]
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


def can_preview_any_import(user: User | AnonymousUser) -> bool:
    """Return whether a user can access the import preview workflow."""
    return any(
        can_preview_import(user, import_type)
        for import_type, _label in ImportType.choices
    )
