from __future__ import annotations

from dataclasses import dataclass

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.services import assign_role
from apps.service_desk.models import Ticket, TicketCategory, TicketPriority
from apps.service_desk.services import create_ticket
from apps.software_assets.models import (
    InstallationLifecycleState,
    LicenseSecretReference,
    SoftwareLicense,
    SoftwareLicenseStatus,
    SoftwareLicenseType,
    SoftwareProduct,
    SoftwareTicketLink,
    SoftwareVendor,
)
from apps.software_assets.services import create_software_product


@dataclass(frozen=True)
class SoftwareViewSetup:
    unit: OrganizationUnit
    manager: User
    requester: User
    outsider: User
    vendor: SoftwareVendor
    product: SoftwareProduct


@pytest.fixture
def software_view_setup() -> SoftwareViewSetup:
    call_command("seed_software_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    manager = User.objects.create_user(username="software.view.manager")
    requester = User.objects.create_user(username="software.view.requester")
    outsider = User.objects.create_user(username="software.view.outsider")
    assign_role(
        actor=None,
        user=manager,
        role=RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        reason="Software manager",
    )
    vendor = SoftwareVendor.objects.get(code="MICROSOFT")
    product = SoftwareProduct.objects.get(vendor=vendor, name="Windows Server")
    return SoftwareViewSetup(
        unit=unit,
        manager=manager,
        requester=requester,
        outsider=outsider,
        vendor=vendor,
        product=product,
    )


@pytest.mark.django_db
def test_software_views_redirect_to_login(client: Client) -> None:
    response = client.get(reverse("software_assets:product_list"))

    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/login/")


@pytest.mark.django_db
def test_product_list_shows_visible_catalog(
    client: Client,
    software_view_setup: SoftwareViewSetup,
) -> None:
    client.force_login(software_view_setup.requester)

    response = client.get(reverse("software_assets:product_list"))

    assert response.status_code == 200
    assert software_view_setup.product.name.encode() in response.content


@pytest.mark.django_db
def test_product_create_view_uses_service_layer(
    client: Client,
    software_view_setup: SoftwareViewSetup,
) -> None:
    client.force_login(software_view_setup.manager)

    response = client.post(
        reverse("software_assets:product_create"),
        data={
            "vendor": str(software_view_setup.vendor.pk),
            "name": "SQL Server",
            "category": "Database",
            "purpose": "Database platform",
            "licensing_model": "COMMERCIAL",
            "approval_state": "APPROVED",
            "support_status": "SUPPORTED",
            "notes": "",
        },
    )

    product = SoftwareProduct.objects.get(name="SQL Server")
    assert response.status_code == 302
    assert response["Location"] == reverse(
        "software_assets:product_detail",
        args=[product.pk],
    )
    assert AuditEvent.objects.filter(action="software_assets.product.created").exists()


@pytest.mark.django_db
def test_license_and_secret_reference_views(
    client: Client,
    software_view_setup: SoftwareViewSetup,
) -> None:
    client.force_login(software_view_setup.manager)

    license_response = client.post(
        reverse(
            "software_assets:license_create", args=[software_view_setup.product.pk]
        ),
        data={
            "license_identifier": "VIEW-LIC-001",
            "license_type": SoftwareLicenseType.VOLUME,
            "status": SoftwareLicenseStatus.ACTIVE,
            "responsible_unit": str(software_view_setup.unit.pk),
        },
    )
    license_record = SoftwareLicense.objects.get(license_identifier="VIEW-LIC-001")
    secret_response = client.post(
        reverse("software_assets:secret_reference_create", args=[license_record.pk]),
        data={
            "provider": "PASSWORD_MANAGER",
            "provider_name": "KeePassXC",
            "external_identifier": (
                "NAS://OSLK/ITOpsDesk-Licenses.kdbx / Software / View"
            ),
            "masked_value": "*****-11111",
            "responsible_unit": str(software_view_setup.unit.pk),
            "owner_contact": "OSLK-admin",
            "notes": "",
        },
    )

    assert license_response.status_code == 302
    assert secret_response.status_code == 302
    assert LicenseSecretReference.objects.filter(license=license_record).exists()


@pytest.mark.django_db
def test_installation_workflow_views(
    client: Client,
    software_view_setup: SoftwareViewSetup,
) -> None:
    client.force_login(software_view_setup.manager)

    create_response = client.post(
        reverse(
            "software_assets:installation_create",
            args=[software_view_setup.product.pk],
        ),
        data={
            "target_user": str(software_view_setup.requester.pk),
            "installation_type": "INSTALLED",
            "source": "MANUAL",
            "lifecycle_state": InstallationLifecycleState.INSTALLED,
            "confidence": "100",
            "verification_notes": "Manual registration",
        },
    )
    installation = software_view_setup.product.installations.get()
    verify_response = client.post(
        reverse("software_assets:installation_verify", args=[installation.pk]),
        data={"notes": "Checked."},
    )
    remove_response = client.post(
        reverse("software_assets:installation_remove", args=[installation.pk]),
        data={"reason": "Removed from workstation."},
    )

    installation.refresh_from_db()
    assert create_response.status_code == 302
    assert verify_response.status_code == 302
    assert remove_response.status_code == 302
    assert installation.lifecycle_state == InstallationLifecycleState.REMOVED


@pytest.mark.django_db
def test_product_ticket_link_view(
    client: Client,
    software_view_setup: SoftwareViewSetup,
) -> None:
    call_command("seed_service_desk_reference_data")
    ticket = create_ticket(
        actor=software_view_setup.manager,
        requester=software_view_setup.manager,
        title="Software request",
        description="Need product linked.",
        category=TicketCategory.objects.get(code="GENERAL"),
        priority=TicketPriority.objects.get(code="NORMAL"),
        organization_unit=software_view_setup.unit,
    )
    client.force_login(software_view_setup.manager)

    response = client.post(
        reverse(
            "software_assets:product_ticket_link", args=[software_view_setup.product.pk]
        ),
        data={
            "ticket": str(ticket.pk),
            "link_type": SoftwareTicketLink.LinkType.AFFECTS,
        },
    )

    assert response.status_code == 302
    assert isinstance(ticket, Ticket)
    assert software_view_setup.product.ticket_links.filter(ticket=ticket).exists()


@pytest.mark.django_db
def test_software_manager_required_for_create_view(
    client: Client,
    software_view_setup: SoftwareViewSetup,
) -> None:
    create_software_product(
        actor=software_view_setup.manager,
        vendor=software_view_setup.vendor,
        name="Restricted Product",
    )
    client.force_login(software_view_setup.outsider)

    response = client.post(
        reverse("software_assets:product_create"),
        data={
            "vendor": str(software_view_setup.vendor.pk),
            "name": "Should Fail",
            "licensing_model": "COMMERCIAL",
            "approval_state": "UNKNOWN",
            "support_status": "UNKNOWN",
        },
    )

    assert response.status_code == 403
