from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from io import BytesIO
from typing import cast

import pytest
from django.core import mail
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook, load_workbook

from apps.accounts.models import User
from apps.assets.models import Asset, AssetCategory, Manufacturer
from apps.assets.services import create_asset
from apps.audit.models import AuditEvent
from apps.organizations.models import OrganizationUnit, RoleAssignment
from apps.organizations.services import assign_role
from apps.reports.models import (
    ExchangeStatus,
    ExportFormat,
    ImportBatch,
    ImportBatchStatus,
    ImportRowStatus,
    ImportType,
    ReportExport,
    ReportType,
    ScheduledReport,
    ScheduledReportCadence,
)
from apps.reports.policies import (
    can_export_report,
    can_export_report_field,
    can_preview_any_import,
    can_preview_import,
    can_view_reports,
)
from apps.reports.selectors import (
    ReportFieldSensitivity,
    dashboard_summary,
    report_rows,
)
from apps.reports.services import (
    confirm_import_batch,
    deliver_due_scheduled_reports,
    generate_report_export,
    preview_csv_import,
    preview_import,
)
from apps.service_desk.models import TicketCategory, TicketPriority
from apps.service_desk.services import create_ticket
from apps.software_assets.models import (
    SoftwareInstallation,
    SoftwareLicenseStatus,
    SoftwareLicenseType,
    SoftwareProduct,
)
from apps.software_assets.services import (
    allocate_license,
    create_license_entitlement,
    create_software_license,
)
from apps.work_management.models import WorkLog, WorkType
from apps.work_management.services import assign_work_order, create_work_order


@dataclass(frozen=True)
class ReportsSetup:
    unit: OrganizationUnit
    manager: User
    technician: User
    outsider: User


