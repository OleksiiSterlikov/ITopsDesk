"""Software asset management read selectors."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.db.models import Count, Q, QuerySet, Sum
from django.utils import timezone

from apps.accounts.models import User
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.software_assets.models import (
    InstallationLifecycleState,
    LicenseEntitlement,
    SoftwareInstallation,
    SoftwareLicense,
    SoftwareProduct,
)


def product_base_queryset() -> QuerySet[SoftwareProduct]:
    """Return optimized product catalog queryset."""
    return SoftwareProduct.objects.select_related("vendor").prefetch_related(
        "editions",
        "versions",
    )


def products_visible_to_user(user: User | AnonymousUser) -> QuerySet[SoftwareProduct]:
    """Return product catalog entries visible to authenticated users."""
    queryset = product_base_queryset().filter(is_active=True)
    if not isinstance(user, User) or not user.is_authenticated:
        return queryset.none()
    return queryset


def license_base_queryset() -> QuerySet[SoftwareLicense]:
    """Return optimized license queryset."""
    return SoftwareLicense.objects.select_related(
        "product",
        "product__vendor",
        "edition",
        "responsible_unit",
    ).prefetch_related("entitlements", "secret_reference")


def licenses_visible_to_user(user: User | AnonymousUser) -> QuerySet[SoftwareLicense]:
    """Return licenses visible to a user."""
    queryset = license_base_queryset()
    if not isinstance(user, User) or not user.is_authenticated:
        return queryset.none()

    active_assignments = _active_assignments(user)
    if active_assignments.filter(
        role__in=[
            RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
            RoleAssignment.BusinessRole.AUDITOR,
        ],
        scope_type=RoleAssignment.ScopeType.GLOBAL,
    ).exists():
        return queryset

    unit_ids = _descendant_unit_ids(
        list(
            active_assignments.filter(
                role__in=[
                    RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
                    RoleAssignment.BusinessRole.AUDITOR,
                ],
                scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
                organization_unit__isnull=False,
            ).values_list("organization_unit_id", flat=True)
        )
    )
    if not unit_ids:
        return queryset.none()
    return queryset.filter(responsible_unit_id__in=unit_ids)


def installation_base_queryset() -> QuerySet[SoftwareInstallation]:
    """Return optimized installation queryset."""
    return SoftwareInstallation.objects.select_related(
        "product",
        "product__vendor",
        "version",
        "target_asset",
        "target_asset__responsible_unit",
        "target_user",
        "target_unit",
        "target_room",
        "target_room__responsible_unit",
        "target_rack",
        "target_rack__responsible_unit",
        "license_allocation",
        "license_allocation__entitlement__license",
    )


def installations_visible_to_user(
    user: User | AnonymousUser,
) -> QuerySet[SoftwareInstallation]:
    """Return software installations visible to a user."""
    queryset = installation_base_queryset()
    if not isinstance(user, User) or not user.is_authenticated:
        return queryset.none()

    active_assignments = _active_assignments(user)
    if active_assignments.filter(
        role__in=[
            RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
            RoleAssignment.BusinessRole.AUDITOR,
        ],
        scope_type=RoleAssignment.ScopeType.GLOBAL,
    ).exists():
        return queryset

    visibility_filter = Q(target_user=user) | Q(target_asset__assigned_user=user)
    unit_ids = _descendant_unit_ids(
        list(
            active_assignments.filter(
                role__in=[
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
            Q(target_unit_id__in=unit_ids)
            | Q(target_asset__responsible_unit_id__in=unit_ids)
            | Q(target_room__responsible_unit_id__in=unit_ids)
            | Q(target_rack__responsible_unit_id__in=unit_ids)
        )
    return queryset.filter(visibility_filter).distinct()


def license_compliance_rows(
    user: User | AnonymousUser,
) -> QuerySet[LicenseEntitlement]:
    """Return entitlements annotated for basic compliance summaries."""
    visible_license_ids = licenses_visible_to_user(user).values("id")
    return LicenseEntitlement.objects.filter(
        license_id__in=visible_license_ids
    ).annotate(
        allocated_quantity=Sum(
            "allocations__quantity",
            filter=Q(allocations__revoked_at__isnull=True),
            default=0,
        ),
        active_installation_count=Count(
            "allocations__installations",
            filter=~Q(
                allocations__installations__lifecycle_state=InstallationLifecycleState.REMOVED
            ),
            distinct=True,
        ),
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
