"""Admin registration for location models."""

from __future__ import annotations

from django.contrib import admin

from apps.locations.models import Building, Floor, Rack, Room, Site


@admin.register(Site)
class SiteAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "responsible_unit", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(Building)
class BuildingAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "site", "responsible_unit", "is_active")
    list_filter = ("is_active", "site")
    search_fields = ("code", "name", "site__code")


@admin.register(Floor)
class FloorAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "building", "level", "is_active")
    list_filter = ("is_active", "building__site")
    search_fields = ("code", "name", "building__code")


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "floor", "responsible_unit", "is_active")
    list_filter = ("is_active", "floor__building__site")
    search_fields = ("code", "name", "floor__code")


@admin.register(Rack)
class RackAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "room", "responsible_unit", "is_active")
    list_filter = ("is_active", "room__floor__building__site")
    search_fields = ("code", "name", "room__code")