@pytest.fixture
def reports_setup() -> ReportsSetup:
    call_command("seed_service_desk_reference_data")
    call_command("seed_asset_reference_data")
    call_command("seed_software_reference_data")
    call_command("seed_work_management_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    manager = User.objects.create_user(username="reports.manager")
    technician = User.objects.create_user(username="reports.technician")
    outsider = User.objects.create_user(username="reports.outsider")
    for role in [
        RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
        RoleAssignment.BusinessRole.ASSET_MANAGER,
        RoleAssignment.BusinessRole.SOFTWARE_MANAGER,
        RoleAssignment.BusinessRole.TEAM_LEAD,
    ]:
        assign_role(actor=None, user=manager, role=role, reason="Reports manager")
    assign_role(
        actor=None,
        user=technician,
        role=RoleAssignment.BusinessRole.TECHNICIAN,
        reason="Technician",
    )
    return ReportsSetup(
        unit=unit,
        manager=manager,
        technician=technician,
        outsider=outsider,
    )


def _create_report_source_data(setup: ReportsSetup) -> None:
    create_ticket(
        actor=setup.manager,
        requester=setup.manager,
        title="Prepare report source ticket",
        description="Ticket for report selectors.",
        category=TicketCategory.objects.get(code="GENERAL"),
        priority=TicketPriority.objects.get(code="NORMAL"),
        organization_unit=setup.unit,
    )
    create_asset(
        actor=setup.manager,
        category=AssetCategory.objects.get(code="LAPTOP"),
        manufacturer=Manufacturer.objects.get(code="DELL"),
        inventory_number="REP-001",
        serial_number="REP-SN-001",
        responsible_unit=setup.unit,
    )
    product = SoftwareProduct.objects.get(name="Windows Server")
    license_record = create_software_license(
        actor=setup.manager,
        product=product,
        license_identifier="REP-LIC-001",
        license_type=SoftwareLicenseType.VOLUME,
        status=SoftwareLicenseStatus.ACTIVE,
        responsible_unit=setup.unit,
    )
    entitlement = create_license_entitlement(
        actor=setup.manager,
        license_record=license_record,
        quantity=2,
    )
    allocate_license(
        actor=setup.manager,
        entitlement=entitlement,
        allocated_to_user=setup.manager,
    )
    work_order = create_work_order(
        actor=setup.manager,
        title="Prepare report source work",
        work_type=WorkType.objects.get(code="MAINTENANCE"),
        organization_unit=setup.unit,
    )
    assign_work_order(
        actor=setup.manager,
        work_order=work_order,
        assigned_to=setup.technician,
    )


@pytest.mark.django_db
def test_dashboard_and_report_rows_are_permission_filtered(
    reports_setup: ReportsSetup,
) -> None:
    _create_report_source_data(reports_setup)

    summary = dashboard_summary(reports_setup.manager)
    ticket_rows = report_rows(reports_setup.manager, ReportType.TICKETS_BY_STATUS)
    asset_rows = report_rows(reports_setup.manager, ReportType.ASSETS_BY_STATUS)
    license_rows = report_rows(
        reports_setup.manager,
        ReportType.SOFTWARE_LICENSE_COMPLIANCE,
    )
    outsider_summary = dashboard_summary(reports_setup.outsider)

    assert summary.open_tickets == 1
    assert summary.visible_assets == 1
    assert summary.visible_software_licenses == 1
    assert summary.active_work_orders == 1
    assert ticket_rows[0]["count"] == 1
    assert asset_rows[0]["count"] == 1
    assert license_rows[0]["license_identifier"] == "REP-LIC-001"
    assert outsider_summary.open_tickets == 0


@pytest.mark.django_db
def test_controlled_report_export_records_audit(reports_setup: ReportsSetup) -> None:
    _create_report_source_data(reports_setup)

    generated = generate_report_export(
        actor=reports_setup.manager,
        report_type=ReportType.TICKETS_BY_STATUS,
    )

    assert generated.filename.endswith(".csv")
    assert isinstance(generated.content, str)
    assert "status,count" in generated.content
    assert ReportExport.objects.filter(
        report_type=ReportType.TICKETS_BY_STATUS
    ).exists()
    assert AuditEvent.objects.filter(action="reports.export.generated").exists()
    event = AuditEvent.objects.get(action="reports.export.generated")
    assert event.new_values["field_sensitivity"] == {
        "status": ReportFieldSensitivity.STANDARD,
        "count": ReportFieldSensitivity.STANDARD,
    }
    assert can_view_reports(reports_setup.manager)
    assert can_export_report(reports_setup.manager)
    assert can_export_report(reports_setup.manager, ReportType.TICKETS_BY_STATUS)
    assert not can_export_report(reports_setup.outsider)


@pytest.mark.django_db
def test_report_export_is_restricted_by_report_type_and_field_sensitivity(
    reports_setup: ReportsSetup,
) -> None:
    asset_manager = User.objects.create_user(username="reports.asset-manager")
    assign_role(
        actor=None,
        user=asset_manager,
        role=RoleAssignment.BusinessRole.ASSET_MANAGER,
        reason="Asset report access",
    )

    assert can_export_report(asset_manager, ReportType.ASSETS_BY_STATUS)
    assert not can_export_report(
        asset_manager,
        ReportType.SOFTWARE_LICENSE_COMPLIANCE,
    )
    assert not can_export_report_field(
        asset_manager,
        report_type=ReportType.SOFTWARE_LICENSE_COMPLIANCE,
        field_name="license_identifier",
    )
    assert not can_export_report_field(
        reports_setup.manager,
        report_type=ReportType.TICKETS_BY_STATUS,
        field_name="unknown_future_field",
    )
    with pytest.raises(PermissionDenied):
        generate_report_export(
            actor=asset_manager,
            report_type=ReportType.SOFTWARE_LICENSE_COMPLIANCE,
        )


@pytest.mark.django_db
def test_csv_import_preview_records_row_errors_and_duplicates(
    reports_setup: ReportsSetup,
) -> None:
    content = "inventory_number,serial_number\nIMP-001,SN-001\nIMP-001,SN-002\n,\n"

    batch = preview_csv_import(
        actor=reports_setup.manager,
        import_type=ImportType.ASSETS,
        original_filename="assets.csv",
        content=content,
    )

    assert isinstance(batch, ImportBatch)
    assert batch.total_rows == 3
    assert batch.valid_rows == 1
    assert batch.duplicate_rows == 1
    assert batch.invalid_rows == 1
    assert batch.rows.filter(status=ImportRowStatus.DUPLICATE).exists()
    assert batch.rows.filter(status=ImportRowStatus.INVALID).exists()
    assert AuditEvent.objects.filter(action="reports.import_preview.created").exists()
    assert can_preview_import(reports_setup.manager, ImportType.ASSETS)
    assert can_preview_any_import(reports_setup.manager)
    assert not can_preview_import(reports_setup.outsider, ImportType.ASSETS)
    assert not can_preview_any_import(reports_setup.outsider)


@pytest.mark.django_db
def test_xlsx_export_and_import_preview_are_supported(
    reports_setup: ReportsSetup,
) -> None:
    _create_report_source_data(reports_setup)

    generated = generate_report_export(
        actor=reports_setup.manager,
        report_type=ReportType.TICKETS_BY_STATUS,
        export_format=ExportFormat.XLSX,
    )
    workbook = load_workbook(BytesIO(cast(bytes, generated.content)), read_only=True)
    rows = list(workbook.active.iter_rows(values_only=True))

    import_workbook = Workbook()
    worksheet = import_workbook.active
    worksheet.append(["inventory_number", "serial_number"])
    worksheet.append(["XLSX-IMP-001", "XLSX-SN-001"])
    output = BytesIO()
    import_workbook.save(output)

    batch = preview_import(
        actor=reports_setup.manager,
        import_type=ImportType.ASSETS,
        original_filename="assets.xlsx",
        content=output.getvalue(),
    )

    assert generated.filename.endswith(".xlsx")
    assert isinstance(generated.content, bytes)
    assert rows[0] == ("status", "count")
    assert batch.file_format == ExportFormat.XLSX
    assert batch.total_rows == 1
    assert batch.valid_rows == 1


@pytest.mark.django_db
def test_xlsx_import_preview_rejects_formulas(
    reports_setup: ReportsSetup,
) -> None:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["inventory_number", "serial_number"])
    worksheet.append(["=1+1", "XLSX-SN-FORMULA"])
    output = BytesIO()
    workbook.save(output)

    with pytest.raises(ValidationError):
        preview_import(
            actor=reports_setup.manager,
            import_type=ImportType.ASSETS,
            original_filename="assets.xlsx",
            content=output.getvalue(),
        )


