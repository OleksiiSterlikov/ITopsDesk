from __future__ import annotations

from dataclasses import dataclass

import pytest
from django.core.management import call_command
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.services import assign_role
from apps.work_management.models import WorkLog, WorkOrder, WorkOrderStatus, WorkType
from apps.work_management.services import assign_work_order, create_work_order


@dataclass(frozen=True)
class WorkViewSetup:
    unit: OrganizationUnit
    manager: User
    technician: User
    outsider: User
    work_type: WorkType


@pytest.fixture
def work_view_setup() -> WorkViewSetup:
    call_command("seed_work_management_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    manager = User.objects.create_user(username="work.view.manager")
    technician = User.objects.create_user(username="work.view.technician")
    outsider = User.objects.create_user(username="work.view.outsider")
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
    work_type = WorkType.objects.get(code="MAINTENANCE")
    return WorkViewSetup(
        unit=unit,
        manager=manager,
        technician=technician,
        outsider=outsider,
        work_type=work_type,
    )


@pytest.mark.django_db
def test_work_order_views_redirect_to_login(client: Client) -> None:
    response = client.get(reverse("work_management:work_order_list"))

    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/login/")


@pytest.mark.django_db
def test_manager_can_create_work_order_from_view(
    client: Client,
    work_view_setup: WorkViewSetup,
) -> None:
    client.force_login(work_view_setup.manager)

    response = client.post(
        reverse("work_management:work_order_create"),
        {
            "title": "Replace access point",
            "work_type": str(work_view_setup.work_type.pk),
            "description": "AP is unstable.",
            "priority": "NORMAL",
            "organization_unit": str(work_view_setup.unit.pk),
            "due_at": "",
        },
    )

    assert response.status_code == 302
    assert WorkOrder.objects.filter(title="Replace access point").exists()


@pytest.mark.django_db
def test_outsider_cannot_open_work_order_detail(
    client: Client,
    work_view_setup: WorkViewSetup,
) -> None:
    work_order = create_work_order(
        actor=work_view_setup.manager,
        title="Restricted work",
        work_type=work_view_setup.work_type,
        organization_unit=work_view_setup.unit,
    )
    client.force_login(work_view_setup.outsider)

    response = client.get(
        reverse("work_management:work_order_detail", args=[work_order.pk]),
    )

    assert response.status_code == 404


@pytest.mark.django_db
def test_assigned_technician_can_record_work_and_complete(
    client: Client,
    work_view_setup: WorkViewSetup,
) -> None:
    work_order = create_work_order(
        actor=work_view_setup.manager,
        title="Check classroom projector",
        work_type=work_view_setup.work_type,
        organization_unit=work_view_setup.unit,
    )
    assign_work_order(
        actor=work_view_setup.manager,
        work_order=work_order,
        assigned_to=work_view_setup.technician,
    )
    client.force_login(work_view_setup.technician)

    log_response = client.post(
        reverse("work_management:work_log_create", args=[work_order.pk]),
        {
            "work_date": "",
            "duration_minutes": "30",
            "performed_action": "Checked projector lamp and input cable.",
            "result": "Projector works.",
        },
    )
    complete_response = client.post(
        reverse("work_management:work_order_complete", args=[work_order.pk]),
        {"completion_summary": "Projector check completed."},
    )
    work_order.refresh_from_db()

    assert log_response.status_code == 302
    assert complete_response.status_code == 302
    assert WorkLog.objects.filter(work_order=work_order).exists()
    assert work_order.status == WorkOrderStatus.COMPLETED
