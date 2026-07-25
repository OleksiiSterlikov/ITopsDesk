"""Reporting and controlled exchange service functions."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from io import BytesIO, StringIO
from typing import Any
from uuid import UUID

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.mail import EmailMessage
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.text import slugify
from django.utils.translation import gettext as _
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import Cell

from apps.accounts.models import User
from apps.assets.models import (
    Asset,
    AssetCategory,
    Manufacturer,
    normalize_asset_identifier,
)
from apps.assets.services import create_asset
from apps.audit.services import record_audit_event
from apps.organizations.models import OrganizationUnit
from apps.reports.models import (
    ExchangeStatus,
    ExportFormat,
    ImportBatch,
    ImportBatchStatus,
    ImportPreviewRow,
    ImportRowStatus,
    ImportType,
    ReportExport,
    ScheduledReport,
    ScheduledReportCadence,
)
from apps.reports.policies import (
    can_confirm_import,
    can_export_report,
    can_export_report_field,
    can_preview_import,
)
from apps.reports.selectors import (
    report_field_names,
    report_field_sensitivity,
    report_rows,
    report_title,
)
from apps.service_desk.models import Ticket
from apps.software_assets.models import (
    InstallationSource,
    SoftwareProduct,
    SoftwareVersion,
    normalize_software_label,
)
from apps.software_assets.services import register_installation
from apps.work_management.models import WorkOrder
from apps.work_management.services import record_work_log


@dataclass(frozen=True)
class GeneratedExport:
    """Generated report export payload."""

    export: ReportExport
    content: str | bytes
    content_type: str
    filename: str


@dataclass(frozen=True)
class ImportRowApplicationResult:
    """Result metadata for one confirmed import preview row."""

    target_object_type: str
    target_object_id: str
    result_message: str
    applied: bool


@transaction.atomic
def generate_report_export(
    *,
    actor: User | AnonymousUser,
    report_type: str,
    export_format: str = ExportFormat.CSV,
) -> GeneratedExport:
    """Generate a controlled report export and audit metadata."""
    if not can_export_report(actor, report_type):
        raise PermissionDenied
    if export_format not in ExportFormat.values:
        raise ValidationError(_("Unsupported export format."))

    user = actor if isinstance(actor, User) and actor.is_authenticated else None
    all_fields = report_field_names(report_type)
    fields = _allowed_export_fields(
        actor=actor,
        report_type=report_type,
        field_names=all_fields,
    )
    if not fields:
        raise PermissionDenied
    rows = report_rows(actor, report_type)
    filename = _export_filename(report_type, export_format)
    export = ReportExport.objects.create(
        report_type=report_type,
        export_format=export_format,
        status=ExchangeStatus.PENDING,
        requested_by=user,
        field_names=fields,
        file_name=filename,
    )

    if export_format == ExportFormat.CSV:
        content: str | bytes = _rows_to_csv(rows, fields)
        content_type = "text/csv; charset=utf-8"
    else:
        content = _rows_to_xlsx(rows, fields, sheet_title=report_title(report_type))
        content_type = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
    export.status = ExchangeStatus.COMPLETED
    export.row_count = len(rows)
    export.completed_at = timezone.now()
    export.full_clean()
    export.save()
    record_audit_event(
        actor=actor,
        action="reports.export.generated",
        object_type="reports.ReportExport",
        object_id=str(export.pk),
        new_values={
            "report_type": report_type,
            "export_format": export_format,
            "row_count": export.row_count,
            "field_names": fields,
            "field_sensitivity": {
                field: report_field_sensitivity(report_type, field) for field in fields
            },
        },
        reason=_("Controlled report export generated."),
    )
    return GeneratedExport(
        export=export,
        content=content,
        content_type=content_type,
        filename=filename,
    )


@transaction.atomic
def preview_csv_import(
    *,
    actor: User,
    import_type: str,
    original_filename: str,
    content: str,
) -> ImportBatch:
    """Create a CSV import preview without mutating operational records."""
    return preview_import(
        actor=actor,
        import_type=import_type,
        original_filename=original_filename,
        content=content,
        file_format=ExportFormat.CSV,
    )


@transaction.atomic
def preview_import(
    *,
    actor: User,
    import_type: str,
    original_filename: str,
    content: str | bytes,
    file_format: str | None = None,
) -> ImportBatch:
    """Create a CSV/XLSX import preview without mutating operational records."""
    if not can_preview_import(actor, import_type):
        raise PermissionDenied
    if import_type not in ImportType.values:
        raise ValidationError(_("Unsupported import type."))
    resolved_format = file_format or _file_format_from_name(original_filename)
    if resolved_format not in {ExportFormat.CSV, ExportFormat.XLSX}:
        raise ValidationError(_("Only CSV or XLSX import preview is supported now."))
    if resolved_format == ExportFormat.CSV and not original_filename.lower().endswith(
        ".csv"
    ):
        raise ValidationError(_("CSV import preview requires a .csv file."))
    if resolved_format == ExportFormat.XLSX and not original_filename.lower().endswith(
        ".xlsx"
    ):
        raise ValidationError(_("XLSX import preview requires a .xlsx file."))

    batch = ImportBatch(
        import_type=import_type,
        file_format=resolved_format,
        status=ImportBatchStatus.PENDING,
        original_filename=original_filename,
        uploaded_by=actor,
    )
    batch.full_clean()
    batch.save()

    rows = _parse_import_rows(content=content, file_format=resolved_format)
    if not rows:
        batch.status = ImportBatchStatus.FAILED
        batch.notes = _("Import header is required.")
        batch.save(update_fields=["status", "notes"])
        raise ValidationError(_("Import header is required."))

    seen_keys: set[str] = set()
    total_rows = valid_rows = invalid_rows = duplicate_rows = 0
    for row_number, raw_row in rows:
        total_rows += 1
        raw_data = _clean_raw_row(raw_row)
        normalized_data, errors, matching_key = _validate_preview_row(
            import_type,
            raw_data,
        )
        status = ImportRowStatus.VALID
        if errors:
            status = ImportRowStatus.INVALID
            invalid_rows += 1
        elif matching_key and matching_key in seen_keys:
            status = ImportRowStatus.DUPLICATE
            errors.append(_("Duplicate row in preview payload."))
            duplicate_rows += 1
        else:
            valid_rows += 1
        if matching_key:
            seen_keys.add(matching_key)
        ImportPreviewRow.objects.create(
            batch=batch,
            row_number=row_number,
            status=status,
            matching_key=matching_key,
            raw_data=raw_data,
            normalized_data=normalized_data,
            errors=[str(error) for error in errors],
        )

    batch.status = ImportBatchStatus.COMPLETED
    batch.total_rows = total_rows
    batch.valid_rows = valid_rows
    batch.invalid_rows = invalid_rows
    batch.duplicate_rows = duplicate_rows
    batch.preview_completed_at = timezone.now()
    batch.full_clean()
    batch.save()
    record_audit_event(
        actor=actor,
        action="reports.import_preview.created",
        object_type="reports.ImportBatch",
        object_id=str(batch.pk),
        new_values={
            "import_type": import_type,
            "file_format": resolved_format,
            "total_rows": total_rows,
            "valid_rows": valid_rows,
            "invalid_rows": invalid_rows,
            "duplicate_rows": duplicate_rows,
        },
        reason=_("Import preview created without applying changes."),
    )
    return batch


def deliver_scheduled_report(
    *,
    scheduled_report: ScheduledReport,
    now: datetime | None = None,
) -> ReportExport:
    """Generate and email one scheduled report delivery."""
    run_at = now or timezone.now()
    if not scheduled_report.is_active:
        raise ValidationError(_("Scheduled report is inactive."))

    recipients: list[str] = []
    try:
        recipients = _scheduled_report_recipients(scheduled_report)
        if not recipients:
            raise ValidationError(
                _("Scheduled report requires at least one recipient.")
            )
        generated = generate_report_export(
            actor=scheduled_report.created_by or AnonymousUser(),
            report_type=scheduled_report.report_type,
            export_format=scheduled_report.export_format,
        )
        message = EmailMessage(
            subject=_("Scheduled report: %(name)s") % {"name": scheduled_report.name},
            body=_("The scheduled report is attached."),
            to=recipients,
        )
        attachment_content = generated.content
        if isinstance(attachment_content, str):
            attachment_content = attachment_content.encode("utf-8")
        message.attach(generated.filename, attachment_content, generated.content_type)
        message.send(fail_silently=False)
    except Exception as exc:
        scheduled_report.last_run_at = run_at
        scheduled_report.last_delivery_status = ExchangeStatus.FAILED
        scheduled_report.last_error_message = str(exc)
        scheduled_report.full_clean()
        scheduled_report.save(
            update_fields=[
                "last_run_at",
                "last_delivery_status",
                "last_error_message",
                "updated_at",
            ]
        )
        record_audit_event(
            actor=scheduled_report.created_by,
            action="reports.scheduled_report.delivery_failed",
            object_type="reports.ScheduledReport",
            object_id=str(scheduled_report.pk),
            new_values={"error": str(exc)},
        )
        raise

    scheduled_report.last_run_at = run_at
    scheduled_report.next_run_at = _next_run_at(
        scheduled_report.cadence,
        from_datetime=run_at,
    )
    scheduled_report.last_delivery_status = ExchangeStatus.COMPLETED
    scheduled_report.last_error_message = ""
    scheduled_report.full_clean()
    scheduled_report.save(
        update_fields=[
            "last_run_at",
            "next_run_at",
            "last_delivery_status",
            "last_error_message",
            "updated_at",
        ]
    )
    record_audit_event(
        actor=scheduled_report.created_by,
        action="reports.scheduled_report.delivered",
        object_type="reports.ScheduledReport",
        object_id=str(scheduled_report.pk),
        new_values={
            "report_type": scheduled_report.report_type,
            "export_format": scheduled_report.export_format,
            "recipient_count": len(recipients),
            "report_export_id": str(generated.export.pk),
        },
    )
    return generated.export


def deliver_due_scheduled_reports(*, now: datetime | None = None) -> int:
    """Deliver active scheduled reports due at or before now."""
    run_at = now or timezone.now()
    delivered_count = 0
    for scheduled_report in ScheduledReport.objects.filter(
        is_active=True,
        next_run_at__isnull=False,
        next_run_at__lte=run_at,
    ).select_related("created_by"):
        try:
            deliver_scheduled_report(scheduled_report=scheduled_report, now=run_at)
        except Exception:
            continue
        else:
            delivered_count += 1
    return delivered_count


@transaction.atomic
def confirm_import_batch(
    *,
    actor: User,
    batch: ImportBatch,
    reason: str,
) -> ImportBatch:
    """Confirm a completed import preview and apply safe create-only domain changes."""
    if not can_confirm_import(actor, batch.import_type):
        raise PermissionDenied
    if not reason.strip():
        raise ValidationError(_("Import confirmation reason is required."))

    locked_batch = ImportBatch.objects.select_for_update().get(pk=batch.pk)
    if locked_batch.status == ImportBatchStatus.CONFIRMED:
        return locked_batch
    if locked_batch.status != ImportBatchStatus.COMPLETED:
        raise ValidationError(_("Only completed import previews can be confirmed."))
    if locked_batch.invalid_rows or locked_batch.duplicate_rows:
        raise ValidationError(
            _(
                "Import batch contains invalid or duplicate rows "
                "and cannot be confirmed."
            )
        )

    rows = list(locked_batch.rows.select_for_update().order_by("row_number"))
    applied_rows = skipped_rows = 0
    for row in rows:
        try:
            result = _apply_import_preview_row(
                actor=actor,
                import_type=locked_batch.import_type,
                row=row,
                reason=reason,
            )
        except ValidationError as exc:
            raise ValidationError(
                _("Import row %(row_number)s could not be applied: %(error)s")
                % {
                    "row_number": row.row_number,
                    "error": _validation_error_text(exc),
                }
            ) from exc
        row.target_object_type = result.target_object_type
        row.target_object_id = result.target_object_id
        row.result_message = result.result_message
        row.applied_at = timezone.now()
        row.full_clean()
        row.save(
            update_fields=[
                "target_object_type",
                "target_object_id",
                "result_message",
                "applied_at",
            ]
        )
        if result.applied:
            applied_rows += 1
        else:
            skipped_rows += 1

    locked_batch.status = ImportBatchStatus.CONFIRMED
    locked_batch.confirmed_by = actor
    locked_batch.confirmed_at = timezone.now()
    locked_batch.confirmation_reason = reason.strip()
    locked_batch.applied_rows = applied_rows
    locked_batch.skipped_rows = skipped_rows
    locked_batch.full_clean()
    locked_batch.save()
    record_audit_event(
        actor=actor,
        action="reports.import_batch.confirmed",
        object_type="reports.ImportBatch",
        object_id=str(locked_batch.pk),
        new_values={
            "import_type": locked_batch.import_type,
            "total_rows": locked_batch.total_rows,
            "applied_rows": applied_rows,
            "skipped_rows": skipped_rows,
        },
        reason=reason,
    )
    return locked_batch


def _rows_to_csv(rows: list[dict[str, Any]], fields: list[str]) -> str:
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field, "") for field in fields})
    return output.getvalue()


def _rows_to_xlsx(
    rows: list[dict[str, Any]],
    fields: list[str],
    *,
    sheet_title: str,
) -> bytes:
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = (sheet_title or "Report")[:31]
    worksheet.append(fields)
    for row in rows:
        worksheet.append([row.get(field, "") for field in fields])
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _allowed_export_fields(
    *,
    actor: User | AnonymousUser,
    report_type: str,
    field_names: list[str],
) -> list[str]:
    return [
        field_name
        for field_name in field_names
        if can_export_report_field(
            actor,
            report_type=report_type,
            field_name=field_name,
        )
    ]


def _export_filename(report_type: str, export_format: str) -> str:
    title = slugify(report_title(report_type)) or report_type.lower()
    timestamp = timezone.now().strftime("%Y%m%d-%H%M%S")
    extension = "xlsx" if export_format == ExportFormat.XLSX else "csv"
    return f"{title}-{timestamp}.{extension}"


def _file_format_from_name(filename: str) -> str:
    lowered_filename = filename.lower()
    if lowered_filename.endswith(".csv"):
        return ExportFormat.CSV
    if lowered_filename.endswith(".xlsx"):
        return ExportFormat.XLSX
    raise ValidationError(_("Only CSV or XLSX import preview is supported now."))


def _parse_import_rows(
    *,
    content: str | bytes,
    file_format: str,
) -> list[tuple[int, dict[str, Any]]]:
    if file_format == ExportFormat.CSV:
        if isinstance(content, bytes):
            content = content.decode("utf-8-sig")
        reader = csv.DictReader(StringIO(content))
        if reader.fieldnames is None:
            return []
        return [(row_number, raw_row) for row_number, raw_row in enumerate(reader, 2)]
    if not isinstance(content, bytes):
        content = content.encode("utf-8")
    workbook = load_workbook(BytesIO(content), read_only=True, data_only=False)
    worksheet = workbook.active
    rows = list(worksheet.iter_rows())
    if not rows:
        return []
    headers = [_xlsx_cell_to_string(cell).strip() for cell in rows[0]]
    if not any(headers):
        return []
    parsed_rows: list[tuple[int, dict[str, Any]]] = []
    for row_number, cells in enumerate(rows[1:], start=2):
        raw_row: dict[str, Any] = {}
        row_has_values = False
        for index, header in enumerate(headers):
            if not header:
                continue
            cell = cells[index] if index < len(cells) else None
            value = _xlsx_cell_to_string(cell)
            if value:
                row_has_values = True
            raw_row[header] = value
        if row_has_values:
            parsed_rows.append((row_number, raw_row))
    return parsed_rows


def _xlsx_cell_to_string(cell: Cell | None) -> str:
    if cell is None or cell.value is None:
        return ""
    value = cell.value
    if isinstance(value, str) and value.startswith("="):
        raise ValidationError(_("XLSX formulas are not allowed in import preview."))
    return str(value).strip()


def _clean_raw_row(raw_row: dict[str, Any]) -> dict[str, str]:
    return {
        str(key or "").strip(): str(value or "").strip()
        for key, value in raw_row.items()
        if key is not None
    }


def _validate_preview_row(
    import_type: str,
    raw_data: dict[str, str],
) -> tuple[dict[str, str], list[str], str]:
    normalized_data = {key: value.strip() for key, value in raw_data.items()}
    if import_type == ImportType.ASSETS:
        return _validate_asset_preview_row(normalized_data)
    if import_type == ImportType.SOFTWARE_INSTALLATIONS:
        return _validate_software_installation_preview_row(normalized_data)
    if import_type == ImportType.WORK_LOGS:
        return _validate_work_log_preview_row(normalized_data)
    return normalized_data, [str(_("Unsupported import type."))], ""


def _validate_asset_preview_row(
    row: dict[str, str],
) -> tuple[dict[str, str], list[str], str]:
    errors: list[str] = []
    identifiers = [
        row.get("public_id", ""),
        row.get("inventory_number", ""),
        row.get("external_identifier", ""),
        row.get("serial_number", ""),
    ]
    if not any(identifiers):
        errors.append(
            str(
                _(
                    "Asset preview requires public_id, inventory_number, "
                    "external_identifier or serial_number."
                )
            )
        )
    matching_key = next((value for value in identifiers if value), "")
    return row, errors, f"asset:{matching_key.casefold()}" if matching_key else ""


def _validate_software_installation_preview_row(
    row: dict[str, str],
) -> tuple[dict[str, str], list[str], str]:
    errors: list[str] = []
    product_name = row.get("product_name", "")
    target = (
        row.get("target_asset_public_id", "")
        or row.get("target_user", "")
        or row.get("target_location", "")
    )
    if not product_name:
        errors.append(str(_("Software installation preview requires product_name.")))
    if not target:
        errors.append(
            str(
                _(
                    "Software installation preview requires target_asset_public_id, "
                    "target_user or target_location."
                )
            )
        )
    version = row.get("version", "")
    matching_key = "|".join(
        [product_name.casefold(), version.casefold(), target.casefold()]
    )
    if product_name and target:
        return row, errors, f"software-installation:{matching_key}"
    return row, errors, ""


def _validate_work_log_preview_row(
    row: dict[str, str],
) -> tuple[dict[str, str], list[str], str]:
    errors: list[str] = []
    parent = row.get("work_order_number", "") or row.get("ticket_number", "")
    for field_name in ["work_date", "duration_minutes", "performed_action", "result"]:
        if not row.get(field_name, ""):
            errors.append(
                str(_("Work log preview requires %(field)s.") % {"field": field_name})
            )
    if not parent:
        errors.append(
            str(_("Work log preview requires work_order_number or ticket_number."))
        )
    matching_key = "|".join(
        [
            parent.casefold(),
            row.get("work_date", "").casefold(),
            row.get("performed_action", "").casefold(),
        ]
    )
    return row, errors, f"work-log:{matching_key}" if parent else ""


def _apply_import_preview_row(
    *,
    actor: User,
    import_type: str,
    row: ImportPreviewRow,
    reason: str,
) -> ImportRowApplicationResult:
    if row.status != ImportRowStatus.VALID:
        raise ValidationError(_("Only valid import rows can be applied."))
    if import_type == ImportType.ASSETS:
        return _apply_asset_import_row(actor=actor, row=row, reason=reason)
    if import_type == ImportType.SOFTWARE_INSTALLATIONS:
        return _apply_software_installation_import_row(
            actor=actor,
            row=row,
            reason=reason,
        )
    if import_type == ImportType.WORK_LOGS:
        return _apply_work_log_import_row(actor=actor, row=row, reason=reason)
    raise ValidationError(_("Unsupported import type."))


def _apply_asset_import_row(
    *,
    actor: User,
    row: ImportPreviewRow,
    reason: str,
) -> ImportRowApplicationResult:
    data = _row_data(row)
    existing_asset = _find_existing_asset(data)
    if existing_asset is not None:
        return ImportRowApplicationResult(
            target_object_type="assets.Asset",
            target_object_id=str(existing_asset.pk),
            result_message=str(_("Existing asset matched; no changes applied.")),
            applied=False,
        )

    if data.get("public_id"):
        raise ValidationError(
            _("Unknown public_id cannot be used to create a new asset.")
        )
    if data.get("external_identifier") and not (
        data.get("inventory_number") or data.get("serial_number")
    ):
        raise ValidationError(
            _(
                "External asset identifiers require a dedicated identifier service "
                "and cannot create assets in the MVP import flow."
            )
        )

    category_code = data.get("category_code", "")
    manufacturer_code = data.get("manufacturer_code", "")
    if not category_code or not manufacturer_code:
        raise ValidationError(
            _("Asset import confirmation requires category_code and manufacturer_code.")
        )
    category = _get_asset_category(category_code)
    manufacturer = _get_manufacturer(manufacturer_code)
    responsible_unit = _get_optional_unit(data.get("responsible_unit_code", ""))
    asset = create_asset(
        actor=actor,
        category=category,
        manufacturer=manufacturer,
        inventory_number=data.get("inventory_number", ""),
        serial_number=data.get("serial_number", ""),
        responsible_unit=responsible_unit,
        hostname=data.get("hostname", ""),
        mac_address=data.get("mac_address", ""),
        ip_address=data.get("ip_address") or None,
        notes=data.get("notes", ""),
        reason=reason,
    )
    return ImportRowApplicationResult(
        target_object_type="assets.Asset",
        target_object_id=str(asset.pk),
        result_message=str(_("Asset created from confirmed import row.")),
        applied=True,
    )


def _apply_software_installation_import_row(
    *,
    actor: User,
    row: ImportPreviewRow,
    reason: str,
) -> ImportRowApplicationResult:
    data = _row_data(row)
    product = _get_software_product(
        product_name=data.get("product_name", ""),
        vendor_code=data.get("vendor_code", ""),
    )
    version = _get_optional_software_version(
        product=product,
        version_label=data.get("version", ""),
    )
    target_asset = _get_optional_asset_by_public_id(
        data.get("target_asset_public_id", "")
    )
    target_user = _get_optional_user_by_username(data.get("target_user", ""))
    if target_asset is None and target_user is None:
        raise ValidationError(
            _(
                "Software installation confirmation requires target_asset_public_id "
                "or target_user. Location-only imports need structured location "
                "matching and are not enabled for the MVP release candidate."
            )
        )
    installed_at = _parse_optional_date(data.get("installed_at", ""))
    installation = register_installation(
        actor=actor,
        product=product,
        version=version,
        target_asset=target_asset,
        target_user=target_user,
        source=InstallationSource.IMPORT,
        installed_at=installed_at,
        verification_notes=data.get("verification_notes", ""),
        reason=reason,
    )
    return ImportRowApplicationResult(
        target_object_type="software_assets.SoftwareInstallation",
        target_object_id=str(installation.pk),
        result_message=str(
            _("Software installation created from confirmed import row.")
        ),
        applied=True,
    )


def _apply_work_log_import_row(
    *,
    actor: User,
    row: ImportPreviewRow,
    reason: str,
) -> ImportRowApplicationResult:
    data = _row_data(row)
    work_order = _get_optional_work_order(data.get("work_order_number", ""))
    ticket = _get_optional_ticket(data.get("ticket_number", ""))
    if work_order is None and ticket is None:
        raise ValidationError(
            _("Work log import confirmation requires a parent record.")
        )
    work_date = _parse_required_date(data.get("work_date", ""))
    duration_minutes = _parse_positive_int(data.get("duration_minutes", ""))
    work_log = record_work_log(
        actor=actor,
        work_order=work_order,
        ticket=ticket,
        work_date=work_date,
        duration_minutes=duration_minutes,
        performed_action=data.get("performed_action", ""),
        result=data.get("result", ""),
        reason=reason,
    )
    return ImportRowApplicationResult(
        target_object_type="work_management.WorkLog",
        target_object_id=str(work_log.pk),
        result_message=str(_("Work log recorded from confirmed import row.")),
        applied=True,
    )


def _row_data(row: ImportPreviewRow) -> dict[str, str]:
    return {key: str(value).strip() for key, value in row.normalized_data.items()}


def _find_existing_asset(row: dict[str, str]) -> Asset | None:
    public_id = row.get("public_id", "")
    if public_id:
        return _get_optional_asset_by_public_id(public_id)
    inventory_number = row.get("inventory_number", "")
    if inventory_number:
        asset = Asset.objects.filter(inventory_number=inventory_number).first()
        if asset is not None:
            return asset
    serial_number = row.get("serial_number", "")
    if serial_number:
        asset = Asset.objects.filter(
            normalized_serial_number=normalize_asset_identifier(serial_number)
        ).first()
        if asset is not None:
            return asset
    return None


def _get_optional_asset_by_public_id(public_id: str) -> Asset | None:
    if not public_id:
        return None
    try:
        parsed_public_id = UUID(public_id)
    except ValueError as exc:
        raise ValidationError(_("Asset public_id must be a valid UUID.")) from exc
    try:
        return Asset.objects.get(public_id=parsed_public_id)
    except Asset.DoesNotExist as exc:
        raise ValidationError(_("Asset public_id was not found.")) from exc


def _get_asset_category(code: str) -> AssetCategory:
    try:
        return AssetCategory.objects.get(code=code, is_active=True)
    except AssetCategory.DoesNotExist as exc:
        raise ValidationError(_("Asset category was not found.")) from exc


def _get_manufacturer(code: str) -> Manufacturer:
    try:
        return Manufacturer.objects.get(code=code, is_active=True)
    except Manufacturer.DoesNotExist as exc:
        raise ValidationError(_("Asset manufacturer was not found.")) from exc


def _get_optional_unit(code: str) -> OrganizationUnit | None:
    if not code:
        return None
    try:
        return OrganizationUnit.objects.get(code=code, is_active=True)
    except OrganizationUnit.DoesNotExist as exc:
        raise ValidationError(_("Organization unit was not found.")) from exc


def _get_software_product(*, product_name: str, vendor_code: str) -> SoftwareProduct:
    if not product_name:
        raise ValidationError(_("Software product_name is required."))
    queryset = SoftwareProduct.objects.filter(
        normalized_name=normalize_software_label(product_name),
        is_active=True,
    )
    if vendor_code:
        queryset = queryset.filter(vendor__code=vendor_code)
    products = list(queryset[:2])
    if len(products) != 1:
        raise ValidationError(
            _(
                "Software product match must be unique; provide vendor_code when "
                "product_name is ambiguous."
            )
        )
    return products[0]


def _get_optional_software_version(
    *,
    product: SoftwareProduct,
    version_label: str,
) -> SoftwareVersion | None:
    if not version_label:
        return None
    versions = list(
        SoftwareVersion.objects.filter(
            product=product,
            normalized_version=normalize_software_label(version_label),
            is_active=True,
        )[:2]
    )
    if len(versions) != 1:
        raise ValidationError(_("Software version match must be unique."))
    return versions[0]


def _get_optional_user_by_username(username: str) -> User | None:
    if not username:
        return None
    try:
        return User.objects.get(username=username, is_active=True)
    except User.DoesNotExist as exc:
        raise ValidationError(_("Target user was not found.")) from exc


def _get_optional_work_order(number: str) -> WorkOrder | None:
    if not number:
        return None
    try:
        return WorkOrder.objects.get(number=number)
    except WorkOrder.DoesNotExist as exc:
        raise ValidationError(_("Work order was not found.")) from exc


def _get_optional_ticket(number: str) -> Ticket | None:
    if not number:
        return None
    try:
        return Ticket.objects.get(number=number)
    except Ticket.DoesNotExist as exc:
        raise ValidationError(_("Ticket was not found.")) from exc


def _parse_optional_date(value: str) -> date | None:
    if not value:
        return None
    return _parse_required_date(value)


def _parse_required_date(value: str) -> date:
    parsed_date = parse_date(value)
    if parsed_date is None:
        raise ValidationError(_("Date must use ISO format YYYY-MM-DD."))
    return parsed_date


def _parse_positive_int(value: str) -> int:
    try:
        parsed_value = int(value)
    except ValueError as exc:
        raise ValidationError(_("Duration must be a positive integer.")) from exc
    if parsed_value < 1:
        raise ValidationError(_("Duration must be a positive integer."))
    return parsed_value


def _validation_error_text(exc: ValidationError) -> str:
    if hasattr(exc, "messages"):
        return "; ".join(str(message) for message in exc.messages)
    return str(exc)


def _scheduled_report_recipients(scheduled_report: ScheduledReport) -> list[str]:
    return [
        recipient.strip()
        for recipient in scheduled_report.recipients.replace(";", ",").split(",")
        if recipient.strip()
    ]


def _next_run_at(cadence: str, *, from_datetime: datetime) -> datetime:
    if cadence == ScheduledReportCadence.DAILY:
        return from_datetime + timedelta(days=1)
    if cadence == ScheduledReportCadence.WEEKLY:
        return from_datetime + timedelta(weeks=1)
    if cadence == ScheduledReportCadence.MONTHLY:
        return from_datetime + timedelta(days=31)
    raise ValidationError(_("Unsupported scheduled report cadence."))
