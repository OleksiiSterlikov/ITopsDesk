"""Work management read selectors."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.service_desk.selectors import tickets_visible_to_user
from apps.work_management.models import WorkLog, WorkOrder


def work_order_base_queryset() -> QuerySet[WorkOrder]:
    """Return optimized work order queryset."""
    return WorkOrder.objects.select_related(
        "work_type",
        "ticket",
        "ticket__status",
        "organization_unit",
        "target_room",
        "target_room__responsible_unit",
        "target_rack",
        "target_rack__responsible_unit",
        "created_by",
        "completed_by",
    ).prefetch_related(
        "related_assets",
        "assignments",
        "assignments__assigned_to",
        "assignments__assigned_team",
    )


def work_orders_visible_to_user(user: User | AnonymousUser) -> QuerySet[WorkOrder]:
    """Return work orders visible to a user."""
    queryset = work_order_base_queryset()
    if not isinstance(user, User) or not user.is_authenticated:
        return queryset.none()

    active_assignments = _active_assignments(user)
    if active_assignments.filter(
        role__in=[
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
            RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
            RoleAssignment.BusinessRole.AUDITOR,
        ],
        scope_type=RoleAssignment.ScopeType.GLOBAL,
    ).exists():
        return queryset

    visibility_filter = (
        Q(created_by=user)
        | Q(assignments__assigned_to=user, assignments__unassigned_at__isnull=True)
        | Q(related_assets__assigned_user=user)
        | Q(related_assets__responsible_person=user)
        | Q(ticket_id__in=tickets_visible_to_user(user).values("id"))
    )

    team_ids = list(
        active_assignments.filter(
            role__in=[
                RoleAssignment.BusinessRole.TECHNICIAN,
                RoleAssignment.BusinessRole.ENGINEER,
                RoleAssignment.BusinessRole.TEAM_LEAD,
            ],
            scope_type=RoleAssignment.ScopeType.TEAM,
            team__isnull=False,
        ).values_list("team_id", flat=True)
    )
    if team_ids:
        visibility_filter |= Q(
            assignments__assigned_team_id__in=team_ids,
            assignments__unassigned_at__isnull=True,
        )

    unit_ids = _descendant_unit_ids(
        list(
            active_assignments.filter(
                role__in=[
                    RoleAssignment.BusinessRole.TECHNICIAN,
                    RoleAssignment.BusinessRole.ENGINEER,
                    RoleAssignment.BusinessRole.TEAM_LEAD,
                    RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
                    RoleAssignment.BusinessRole.ASSET_MANAGER,
                    RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
                    RoleAssignment.BusinessRole.AUDITOR,
                ],
                scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
                organization_unit__isnull=False,
            ).values_list("organization_unit_id", flat=True)
        )
    )
    if unit_ids:
        visibility_filter |= (
            Q(organization_unit_id__in=unit_ids)
            | Q(ticket__organization_unit_id__in=unit_ids)
            | Q(target_room__responsible_unit_id__in=unit_ids)
            | Q(target_rack__responsible_unit_id__in=unit_ids)
            | Q(related_assets__responsible_unit_id__in=unit_ids)
        )
    return queryset.filter(visibility_filter).distinct()


def work_log_base_queryset() -> QuerySet[WorkLog]:
    """Return optimized work log queryset."""
    return WorkLog.objects.select_related(
        "work_order",
        "work_order__work_type",
        "ticket",
        "author",
        "location_room",
        "location_rack",
        "amended_log",
    ).prefetch_related("related_assets", "material_usages")


def work_logs_visible_to_user(user: User | AnonymousUser) -> QuerySet[WorkLog]:
    """Return work logs visible to a user."""
    queryset = work_log_base_queryset()
    if not isinstance(user, User) or not user.is_authenticated:
        return queryset.none()
    return queryset.filter(
        Q(author=user)
        | Q(work_order_id__in=work_orders_visible_to_user(user).values("id"))
        | Q(ticket_id__in=tickets_visible_to_user(user).values("id"))
    ).distinct()


def technician_workload_rows(user: User | AnonymousUser) -> QuerySet[Any]:
    """Return visible active work orders grouped by assigned technician."""
    return (
        work_orders_visible_to_user(user)
        .exclude(status__in=["COMPLETED", "CANCELLED"])
        .values(
            "assignments__assigned_to",
            "assignments__assigned_to__username",
        )
        .annotate(active_work_order_count=Count("id", distinct=True))
        .order_by("assignments__assigned_to__username")
    )


def _active_assignments(user: User) -> QuerySet[RoleAssignment]:
    now = timezone.now()
    return RoleAssignment.objects.filter(
        user=user,
        is_active=True,
        starts_at__lte=now,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))


def _descendant_unit_ids(unit_ids: list[object]) -> list[object]:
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
