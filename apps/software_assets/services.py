"""Software asset management service functions."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.audit.services import record_audit_event
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket
from apps.software_assets.models import (
    InstallationLifecycleState,
    InstallationSource,
    InstallationType,
    LicenseAllocation,
    LicenseEntitlement,
    LicenseSecretReference,
    SecretProvider,
    SecretVerificationStatus,
    SoftwareEdition,
    SoftwareInstallation,
    SoftwareInstallationHistory,
    SoftwareLicense,
    SoftwareLicenseStatus,
    SoftwareLicenseType,
    SoftwareLicensingModel,
    SoftwareProduct,
    SoftwareTicketLink,
    SoftwareVendor,
    SoftwareVersion,
)


@transaction.atomic
def create_software_product(
    *,
    actor: User | AnonymousUser | None,
    vendor: SoftwareVendor,
    name: str,
    category: str = "",
    purpose: str = "",
    licensing_model: str = SoftwareLicensingModel.COMMERCIAL,
    approval_state: str = "UNKNOWN",
    support_status: str = "UNKNOWN",
    notes: str = "",
    reason: str = "",
) -> SoftwareProduct:
    """Create a software catalog product and audit it."""
    product = SoftwareProduct(
        vendor=vendor,
        name=name,
        category=category,
        purpose=purpose,
        licensing_model=licensing_model,
        approval_state=approval_state,
        support_status=support_status,
        notes=notes,
    )
    product.full_clean()
    product.save()
    record_audit_event(
        actor=actor,
        action="software_assets.product.created",
        object_type="software_assets.SoftwareProduct",
        object_id=str(product.pk),
        new_values=_product_values(product),
        reason=reason,
    )
    return product


@transaction.atomic
def create_software_license(
    *,
    actor: User | AnonymousUser | None,
    product: SoftwareProduct,
    license_identifier: str,
    edition: SoftwareEdition | None = None,
    license_type: str = SoftwareLicenseType.SUBSCRIPTION,
    status: str = SoftwareLicenseStatus.DRAFT,
    valid_from: date | None = None,
    valid_until: date | None = None,
    support_end_date: date | None = None,
    supplier: str = "",
    contract_reference: str = "",
    cost: Decimal | None = None,
    responsible_unit: OrganizationUnit | None = None,
    notes: str = "",
    reason: str = "",
) -> SoftwareLicense:
    """Create a software license container and audit it."""
    license_record = SoftwareLicense(
        product=product,
        edition=edition,
        license_identifier=license_identifier,
        license_type=license_type,
        status=status,
        valid_from=valid_from,
        valid_until=valid_until,
        support_end_date=support_end_date,
        supplier=supplier,
        contract_reference=contract_reference,
        cost=cost,
        responsible_unit=responsible_unit,
        notes=notes,
    )
    license_record.full_clean()
    license_record.save()
    record_audit_event(
        actor=actor,
        action="software_assets.license.created",
        object_type="software_assets.SoftwareLicense",
        object_id=str(license_record.pk),
        new_values=_license_values(license_record),
        reason=reason,
    )
    return license_record


@transaction.atomic
def create_license_secret_reference(
    *,
    actor: User,
    license_record: SoftwareLicense,
    external_identifier: str,
    masked_value: str = "",
    provider: str = SecretProvider.PASSWORD_MANAGER,
    provider_name: str = "KeePassXC",
    responsible_unit: OrganizationUnit | None = None,
    owner_contact: str = "",
    notes: str = "",
) -> LicenseSecretReference:
    """Create an external license secret reference without storing the secret."""
    reference = LicenseSecretReference(
        license=license_record,
        provider=provider,
        provider_name=provider_name,
        external_identifier=external_identifier,
        masked_value=masked_value,
        responsible_unit=responsible_unit or license_record.responsible_unit,
        owner_contact=owner_contact,
        notes=notes,
    )
    reference.full_clean()
    reference.save()
    record_audit_event(
        actor=actor,
        action="software_assets.license_secret_reference.created",
        object_type="software_assets.LicenseSecretReference",
        object_id=str(reference.pk),
        new_values=_secret_reference_values(reference),
    )
    return reference


@transaction.atomic
def verify_license_secret_reference(
    *,
    actor: User,
    reference: LicenseSecretReference,
    verification_status: str = SecretVerificationStatus.VERIFIED,
    notes: str = "",
) -> LicenseSecretReference:
    """Verify whether the external license secret reference is still valid."""
    locked_reference = LicenseSecretReference.objects.select_for_update().get(
        pk=reference.pk
    )
    previous_values = _secret_reference_values(locked_reference)
    locked_reference.verification_status = verification_status
    locked_reference.last_verified_at = timezone.now()
    locked_reference.verified_by = actor
    if notes:
        locked_reference.notes = notes
    locked_reference.full_clean()
    locked_reference.save()
    record_audit_event(
        actor=actor,
        action="software_assets.license_secret_reference.verified",
        object_type="software_assets.LicenseSecretReference",
        object_id=str(locked_reference.pk),
        previous_values=previous_values,
        new_values=_secret_reference_values(locked_reference),
        reason=notes,
    )
    return locked_reference


@transaction.atomic
def create_license_entitlement(
    *,
    actor: User | AnonymousUser | None,
    license_record: SoftwareLicense,
    quantity: int,
    valid_from: date | None = None,
    valid_until: date | None = None,
    notes: str = "",
) -> LicenseEntitlement:
    """Create a purchased or granted entitlement quantity."""
    entitlement = LicenseEntitlement(
        license=license_record,
        quantity=quantity,
        valid_from=valid_from,
        valid_until=valid_until,
        notes=notes,
    )
    entitlement.full_clean()
    entitlement.save()
    record_audit_event(
        actor=actor,
        action="software_assets.license_entitlement.created",
        object_type="software_assets.LicenseEntitlement",
        object_id=str(entitlement.pk),
        new_values={
            "license_id": str(license_record.pk),
            "quantity": quantity,
        },
    )
    return entitlement


@transaction.atomic
def allocate_license(
    *,
    actor: User,
    entitlement: LicenseEntitlement,
    quantity: int = 1,
    allocated_to_asset: Asset | None = None,
    allocated_to_user: User | None = None,
    allocated_to_unit: OrganizationUnit | None = None,
    allocated_to_room: Room | None = None,
    allocated_to_rack: Rack | None = None,
    override_allowed: bool = False,
    override_reason: str = "",
    notes: str = "",
) -> LicenseAllocation:
    """Allocate an entitlement while enforcing over-allocation rules."""
    if override_allowed and not override_reason:
        raise ValidationError(_("Override reason is required."))

    locked_entitlement = LicenseEntitlement.objects.select_for_update().get(
        pk=entitlement.pk
    )
    currently_allocated = (
        locked_entitlement.allocations.filter(revoked_at__isnull=True).aggregate(
            total=Sum("quantity")
        )["total"]
        or 0
    )
    if (
        currently_allocated + quantity > locked_entitlement.quantity
        and not override_allowed
    ):
        raise ValidationError(_("License allocation exceeds entitlement quantity."))

    allocation = LicenseAllocation(
        entitlement=locked_entitlement,
        quantity=quantity,
        allocated_to_asset=allocated_to_asset,
        allocated_to_user=allocated_to_user,
        allocated_to_unit=allocated_to_unit,
        allocated_to_room=allocated_to_room,
        allocated_to_rack=allocated_to_rack,
        allocated_by=actor,
        override_allowed=override_allowed,
        override_reason=override_reason,
        notes=notes,
    )
    allocation.full_clean()
    allocation.save()
    record_audit_event(
        actor=actor,
        action="software_assets.license_allocation.created",
        object_type="software_assets.LicenseAllocation",
        object_id=str(allocation.pk),
        new_values=_allocation_values(allocation),
        reason=override_reason or notes,
    )
    return allocation


@transaction.atomic
def register_installation(
    *,
    actor: User,
    product: SoftwareProduct,
    version: SoftwareVersion | None = None,
    target_asset: Asset | None = None,
    target_user: User | None = None,
    target_unit: OrganizationUnit | None = None,
    target_room: Room | None = None,
    target_rack: Rack | None = None,
    installation_type: str = InstallationType.INSTALLED,
    source: str = InstallationSource.MANUAL,
    lifecycle_state: str = InstallationLifecycleState.INSTALLED,
    license_allocation: LicenseAllocation | None = None,
    installed_at: date | None = None,
    confidence: int = 100,
    verification_notes: str = "",
    reason: str = "",
) -> SoftwareInstallation:
    """Register a software installation and reject active duplicates."""
    if _active_duplicate_installation_exists(
        product=product,
        version=version,
        target_asset=target_asset,
        target_user=target_user,
        target_unit=target_unit,
        target_room=target_room,
        target_rack=target_rack,
    ):
        raise ValidationError(_("Active duplicate software installation exists."))

    installation = SoftwareInstallation(
        product=product,
        version=version,
        target_asset=target_asset,
        target_user=target_user,
        target_unit=target_unit,
        target_room=target_room,
        target_rack=target_rack,
        installation_type=installation_type,
        source=source,
        lifecycle_state=lifecycle_state,
        license_allocation=license_allocation,
        installed_at=installed_at,
        confidence=confidence,
        verification_notes=verification_notes,
        created_by=actor,
    )
    installation.full_clean()
    installation.save()
    _record_installation_history(
        installation=installation,
        actor=actor,
        event_type=SoftwareInstallationHistory.EventType.CREATED,
        new_values=_installation_values(installation),
        reason=reason,
    )
    record_audit_event(
        actor=actor,
        action="software_assets.installation.created",
        object_type="software_assets.SoftwareInstallation",
        object_id=str(installation.pk),
        new_values=_installation_values(installation),
        reason=reason,
    )
    return installation


@transaction.atomic
def verify_installation(
    *,
    actor: User,
    installation: SoftwareInstallation,
    verified_at: date | None = None,
    notes: str = "",
) -> SoftwareInstallation:
    """Mark an installation as verified and preserve history."""
    locked_installation = SoftwareInstallation.objects.select_for_update().get(
        pk=installation.pk
    )
    previous_values = _installation_values(locked_installation)
    locked_installation.lifecycle_state = InstallationLifecycleState.VERIFIED
    locked_installation.last_verified_at = verified_at or timezone.localdate()
    locked_installation.verification_notes = notes
    locked_installation.full_clean()
    locked_installation.save()
    new_values = _installation_values(locked_installation)
    _record_installation_history(
        installation=locked_installation,
        actor=actor,
        event_type=SoftwareInstallationHistory.EventType.VERIFIED,
        previous_values=previous_values,
        new_values=new_values,
        reason=notes,
    )
    record_audit_event(
        actor=actor,
        action="software_assets.installation.verified",
        object_type="software_assets.SoftwareInstallation",
        object_id=str(locked_installation.pk),
        previous_values=previous_values,
        new_values=new_values,
        reason=notes,
    )
    return locked_installation


@transaction.atomic
def remove_installation(
    *,
    actor: User,
    installation: SoftwareInstallation,
    removed_at: date | None = None,
    reason: str = "",
) -> SoftwareInstallation:
    """Close an installation record instead of deleting it."""
    locked_installation = SoftwareInstallation.objects.select_for_update().get(
        pk=installation.pk
    )
    previous_values = _installation_values(locked_installation)
    locked_installation.lifecycle_state = InstallationLifecycleState.REMOVED
    locked_installation.removed_at = removed_at or timezone.localdate()
    locked_installation.full_clean()
    locked_installation.save()
    new_values = _installation_values(locked_installation)
    _record_installation_history(
        installation=locked_installation,
        actor=actor,
        event_type=SoftwareInstallationHistory.EventType.REMOVED,
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    record_audit_event(
        actor=actor,
        action="software_assets.installation.removed",
        object_type="software_assets.SoftwareInstallation",
        object_id=str(locked_installation.pk),
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    return locked_installation


@transaction.atomic
def link_software_to_ticket(
    *,
    actor: User,
    ticket: Ticket,
    product: SoftwareProduct | None = None,
    license_record: SoftwareLicense | None = None,
    installation: SoftwareInstallation | None = None,
    link_type: str = SoftwareTicketLink.LinkType.AFFECTS,
) -> SoftwareTicketLink:
    """Link software records to a Service Desk ticket."""
    link = SoftwareTicketLink(
        product=product,
        license=license_record,
        installation=installation,
        ticket=ticket,
        link_type=link_type,
        created_by=actor,
    )
    link.full_clean()
    link.save()
    record_audit_event(
        actor=actor,
        action="software_assets.ticket_link.created",
        object_type="software_assets.SoftwareTicketLink",
        object_id=str(link.pk),
        new_values={
            "ticket_id": str(ticket.pk),
            "product_id": str(product.pk) if product is not None else None,
            "license_id": str(license_record.pk)
            if license_record is not None
            else None,
            "installation_id": str(installation.pk)
            if installation is not None
            else None,
            "link_type": link_type,
        },
    )
    return link


def _active_duplicate_installation_exists(
    *,
    product: SoftwareProduct,
    version: SoftwareVersion | None,
    target_asset: Asset | None,
    target_user: User | None,
    target_unit: OrganizationUnit | None,
    target_room: Room | None,
    target_rack: Rack | None,
) -> bool:
    return (
        SoftwareInstallation.objects.filter(
            product=product,
            version=version,
            target_asset=target_asset,
            target_user=target_user,
            target_unit=target_unit,
            target_room=target_room,
            target_rack=target_rack,
        )
        .exclude(lifecycle_state=InstallationLifecycleState.REMOVED)
        .exists()
    )


def _record_installation_history(
    *,
    installation: SoftwareInstallation,
    actor: User | AnonymousUser | None,
    event_type: str,
    previous_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    reason: str = "",
) -> SoftwareInstallationHistory:
    return SoftwareInstallationHistory.objects.create(
        installation=installation,
        actor=actor if isinstance(actor, User) and actor.is_authenticated else None,
        event_type=event_type,
        previous_values=previous_values or {},
        new_values=new_values or {},
        reason=reason,
    )


def _product_values(product: SoftwareProduct) -> dict[str, Any]:
    return {
        "vendor_id": str(product.vendor_id),
        "name": product.name,
        "normalized_name": product.normalized_name,
        "licensing_model": product.licensing_model,
        "approval_state": product.approval_state,
        "support_status": product.support_status,
    }


def _license_values(license_record: SoftwareLicense) -> dict[str, Any]:
    return {
        "license_identifier": license_record.license_identifier,
        "product_id": str(license_record.product_id),
        "edition_id": (
            str(license_record.edition_id)
            if license_record.edition_id is not None
            else None
        ),
        "license_type": license_record.license_type,
        "status": license_record.status,
        "valid_until": (
            license_record.valid_until.isoformat()
            if license_record.valid_until is not None
            else None
        ),
        "responsible_unit_id": (
            str(license_record.responsible_unit_id)
            if license_record.responsible_unit_id is not None
            else None
        ),
    }


def _secret_reference_values(reference: LicenseSecretReference) -> dict[str, Any]:
    return {
        "license_id": str(reference.license_id),
        "provider": reference.provider,
        "provider_name": reference.provider_name,
        "external_identifier": reference.external_identifier,
        "masked_value": reference.masked_value,
        "verification_status": reference.verification_status,
        "last_verified_at": (
            reference.last_verified_at.isoformat()
            if reference.last_verified_at is not None
            else None
        ),
    }


def _allocation_values(allocation: LicenseAllocation) -> dict[str, Any]:
    return {
        "entitlement_id": str(allocation.entitlement_id),
        "quantity": allocation.quantity,
        "allocated_to_asset_id": (
            str(allocation.allocated_to_asset_id)
            if allocation.allocated_to_asset_id is not None
            else None
        ),
        "allocated_to_user_id": (
            str(allocation.allocated_to_user_id)
            if allocation.allocated_to_user_id is not None
            else None
        ),
        "allocated_to_unit_id": (
            str(allocation.allocated_to_unit_id)
            if allocation.allocated_to_unit_id is not None
            else None
        ),
        "override_allowed": allocation.override_allowed,
    }


def _installation_values(installation: SoftwareInstallation) -> dict[str, Any]:
    return {
        "product_id": str(installation.product_id),
        "version_id": (
            str(installation.version_id)
            if installation.version_id is not None
            else None
        ),
        "target_asset_id": (
            str(installation.target_asset_id)
            if installation.target_asset_id is not None
            else None
        ),
        "target_user_id": (
            str(installation.target_user_id)
            if installation.target_user_id is not None
            else None
        ),
        "target_unit_id": (
            str(installation.target_unit_id)
            if installation.target_unit_id is not None
            else None
        ),
        "target_room_id": (
            str(installation.target_room_id)
            if installation.target_room_id is not None
            else None
        ),
        "target_rack_id": (
            str(installation.target_rack_id)
            if installation.target_rack_id is not None
            else None
        ),
        "lifecycle_state": installation.lifecycle_state,
        "source": installation.source,
        "license_allocation_id": (
            str(installation.license_allocation_id)
            if installation.license_allocation_id is not None
            else None
        ),
    }
