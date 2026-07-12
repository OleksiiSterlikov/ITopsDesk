"""Organization service functions."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.services import record_audit_event
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team


def _role_assignment_audit_values(
    assignment: RoleAssignment,
) -> dict[str, Any]:
    return {
        "user_id": str(assignment.user_id),
        "role": assignment.role,
        "scope_type": assignment.scope_type,
        "organization_unit_id": (
            str(assignment.organization_unit_id)
            if assignment.organization_unit_id is not None
            else None
        ),
        "team_id": str(assignment.team_id) if assignment.team_id is not None else None,
        "starts_at": assignment.starts_at.isoformat(),
        "ends_at": assignment.ends_at.isoformat()
        if assignment.ends_at is not None
        else None,
        "is_active": assignment.is_active,
    }


def _tracked_changes(
    instance: object,
    field_values: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    previous_values = {
        field_name: getattr(instance, field_name) for field_name in field_values
    }
    new_values = {
        field_name: value
        for field_name, value in field_values.items()
        if previous_values[field_name] != value
    }
    changed_previous_values = {
        field_name: previous_values[field_name] for field_name in new_values
    }
    return changed_previous_values, new_values


@transaction.atomic
def assign_role(
    *,
    actor: User | AnonymousUser | None,
    user: User,
    role: str,
    scope_type: str = RoleAssignment.ScopeType.GLOBAL,
    organization_unit: OrganizationUnit | None = None,
    team: Team | None = None,
    reason: str = "",
) -> RoleAssignment:
    """Assign a business role and audit the privileged change."""
    assignment = RoleAssignment(
        user=user,
        role=role,
        scope_type=scope_type,
        organization_unit=organization_unit,
        team=team,
        reason=reason,
    )
    assignment.full_clean()
    assignment.save()
    record_audit_event(
        actor=actor,
        action="organizations.role_assignment.created",
        object_type="organizations.RoleAssignment",
        object_id=str(assignment.pk),
        new_values=_role_assignment_audit_values(assignment),
        reason=reason,
    )
    return assignment


@transaction.atomic
def revoke_role_assignment(
    *,
    actor: User | AnonymousUser | None,
    assignment: RoleAssignment,
    reason: str,
) -> RoleAssignment:
    """Deactivate a business role assignment and audit the change."""
    locked_assignment = RoleAssignment.objects.select_for_update().get(pk=assignment.pk)
    previous_values = _role_assignment_audit_values(locked_assignment)
    if locked_assignment.is_active:
        locked_assignment.is_active = False
        effective_now = timezone.now()
        if (
            locked_assignment.ends_at is None
            and effective_now > locked_assignment.starts_at
        ):
            locked_assignment.ends_at = effective_now
        locked_assignment.reason = reason or locked_assignment.reason
        locked_assignment.full_clean()
        locked_assignment.save(
            update_fields=["is_active", "ends_at", "reason", "updated_at"]
        )

    record_audit_event(
        actor=actor,
        action="organizations.role_assignment.revoked",
        object_type="organizations.RoleAssignment",
        object_id=str(locked_assignment.pk),
        previous_values=previous_values,
        new_values=_role_assignment_audit_values(locked_assignment),
        reason=reason,
    )
    return locked_assignment


@transaction.atomic
def expire_role_assignments(
    *,
    actor: User | AnonymousUser | None = None,
    now: datetime | None = None,
    reason: str = "Role assignment expired.",
) -> int:
    """Deactivate active assignments whose end time has passed."""
    effective_now = now or timezone.now()
    expired_assignments: Iterable[RoleAssignment] = (
        RoleAssignment.objects.select_for_update()
        .filter(is_active=True, ends_at__isnull=False, ends_at__lte=effective_now)
        .order_by("pk")
    )
    count = 0
    for assignment in expired_assignments:
        previous_values = _role_assignment_audit_values(assignment)
        assignment.is_active = False
        assignment.reason = reason
        assignment.full_clean()
        assignment.save(update_fields=["is_active", "reason", "updated_at"])
        record_audit_event(
            actor=actor,
            action="organizations.role_assignment.expired",
            object_type="organizations.RoleAssignment",
            object_id=str(assignment.pk),
            previous_values=previous_values,
            new_values=_role_assignment_audit_values(assignment),
            reason=reason,
        )
        count += 1
    return count


@transaction.atomic
def update_organization_unit(
    *,
    actor: User | AnonymousUser | None,
    organization_unit: OrganizationUnit,
    reason: str,
    name: str | None = None,
    parent: OrganizationUnit | None = None,
    is_active: bool | None = None,
) -> OrganizationUnit:
    """Update controlled organization unit fields and audit changed values."""
    locked_unit = OrganizationUnit.objects.select_for_update().get(
        pk=organization_unit.pk
    )
    requested_values: dict[str, Any] = {}
    if name is not None:
        requested_values["name"] = name
    if parent is not None:
        requested_values["parent"] = parent
    if is_active is not None:
        requested_values["is_active"] = is_active

    previous_values, new_values = _tracked_changes(locked_unit, requested_values)
    if not new_values:
        return locked_unit

    for field_name, value in new_values.items():
        setattr(locked_unit, field_name, value)
    locked_unit.full_clean()
    locked_unit.save()

    record_audit_event(
        actor=actor,
        action="organizations.organization_unit.updated",
        object_type="organizations.OrganizationUnit",
        object_id=str(locked_unit.pk),
        previous_values={
            field_name: str(value) for field_name, value in previous_values.items()
        },
        new_values={field_name: str(value) for field_name, value in new_values.items()},
        reason=reason,
    )
    return locked_unit
