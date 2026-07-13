from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.assets.models import (
    Asset,
    AssetCategory,
    AssetLifecycleStatus,
    AssetModel,
    AssetTicketLink,
    Manufacturer,
)
from apps.assets.services import AssetAttachmentInput, attach_asset_file, create_asset
from apps.audit.models import AuditEvent
from apps.locations.models import Building, Floor, Room, Site
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.services import assign_role
from apps.service_desk.models import TicketCategory, TicketPriority
from apps.service_desk.services import create_ticket


@dataclass(frozen=True)
class AssetViewSetup:
    unit: OrganizationUnit
    manager: User
    requester: User
    outsider: User
    category: AssetCategory
    manufacturer: Manufacturer
    model: AssetModel
    room: Room
    other_room: Room


@pytest.fixture
def asset_view_setup() -> AssetViewSetup:
    call_command("seed_asset_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    manager = User.objects.create_user(username="asset.view.manager")
    requester = User.objects.create_user(username="asset.view.requester")
    outsider = User.objects.create_user(username="asset.view.outsider")
    site = Site.objects.create(code="HQ", name="Headquarters", responsible_unit=unit)
    building = Building.objects.create(site=site, code="A", name="Main Building")
    floor = Floor.objects.create(
        building=building,
        code="01",
        name="First Floor",
        level=1,
    )
    room = Room.objects.create(
        floor=floor,
        code="101",
        name="Helpdesk",
        responsible_unit=unit,
    )
    other_room = Room.objects.create(
        floor=floor,
        code="102",
        name="Storage",
        responsible_unit=unit,
    )
    category = AssetCategory.objects.get(code="LAPTOP")
    manufacturer = Manufacturer.objects.get(code="DELL")
    model = AssetModel.objects.get(
        category=category,
        manufacturer=manufacturer,
        name="Latitude",
    )
    assign_role(
        actor=None,
        user=manager,
        role=RoleAssignment.BusinessRole.ASSET_MANAGER,
        reason="Manage assets",
    )
    return AssetViewSetup(
        unit=unit,
        manager=manager,
        requester=requester,
        outsider=outsider,
        category=category,
        manufacturer=manufacturer,
        model=model,
        room=room,
        other_room=other_room,
    )


def _create_asset(
    setup: AssetViewSetup,
    *,
    inventory_number: str = "UI-001",
    assigned_user: User | None = None,
) -> Asset:
    return create_asset(
        actor=setup.manager,
        category=setup.category,
        manufacturer=setup.manufacturer,
        model=setup.model,
        inventory_number=inventory_number,
        serial_number=f"SN-{inventory_number}",
        lifecycle_status=AssetLifecycleStatus.IN_STOCK,
        current_location_room=setup.room,
        responsible_unit=setup.unit,
        assigned_user=assigned_user,
        reason="Create asset for view test",
    )


@pytest.mark.django_db
def test_asset_views_redirect_to_login(client: Client) -> None:
    response = client.get(reverse("assets:asset_list"))
    login_response = client.get(reverse("login"))

    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/login/")
    assert login_response.status_code == 200


@pytest.mark.django_db
def test_asset_list_shows_only_visible_assets(
    client: Client,
    asset_view_setup: AssetViewSetup,
) -> None:
    asset = _create_asset(
        asset_view_setup,
        inventory_number="UI-VISIBLE",
        assigned_user=asset_view_setup.requester,
    )

    client.force_login(asset_view_setup.requester)
    requester_response = client.get(reverse("assets:asset_list"))

    client.force_login(asset_view_setup.outsider)
    outsider_response = client.get(reverse("assets:asset_list"))

    assert requester_response.status_code == 200
    assert asset.inventory_number.encode() in requester_response.content
    assert outsider_response.status_code == 200
    assert asset.inventory_number.encode() not in outsider_response.content


@pytest.mark.django_db
def test_asset_create_view_uses_service_layer(
    client: Client,
    asset_view_setup: AssetViewSetup,
) -> None:
    client.force_login(asset_view_setup.manager)

    response = client.post(
        reverse("assets:asset_create"),
        data={
            "inventory_number": "UI-CREATE",
            "serial_number": "SN-UI-CREATE",
            "category": str(asset_view_setup.category.pk),
            "manufacturer": str(asset_view_setup.manufacturer.pk),
            "model": str(asset_view_setup.model.pk),
            "lifecycle_status": AssetLifecycleStatus.IN_STOCK,
            "condition": "GOOD",
            "current_location_room": str(asset_view_setup.room.pk),
            "responsible_unit": str(asset_view_setup.unit.pk),
        },
    )

    asset = Asset.objects.get(inventory_number="UI-CREATE")
    assert response.status_code == 302
    assert response["Location"] == reverse("assets:asset_detail", args=[asset.pk])
    assert asset.status_history.filter(
        new_status=AssetLifecycleStatus.IN_STOCK
    ).exists()
    assert AuditEvent.objects.filter(action="assets.asset.created").exists()


@pytest.mark.django_db
def test_asset_detail_denies_invisible_asset(
    client: Client,
    asset_view_setup: AssetViewSetup,
) -> None:
    asset = _create_asset(asset_view_setup, inventory_number="UI-HIDDEN")
    client.force_login(asset_view_setup.outsider)

    response = client.get(reverse("assets:asset_detail", args=[asset.pk]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_asset_workflow_views_use_permissions(
    client: Client,
    asset_view_setup: AssetViewSetup,
) -> None:
    asset = _create_asset(asset_view_setup, inventory_number="UI-WORKFLOW")
    client.force_login(asset_view_setup.manager)

    assign_response = client.post(
        reverse("assets:asset_assign", args=[asset.pk]),
        data={
            "assigned_user": str(asset_view_setup.requester.pk),
            "responsible_unit": str(asset_view_setup.unit.pk),
            "location_room": str(asset_view_setup.room.pk),
            "reason": "Issue device",
        },
    )
    move_response = client.post(
        reverse("assets:asset_move", args=[asset.pk]),
        data={
            "to_location_room": str(asset_view_setup.other_room.pk),
            "reason": "Move to storage",
        },
    )
    status_response = client.post(
        reverse("assets:asset_status_change", args=[asset.pk]),
        data={
            "new_status": AssetLifecycleStatus.IN_REPAIR,
            "reason": "Repair required",
        },
    )

    asset.refresh_from_db()
    assert assign_response.status_code == 302
    assert move_response.status_code == 302
    assert status_response.status_code == 302
    assert asset.assigned_user == asset_view_setup.requester
    assert asset.current_location_room == asset_view_setup.other_room
    assert asset.lifecycle_status == AssetLifecycleStatus.IN_REPAIR
    assert asset.movements.count() == 2
    assert asset.status_history.filter(
        new_status=AssetLifecycleStatus.IN_REPAIR
    ).exists()


@pytest.mark.django_db
def test_asset_attachment_download_is_protected(
    client: Client,
    asset_view_setup: AssetViewSetup,
    tmp_path: Path,
    settings: Any,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    asset = _create_asset(
        asset_view_setup,
        inventory_number="UI-ATTACH",
        assigned_user=asset_view_setup.requester,
    )
    upload = SimpleUploadedFile("note.txt", b"hello", content_type="text/plain")
    attachment = attach_asset_file(
        actor=asset_view_setup.manager,
        asset=asset,
        attachment=AssetAttachmentInput(
            file=upload,
            original_filename="note.txt",
            content_type="text/plain",
            size=upload.size or 0,
        ),
    )
    url = reverse("assets:asset_attachment_download", args=[asset.pk, attachment.pk])

    client.force_login(asset_view_setup.requester)
    allowed_response = client.get(url)

    client.force_login(asset_view_setup.outsider)
    denied_response = client.get(url)

    assert allowed_response.status_code == 200
    assert "attachment" in allowed_response["Content-Disposition"]
    assert denied_response.status_code == 403


@pytest.mark.django_db
def test_asset_ticket_link_view_uses_visible_ticket(
    client: Client,
    asset_view_setup: AssetViewSetup,
) -> None:
    call_command("seed_service_desk_reference_data")
    asset = _create_asset(asset_view_setup, inventory_number="UI-TICKET")
    ticket = create_ticket(
        actor=asset_view_setup.manager,
        requester=asset_view_setup.manager,
        title="Device replacement",
        description="Link asset to the request.",
        category=TicketCategory.objects.get(code="GENERAL"),
        priority=TicketPriority.objects.get(code="NORMAL"),
        organization_unit=asset_view_setup.unit,
    )
    client.force_login(asset_view_setup.manager)

    response = client.post(
        reverse("assets:asset_ticket_link", args=[asset.pk]),
        data={
            "ticket": str(ticket.pk),
            "link_type": AssetTicketLink.LinkType.AFFECTS,
        },
    )

    assert response.status_code == 302
    assert asset.ticket_links.filter(ticket=ticket).exists()
