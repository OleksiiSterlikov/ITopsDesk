"""Asset inventory read selectors."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.organizations.models import OrganizationUnit, RoleAssignment


def asset_base_queryset() -> QuerySet[Asset]:
    """Return optimized base queryset for asset list/detail screens."""
    return Asset.objects.select_related(
        "category",
        "manufacturer",
        "model",
        "assigned_user",
        "responsible_person",
        "responsible_unit",
        "current_location_room",
        "current_location_room__responsible_unit",
        "current_location_rack",
        "current_location_rack__responsible_unit",
    )


def assets_visible_to_user(user: User | AnonymousUser) -> QuerySet[Asset]:
    """Return assets visible to a user according to Phase 3 policy boundaries."""
    queryset = asset_base_queryset()
    if not isinstance(user, User) or not user.is_authenticated:
        return queryset.none()

    now = timezone.now()
    active_assignments = RoleAssignment.objects.filter(
        user=user,
        is_active=True,
        starts_at__lte=now,
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))

    if active_assignments.filter(
        role__in=[
            RoleAssignment.BusinessRole.ASSET_MANAGER,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
            RoleAssignment.BusinessRole.AUDITOR,
        ],
        scope_type=RoleAssignment.ScopeType.GLOBAL,
    ).exists():
        return queryset

    visibility_filter = Q(assigned_user=user) | Q(responsible_person=user)
    unit_ids = _descendant_unit_ids(
        list(
            active_assignments.filter(
                role__in=[
                    RoleAssignment.BusinessRole.ASSET_MANAGER,
                    RoleAssignment.BusinessRole.AUDITOR,
                ],
                scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
                organization_unit__isnull=False,
            ).values_list("organization_unit_id", flat=True)
        )
    )
    if unit_ids:
        visibility_filter |= (
            Q(responsible_unit_id__in=unit_ids)
            | Q(current_location_room__responsible_unit_id__in=unit_ids)
            | Q(current_location_rack__responsible_unit_id__in=unit_ids)
        )

    return queryset.filter(visibility_filter).distinct()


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
