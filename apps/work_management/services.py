"""Work management service functions."""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.assets.models import Asset
from apps.audit.services import record_audit_event
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import Ticket
from apps.work_management.models import (
    MaintenanceOccurrence,
    MaintenanceOccurrenceStatus,
    MaintenancePlan,
    MaterialUsage,
    WorkLog,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderPriority,
    WorkOrderStatus,
    WorkType,
)


@dataclass(frozen=True)
class MaterialUsageInput:
    """Validated material usage input for work log services."""

    name: str
    quantity: Decimal
    unit: str
    notes: str = ""


@transaction.atomic
def create_work_order(
    *,
    actor: User | AnonymousUser | None,
    title: str,
    work_type: WorkType,
    description: str = "",
    priority: str = WorkOrderPriority.NORMAL,
    ticket: Ticket | None = None,
    organization_unit: OrganizationUnit | None = None,
    target_room: Room | None = None,
    target_rack: Rack | None = None,
    related_assets: list[Asset] | None = None,
    due_at: Any | None = None,
    reason: str = "",
) -> WorkOrder:
    """Create a work order and record an audit event."""
    created_by = actor if isinstance(actor, User) and actor.is_authenticated else None
    work_order = WorkOrder(
        number=_generate_work_order_number(),
        title=title,
        description=description,
        work_type=work_type,
        priority=priority,
        ticket=ticket,
        organization_unit=organization_unit,
        target_room=target_room,
        target_rack=target_rack,
        created_by=created_by,
        due_at=due_at,
    )
    work_order.full_clean()
    work_order.save()
    if related_assets:
        work_order.related_assets.set(related_assets)
    record_audit_event(
        actor=actor,
        action="work_management.work_order.created",
        object_type="work_management.WorkOrder",
        object_id=str(work_order.pk),
        new_values=_work_order_values(work_order),
        reason=reason,
    )
    return work_order


@transaction.atomic
def assign_work_order(
    *,
    actor: User,
    work_order: WorkOrder,
    assigned_to: User | None = None,
    assigned_team: Team | None = None,
    reason: str = "",
) -> WorkOrderAssignment:
    """Assign work while preserving assignment history."""
    if assigned_to is None and assigned_team is None:
        raise ValidationError(_("Assignment target is required."))

    locked_work_order = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    previous_values = _work_order_values(locked_work_order)
    assignment = WorkOrderAssignment(
        work_order=locked_work_order,
        assigned_to=assigned_to,
        assigned_team=assigned_team,
        assigned_by=actor,
        reason=reason,
    )
    assignment.full_clean()
    assignment.save()

    if locked_work_order.status in {WorkOrderStatus.DRAFT, WorkOrderStatus.OPEN}:
        locked_work_order.status = WorkOrderStatus.ASSIGNED
        locked_work_order.full_clean()
        locked_work_order.save()

    record_audit_event(
        actor=actor,
        action="work_management.work_order.assigned",
        object_type="work_management.WorkOrder",
        object_id=str(locked_work_order.pk),
        previous_values=previous_values,
        new_values={
            **_work_order_values(locked_work_order),
            "assigned_to_id": _optional_pk(assigned_to),
            "assigned_team_id": _optional_pk(assigned_team),
        },
        reason=reason,
    )
    return assignment


