"""Admin registration for audit models."""

from __future__ import annotations

from django.contrib import admin
from django.http import HttpRequest

from apps.audit.models import AuditEvent


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    """Read-only admin view for append-only audit events."""

    date_hierarchy = "created_at"
    list_display = ("created_at", "action", "object_type", "object_id", "actor")
    list_filter = ("action", "object_type")
    readonly_fields = (
        "id",
        "actor",
        "action",
        "object_type",
        "object_id",
        "correlation_id",
        "source_ip",
        "previous_values",
        "new_values",
        "reason",
        "created_at",
    )
    search_fields = ("action", "object_type", "object_id", "reason")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: AuditEvent | None = None
    ) -> bool:
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: AuditEvent | None = None
    ) -> bool:
        return False
