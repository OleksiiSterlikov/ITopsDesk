"""Reporting and controlled exchange service functions."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.audit.services import record_audit_event
from apps.reports.models import (
    ExchangeStatus,
    ExportFormat,
    ImportBatch,
    ImportPreviewRow,
    ImportRowStatus,
    ImportType,
    ReportExport,
)
from apps.reports.policies import (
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


@dataclass(frozen=True)
class GeneratedExport:
    """Generated report export payload."""

    export: ReportExport
    content: str
    content_type: str
    filename: str


@transaction.atomic
def generate_report_export(
    *,
    actor: User | AnonymousUser,
    report_type: str,
    export_format: str = ExportFormat.CSV,
) -> GeneratedExport:
    """Generate a controlled CSV report export and audit metadata."""
    if not can_export_report(actor, report_type):
        raise PermissionDenied
    if export_format != ExportFormat.CSV:
        raise ValidationError(_("Only CSV export is supported now."))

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
    filename = _export_filename(report_type)
    export = ReportExport.objects.create(
        report_type=report_type,
        export_format=export_format,
        status=ExchangeStatus.PENDING,
        requested_by=user,
        field_names=fields,
        file_name=filename,
    )

    csv_content = _rows_to_csv(rows, fields)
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
        content=csv_content,
        content_type="text/csv; charset=utf-8",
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
    if not can_preview_import(actor, import_type):
        raise PermissionDenied
    if not original_filename.lower().endswith(".csv"):
        raise ValidationError(_("Only CSV import preview is supported now."))
    if import_type not in ImportType.values:
        raise ValidationError(_("Unsupported import type."))

    batch = ImportBatch(
        import_type=import_type,
        file_format=ExportFormat.CSV,
        status=ExchangeStatus.PENDING,
        original_filename=original_filename,
        uploaded_by=actor,
    )
    batch.full_clean()
    batch.save()

    reader = csv.DictReader(StringIO(content))
    if reader.fieldnames is None:
        batch.status = ExchangeStatus.FAILED
        batch.notes = _("CSV header is required.")
        batch.save(update_fields=["status", "notes"])
        raise ValidationError(_("CSV header is required."))

    seen_keys: set[str] = set()
    total_rows = valid_rows = invalid_rows = duplicate_rows = 0
    for row_number, raw_row in enumerate(reader, start=2):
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

    batch.status = ExchangeStatus.COMPLETED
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
            "file_format": ExportFormat.CSV,
            "total_rows": total_rows,
            "valid_rows": valid_rows,
            "invalid_rows": invalid_rows,
            "duplicate_rows": duplicate_rows,
        },
        reason=_("Import preview created without applying changes."),
    )
    return batch


def _rows_to_csv(rows: list[dict[str, Any]], fields: list[str]) -> str:
    output = StringIO()
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field, "") for field in fields})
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


def _export_filename(report_type: str) -> str:
    title = slugify(report_title(report_type)) or report_type.lower()
    timestamp = timezone.now().strftime("%Y%m%d-%H%M%S")
    return f"{title}-{timestamp}.csv"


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
