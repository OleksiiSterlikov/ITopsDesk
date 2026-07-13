"""Admin registration for asset inventory models."""

from __future__ import annotations

from django.contrib import admin
from django.db import models
from django.http import HttpRequest

from apps.assets.models import (
    Asset,
    AssetAssignment,
    AssetAttachment,
    AssetCategory,
    AssetIdentifier,
    AssetModel,
    AssetMovement,
    AssetRelation,
    AssetStatusHistory,
    AssetTicketLink,
    Manufacturer,
)


class OperationalReadOnlyAdminMixin:
    """Prevent admin edits that would bypass asset services."""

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


@admin.register(AssetCategory)
class AssetCategoryAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "require_inventory_number",
        "require_serial_number",
        "is_active",
    )
    list_filter = ("is_active", "require_inventory_number", "require_serial_number")
    search_fields = ("code", "name")


@admin.register(Manufacturer)
class ManufacturerAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(AssetModel)
class AssetModelAdmin(admin.ModelAdmin):
    list_display = ("name", "manufacturer", "category", "model_number", "is_active")
    list_filter = ("is_active", "category", "manufacturer")
    search_fields = ("name", "model_number", "manufacturer__name")


class AssetIdentifierInline(admin.TabularInline):
    model = AssetIdentifier
    extra = 0
    readonly_fields = (
        "identifier_type",
        "value",
        "normalized_value",
        "is_primary",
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


class AssetStatusHistoryInline(admin.TabularInline):
    model = AssetStatusHistory
    extra = 0
    readonly_fields = (
        "changed_by",
        "previous_status",
        "new_status",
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


@admin.register(Asset)
class AssetAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    date_hierarchy = "created_at"
    list_display = (
        "inventory_number",
        "category",
        "manufacturer",
        "model",
        "lifecycle_status",
        "assigned_user",
    )
    list_filter = ("lifecycle_status", "condition", "category", "manufacturer")
    search_fields = (
        "inventory_number",
        "serial_number",
        "hostname",
        "mac_address",
        "ip_address",
    )
    inlines = [AssetIdentifierInline, AssetStatusHistoryInline]


@admin.register(AssetIdentifier)
class AssetIdentifierAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("asset", "identifier_type", "value", "is_primary")
    list_filter = ("identifier_type", "is_primary")
    search_fields = ("asset__inventory_number", "value", "normalized_value")


@admin.register(AssetAssignment)
class AssetAssignmentAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "asset", "assigned_by", "assigned_user")
    list_filter = ("responsible_unit", "location_room")
    search_fields = ("asset__inventory_number", "assigned_user__username")


@admin.register(AssetMovement)
class AssetMovementAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "asset", "moved_by", "to_location_room")
    list_filter = ("to_location_room", "to_location_rack")
    search_fields = ("asset__inventory_number", "moved_by__username")


@admin.register(AssetStatusHistory)
class AssetStatusHistoryAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "asset",
        "previous_status",
        "new_status",
        "changed_by",
    )
    list_filter = ("new_status",)
    search_fields = ("asset__inventory_number",)


@admin.register(AssetAttachment)
class AssetAttachmentAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "asset", "original_filename", "uploaded_by", "size")
    list_filter = ("content_type",)
    search_fields = ("asset__inventory_number", "original_filename")


@admin.register(AssetRelation)
class AssetRelationAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "created_at",
        "from_asset",
        "relation_type",
        "to_asset",
        "created_by",
    )
    list_filter = ("relation_type",)
    search_fields = ("from_asset__inventory_number", "to_asset__inventory_number")


@admin.register(AssetTicketLink)
class AssetTicketLinkAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("created_at", "asset", "link_type", "ticket", "created_by")
    list_filter = ("link_type",)
    search_fields = ("asset__inventory_number", "ticket__number")
