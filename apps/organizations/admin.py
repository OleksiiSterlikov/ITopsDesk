"""Admin registration for organization models."""

from __future__ import annotations

from django.contrib import admin

from apps.organizations.models import (
    OrganizationUnit,
    Position,
    RoleAssignment,
    Team,
    UserProfile,
)


@admin.register(OrganizationUnit)
class OrganizationUnitAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "parent", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(Position)
class PositionAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "organization_unit", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "organization_unit", "position", "is_active")
    list_filter = ("is_active",)
    search_fields = ("user__username", "user__email")


@admin.register(RoleAssignment)
class RoleAssignmentAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "scope_type", "scope_label", "is_active")
    list_filter = ("role", "scope_type", "is_active")
    search_fields = ("user__username", "user__email", "reason")
