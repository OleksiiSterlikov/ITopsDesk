"""Reporting and controlled exchange models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _


class ReportType(models.TextChoices):
    DASHBOARD_SUMMARY = "DASHBOARD_SUMMARY", _("Dashboard summary")
    TICKETS_BY_STATUS = "TICKETS_BY_STATUS", _("Tickets by status")
    ASSETS_BY_STATUS = "ASSETS_BY_STATUS", _("Assets by status")
    SOFTWARE_LICENSE_COMPLIANCE = (
        "SOFTWARE_LICENSE_COMPLIANCE",
        _("Software license compliance"),
    )
    WORK_ORDERS_BY_STATUS = "WORK_ORDERS_BY_STATUS", _("Work orders by status")
    TECHNICIAN_WORKLOAD = "TECHNICIAN_WORKLOAD", _("Technician workload")


class ExportFormat(models.TextChoices):
    CSV = "CSV", _("CSV")
    XLSX = "XLSX", _("XLSX")


class ExchangeStatus(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    COMPLETED = "COMPLETED", _("Completed")
    FAILED = "FAILED", _("Failed")


class ImportBatchStatus(models.TextChoices):
    PENDING = "PENDING", _("Pending")
    COMPLETED = "COMPLETED", _("Completed")
    CONFIRMED = "CONFIRMED", _("Confirmed")
    FAILED = "FAILED", _("Failed")


class ImportType(models.TextChoices):
    ASSETS = "ASSETS", _("Assets")
    SOFTWARE_INSTALLATIONS = "SOFTWARE_INSTALLATIONS", _("Software installations")
    WORK_LOGS = "WORK_LOGS", _("Work logs")


class ImportRowStatus(models.TextChoices):
    VALID = "VALID", _("Valid")
    INVALID = "INVALID", _("Invalid")
    DUPLICATE = "DUPLICATE", _("Duplicate")


class ScheduledReportCadence(models.TextChoices):
    DAILY = "DAILY", _("Daily")
    WEEKLY = "WEEKLY", _("Weekly")
    MONTHLY = "MONTHLY", _("Monthly")


class ReportExport(models.Model):
    """Audit-friendly metadata for a controlled report export."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report_type = models.CharField(
        _("report type"),
        max_length=50,
        choices=ReportType.choices,
    )
    export_format = models.CharField(
        _("export format"),
        max_length=10,
        choices=ExportFormat.choices,
        default=ExportFormat.CSV,
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=ExchangeStatus.choices,
        default=ExchangeStatus.PENDING,
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="report_exports",
        null=True,
        blank=True,
        verbose_name=_("requested by"),
    )
    row_count = models.PositiveIntegerField(_("row count"), default=0)
    field_names = models.JSONField(_("field names"), default=list, blank=True)
    file_name = models.CharField(_("file name"), max_length=255, blank=True)
    error_message = models.TextField(_("error message"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("report export")
        verbose_name_plural = _("report exports")

    def __str__(self) -> str:
        return f"{self.report_type} {self.export_format}"


class ImportBatch(models.Model):
    """Metadata for an import preview and confirmation workflow."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    import_type = models.CharField(
        _("import type"),
        max_length=50,
        choices=ImportType.choices,
    )
    file_format = models.CharField(
        _("file format"),
        max_length=10,
        choices=ExportFormat.choices,
        default=ExportFormat.CSV,
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=ImportBatchStatus.choices,
        default=ImportBatchStatus.PENDING,
    )
    original_filename = models.CharField(_("original filename"), max_length=255)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="import_batches",
        null=True,
        blank=True,
        verbose_name=_("uploaded by"),
    )
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="confirmed_import_batches",
        null=True,
        blank=True,
        verbose_name=_("confirmed by"),
    )
    total_rows = models.PositiveIntegerField(_("total rows"), default=0)
    valid_rows = models.PositiveIntegerField(_("valid rows"), default=0)
    invalid_rows = models.PositiveIntegerField(_("invalid rows"), default=0)
    duplicate_rows = models.PositiveIntegerField(_("duplicate rows"), default=0)
    applied_rows = models.PositiveIntegerField(_("applied rows"), default=0)
    skipped_rows = models.PositiveIntegerField(_("skipped rows"), default=0)
    confirmation_reason = models.TextField(_("confirmation reason"), blank=True)
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    preview_completed_at = models.DateTimeField(
        _("preview completed at"),
        null=True,
        blank=True,
    )
    confirmed_at = models.DateTimeField(_("confirmed at"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("import batch")
        verbose_name_plural = _("import batches")

    def __str__(self) -> str:
        return f"{self.import_type} - {self.original_filename}"

    def clean(self) -> None:
        super().clean()
        if self.file_format != ExportFormat.CSV:
            raise ValidationError(
                {"file_format": _("Only CSV preview is supported now.")}
            )


class ImportPreviewRow(models.Model):
    """Parsed import preview row with row-level errors."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.CASCADE,
        related_name="rows",
        verbose_name=_("batch"),
    )
    row_number = models.PositiveIntegerField(_("row number"))
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=ImportRowStatus.choices,
    )
    matching_key = models.CharField(_("matching key"), max_length=255, blank=True)
    raw_data = models.JSONField(_("raw data"), default=dict)
    normalized_data = models.JSONField(_("normalized data"), default=dict, blank=True)
    errors = models.JSONField(_("errors"), default=list, blank=True)
    target_object_type = models.CharField(
        _("target object type"),
        max_length=100,
        blank=True,
    )
    target_object_id = models.CharField(
        _("target object id"), max_length=100, blank=True
    )
    result_message = models.TextField(_("result message"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    applied_at = models.DateTimeField(_("applied at"), null=True, blank=True)

    class Meta:
        ordering = ["row_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["batch", "row_number"],
                name="reports_import_preview_row_number_unique",
            ),
        ]
        verbose_name = _("import preview row")
        verbose_name_plural = _("import preview rows")

    def __str__(self) -> str:
        return f"{self.batch} row {self.row_number}"


class ScheduledReport(models.Model):
    """Scheduled report metadata without automatic delivery in this slice."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_("name"), max_length=255)
    report_type = models.CharField(
        _("report type"),
        max_length=50,
        choices=ReportType.choices,
    )
    export_format = models.CharField(
        _("export format"),
        max_length=10,
        choices=ExportFormat.choices,
        default=ExportFormat.CSV,
    )
    cadence = models.CharField(
        _("cadence"),
        max_length=20,
        choices=ScheduledReportCadence.choices,
    )
    recipients = models.TextField(_("recipients"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="scheduled_reports",
        null=True,
        blank=True,
        verbose_name=_("created by"),
    )
    next_run_at = models.DateTimeField(_("next run at"), null=True, blank=True)
    last_run_at = models.DateTimeField(_("last run at"), null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("scheduled report")
        verbose_name_plural = _("scheduled reports")

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        super().clean()
        if self.export_format != ExportFormat.CSV:
            raise ValidationError(
                {"export_format": _("Only CSV export is supported now.")}
            )
