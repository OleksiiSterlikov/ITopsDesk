from __future__ import annotations

from dataclasses import dataclass

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command

from apps.accounts.models import User
from apps.assets.models import (
    Asset,
    AssetAssignment,
    AssetCategory,
    AssetIdentifier,
    AssetLifecycleStatus,
    AssetModel,
    AssetMovement,
    AssetStatusHistory,
    Manufacturer,
)
from apps.assets.policies import (
    can_access_asset_create,
    can_create_asset,
    can_manage_asset,
    can_view_asset,
)
from apps.assets.selectors import assets_visible_to_user
from apps.assets.services import (
    AssetAttachmentInput,
    assign_asset,
    attach_asset_file,
    change_asset_status,
    create_asset,
    link_asset_to_ticket,
    move_asset,
)
from apps.audit.models import AuditEvent
from apps.locations.models import Building, Floor, Rack, Room, Site
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.services import assign_role
from apps.service_desk.models import TicketCategory, TicketPriority
from apps.service_desk.services import create_ticket


@dataclass(frozen=True)
class AssetSetup:
    unit: OrganizationUnit
    child_unit: OrganizationUnit
    manager: User
    assigned_user: User
    outsider: User
    category: AssetCategory
    manufacturer: Manufacturer
    model: AssetModel
    room: Room
    other_room: Room
    rack: Rack


@pytest.fixture
def asset_setup() -> AssetSetup:
    call_command("seed_asset_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    child_unit = OrganizationUnit.objects.create(
        code="IT-SD",
        name="Service Desk",
        parent=unit,
    )
    manager = User.objects.create_user(username="asset.manager")
    assigned_user = User.objects.create_user(username="assigned.user")
    outsider = User.objects.create_user(username="asset.outsider")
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
        responsible_unit=child_unit,
    )
    other_room = Room.objects.create(
        floor=floor,
        code="102",
        name="Storage",
        responsible_unit=child_unit,
    )
    rack = Rack.objects.create(
        room=room,
        code="R1",
        name="Rack 1",
        responsible_unit=child_unit,
    )
    category = AssetCategory.objects.get(code="LAPTOP")
    manufacturer = Manufacturer.objects.get(code="DELL")
    model = AssetModel.objects.get(
        category=category,
        manufacturer=manufacturer,
        name="Latitude",
    )
    return AssetSetup(
        unit=unit,
        child_unit=child_unit,
        manager=manager,
        assigned_user=assigned_user,
        outsider=outsider,
        category=category,
        manufacturer=manufacturer,
        model=model,
        room=room,
        other_room=other_room,
        rack=rack,
    )


def _create_asset(
    setup: AssetSetup,
    *,
    inventory_number: str = "INV-001",
    serial_number: str = " SN 001 ",
    assigned_user: User | None = None,
    responsible_unit: OrganizationUnit | None = None,
) -> Asset:
    return create_asset(
        actor=setup.manager,
        category=setup.category,
        manufacturer=setup.manufacturer,
        model=setup.model,
        inventory_number=inventory_number,
        serial_number=serial_number,
        lifecycle_status=AssetLifecycleStatus.IN_STOCK,
        current_location_room=setup.room,
        responsible_unit=responsible_unit or setup.child_unit,
        assigned_user=assigned_user,
        hostname=f"host-{inventory_number.lower()}",
        mac_address=f"AA:BB:CC:{inventory_number[-3:]}",
        ip_address="10.0.0.10",
        reason="Initial asset card",
    )


@pytest.mark.django_db
def test_seed_asset_reference_data_is_idempotent() -> None:
    call_command("seed_asset_reference_data")
    first_category_count = AssetCategory.objects.count()
    first_model_count = AssetModel.objects.count()

    call_command("seed_asset_reference_data")

    assert AssetCategory.objects.count() == first_category_count
    assert AssetModel.objects.count() == first_model_count
    assert AssetCategory.objects.filter(code="LAPTOP").exists()


@pytest.mark.django_db
def test_create_asset_records_identifiers_status_history_and_audit(
    asset_setup: AssetSetup,
) -> None:
    asset = _create_asset(asset_setup)

    assert asset.normalized_serial_number == "SN001"
    assert asset.qr_payload == str(asset.public_id)
    assert AssetStatusHistory.objects.filter(
        asset=asset,
        previous_status="",
        new_status=AssetLifecycleStatus.IN_STOCK,
    ).exists()
    assert AssetIdentifier.objects.filter(
        asset=asset,
        identifier_type=AssetIdentifier.IdentifierType.QR,
        normalized_value=str(asset.public_id).upper(),
    ).exists()
    assert AssetIdentifier.objects.filter(
        asset=asset,
        identifier_type=AssetIdentifier.IdentifierType.INVENTORY,
        normalized_value="INV-001",
    ).exists()
    assert AuditEvent.objects.filter(action="assets.asset.created").exists()


@pytest.mark.django_db
def test_asset_requires_category_specific_inventory_number(
    asset_setup: AssetSetup,
) -> None:
    with pytest.raises(ValidationError):
        create_asset(
            actor=asset_setup.manager,
            category=asset_setup.category,
            manufacturer=asset_setup.manufacturer,
            model=asset_setup.model,
            serial_number="SN-REQUIRED",
        )


