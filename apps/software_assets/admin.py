"""Admin registration for software asset management."""

from __future__ import annotations

from django.contrib import admin
from django.db import models
from django.http import HttpRequest

from apps.software_assets.models import (
    LicenseAllocation,
    LicenseEntitlement,
    LicenseSecretReference,
    SoftwareEdition,
    SoftwareInstallation,
    SoftwareInstallationHistory,
    SoftwareLicense,
    SoftwareProduct,
    SoftwareRelation,
    SoftwareTicketLink,
    SoftwareVendor,
    SoftwareVersion,
)


@admin.register(SoftwareVendor)
class SoftwareVendorAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "is_active", "updated_at"]
    search_fields = ["code", "name"]
    list_filter = ["is_active"]


@admin.register(SoftwareProduct)
class SoftwareProductAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "vendor",
        "licensing_model",
        "approval_state",
        "support_status",
        "is_active",
    ]
    search_fields = ["name", "vendor__name", "category"]
    list_filter = ["licensing_model", "approval_state", "support_status", "is_active"]


@admin.register(SoftwareEdition)
class SoftwareEditionAdmin(admin.ModelAdmin):
    list_display = ["name", "product", "is_active"]
    search_fields = ["name", "product__name", "product__vendor__name"]
    list_filter = ["is_active"]


@admin.register(SoftwareVersion)
class SoftwareVersionAdmin(admin.ModelAdmin):
    list_display = ["version", "product", "edition", "support_end_date", "is_active"]
    search_fields = ["version", "product__name", "edition__name"]
    list_filter = ["is_active", "support_end_date"]


class OperationalReadOnlyAdminMixin:
    """Keep operational records read-only in admin."""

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


@admin.register(SoftwareLicense)
class SoftwareLicenseAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["license_identifier", "product", "license_type", "status"]
    search_fields = ["license_identifier", "product__name", "contract_reference"]
    list_filter = ["license_type", "status"]


@admin.register(LicenseSecretReference)
class LicenseSecretReferenceAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["license", "provider", "provider_name", "verification_status"]
    search_fields = ["license__license_identifier", "external_identifier"]
    list_filter = ["provider", "verification_status"]


@admin.register(LicenseEntitlement)
class LicenseEntitlementAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["license", "quantity", "valid_from", "valid_until"]
    search_fields = ["license__license_identifier", "license__product__name"]


@admin.register(LicenseAllocation)
class LicenseAllocationAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = [
        "entitlement",
        "quantity",
        "allocated_by",
        "created_at",
        "revoked_at",
    ]
    search_fields = [
        "entitlement__license__license_identifier",
        "allocated_to_asset__inventory_number",
        "allocated_to_user__username",
    ]


@admin.register(SoftwareInstallation)
class SoftwareInstallationAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["product", "version", "lifecycle_state", "source", "created_at"]
    search_fields = [
        "product__name",
        "version__version",
        "target_asset__inventory_number",
        "target_user__username",
    ]
    list_filter = ["lifecycle_state", "source", "installation_type"]


@admin.register(SoftwareInstallationHistory)
class SoftwareInstallationHistoryAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["installation", "event_type", "actor", "created_at"]
    search_fields = ["installation__product__name", "actor__username"]
    list_filter = ["event_type"]


@admin.register(SoftwareRelation)
class SoftwareRelationAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["from_product", "relation_type", "to_product", "created_by"]
    search_fields = ["from_product__name", "to_product__name"]
    list_filter = ["relation_type"]


@admin.register(SoftwareTicketLink)
class SoftwareTicketLinkAdmin(OperationalReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = ["ticket", "product", "license", "installation", "link_type"]
    search_fields = ["ticket__number", "product__name", "license__license_identifier"]
    list_filter = ["link_type"]
