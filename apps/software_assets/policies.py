"""Software asset management authorization policy helpers."""

from __future__ import annotations

from django.contrib.auth.models import AnonymousUser

from apps.accounts.models import User
from apps.assets.policies import can_view_asset
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.policies import has_business_role
from apps.software_assets.models import (
    LicenseSecretReference,
    SoftwareInstallation,
    SoftwareLicense,
    SoftwareProduct,
)


def can_manage_software_catalog(user: User | AnonymousUser) -> bool:
    """Return whether a user can maintain software catalog records."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return has_business_role(
        user,
        RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
    ) or has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN)


def can_view_software_product(
    user: User | AnonymousUser,
    product: SoftwareProduct,
) -> bool:
    """Return whether a user can view catalog metadata."""
    return isinstance(user, User) and user.is_authenticated and product.is_active


def can_manage_software_license(
    user: User | AnonymousUser,
    license_record: SoftwareLicense | None = None,
    *,
    organization_unit: OrganizationUnit | None = None,
) -> bool:
    """Return whether a user can maintain licenses in scope."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True

    scope_unit = organization_unit
    if license_record is not None:
        scope_unit = license_record.responsible_unit
    return has_business_role(
        user,
        RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        organization_unit=scope_unit,
    )


def can_view_software_license(
    user: User | AnonymousUser,
    license_record: SoftwareLicense,
) -> bool:
    """Return whether a user can view license metadata without unmasked secrets."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if can_manage_software_license(user, license_record):
        return True
    return has_business_role(
        user,
        RoleAssignment.BusinessRole.AUDITOR,
        organization_unit=license_record.responsible_unit,
    )


def can_open_license_secret_reference(
    user: User | AnonymousUser,
    reference: LicenseSecretReference,
) -> bool:
    """Return whether a user can open the external secret reference location."""
    return can_manage_software_license(user, reference.license)


def can_manage_installation(
    user: User | AnonymousUser,
    installation: SoftwareInstallation | None = None,
    *,
    organization_unit: OrganizationUnit | None = None,
) -> bool:
    """Return whether a user can mutate software installations in scope."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SYSTEM_ADMIN):
        return True
    if installation is not None:
        if installation.target_asset is not None and can_view_asset(
            user,
            installation.target_asset,
        ):
            return has_business_role(user, RoleAssignment.BusinessRole.SOFTWARE_MANAGER)
        organization_unit = _installation_unit(installation)
    return has_business_role(
        user,
        RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        organization_unit=organization_unit,
    )


def can_view_installation(
    user: User | AnonymousUser,
    installation: SoftwareInstallation,
) -> bool:
    """Return whether a user can view a software installation."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if can_manage_installation(user, installation):
        return True
    if installation.target_user_id == user.pk:
        return True
    if installation.target_asset is not None and can_view_asset(
        user,
        installation.target_asset,
    ):
        return True
    return has_business_role(
        user,
        RoleAssignment.BusinessRole.AUDITOR,
        organization_unit=_installation_unit(installation),
    )


def _installation_unit(
    installation: SoftwareInstallation,
) -> OrganizationUnit | None:
    if installation.target_unit is not None:
        return installation.target_unit
    if (
        installation.target_asset is not None
        and installation.target_asset.responsible_unit
    ):
        return installation.target_asset.responsible_unit
    if installation.target_room is not None:
        return installation.target_room.responsible_unit
    if installation.target_rack is not None:
        return installation.target_rack.responsible_unit
    return None
