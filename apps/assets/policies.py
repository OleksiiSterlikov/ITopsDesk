"""Asset inventory authorization policy helpers."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.organizations.models import RoleAssignment
from apps.organizations.policies import has_business_role


def can_access_asset_create(user: User | AnonymousUser) -> bool:
    """Return whether a user can open asset creation workflows."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return _active_asset_roles(user).exists()


def can_create_asset(
    user: User | AnonymousUser,
    *,
    asset_scope: Asset | None = None,
) -> bool:
    """Return whether a user can create an asset in the selected business scope."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return (
        has_business_role(
            user,
            RoleAssignment.BusinessRole.ASSET_MANAGER,
        )
        or has_business_role(
            user,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
        )
        or (
            asset_scope is not None
            and _has_asset_scope(
                user, asset_scope, RoleAssignment.BusinessRole.ASSET_MANAGER
            )
        )
    )


def can_view_asset(user: User | AnonymousUser, asset: Asset) -> bool:
    """Return whether a user can view an asset card."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if asset.assigned_user_id == user.pk or asset.responsible_person_id == user.pk:
        return True
    if _has_asset_scope(user, asset, RoleAssignment.BusinessRole.ASSET_MANAGER):
        return True
    return _has_asset_scope(user, asset, RoleAssignment.BusinessRole.AUDITOR)


def can_manage_asset(user: User | AnonymousUser, asset: Asset) -> bool:
    """Return whether a user can mutate an asset card through services."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True
    return _has_asset_scope(user, asset, RoleAssignment.BusinessRole.ASSET_MANAGER)


def _has_asset_scope(user: User, asset: Asset, role: str) -> bool:
    if has_business_role(user, role):
        return True
    if asset.responsible_unit is not None:
        return has_business_role(user, role, organization_unit=asset.responsible_unit)
    if (
        asset.current_location_room is not None
        and asset.current_location_room.responsible_unit is not None
    ):
        return has_business_role(
            user,
            role,
            organization_unit=asset.current_location_room.responsible_unit,
        )
    if (
        asset.current_location_rack is not None
        and asset.current_location_rack.responsible_unit is not None
    ):
        return has_business_role(
            user,
            role,
            organization_unit=asset.current_location_rack.responsible_unit,
        )
    return False


def _active_asset_roles(user: User) -> QuerySet[RoleAssignment]:
    now = timezone.now()
    return RoleAssignment.objects.filter(
        user=user,
        is_active=True,
        starts_at__lte=now,
        role__in=[
            RoleAssignment.BusinessRole.ASSET_MANAGER,
            RoleAssignment.BusinessRole.SYSTEM_ADMIN,
        ],
    ).filter(Q(ends_at__isnull=True) | Q(ends_at__gt=now))
