"""Asset inventory service functions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.core.files.base import File
from django.db import transaction
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.assets.models import (
    Asset,
    AssetAssignment,
    AssetAttachment,
    AssetCategory,
    AssetIdentifier,
    AssetLifecycleStatus,
    AssetModel,
    AssetMovement,
    AssetStatusHistory,
    AssetTicketLink,
    Manufacturer,
)
from apps.audit.services import record_audit_event
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket


@dataclass(frozen=True)
class AssetAttachmentInput:
    """Validated attachment input for asset services."""

    file: File
    original_filename: str
    content_type: str
    size: int


@transaction.atomic
def create_asset(
    *,
    actor: User | AnonymousUser | None,
    category: AssetCategory,
    manufacturer: Manufacturer,
    model: AssetModel | None = None,
    inventory_number: str | None = None,
    serial_number: str = "",
    lifecycle_status: str = AssetLifecycleStatus.DRAFT,
    condition: str = "UNKNOWN",
    current_location_room: Room | None = None,
    current_location_rack: Rack | None = None,
    responsible_person: User | None = None,
    responsible_unit: OrganizationUnit | None = None,
    assigned_user: User | None = None,
    acquisition_date: date | None = None,
    commissioning_date: date | None = None,
    warranty_end_date: date | None = None,
    purchase_cost: Decimal | None = None,
    hostname: str = "",
    mac_address: str = "",
    ip_address: str | None = None,
    notes: str = "",
    reason: str = "",
) -> Asset:
    """Create an asset card with initial identifiers, status history and audit."""
    asset = Asset(
        category=category,
        manufacturer=manufacturer,
        model=model,
        inventory_number=inventory_number or "",
        serial_number=serial_number,
        lifecycle_status=lifecycle_status,
        condition=condition,
        current_location_room=current_location_room,
        current_location_rack=current_location_rack,
        responsible_person=responsible_person,
        responsible_unit=responsible_unit,
        assigned_user=assigned_user,
        acquisition_date=acquisition_date,
        commissioning_date=commissioning_date,
        warranty_end_date=warranty_end_date,
        purchase_cost=purchase_cost,
        hostname=hostname,
        mac_address=mac_address,
        ip_address=ip_address,
        notes=notes,
    )
    asset.full_clean()
    asset.save()
    _sync_core_identifiers(asset)
    AssetStatusHistory.objects.create(
        asset=asset,
        changed_by=_normalized_actor(actor),
        previous_status="",
        new_status=lifecycle_status,
        reason=reason,
    )
    record_audit_event(
        actor=actor,
        action="assets.asset.created",
        object_type="assets.Asset",
        object_id=str(asset.pk),
        new_values=_asset_audit_values(asset),
        reason=reason,
    )
    return asset


@transaction.atomic
def assign_asset(
    *,
    actor: User,
    asset: Asset,
    assigned_user: User | None = None,
    responsible_person: User | None = None,
    responsible_unit: OrganizationUnit | None = None,
    location_room: Room | None = None,
    location_rack: Rack | None = None,
    reason: str = "",
) -> AssetAssignment:
    """Assign asset responsibility/location and preserve history."""
    if not any(
        [
            assigned_user,
            responsible_person,
            responsible_unit,
            location_room,
            location_rack,
        ]
    ):
        raise ValidationError(_("At least one assignment target is required."))

    locked_asset = Asset.objects.select_for_update().get(pk=asset.pk)
    previous_values = _asset_assignment_values(locked_asset)
    assignment = AssetAssignment.objects.create(
        asset=locked_asset,
        assigned_by=actor,
        assigned_user=assigned_user,
        responsible_person=responsible_person,
        responsible_unit=responsible_unit,
        location_room=location_room,
        location_rack=location_rack,
        reason=reason,
    )
    movement_needed = _movement_or_assignee_changed(
        locked_asset,
        assigned_user=assigned_user,
        location_room=location_room,
        location_rack=location_rack,
    )

    if movement_needed:
        AssetMovement.objects.create(
            asset=locked_asset,
            moved_by=actor,
            from_location_room=locked_asset.current_location_room,
            to_location_room=location_room,
            from_location_rack=locked_asset.current_location_rack,
            to_location_rack=location_rack,
            from_assigned_user=locked_asset.assigned_user,
            to_assigned_user=assigned_user,
            reason=reason,
        )

    locked_asset.assigned_user = assigned_user
    locked_asset.responsible_person = responsible_person
    locked_asset.responsible_unit = responsible_unit
    locked_asset.current_location_room = location_room
    locked_asset.current_location_rack = location_rack
    if assigned_user is not None and locked_asset.lifecycle_status in {
        AssetLifecycleStatus.DRAFT,
        AssetLifecycleStatus.IN_STOCK,
        AssetLifecycleStatus.RESERVED,
    }:
        previous_status = locked_asset.lifecycle_status
        locked_asset.lifecycle_status = AssetLifecycleStatus.IN_USE
        AssetStatusHistory.objects.create(
            asset=locked_asset,
            changed_by=actor,
            previous_status=previous_status,
            new_status=AssetLifecycleStatus.IN_USE,
            reason=reason,
        )
    locked_asset.full_clean()
    locked_asset.save()

    new_values = _asset_assignment_values(locked_asset)
    record_audit_event(
        actor=actor,
        action="assets.asset.assigned",
        object_type="assets.Asset",
        object_id=str(locked_asset.pk),
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    return assignment


@transaction.atomic
def move_asset(
    *,
    actor: User,
    asset: Asset,
    to_location_room: Room | None = None,
    to_location_rack: Rack | None = None,
    reason: str = "",
) -> AssetMovement:
    """Move an asset and preserve movement history."""
    if to_location_room is None and to_location_rack is None:
        raise ValidationError(_("Target location is required."))

    locked_asset = Asset.objects.select_for_update().get(pk=asset.pk)
    previous_values = _asset_assignment_values(locked_asset)
    movement = AssetMovement.objects.create(
        asset=locked_asset,
        moved_by=actor,
        from_location_room=locked_asset.current_location_room,
        to_location_room=to_location_room,
        from_location_rack=locked_asset.current_location_rack,
        to_location_rack=to_location_rack,
        from_assigned_user=locked_asset.assigned_user,
        to_assigned_user=locked_asset.assigned_user,
        reason=reason,
    )
    locked_asset.current_location_room = to_location_room
    locked_asset.current_location_rack = to_location_rack
    locked_asset.full_clean()
    locked_asset.save()
    new_values = _asset_assignment_values(locked_asset)
    record_audit_event(
        actor=actor,
        action="assets.asset.moved",
        object_type="assets.Asset",
        object_id=str(locked_asset.pk),
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    return movement


@transaction.atomic
def change_asset_status(
    *,
    actor: User,
    asset: Asset,
    new_status: str,
    reason: str,
) -> Asset:
    """Change asset lifecycle status and preserve status history."""
    locked_asset = Asset.objects.select_for_update().get(pk=asset.pk)
    previous_status = locked_asset.lifecycle_status
    if previous_status == new_status:
        return locked_asset

    locked_asset.lifecycle_status = new_status
    locked_asset.full_clean()
    locked_asset.save(update_fields=["lifecycle_status", "updated_at"])
    AssetStatusHistory.objects.create(
        asset=locked_asset,
        changed_by=actor,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
    )
    record_audit_event(
        actor=actor,
        action="assets.asset.status_changed",
        object_type="assets.Asset",
        object_id=str(locked_asset.pk),
        previous_values={"lifecycle_status": previous_status},
        new_values={"lifecycle_status": new_status},
        reason=reason,
    )
    return locked_asset


@transaction.atomic
def attach_asset_file(
    *,
    actor: User,
    asset: Asset,
    attachment: AssetAttachmentInput,
) -> AssetAttachment:
    """Attach a protected file to an asset."""
    asset_attachment = AssetAttachment(
        asset=asset,
        uploaded_by=actor,
        file=attachment.file,
        original_filename=attachment.original_filename,
        content_type=attachment.content_type,
        size=attachment.size,
    )
    asset_attachment.full_clean()
    asset_attachment.save()
    record_audit_event(
        actor=actor,
        action="assets.asset.attachment_added",
        object_type="assets.Asset",
        object_id=str(asset.pk),
        new_values={
            "attachment_id": str(asset_attachment.pk),
            "filename": asset_attachment.original_filename,
        },
    )
    return asset_attachment


@transaction.atomic
def link_asset_to_ticket(
    *,
    actor: User,
    asset: Asset,
    ticket: Ticket,
    link_type: str = AssetTicketLink.LinkType.AFFECTS,
) -> AssetTicketLink:
    """Link an asset to a Service Desk ticket."""
    link = AssetTicketLink.objects.create(
        asset=asset,
        ticket=ticket,
        link_type=link_type,
        created_by=actor,
    )
    record_audit_event(
        actor=actor,
        action="assets.asset.ticket_linked",
        object_type="assets.Asset",
        object_id=str(asset.pk),
        new_values={
            "ticket_id": str(ticket.pk),
            "ticket_number": ticket.number,
            "link_type": link_type,
        },
    )
    return link


def _normalized_actor(actor: User | AnonymousUser | None) -> User | None:
    return actor if isinstance(actor, User) and actor.is_authenticated else None


def _sync_core_identifiers(asset: Asset) -> None:
    identifier_values = [
        (
            AssetIdentifier.IdentifierType.QR,
            asset.qr_payload,
            True,
        ),
        (
            AssetIdentifier.IdentifierType.INVENTORY,
            asset.inventory_number or "",
            True,
        ),
        (
            AssetIdentifier.IdentifierType.SERIAL,
            asset.serial_number,
            True,
        ),
        (
            AssetIdentifier.IdentifierType.HOSTNAME,
            asset.hostname,
            False,
        ),
        (
            AssetIdentifier.IdentifierType.MAC,
            asset.mac_address,
            False,
        ),
        (
            AssetIdentifier.IdentifierType.IP,
            asset.ip_address or "",
            False,
        ),
    ]
    for identifier_type, value, is_primary in identifier_values:
        if not value:
            continue
        identifier = AssetIdentifier(
            asset=asset,
            identifier_type=identifier_type,
            value=value,
            is_primary=is_primary,
        )
        identifier.full_clean()
        identifier.save()


def _asset_audit_values(asset: Asset) -> dict[str, Any]:
    return {
        "public_id": str(asset.public_id),
        "inventory_number": asset.inventory_number,
        "serial_number": asset.serial_number,
        "category_id": str(asset.category_id),
        "manufacturer_id": str(asset.manufacturer_id),
        "model_id": str(asset.model_id) if asset.model_id is not None else None,
        "lifecycle_status": asset.lifecycle_status,
        "condition": asset.condition,
        "responsible_unit_id": (
            str(asset.responsible_unit_id)
            if asset.responsible_unit_id is not None
            else None
        ),
        "assigned_user_id": (
            str(asset.assigned_user_id) if asset.assigned_user_id is not None else None
        ),
        "current_location_room_id": (
            str(asset.current_location_room_id)
            if asset.current_location_room_id is not None
            else None
        ),
        "current_location_rack_id": (
            str(asset.current_location_rack_id)
            if asset.current_location_rack_id is not None
            else None
        ),
    }


def _asset_assignment_values(asset: Asset) -> dict[str, str | None]:
    return {
        "assigned_user_id": (
            str(asset.assigned_user_id) if asset.assigned_user_id is not None else None
        ),
        "responsible_person_id": (
            str(asset.responsible_person_id)
            if asset.responsible_person_id is not None
            else None
        ),
        "responsible_unit_id": (
            str(asset.responsible_unit_id)
            if asset.responsible_unit_id is not None
            else None
        ),
        "current_location_room_id": (
            str(asset.current_location_room_id)
            if asset.current_location_room_id is not None
            else None
        ),
        "current_location_rack_id": (
            str(asset.current_location_rack_id)
            if asset.current_location_rack_id is not None
            else None
        ),
        "lifecycle_status": asset.lifecycle_status,
    }


def _movement_or_assignee_changed(
    asset: Asset,
    *,
    assigned_user: User | None,
    location_room: Room | None,
    location_rack: Rack | None,
) -> bool:
    return (
        asset.assigned_user_id != (assigned_user.pk if assigned_user else None)
        or asset.current_location_room_id
        != (location_room.pk if location_room else None)
        or asset.current_location_rack_id
        != (location_rack.pk if location_rack else None)
    )
