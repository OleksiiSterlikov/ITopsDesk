"""Service Desk read selectors."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.organizations.models import OrganizationUnit, RoleAssignment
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

    if _has_global_role(
        active_assignments,
        role=RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
    ):
        return queryset

    visibility_filter = Q(requester=user) | Q(affected_user=user) | Q(assigned_to=user)

    global_queue_roles = [
        RoleAssignment.BusinessRole.TECHNICIAN,
        RoleAssignment.BusinessRole.ENGINEER,
        RoleAssignment.BusinessRole.TEAM_LEAD,
    ]
    if active_assignments.filter(
        role__in=global_queue_roles,
        scope_type=RoleAssignment.ScopeType.GLOBAL,
    ).exists():
        visibility_filter |= Q(queue__isnull=False)

    if _has_global_role(active_assignments, role=RoleAssignment.BusinessRole.TEAM_LEAD):
        visibility_filter |= Q(assigned_team__isnull=False) | Q(
            organization_unit__isnull=False
        )

    queue_team_ids = list(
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
    if queue_team_ids:
        visibility_filter |= Q(queue__team_id__in=queue_team_ids)

    team_lead_team_ids = list(
        active_assignments.filter(
            role=RoleAssignment.BusinessRole.TEAM_LEAD,
            is_active=True,
            scope_type=RoleAssignment.ScopeType.TEAM,
            team__isnull=False,
        ).values_list("team_id", flat=True)
    )
    if team_lead_team_ids:
        visibility_filter |= Q(assigned_team_id__in=team_lead_team_ids)

    unit_ids = _descendant_unit_ids(
        list(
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
    )
    if unit_ids:
        visibility_filter |= (
            Q(queue__organization_unit_id__in=unit_ids)
            | Q(organization_unit_id__in=unit_ids)
            | Q(assigned_team__organization_unit_id__in=unit_ids)
        )

    return queryset.filter(visibility_filter).distinct()


def _has_global_role(
    assignments: QuerySet[RoleAssignment],
    *,
    role: str,
) -> bool:
    return assignments.filter(
        role=role,
        scope_type=RoleAssignment.ScopeType.GLOBAL,
    ).exists()


def _descendant_unit_ids(unit_ids: list[object]) -> list[object]:
    """Return selected organization units and all descendants."""
    if not unit_ids:
        return []

    selected_ids = set(unit_ids)
    units = list(
        OrganizationUnit.objects.filter(is_active=True).values_list("id", "parent_id")
    )
    changed = True
    while changed:
        changed = False
        for unit_id, parent_id in units:
            if parent_id in selected_ids and unit_id not in selected_ids:
                selected_ids.add(unit_id)
                changed = True
    return list(selected_ids)
