from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client

from apps.accounts.models import User
from apps.assets.models import Asset, AssetCategory, Manufacturer
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team
from apps.organizations.services import assign_role
from apps.reports.models import ImportBatch, ImportType, ReportType
from apps.service_desk.models import Ticket, TicketCategory, TicketPriority, TicketQueue
from apps.software_assets.models import (
    SoftwareInstallation,
    SoftwareProduct,
    SoftwareVendor,
)
from apps.work_management.models import WorkLog, WorkOrder, WorkType


@dataclass(frozen=True)
class ApiSetup:
    unit: OrganizationUnit
    team: Team
    queue: TicketQueue
    manager: User
    technician: User
    requester: User
    outsider: User


@pytest.fixture
def api_setup() -> ApiSetup:
    call_command("seed_service_desk_reference_data")
    call_command("seed_asset_reference_data")
    call_command("seed_software_reference_data")
    call_command("seed_work_management_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    team = Team.objects.create(code="SD", name="Service Desk", organization_unit=unit)
    queue = TicketQueue.objects.create(
        code="API",
        name="API Queue",
        team=team,
        organization_unit=unit,
    )
    manager = User.objects.create_user(username="api.manager")
    technician = User.objects.create_user(username="api.technician")
    requester = User.objects.create_user(username="api.requester")
    outsider = User.objects.create_user(username="api.outsider")
    for role in [
        RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
        RoleAssignment.BusinessRole.ASSET_MANAGER,
        RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        RoleAssignment.BusinessRole.TEAM_LEAD,
    ]:
        assign_role(actor=None, user=manager, role=role, reason="API test manager")
    assign_role(
        actor=None,
        user=technician,
        role=RoleAssignment.BusinessRole.TECHNICIAN,
        reason="API test technician",
    )
    return ApiSetup(
        unit=unit,
        team=team,
        queue=queue,
        manager=manager,
        technician=technician,
        requester=requester,
        outsider=outsider,
    )


def _post_json(client: Client, path: str, data: dict[str, object]) -> Any:
    return client.post(
        path,
        data=json.dumps(data),
        content_type="application/json",
    )


@pytest.mark.django_db
def test_service_desk_internal_api_uses_permissions_and_services(
    client: Client,
    api_setup: ApiSetup,
) -> None:
    category = TicketCategory.objects.get(code="GENERAL")
    priority = TicketPriority.objects.get(code="NORMAL")

    client.force_login(api_setup.requester)
    create_response = _post_json(
        client,
        "/api/v1/service-desk/tickets/",
        {
            "title": "API ticket",
            "description": "Created through internal API.",
            "category": str(category.pk),
            "priority": str(priority.pk),
            "queue": str(api_setup.queue.pk),
            "organization_unit": str(api_setup.unit.pk),
        },
    )
    ticket = Ticket.objects.get(title="API ticket")

    client.force_login(api_setup.outsider)
    denied_response = client.get(f"/api/v1/service-desk/tickets/{ticket.pk}/")

    client.force_login(api_setup.manager)
    assign_response = _post_json(
        client,
        f"/api/v1/service-desk/tickets/{ticket.pk}/assign/",
        {
            "assigned_to": str(api_setup.technician.pk),
            "queue": str(api_setup.queue.pk),
            "reason": "API assignment",
        },
    )
    status_response = _post_json(
        client,
        f"/api/v1/service-desk/tickets/{ticket.pk}/status/",
        {"new_status_code": "IN_PROGRESS", "reason": "API work started"},
    )

    ticket.refresh_from_db()
    assert create_response.status_code == 201
    assert denied_response.status_code == 404
    assert assign_response.status_code == 200
    assert status_response.status_code == 200
    assert ticket.assigned_to == api_setup.technician
    assert ticket.status.code == "IN_PROGRESS"


@pytest.mark.django_db
def test_asset_internal_api_preserves_history_and_denies_outsider(
    client: Client,
    api_setup: ApiSetup,
) -> None:
    category = AssetCategory.objects.get(code="LAPTOP")
    manufacturer = Manufacturer.objects.get(code="DELL")

    client.force_login(api_setup.manager)
    create_response = _post_json(
        client,
        "/api/v1/assets/",
        {
            "category": str(category.pk),
            "manufacturer": str(manufacturer.pk),
            "inventory_number": "API-ASSET-001",
            "serial_number": "API-SN-001",
            "responsible_unit": str(api_setup.unit.pk),
        },
    )
    asset = Asset.objects.get(inventory_number="API-ASSET-001")

    client.force_login(api_setup.outsider)
    denied_response = client.get(f"/api/v1/assets/{asset.pk}/")

    client.force_login(api_setup.manager)
    status_response = _post_json(
        client,
        f"/api/v1/assets/{asset.pk}/status/",
        {"new_status": "IN_REPAIR", "reason": "API diagnostic"},
    )

    asset.refresh_from_db()
    assert create_response.status_code == 201
    assert denied_response.status_code == 404
    assert status_response.status_code == 200
    assert asset.lifecycle_status == "IN_REPAIR"
    assert asset.status_history.filter(new_status="IN_REPAIR").exists()


@pytest.mark.django_db
def test_software_work_and_reports_internal_api_core_workflows(
    client: Client,
    api_setup: ApiSetup,
) -> None:
    client.force_login(api_setup.manager)
    vendor = SoftwareVendor.objects.get(code="MICROSOFT")
    product_response = _post_json(
        client,
        "/api/v1/software/products/",
        {
            "vendor": str(vendor.pk),
            "name": "API Software",
            "licensing_model": "COMMERCIAL",
            "approval_state": "APPROVED",
            "support_status": "SUPPORTED",
        },
    )
    product = SoftwareProduct.objects.get(name="API Software")
    installation_response = _post_json(
        client,
        "/api/v1/software/installations/",
        {
            "product": str(product.pk),
            "target_user": str(api_setup.requester.pk),
            "installation_type": "INSTALLED",
            "source": "MANUAL",
            "lifecycle_state": "INSTALLED",
        },
    )
    installation = SoftwareInstallation.objects.get(product=product)
    verify_response = _post_json(
        client,
        f"/api/v1/software/installations/{installation.pk}/verify/",
        {"notes": "Verified through API."},
    )

    work_type = WorkType.objects.get(code="MAINTENANCE")
    work_order_response = _post_json(
        client,
        "/api/v1/work/orders/",
        {
            "title": "API work order",
            "work_type": str(work_type.pk),
            "organization_unit": str(api_setup.unit.pk),
        },
    )
    work_order = WorkOrder.objects.get(title="API work order")
    assign_response = _post_json(
        client,
        f"/api/v1/work/orders/{work_order.pk}/assign/",
        {"assigned_to": str(api_setup.technician.pk), "reason": "API work assignment"},
    )

    client.force_login(api_setup.technician)
    log_response = _post_json(
        client,
        f"/api/v1/work/orders/{work_order.pk}/logs/",
        {
            "duration_minutes": 25,
            "performed_action": "Checked through API.",
            "result": "Done.",
        },
    )
    complete_response = _post_json(
        client,
        f"/api/v1/work/orders/{work_order.pk}/complete/",
        {"completion_summary": "Completed through API."},
    )

    client.force_login(api_setup.manager)
    dashboard_response = client.get("/api/v1/reports/dashboard/")
    export_response = _post_json(
        client,
        f"/api/v1/reports/{ReportType.TICKETS_BY_STATUS}/export/",
        {"export_format": "XLSX"},
    )
    upload = SimpleUploadedFile(
        "api-assets.csv",
        b"inventory_number,serial_number\nAPI-IMPORT-001,API-IMPORT-SN-001\n",
        content_type="text/csv",
    )
    import_response = client.post(
        "/api/v1/reports/imports/preview/",
        {"import_type": ImportType.ASSETS, "file": upload},
    )

    installation.refresh_from_db()
    work_order.refresh_from_db()
    assert product_response.status_code == 201
    assert installation_response.status_code == 201
    assert verify_response.status_code == 200
    assert installation.lifecycle_state == "VERIFIED"
    assert work_order_response.status_code == 201
    assert assign_response.status_code == 200
    assert log_response.status_code == 201
    assert complete_response.status_code == 200
    assert work_order.status == "COMPLETED"
    assert WorkLog.objects.filter(work_order=work_order).exists()
    assert dashboard_response.status_code == 200
    assert export_response.status_code == 200
    assert export_response["Content-Type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert import_response.status_code == 201
    assert ImportBatch.objects.filter(original_filename="api-assets.csv").exists()
