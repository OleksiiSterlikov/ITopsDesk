"""Service Desk read selectors."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.organizations.models import RoleAssignment
from apps.service_desk.models import Ticket


def ticket_base_queryset() -> QuerySet[Ticket]:
    """Return an optimized base queryset for ticket list/detail screens."""
    return Ticket.objects.select_related(
        "requester",
        "affected_user",
        "category",
        "priority",
        "status",
        "queue",
        "queue__team",
        "assigned_team",
        "assigned_to",
        "organization_unit",
        "location_room",
    )


def tickets_visible_to_user(user: User | AnonymousUser) -> QuerySet[Ticket]:
    """Return tickets visible to a user according to Phase 2 policy boundaries."""
    queryset = ticket_base_queryset()
    if not isinstance(user, User) or not user.is_authenticated:
        return queryset.none()

    now = timezone.now()
    active_assignments = RoleAssignment.objects.filter(
        user=user,
        is_active=True,
        starts_at__lte=now,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))

    if active_assignments.filter(
        role=RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
    ).exists():
        return queryset

    team_ids = list(
        active_assignments.filter(
            role__in=[
                RoleAssignment.BusinessRole.TECHNICIAN,
                RoleAssignment.BusinessRole.ENGINEER,
                RoleAssignment.BusinessRole.TEAM_LEAD,
            ],
            is_active=True,
            scope_type=RoleAssignment.ScopeType.TEAM,
            team__isnull=False,
        ).values_list("team_id", flat=True)
    )
    unit_ids = list(
        active_assignments.filter(
            role__in=[
                RoleAssignment.BusinessRole.TEAM_LEAD,
                RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
            ],
            is_active=True,
            scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
            organization_unit__isnull=False,
        ).values_list("organization_unit_id", flat=True)
    )
    return queryset.filter(
        Q(requester=user)
        | Q(affected_user=user)
        | Q(assigned_to=user)
        | Q(queue__team_id__in=team_ids)
        | Q(assigned_team_id__in=team_ids)
        | Q(organization_unit_id__in=unit_ids)
    ).distinct()