@transaction.atomic
def record_work_log(
    *,
    actor: User,
    performed_action: str,
    result: str,
    duration_minutes: int,
    work_order: WorkOrder | None = None,
    ticket: Ticket | None = None,
    work_date: date | None = None,
    related_assets: list[Asset] | None = None,
    location_room: Room | None = None,
    location_rack: Rack | None = None,
    materials: list[MaterialUsageInput] | None = None,
    amended_log: WorkLog | None = None,
    amendment_reason: str = "",
    reason: str = "",
) -> WorkLog:
    """Record completed work without silently closing the work order."""
    if work_order is None and ticket is None:
        raise ValidationError(_("Work log must be linked to a work order or ticket."))

    locked_work_order = None
    if work_order is not None:
        locked_work_order = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
        if ticket is None:
            ticket = locked_work_order.ticket
        if location_room is None:
            location_room = locked_work_order.target_room
        if location_rack is None:
            location_rack = locked_work_order.target_rack

    work_log = WorkLog(
        work_order=locked_work_order,
        ticket=ticket,
        author=actor,
        work_date=work_date or timezone.localdate(),
        duration_minutes=duration_minutes,
        performed_action=performed_action,
        result=result,
        location_room=location_room,
        location_rack=location_rack,
        amended_log=amended_log,
        amendment_reason=amendment_reason,
    )
    work_log.full_clean()
    work_log.save()
    if related_assets:
        work_log.related_assets.set(related_assets)
    elif locked_work_order is not None:
        work_log.related_assets.set(locked_work_order.related_assets.all())
    for material in materials or []:
        usage = MaterialUsage(
            work_log=work_log,
            name=material.name,
            quantity=material.quantity,
            unit=material.unit,
            notes=material.notes,
        )
        usage.full_clean()
        usage.save()

    if locked_work_order is not None and locked_work_order.status in {
        WorkOrderStatus.OPEN,
        WorkOrderStatus.ASSIGNED,
    }:
        previous_values = _work_order_values(locked_work_order)
        locked_work_order.status = WorkOrderStatus.IN_PROGRESS
        locked_work_order.started_at = locked_work_order.started_at or timezone.now()
        locked_work_order.full_clean()
        locked_work_order.save()
        record_audit_event(
            actor=actor,
            action="work_management.work_order.started",
            object_type="work_management.WorkOrder",
            object_id=str(locked_work_order.pk),
            previous_values=previous_values,
            new_values=_work_order_values(locked_work_order),
            reason=reason,
        )

    record_audit_event(
        actor=actor,
        action="work_management.work_log.recorded",
        object_type="work_management.WorkLog",
        object_id=str(work_log.pk),
        new_values=_work_log_values(work_log),
        reason=reason or amendment_reason,
    )
    return work_log


@transaction.atomic
def complete_work_order(
    *,
    actor: User,
    work_order: WorkOrder,
    completion_summary: str,
    completed_at: Any | None = None,
    reason: str = "",
) -> WorkOrder:
    """Complete a work order explicitly and audit the transition."""
    locked_work_order = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    if locked_work_order.status == WorkOrderStatus.COMPLETED:
        raise ValidationError(_("Work order is already completed."))
    if locked_work_order.status == WorkOrderStatus.CANCELLED:
        raise ValidationError(_("Cancelled work order cannot be completed."))
    if not locked_work_order.work_logs.exists():
        raise ValidationError(_("At least one work log is required before completion."))

    previous_values = _work_order_values(locked_work_order)
    locked_work_order.status = WorkOrderStatus.COMPLETED
    locked_work_order.completed_by = actor
    locked_work_order.completed_at = completed_at or timezone.now()
    locked_work_order.completion_summary = completion_summary
    locked_work_order.full_clean()
    locked_work_order.save()
    record_audit_event(
        actor=actor,
        action="work_management.work_order.completed",
        object_type="work_management.WorkOrder",
        object_id=str(locked_work_order.pk),
        previous_values=previous_values,
        new_values=_work_order_values(locked_work_order),
        reason=reason or completion_summary,
    )
    return locked_work_order


@transaction.atomic
def cancel_work_order(
    *,
    actor: User,
    work_order: WorkOrder,
    reason: str,
) -> WorkOrder:
    """Cancel a work order without deleting operational history."""
    locked_work_order = WorkOrder.objects.select_for_update().get(pk=work_order.pk)
    if locked_work_order.status == WorkOrderStatus.COMPLETED:
        raise ValidationError(_("Completed work order cannot be cancelled."))
    previous_values = _work_order_values(locked_work_order)
    locked_work_order.status = WorkOrderStatus.CANCELLED
    locked_work_order.full_clean()
    locked_work_order.save()
    record_audit_event(
        actor=actor,
        action="work_management.work_order.cancelled",
        object_type="work_management.WorkOrder",
        object_id=str(locked_work_order.pk),
        previous_values=previous_values,
        new_values=_work_order_values(locked_work_order),
        reason=reason,
    )
    return locked_work_order


@transaction.atomic
def create_maintenance_plan(
    *,
    actor: User,
    name: str,
    work_type: WorkType,
    interval_days: int,
    description: str = "",
    asset: Asset | None = None,
    organization_unit: OrganizationUnit | None = None,
    room: Room | None = None,
    rack: Rack | None = None,
    next_due_at: Any | None = None,
) -> MaintenancePlan:
    """Create a preventive maintenance plan."""
    plan = MaintenancePlan(
        name=name,
        work_type=work_type,
        description=description,
        asset=asset,
        organization_unit=organization_unit,
        room=room,
        rack=rack,
        interval_days=interval_days,
        next_due_at=next_due_at,
        created_by=actor,
    )
    plan.full_clean()
    plan.save()
    record_audit_event(
        actor=actor,
        action="work_management.maintenance_plan.created",
        object_type="work_management.MaintenancePlan",
        object_id=str(plan.pk),
        new_values={
            "name": plan.name,
            "work_type_id": str(plan.work_type_id),
            "interval_days": plan.interval_days,
        },
    )
    return plan


