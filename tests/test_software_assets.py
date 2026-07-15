from __future__ import annotations

from dataclasses import dataclass
from typing import Any, cast

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.services import assign_role
from apps.service_desk.models import TicketCategory, TicketPriority
from apps.service_desk.services import create_ticket
from apps.software_assets.models import (
    InstallationLifecycleState,
    LicenseAllocation,
    LicenseSecretReference,
    SecretProvider,
    SecretVerificationStatus,
    SoftwareInstallationHistory,
    SoftwareLicense,
    SoftwareLicenseStatus,
    SoftwareLicenseType,
    SoftwareProduct,
    SoftwareTicketLink,
    SoftwareVendor,
)
from apps.software_assets.policies import (
    can_manage_software_license,
    can_open_license_secret_reference,
    can_view_software_license,
)
from apps.software_assets.selectors import (
    license_compliance_rows,
    licenses_visible_to_user,
)
from apps.software_assets.services import (
    allocate_license,
    create_license_entitlement,
    create_license_secret_reference,
    create_software_license,
    create_software_product,
    link_software_to_ticket,
    register_installation,
    remove_installation,
    verify_installation,
    verify_license_secret_reference,
)


@dataclass(frozen=True)
class SoftwareSetup:
    unit: OrganizationUnit
    manager: User
    requester: User
    outsider: User
    vendor: SoftwareVendor
    product: SoftwareProduct