@pytest.mark.django_db
def test_due_scheduled_report_delivery_emails_export_and_updates_state(
    reports_setup: ReportsSetup,
) -> None:
    _create_report_source_data(reports_setup)
    scheduled_report = ScheduledReport.objects.create(
        name="Daily ticket status",
        report_type=ReportType.TICKETS_BY_STATUS,
        export_format=ExportFormat.XLSX,
        cadence=ScheduledReportCadence.DAILY,
        recipients="ops@example.local; audit@example.local",
        created_by=reports_setup.manager,
        next_run_at=timezone.now() - timedelta(minutes=1),
    )

    delivered_count = deliver_due_scheduled_reports()

    scheduled_report.refresh_from_db()
    assert delivered_count == 1
    assert scheduled_report.last_delivery_status == ExchangeStatus.COMPLETED
    assert scheduled_report.last_run_at is not None
    assert scheduled_report.next_run_at is not None
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["ops@example.local", "audit@example.local"]
    assert mail.outbox[0].attachments[0][0].endswith(".xlsx")
    assert ReportExport.objects.filter(export_format=ExportFormat.XLSX).exists()


@pytest.mark.django_db
def test_due_scheduled_report_delivery_records_failure_and_continues(
    reports_setup: ReportsSetup,
) -> None:
    scheduled_report = ScheduledReport.objects.create(
        name="Broken schedule",
        report_type=ReportType.TICKETS_BY_STATUS,
        export_format=ExportFormat.CSV,
        cadence=ScheduledReportCadence.DAILY,
        recipients="",
        created_by=reports_setup.manager,
        next_run_at=timezone.now() - timedelta(minutes=1),
    )

    delivered_count = deliver_due_scheduled_reports()

    scheduled_report.refresh_from_db()
    assert delivered_count == 0
    assert scheduled_report.last_delivery_status == ExchangeStatus.FAILED
    assert scheduled_report.last_error_message
    assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_confirm_asset_csv_import_creates_records_idempotently(
    reports_setup: ReportsSetup,
) -> None:
    content = (
        "inventory_number,serial_number,category_code,manufacturer_code,"
        "responsible_unit_code\n"
        "IMP-ASSET-001,IMP-SN-001,LAPTOP,DELL,IT\n"
    )
    batch = preview_csv_import(
        actor=reports_setup.manager,
        import_type=ImportType.ASSETS,
        original_filename="assets.csv",
        content=content,
    )

    confirmed = confirm_import_batch(
        actor=reports_setup.manager,
        batch=batch,
        reason="Approved MVP import test",
    )
    repeated = confirm_import_batch(
        actor=reports_setup.manager,
        batch=confirmed,
        reason="Repeated browser submit",
    )

    assert confirmed.status == ImportBatchStatus.CONFIRMED
    assert repeated.status == ImportBatchStatus.CONFIRMED
    assert Asset.objects.filter(inventory_number="IMP-ASSET-001").count() == 1
    confirmed.refresh_from_db()
    assert confirmed.applied_rows == 1
    assert confirmed.skipped_rows == 0
    row = confirmed.rows.get()
    assert row.target_object_type == "assets.Asset"
    assert row.applied_at is not None
    assert (
        AuditEvent.objects.filter(action="reports.import_batch.confirmed").count() == 1
    )


@pytest.mark.django_db
def test_confirm_import_rejects_invalid_or_duplicate_rows(
    reports_setup: ReportsSetup,
) -> None:
    batch = preview_csv_import(
        actor=reports_setup.manager,
        import_type=ImportType.ASSETS,
        original_filename="assets.csv",
        content="inventory_number,serial_number\nDUP-001,SN-1\nDUP-001,SN-2\n,\n",
    )

    with pytest.raises(ValidationError):
        confirm_import_batch(
            actor=reports_setup.manager,
            batch=batch,
            reason="Should be rejected",
        )

    assert batch.rows.filter(applied_at__isnull=False).count() == 0
    assert Asset.objects.filter(inventory_number="DUP-001").count() == 0