@pytest.mark.django_db
def test_assign_asset_records_assignment_movement_status_and_audit(
    asset_setup: AssetSetup,
) -> None:
    asset = _create_asset(asset_setup, inventory_number="INV-ASSIGN")

    assignment = assign_asset(
        actor=asset_setup.manager,
        asset=asset,
        assigned_user=asset_setup.assigned_user,
        responsible_unit=asset_setup.child_unit,
        location_room=asset_setup.room,
        reason="Issued to employee",
    )

    asset.refresh_from_db()
    assert isinstance(assignment, AssetAssignment)
    assert asset.assigned_user == asset_setup.assigned_user
    assert asset.lifecycle_status == AssetLifecycleStatus.IN_USE
    assert AssetMovement.objects.filter(asset=asset).exists()
    assert AssetStatusHistory.objects.filter(
        asset=asset,
        new_status=AssetLifecycleStatus.IN_USE,
    ).exists()
    assert AuditEvent.objects.filter(action="assets.asset.assigned").exists()


@pytest.mark.django_db
def test_move_and_status_services_preserve_history(asset_setup: AssetSetup) -> None:
    asset = _create_asset(asset_setup, inventory_number="INV-MOVE")

    movement = move_asset(
        actor=asset_setup.manager,
        asset=asset,
        to_location_room=asset_setup.other_room,
        reason="Move to storage",
    )
    changed_asset = change_asset_status(
        actor=asset_setup.manager,
        asset=asset,
        new_status=AssetLifecycleStatus.IN_REPAIR,
        reason="Diagnostic required",
    )

    asset.refresh_from_db()
    assert movement.to_location_room == asset_setup.other_room
    assert asset.current_location_room == asset_setup.other_room
    assert changed_asset.lifecycle_status == AssetLifecycleStatus.IN_REPAIR
    assert AuditEvent.objects.filter(action="assets.asset.moved").exists()
    assert AuditEvent.objects.filter(action="assets.asset.status_changed").exists()


@pytest.mark.django_db
def test_attachment_validation_rejects_disallowed_extension(
    asset_setup: AssetSetup,
) -> None:
    asset = _create_asset(asset_setup, inventory_number="INV-ATTACH")
    upload = SimpleUploadedFile(
        "payload.exe",
        b"binary",
        content_type="application/octet-stream",
    )

    with pytest.raises(ValidationError):
        attach_asset_file(
            actor=asset_setup.manager,
            asset=asset,
            attachment=AssetAttachmentInput(
                file=upload,
                original_filename="payload.exe",
                content_type="application/octet-stream",
                size=upload.size or 0,
            ),
        )


@pytest.mark.django_db
def test_asset_policies_and_selector_scope_visibility(asset_setup: AssetSetup) -> None:
    other_unit = OrganizationUnit.objects.create(code="HR", name="Human Resources")
    asset = _create_asset(
        asset_setup,
        inventory_number="INV-SCOPE",
        assigned_user=asset_setup.assigned_user,
        responsible_unit=asset_setup.child_unit,
    )
    assign_role(
        actor=None,
        user=asset_setup.manager,
        role=RoleAssignment.BusinessRole.ASSET_MANAGER,
        scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
        organization_unit=asset_setup.unit,
        reason="Manage parent unit assets",
    )
    out_of_scope_asset = Asset(
        category=asset_setup.category,
        manufacturer=asset_setup.manufacturer,
        responsible_unit=other_unit,
    )

    assert can_view_asset(asset_setup.assigned_user, asset)
    assert not can_manage_asset(asset_setup.assigned_user, asset)
    assert can_view_asset(asset_setup.manager, asset)
    assert can_manage_asset(asset_setup.manager, asset)
    assert can_access_asset_create(asset_setup.manager)
    assert can_create_asset(asset_setup.manager, asset_scope=asset)
    assert not can_create_asset(asset_setup.manager, asset_scope=out_of_scope_asset)
    assert not can_view_asset(asset_setup.outsider, asset)
    assert asset in assets_visible_to_user(asset_setup.manager)
    assert asset in assets_visible_to_user(asset_setup.assigned_user)
    assert list(assets_visible_to_user(asset_setup.outsider)) == []


@pytest.mark.django_db
def test_link_asset_to_ticket_records_link_and_audit(asset_setup: AssetSetup) -> None:
    call_command("seed_service_desk_reference_data")
    asset = _create_asset(asset_setup, inventory_number="INV-TICKET")
    ticket = create_ticket(
        actor=asset_setup.assigned_user,
        requester=asset_setup.assigned_user,
        title="Laptop keyboard issue",
        description="Several keys do not respond.",
        category=TicketCategory.objects.get(code="GENERAL"),
        priority=TicketPriority.objects.get(code="NORMAL"),
        organization_unit=asset_setup.child_unit,
    )

    link = link_asset_to_ticket(
        actor=asset_setup.manager,
        asset=asset,
        ticket=ticket,
    )

    assert link.ticket == ticket
    assert asset.ticket_links.filter(ticket=ticket).exists()
    assert AuditEvent.objects.filter(action="assets.asset.ticket_linked").exists()
