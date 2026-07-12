"""Organization service functions."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.db import transaction

from apps.accounts.models import User
from apps.audit.services import record_audit_event
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team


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
        new_values={
            "user_id": str(user.pk),
            "role": assignment.role,
            "scope_type": assignment.scope_type,
            "organization_unit_id": (
                str(organization_unit.pk) if organization_unit is not None else None
            ),
            "team_id": str(team.pk) if team is not None else None,
        },
        reason=reason,
    )
    return assignment
