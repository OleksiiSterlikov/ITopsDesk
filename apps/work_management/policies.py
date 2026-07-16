"""Work management authorization policy helpers."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser

from apps.accounts.models import User
from apps.assets.policies import can_view_asset
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.policies import has_business_role
from apps.service_desk.policies import can_view_ticket, can_work_ticket
from apps.work_management.models import WorkLog, WorkOrder

WORK_MANAGER_ROLES = [
    RoleAssignment.BusinessRole.TEAM_LEAD,
    RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
]

WORKER_ROLES = [
    RoleAssignment.BusinessRole.TECHNICIAN,
    RoleAssignment.BusinessRole.ENGINEER,
]


def can_access_work_order_create(user: User | AnonymousUser) -> bool:
    """Return whether a user can open work order creation workflows."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return _has_any_role(
        user,
        [
            *WORKER_ROLES,
            *WORK_MANAGER_ROLES,
            RoleAssignment.BusinessRole.ASSET_MANAGER,
            RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
        ],
    )


def can_create_work_order(
    user: User | AnonymousUser,
    *,
    organization_unit: OrganizationUnit | None = None,
) -> bool:
    """Return whether a user can create a work order in scope."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True
    return any(
        has_business_role(user, role, organization_unit=organization_unit)
        for role in [
            *WORKER_ROLES,
            *WORK_MANAGER_ROLES,
            RoleAssignment.BusinessRole.ASSET_MANAGER,
            RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        ]
    )


def can_view_work_order(user: User | AnonymousUser, work_order: WorkOrder) -> bool:
    """Return whether a user can view a work order."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if work_order.created_by_id == user.pk:
        return True
    if work_order.assignments.filter(
        assigned_to=user, unassigned_at__isnull=True
    ).exists():
        return True
    if work_order.ticket is not None and can_view_ticket(user, work_order.ticket):
        return True
    if (
        work_order.related_assets.filter(
            assigned_user=user,
        ).exists()
        or work_order.related_assets.filter(responsible_person=user).exists()
    ):
        return True
    if _has_work_management_scope(user, work_order):
        return True
    if work_order.related_assets.filter().exists():
        return any(
            can_view_asset(user, asset) for asset in work_order.related_assets.all()
        )
    return has_business_role(
        user,
        RoleAssignment.BusinessRole.AUDITOR,
        organization_unit=_work_order_unit(work_order),
    )


def can_assign_work_order(user: User | AnonymousUser, work_order: WorkOrder) -> bool:
    """Return whether a user can assign a work order."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True
    return any(
        has_business_role(user, role, organization_unit=_work_order_unit(work_order))
        for role in WORK_MANAGER_ROLES
    )


def can_record_work_log(
    user: User | AnonymousUser,
    *,
    work_order: WorkOrder | None = None,
    ticket: object | None = None,
) -> bool:
    """Return whether a user can record work for a work order or ticket."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True
    if work_order is not None:
        if work_order.assignments.filter(
            assigned_to=user,
            unassigned_at__isnull=True,
        ).exists():
            return True
        if _has_worker_scope(user, work_order):
            return True
        if work_order.ticket is not None and can_work_ticket(user, work_order.ticket):
            return True
    if ticket is not None and can_work_ticket(user, ticket):  # type: ignore[arg-type]
        return True
    return False


def can_complete_work_order(user: User | AnonymousUser, work_order: WorkOrder) -> bool:
    """Return whether a user can complete a work order."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if work_order.assignments.filter(
        assigned_to=user, unassigned_at__isnull=True
    ).exists():
        return True
    return can_assign_work_order(user, work_order)


def can_view_work_log(user: User | AnonymousUser, work_log: WorkLog) -> bool:
    """Return whether a user can view a work log."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if work_log.author_id == user.pk:
        return True
    if work_log.work_order is not None and can_view_work_order(
        user, work_log.work_order
    ):
        return True
    if work_log.ticket is not None and can_view_ticket(user, work_log.ticket):
        return True
    return False


def can_manage_maintenance(user: User | AnonymousUser) -> bool:
    """Return whether a user can maintain preventive maintenance plans."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return _has_any_role(
        user,
        [
            RoleAssignment.BusinessRole.TEAM_LEAD,
            RoleAssignment.BusinessRole.ASSET_MANAGER,
            RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
        ],
    )


def _has_work_management_scope(user: User, work_order: WorkOrder) -> bool:
    organization_unit = _work_order_unit(work_order)
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True
    return any(
        has_business_role(user, role, organization_unit=organization_unit)
        for role in [
            *WORK_MANAGER_ROLES,
            RoleAssignment.BusinessRole.AUDITOR,
            RoleAssignment.BusinessRole.ASSET_MANAGER,
            RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        ]
    )


def _has_worker_scope(user: User, work_order: WorkOrder) -> bool:
    organization_unit = _work_order_unit(work_order)
    return any(
        has_business_role(user, role, organization_unit=organization_unit)
        for role in WORKER_ROLES
    )


def _work_order_unit(work_order: WorkOrder) -> OrganizationUnit | None:
    if work_order.organization_unit is not None:
        return work_order.organization_unit
    if work_order.ticket is not None:
        return work_order.ticket.organization_unit
    if work_order.target_room is not None:
        return work_order.target_room.responsible_unit
    if work_order.target_rack is not None:
        return work_order.target_rack.responsible_unit
    asset = work_order.related_assets.filter(responsible_unit__isnull=False).first()
    if asset is not None:
        return asset.responsible_unit
    return None


def _has_any_role(user: User, roles: list[str]) -> bool:
    return any(has_business_role(user, role) for role in roles)