@transaction.atomic
def create_maintenance_occurrence(
    *,
    actor: User,
    plan: MaintenancePlan,
    scheduled_for: Any,
    notes: str = "",
) -> MaintenanceOccurrence:
    """Create a planned maintenance occurrence."""
    occurrence = MaintenanceOccurrence(
        plan=plan,
        scheduled_for=scheduled_for,
        notes=notes,
    )
    occurrence.full_clean()
    occurrence.save()
    record_audit_event(
        actor=actor,
        action="work_management.maintenance_occurrence.created",
        object_type="work_management.MaintenanceOccurrence",
        object_id=str(occurrence.pk),
        new_values={
            "plan_id": str(plan.pk),
            "scheduled_for": scheduled_for.isoformat(),
        },
    )
    return occurrence


@transaction.atomic
def create_work_order_from_occurrence(
    *,
    actor: User,
    occurrence: MaintenanceOccurrence,
    title: str | None = None,
    reason: str = "",
) -> WorkOrder:
    """Create a work order for a maintenance occurrence."""
    locked_occurrence = (
        MaintenanceOccurrence.objects.select_for_update(of=("self",))
        .select_related(
            "plan",
            "plan__work_type",
            "plan__asset",
            "plan__organization_unit",
            "plan__room",
            "plan__rack",
        )
        .get(pk=occurrence.pk)
    )
    if locked_occurrence.work_order is not None:
        raise ValidationError(_("Maintenance occurrence already has a work order."))

    plan = locked_occurrence.plan
    related_assets = [plan.asset] if plan.asset is not None else None
    work_order = create_work_order(
        actor=actor,
        title=title or plan.name,
        description=plan.description,
        work_type=plan.work_type,
        organization_unit=plan.organization_unit,
        target_room=plan.room,
        target_rack=plan.rack,
        related_assets=related_assets,
        due_at=locked_occurrence.scheduled_for,
        reason=reason,
    )
    locked_occurrence.work_order = work_order
    locked_occurrence.status = MaintenanceOccurrenceStatus.WORK_ORDER_CREATED
    locked_occurrence.generated_at = timezone.now()
    locked_occurrence.full_clean()
    locked_occurrence.save()
    record_audit_event(
        actor=actor,
        action="work_management.maintenance_occurrence.work_order_created",
        object_type="work_management.MaintenanceOccurrence",
        object_id=str(locked_occurrence.pk),
        new_values={
            "work_order_id": str(work_order.pk),
            "status": locked_occurrence.status,
        },
        reason=reason,
    )
    return work_order


def _generate_work_order_number() -> str:
    date_part = timezone.localdate().strftime("%Y%m%d")
    for _attempt_number in range(10):
        number = f"WO-{date_part}-{secrets.token_hex(3).upper()}"
        if not WorkOrder.objects.filter(number=number).exists():
            return number
    raise RuntimeError(_("Could not generate a unique work order number."))


def _work_order_values(work_order: WorkOrder) -> dict[str, Any]:
    return {
        "number": work_order.number,
        "title": work_order.title,
        "status": work_order.status,
        "priority": work_order.priority,
        "work_type_id": str(work_order.work_type_id),
        "ticket_id": _optional_pk(work_order.ticket),
        "organization_unit_id": _optional_pk(work_order.organization_unit),
        "target_room_id": _optional_pk(work_order.target_room),
        "target_rack_id": _optional_pk(work_order.target_rack),
        "completed_by_id": _optional_pk(work_order.completed_by),
        "completed_at": (
            work_order.completed_at.isoformat()
            if work_order.completed_at is not None
            else None
        ),
    }


def _work_log_values(work_log: WorkLog) -> dict[str, Any]:
    return {
        "work_order_id": _optional_pk(work_log.work_order),
        "ticket_id": _optional_pk(work_log.ticket),
        "author_id": str(work_log.author_id),
        "work_date": work_log.work_date.isoformat(),
        "duration_minutes": work_log.duration_minutes,
        "amended_log_id": _optional_pk(work_log.amended_log),
    }


def _optional_pk(value: Any | None) -> str | None:
    if value is None:
        return None
    return str(value.pk)
