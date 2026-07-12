"""Admin registration for Service Desk models."""

from __future__ import annotations

from django.contrib import admin
from django.db import models
from django.http import HttpRequest

from apps.service_desk.models import (
    SlaEvent,
    SlaPolicy,
    Ticket,
    TicketAssignment,
    TicketAttachment,
    TicketCategory,
    TicketComment,
    TicketHistory,
    TicketPriority,
    TicketQueue,
    TicketRelation,
    TicketStatus,
)


class OperationalReadOnlyAdminMixin:
    """Prevent admin edits that would bypass Service Desk services."""

    model: type[models.Model]

    def has_add_permission(self, request: HttpRequest) -> bool:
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


@admin.register(TicketCategory)
class TicketCategoryAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "parent", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(TicketPriority)
class TicketPriorityAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "level", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(TicketStatus)
class TicketStatusAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_terminal", "is_active", "sort_order")
    list_filter = ("is_terminal", "is_active")
    search_fields = ("code", "name")


@admin.register(TicketQueue)
class TicketQueueAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "team", "organization_unit", "is_active")
    list_filter = ("is_active", "team")
    search_fields = ("code", "name", "team__code")


@admin.register(SlaPolicy)
class SlaPolicyAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "queue",
        "category",
        "priority",
        "first_response_minutes",
        "resolution_minutes",
        "is_active",
    )
    list_filter = ("is_active", "queue", "priority")
    search_fields = ("name",)


class TicketCommentInline(admin.TabularInline):
    model = TicketComment
    extra = 0
    readonly_fields = ("author", "body", "is_internal", "created_at", "updated_at")
    can_delete = False

    def has_add_permission(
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


class TicketHistoryInline(admin.TabularInline):
    model = TicketHistory
    extra = 0
    readonly_fields = (
        "actor",
        "event_type",
        "previous_values",
        "new_values",
        "reason",
        "created_at",
    )
    can_delete = False

    def has_add_permission(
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


@admin.register(Ticket)
class TicketAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    date_hierarchy = "created_at"
    list_display = ("number", "title", "status", "priority", "queue", "assigned_to")
    list_filter = ("status", "priority", "queue", "category")
    search_fields = ("number", "title", "requester__username", "assigned_to__username")
    readonly_fields = (
        "id",
        "number",
        "first_response_due_at",
        "resolution_due_at",
        "first_response_at",
        "resolved_at",
        "closed_at",
        "cancelled_at",
        "created_at",
        "updated_at",
    )
    inlines = [TicketCommentInline, TicketHistoryInline]


@admin.register(TicketAssignment)
class TicketAssignmentAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "ticket",
        "assigned_by",
        "assigned_to",
        "assigned_team",
    )
    list_filter = ("assigned_team", "queue")
    search_fields = ("ticket__number", "assigned_by__username", "assigned_to__username")


@admin.register(TicketAttachment)
class TicketAttachmentAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "ticket", "original_filename", "uploaded_by", "size")
    list_filter = ("content_type",)
    search_fields = ("ticket__number", "original_filename")


@admin.register(SlaEvent)
class SlaEventAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "ticket", "event_type", "due_at", "is_breached")
    list_filter = ("event_type", "is_breached")
    search_fields = ("ticket__number",)


@admin.register(TicketRelation)
class TicketRelationAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "from_ticket",
        "relation_type",
        "to_ticket",
        "created_by",
    )
    list_filter = ("relation_type",)
    search_fields = ("from_ticket__number", "to_ticket__number")


@admin.register(TicketHistory)
class TicketHistoryAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "ticket", "event_type", "actor")
    list_filter = ("event_type",)
    search_fields = ("ticket__number",)
    readonly_fields = (
        "ticket",
        "actor",
        "event_type",
        "previous_values",
        "new_values",
        "reason",
        "created_at",
    )
