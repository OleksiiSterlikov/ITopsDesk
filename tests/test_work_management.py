from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, cast

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team
from apps.organizations.services import assign_role
from apps.work_management.models import (
    MaintenanceOccurrenceStatus,
    MaterialUsage,
    WorkLog,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderStatus,
    WorkType,
)
from apps.work_management.policies import (
    can_assign_work_order,
    can_record_work_log,
    can_view_work_order,
)
from apps.work_management.selectors import (
    technician_workload_rows,
    work_orders_visible_to_user,
)
from apps.work_management.services import (
    MaterialUsageInput,
    assign_work_order,
    complete_work_order,
    create_maintenance_occurrence,
    create_maintenance_plan,
    create_work_order,
    create_work_order_from_occurrence,
    record_work_log,
)


@dataclass(frozen=True)
class WorkSetup:
    unit: OrganizationUnit
    team: Team
    manager: User
    technician: User
    auditor: User
    outsider: User
    work_type: WorkType


@pytest.fixture
def work_setup() -> WorkSetup:
    call_command("seed_work_management_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    team = Team.objects.create(code="OPS", name="Operations", organization_unit=unit)
    manager = User.objects.create_user(username="work.manager")
    technician = User.objects.create_user(username="work.technician")
    auditor = User.objects.create_user(username="work.auditor")
    outsider = User.objects.create_user(username="work.outsider")
    assign_role(
        actor=None,
        user=manager,
        role=RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
        reason="Global work manager",
    )
    assign_role(
        actor=None,
        user=technician,
        role=RoleAssignment.BusinessRole.TECHNICIAN,
        reason="Global technician",
    )
    assign_role(
        actor=None,
        user=auditor,
        role=RoleAssignment.BusinessRole.AUDITOR,
        reason="Global auditor",
    )
    work_type = WorkType.objects.get(code="MAINTENANCE")
    return WorkSetup(
        unit=unit,
        team=team,
        manager=manager,
        technician=technician,
        auditor=auditor,
        outsider=outsider,
        work_type=work_type,
    )


@pytest.mark.django_db
def test_seed_work_management_reference_data_is_idempotent() -> None:
    call_command("seed_work_management_reference_data")
    first_count = WorkType.objects.count()

    call_command("seed_work_management_reference_data")

    assert WorkType.objects.count() == first_count
    assert WorkType.objects.filter(code="MAINTENANCE").exists()


@pytest.mark.django_db
def test_work_order_assignment_log_and_completion_record_audit(
    work_setup: WorkSetup,
) -> None:
    work_order = create_work_order(
        actor=work_setup.manager,
        title="Replace UPS battery",
        work_type=work_setup.work_type,
        organization_unit=work_setup.unit,
        reason="Planned maintenance",
    )
    assignment = assign_work_order(
        actor=work_setup.manager,
        work_order=work_order,
        assigned_to=work_setup.technician,
        reason="Technician owns UPS maintenance",
    )
    work_log = record_work_log(
        actor=work_setup.technician,
        work_order=work_order,
        duration_minutes=45,
        performed_action="Battery replaced and runtime test started.",
        result="UPS is stable.",
        materials=[
            MaterialUsageInput(
                name="UPS battery cartridge",
                quantity=Decimal("1.00"),
                unit="pcs",
            )
        ],
    )
    completed = complete_work_order(
        actor=work_setup.technician,
        work_order=work_order,
        completion_summary="UPS maintenance completed.",
    )

    assert work_order.number.startswith("WO-")
    assert isinstance(assignment, WorkOrderAssignment)
    assert isinstance(work_log, WorkLog)
    assert MaterialUsage.objects.filter(work_log=work_log).exists()
    assert completed.status == WorkOrderStatus.COMPLETED
    assert AuditEvent.objects.filter(
        action="work_management.work_order.created",
    ).exists()
    assert AuditEvent.objects.filter(
        action="work_management.work_order.assigned",
    ).exists()
    assert AuditEvent.objects.filter(
        action="work_management.work_log.recorded",
    ).exists()
    assert AuditEvent.objects.filter(
        action="work_management.work_order.completed",
    ).exists()


@pytest.mark.django_db
def test_work_log_parent_and_completion_rules(work_setup: WorkSetup) -> None:
    work_order = create_work_order(
        actor=work_setup.manager,
        title="Inspect printer",
        work_type=work_setup.work_type,
        organization_unit=work_setup.unit,
    )

    with pytest.raises(ValidationError):
        record_work_log(
            actor=work_setup.technician,
            duration_minutes=10,
            performed_action="Checked device.",
            result="No issue.",
        )

    with pytest.raises(ValidationError):
        complete_work_order(
            actor=work_setup.manager,
            work_order=work_order,
            completion_summary="Done without log.",
        )


@pytest.mark.django_db
def test_work_permissions_and_selectors(work_setup: WorkSetup) -> None:
    work_order = create_work_order(
        actor=work_setup.manager,
        title="Check network cabinet",
        work_type=work_setup.work_type,
        organization_unit=work_setup.unit,
    )
    assign_work_order(
        actor=work_setup.manager,
        work_order=work_order,
        assigned_to=work_setup.technician,
    )

    rows = technician_workload_rows(work_setup.manager)

    assert can_assign_work_order(work_setup.manager, work_order)
    assert can_record_work_log(work_setup.technician, work_order=work_order)
    assert can_view_work_order(work_setup.technician, work_order)
    assert can_view_work_order(work_setup.auditor, work_order)
    assert not can_view_work_order(work_setup.outsider, work_order)
    assert work_order in work_orders_visible_to_user(work_setup.technician)
    assert work_order not in work_orders_visible_to_user(work_setup.outsider)
    workload_row = cast(Any, rows.get(assignments__assigned_to=work_setup.technician))
    assert workload_row["active_work_order_count"] == 1


@pytest.mark.django_db
def test_maintenance_occurrence_creates_work_order(work_setup: WorkSetup) -> None:
    plan = create_maintenance_plan(
        actor=work_setup.manager,
        name="Quarterly server room inspection",
        work_type=work_setup.work_type,
        interval_days=90,
        organization_unit=work_setup.unit,
        next_due_at=timezone.now(),
    )
    occurrence = create_maintenance_occurrence(
        actor=work_setup.manager,
        plan=plan,
        scheduled_for=timezone.now(),
    )

    work_order = create_work_order_from_occurrence(
        actor=work_setup.manager,
        occurrence=occurrence,
    )
    occurrence.refresh_from_db()

    assert isinstance(work_order, WorkOrder)
    assert occurrence.status == MaintenanceOccurrenceStatus.WORK_ORDER_CREATED
    assert occurrence.work_order == work_order
    assert AuditEvent.objects.filter(
        action="work_management.maintenance_occurrence.work_order_created",
    ).exists()
