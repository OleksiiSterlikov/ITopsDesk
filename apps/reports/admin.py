"""Admin registration for reporting and controlled exchange."""

from __future__ import annotations

from django.contrib import admin
from django.db import models
from django.http import HttpRequest

from apps.reports.models import (
    ImportBatch,
    ImportPreviewRow,
    ReportExport,
    ScheduledReport,
)


class OperationalReadOnlyAdminMixin:
    """Keep operational exchange records read-only in admin."""

    model: type[models.Model]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(
        self,
        request: HttpRequest,
        obj: object | None = None,
    ) -> bool:
        return False

    def has_delete_permission(
        self,
        request: HttpRequest,
        obj: object | None = None,
    ) -> bool:
        return False

    def get_readonly_fields(
        self,
        request: HttpRequest,
        obj: object | None = None,
    ) -> list[str]:
        return [field.name for field in self.model._meta.fields]


@admin.register(ReportExport)
class ReportExportAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = [
        "report_type",
        "export_format",
        "status",
        "requested_by",
        "row_count",
    ]
    search_fields = ["file_name", "requested_by__username"]
    list_filter = ["report_type", "export_format", "status"]


@admin.register(ImportBatch)
class ImportBatchAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = [
        "import_type",
        "file_format",
        "status",
        "uploaded_by",
        "total_rows",
    ]
    search_fields = ["original_filename", "uploaded_by__username"]
    list_filter = ["import_type", "file_format", "status"]


@admin.register(ImportPreviewRow)
class ImportPreviewRowAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["batch", "row_number", "status", "matching_key"]
    search_fields = ["batch__original_filename", "matching_key"]
    list_filter = ["status"]


@admin.register(ScheduledReport)
class ScheduledReportAdmin(admin.ModelAdmin):
    list_display = ["name", "report_type", "cadence", "is_active", "next_run_at"]
    search_fields = ["name", "recipients"]
    list_filter = ["report_type", "cadence", "is_active"]