@pytest.fixture
def software_setup() -> SoftwareSetup:
    call_command("seed_software_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    manager = User.objects.create_user(username="software.manager")
    requester = User.objects.create_user(username="software.requester")
    outsider = User.objects.create_user(username="software.outsider")
    assign_role(
        actor=None,
        user=manager,
        role=RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        reason="Global software manager",
    )
    vendor = SoftwareVendor.objects.get(code="MICROSOFT")
    product = SoftwareProduct.objects.get(vendor=vendor, name="Windows Server")
    return SoftwareSetup(
        unit=unit,
        manager=manager,
        requester=requester,
        outsider=outsider,
        vendor=vendor,
        product=product,
    )


def _create_license(
    setup: SoftwareSetup, identifier: str = "LIC-001"
) -> SoftwareLicense:
    return create_software_license(
        actor=setup.manager,
        product=setup.product,
        license_identifier=identifier,
        license_type=SoftwareLicenseType.VOLUME,
        status=SoftwareLicenseStatus.ACTIVE,
        responsible_unit=setup.unit,
        reason="Initial license",
    )


@pytest.mark.django_db
def test_seed_software_reference_data_is_idempotent() -> None:
    call_command("seed_software_reference_data")
    first_vendor_count = SoftwareVendor.objects.count()
    first_product_count = SoftwareProduct.objects.count()

    call_command("seed_software_reference_data")

    assert SoftwareVendor.objects.count() == first_vendor_count
    assert SoftwareProduct.objects.count() == first_product_count
    assert SoftwareProduct.objects.filter(name="Windows Server").exists()


@pytest.mark.django_db
def test_create_product_license_and_secret_reference_records_audit(
    software_setup: SoftwareSetup,
) -> None:
    product = create_software_product(
        actor=software_setup.manager,
        vendor=software_setup.vendor,
        name="SQL Server",
        category="Database",
        reason="Add database product",
    )
    license_record = create_software_license(
        actor=software_setup.manager,
        product=product,
        license_identifier="SQL-2026",
        status=SoftwareLicenseStatus.ACTIVE,
        responsible_unit=software_setup.unit,
    )
    reference = create_license_secret_reference(
        actor=software_setup.manager,
        license_record=license_record,
        provider=SecretProvider.PASSWORD_MANAGER,
        provider_name="KeePassXC",
        external_identifier=(
            "NAS://OSLK/ITOpsDesk-Licenses.kdbx / Software / Microsoft / SQL Server"
        ),
        masked_value="*****-12345",
    )

    assert product.normalized_name == "sql server"
    assert isinstance(reference, LicenseSecretReference)
    assert "SQL-2026" not in reference.external_identifier
    assert AuditEvent.objects.filter(action="software_assets.product.created").exists()
    assert AuditEvent.objects.filter(action="software_assets.license.created").exists()
    assert AuditEvent.objects.filter(
        action="software_assets.license_secret_reference.created"
    ).exists()


@pytest.mark.django_db
def test_verify_secret_reference_records_audit(software_setup: SoftwareSetup) -> None:
    license_record = _create_license(software_setup, identifier="LIC-VERIFY")
    reference = create_license_secret_reference(
        actor=software_setup.manager,
        license_record=license_record,
        external_identifier="NAS://OSLK/ITOpsDesk-Licenses.kdbx / Software / Test",
        masked_value="*****-99999",
    )

    verified = verify_license_secret_reference(
        actor=software_setup.manager,
        reference=reference,
        verification_status=SecretVerificationStatus.VERIFIED,
        notes="Reference opens in KeePassXC.",
    )

    assert verified.verification_status == SecretVerificationStatus.VERIFIED
    assert verified.last_verified_at is not None
    assert AuditEvent.objects.filter(
        action="software_assets.license_secret_reference.verified"
    ).exists()


@pytest.mark.django_db
def test_license_allocation_rejects_over_allocation(
    software_setup: SoftwareSetup,
) -> None:
    license_record = _create_license(software_setup, identifier="LIC-ALLOC")
    entitlement = create_license_entitlement(
        actor=software_setup.manager,
        license_record=license_record,
        quantity=1,
    )

    allocation = allocate_license(
        actor=software_setup.manager,
        entitlement=entitlement,
        allocated_to_user=software_setup.requester,
    )

    assert isinstance(allocation, LicenseAllocation)
    with pytest.raises(ValidationError):
        allocate_license(
            actor=software_setup.manager,
            entitlement=entitlement,
            allocated_to_unit=software_setup.unit,
        )


@pytest.mark.django_db
def test_installation_duplicate_detection_and_removal_history(
    software_setup: SoftwareSetup,
) -> None:
    installation = register_installation(
        actor=software_setup.manager,
        product=software_setup.product,
        target_user=software_setup.requester,
        reason="Manual record",
    )

    with pytest.raises(ValidationError):
        register_installation(
            actor=software_setup.manager,
            product=software_setup.product,
            target_user=software_setup.requester,
        )

    removed = remove_installation(
        actor=software_setup.manager,
        installation=installation,
        reason="Software removed",
    )
    replacement = register_installation(
        actor=software_setup.manager,
        product=software_setup.product,
        target_user=software_setup.requester,
    )

    assert removed.lifecycle_state == InstallationLifecycleState.REMOVED
    assert replacement.pk != installation.pk
    assert SoftwareInstallationHistory.objects.filter(
        installation=installation,
        event_type=SoftwareInstallationHistory.EventType.REMOVED,
    ).exists()


@pytest.mark.django_db
def test_verify_installation_updates_history_and_audit(
    software_setup: SoftwareSetup,
) -> None:
    installation = register_installation(
        actor=software_setup.manager,
        product=software_setup.product,
        target_user=software_setup.requester,
    )

    verified = verify_installation(
        actor=software_setup.manager,
        installation=installation,
        notes="Validated manually.",
    )

    assert verified.lifecycle_state == InstallationLifecycleState.VERIFIED
    assert verified.last_verified_at is not None
    assert AuditEvent.objects.filter(
        action="software_assets.installation.verified"
    ).exists()


@pytest.mark.django_db
def test_license_policies_and_compliance_selector(
    software_setup: SoftwareSetup,
) -> None:
    license_record = _create_license(software_setup, identifier="LIC-SCOPE")
    entitlement = create_license_entitlement(
        actor=software_setup.manager,
        license_record=license_record,
        quantity=3,
    )
    allocate_license(
        actor=software_setup.manager,
        entitlement=entitlement,
        allocated_to_user=software_setup.requester,
    )
    reference = create_license_secret_reference(
        actor=software_setup.manager,
        license_record=license_record,
        external_identifier="NAS://OSLK/ITOpsDesk-Licenses.kdbx / Software / Scope",
    )

    rows = license_compliance_rows(software_setup.manager)

    assert can_manage_software_license(software_setup.manager, license_record)
    assert can_view_software_license(software_setup.manager, license_record)
    assert can_open_license_secret_reference(software_setup.manager, reference)
    assert not can_view_software_license(software_setup.outsider, license_record)
    assert license_record in licenses_visible_to_user(software_setup.manager)
    compliance_row = cast(Any, rows.get(pk=entitlement.pk))
    assert compliance_row.allocated_quantity == 1


@pytest.mark.django_db
def test_link_software_to_ticket_records_audit(software_setup: SoftwareSetup) -> None:
    call_command("seed_service_desk_reference_data")
    ticket = create_ticket(
        actor=software_setup.requester,
        requester=software_setup.requester,
        title="Install server software",
        description="Need approved software installed.",
        category=TicketCategory.objects.get(code="GENERAL"),
        priority=TicketPriority.objects.get(code="NORMAL"),
        organization_unit=software_setup.unit,
    )

    link = link_software_to_ticket(
        actor=software_setup.manager,
        product=software_setup.product,
        ticket=ticket,
    )

    assert isinstance(link, SoftwareTicketLink)
    assert software_setup.product.ticket_links.filter(ticket=ticket).exists()
    assert AuditEvent.objects.filter(
        action="software_assets.ticket_link.created"
    ).exists()