@pytest.mark.django_db
def test_confirm_software_installation_csv_import(
    reports_setup: ReportsSetup,
) -> None:
    target_asset = create_asset(
        actor=reports_setup.manager,
        category=AssetCategory.objects.get(code="LAPTOP"),
        manufacturer=Manufacturer.objects.get(code="DELL"),
        inventory_number="SW-IMP-ASSET-001",
        serial_number="SW-IMP-SN-001",
        responsible_unit=reports_setup.unit,
    )
    content = (
        "vendor_code,product_name,target_asset_public_id,installed_at\n"
        f"MICROSOFT,Windows Server,{target_asset.public_id},2026-07-20\n"
    )
    batch = preview_csv_import(
        actor=reports_setup.manager,
        import_type=ImportType.SOFTWARE_INSTALLATIONS,
        original_filename="software.csv",
        content=content,
    )

    confirmed = confirm_import_batch(
        actor=reports_setup.manager,
        batch=batch,
        reason="Approved software import test",
    )

    assert confirmed.applied_rows == 1
    assert SoftwareInstallation.objects.filter(
        product__name="Windows Server",
        target_asset=target_asset,
    ).exists()


@pytest.mark.django_db
def test_confirm_work_log_csv_import(
    reports_setup: ReportsSetup,
) -> None:
    work_order = create_work_order(
        actor=reports_setup.manager,
        title="Import work log parent",
        work_type=WorkType.objects.get(code="MAINTENANCE"),
        organization_unit=reports_setup.unit,
    )
    content = (
        "work_order_number,work_date,duration_minutes,performed_action,result\n"
        f"{work_order.number},2026-07-20,30,Checked imported row,Done\n"
    )
    batch = preview_csv_import(
        actor=reports_setup.manager,
        import_type=ImportType.WORK_LOGS,
        original_filename="work-logs.csv",
        content=content,
    )

    confirmed = confirm_import_batch(
        actor=reports_setup.manager,
        batch=batch,
        reason="Approved work log import test",
    )

    assert confirmed.applied_rows == 1
    assert WorkLog.objects.filter(
        work_order=work_order,
        performed_action="Checked imported row",
    ).exists()


@pytest.mark.django_db
def test_report_views_and_import_preview(
    client: Client, reports_setup: ReportsSetup
) -> None:
    _create_report_source_data(reports_setup)
    client.force_login(reports_setup.manager)

    dashboard_response = client.get(reverse("reports:dashboard"))
    report_response = client.get(
        reverse("reports:report_detail", args=[ReportType.TICKETS_BY_STATUS])
    )
    export_response = client.post(
        reverse("reports:report_export", args=[ReportType.TICKETS_BY_STATUS]),
        {"export_format": "CSV"},
    )
    upload = SimpleUploadedFile(
        "assets.csv",
        (
            b"inventory_number,serial_number,category_code,manufacturer_code\n"
            b"WEB-001,WEB-SN-001,LAPTOP,DELL\n"
        ),
        content_type="text/csv",
    )
    import_response = client.post(
        reverse("reports:import_preview"),
        {"import_type": ImportType.ASSETS, "file": upload},
    )
    batch = ImportBatch.objects.get(original_filename="assets.csv")
    confirm_response = client.post(
        reverse("reports:import_batch_confirm", args=[batch.pk]),
        {"reason": "Approved web import test"},
    )

    assert dashboard_response.status_code == 200
    assert report_response.status_code == 200
    assert export_response.status_code == 200
    assert export_response["Content-Type"].startswith("text/csv")
    assert import_response.status_code == 302
    assert confirm_response.status_code == 302
    batch.refresh_from_db()
    assert batch.status == ImportBatchStatus.CONFIRMED
    assert Asset.objects.filter(inventory_number="WEB-001").exists()


@pytest.mark.django_db
def test_report_views_deny_unauthorized_user(
    client: Client,
    reports_setup: ReportsSetup,
) -> None:
    batch = preview_csv_import(
        actor=reports_setup.manager,
        import_type=ImportType.ASSETS,
        original_filename="assets.csv",
        content="inventory_number,serial_number\nDENY-001,DENY-SN-001\n",
    )
    client.force_login(reports_setup.outsider)

    dashboard_response = client.get(reverse("reports:dashboard"))
    import_preview_response = client.get(reverse("reports:import_preview"))
    import_batch_response = client.get(
        reverse("reports:import_batch_detail", args=[batch.pk])
    )

    assert dashboard_response.status_code == 403
    assert import_preview_response.status_code == 403
    assert import_batch_response.status_code == 403
