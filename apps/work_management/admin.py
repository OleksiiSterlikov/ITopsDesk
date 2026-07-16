"""Admin registration for work management."""

from __future__ import annotations

from django.contrib import admin
from django.db import models
from django.http import HttpRequest

from apps.work_management.models import (
    MaintenanceOccurrence,
    MaintenancePlan,
    MaterialUsage,
    WorkLog,
    WorkOrder,
    WorkOrderAssignment,
    WorkType,
)


@admin.register(WorkType)
class WorkTypeAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "is_active", "updated_at"]
    search_fields = ["code", "name"]
    list_filter = ["is_active"]


class OperationalReadOnlyAdminMixin:
    """Keep operational work records read-only in admin."""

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


@admin.register(WorkOrder)
class WorkOrderAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["number", "title", "work_type", "status", "priority", "created_at"]
    search_fields = ["number", "title", "ticket__number"]
    list_filter = ["status", "priority", "work_type"]


@admin.register(WorkOrderAssignment)
class WorkOrderAssignmentAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["work_order", "assigned_to", "assigned_team", "assigned_by"]
    search_fields = ["work_order__number", "assigned_to__username"]


@admin.register(WorkLog)
class WorkLogAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["author", "work_order", "ticket", "work_date", "duration_minutes"]
    search_fields = [
        "author__username",
        "work_order__number",
        "ticket__number",
        "performed_action",
    ]
    list_filter = ["work_date"]


@admin.register(MaterialUsage)
class MaterialUsageAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["name", "quantity", "unit", "work_log"]
    search_fields = ["name", "work_log__work_order__number"]


@admin.register(MaintenancePlan)
class MaintenancePlanAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["name", "work_type", "interval_days", "next_due_at", "is_active"]
    search_fields = ["name", "description"]
    list_filter = ["is_active", "work_type"]


@admin.register(MaintenanceOccurrence)
class MaintenanceOccurrenceAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["plan", "status", "scheduled_for", "work_order"]
    search_fields = ["plan__name", "work_order__number"]
    list_filter = ["status", "scheduled_for"]
