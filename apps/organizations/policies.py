"""Authorization policy helpers for organization-scoped roles."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team


def _active_role_assignments(
    user: User | AnonymousUser,
) -> QuerySet[RoleAssignment]:
    if not isinstance(user, User) or not user.is_authenticated:
        return RoleAssignment.objects.none()

    now = timezone.now()
    return RoleAssignment.objects.filter(
        user=user,
        is_active=True,
        starts_at__lte=now,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))


def has_business_role(
    user: User | AnonymousUser,
    role: str,
    *,
    organization_unit: OrganizationUnit | None = None,
    team: Team | None = None,
) -> bool:
    """Return whether a user has a role in the requested business scope."""
    assignments = _active_role_assignments(user).filter(role=role)

    if assignments.filter(scope_type=RoleAssignment.ScopeType.GLOBAL).exists():
        return True

    if organization_unit is not None:
        unit_ids = organization_unit.self_and_ancestor_ids()
        if assignments.filter(
            scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
            organization_unit_id__in=unit_ids,
        ).exists():
            return True

    if team is not None:
        if assignments.filter(
            scope_type=RoleAssignment.ScopeType.TEAM,
            team=team,
        ).exists():
            return True

        team_unit_ids = team.organization_unit.self_and_ancestor_ids()
        return assignments.filter(
            scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
            organization_unit_id__in=team_unit_ids,
        ).exists()

    return False


def can_manage_organization_unit(
    user: User | AnonymousUser,
    organization_unit: OrganizationUnit,
) -> bool:
    """Policy for maintaining organization reference data."""
    return has_business_role(
        user,
        RoleAssignment.BusinessRole.SYSTEM_ADMIN,
    ) or has_business_role(
        user,
        RoleAssignment.BusinessRole.TEAM_LEAD,
        organization_unit=organization_unit,
    )
