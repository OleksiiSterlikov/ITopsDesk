"""Hierarchical location models."""

from __future__ import annotations

import uuid

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.organizations.models import OrganizationUnit


class Site(models.Model):
    """Top-level physical site."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="responsible_sites",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("site")
        verbose_name_plural = _("sites")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    @property
    def path_label(self) -> str:
        return self.name


class Building(models.Model):
    """Building inside a site."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    site = models.ForeignKey(
        Site,
        on_delete=models.PROTECT,
        related_name="buildings",
        verbose_name=_("site"),
    )
    code = models.CharField(_("code"), max_length=50)
    name = models.CharField(_("name"), max_length=255)
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="responsible_buildings",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["site__code", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["site", "code"],
                name="locations_building_site_code_unique",
            ),
        ]
        verbose_name = _("building")
        verbose_name_plural = _("buildings")

    def __str__(self) -> str:
        return f"{self.site.code}/{self.code} - {self.name}"

    @property
    def path_label(self) -> str:
        return f"{self.site.path_label} / {self.name}"


class Floor(models.Model):
    """Floor inside a building."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    building = models.ForeignKey(
        Building,
        on_delete=models.PROTECT,
        related_name="floors",
        verbose_name=_("building"),
    )
    code = models.CharField(_("code"), max_length=50)
    name = models.CharField(_("name"), max_length=255)
    level = models.IntegerField(_("level"))
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["building__site__code", "building__code", "level", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["building", "code"],
                name="locations_floor_building_code_unique",
            ),
        ]
        verbose_name = _("floor")
        verbose_name_plural = _("floors")

    def __str__(self) -> str:
        return f"{self.building.site.code}/{self.building.code}/{self.code}"

    @property
    def path_label(self) -> str:
        return f"{self.building.path_label} / {self.name}"


class Room(models.Model):
    """Room inside a floor."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    floor = models.ForeignKey(
        Floor,
        on_delete=models.PROTECT,
        related_name="rooms",
        verbose_name=_("floor"),
    )
    code = models.CharField(_("code"), max_length=50)
    name = models.CharField(_("name"), max_length=255)
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="responsible_rooms",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = [
            "floor__building__site__code",
            "floor__building__code",
            "floor__level",
            "code",
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["floor", "code"],
                name="locations_room_floor_code_unique",
            ),
        ]
        verbose_name = _("room")
        verbose_name_plural = _("rooms")

    def __str__(self) -> str:
        return (
            f"{self.floor.building.site.code}/"
            f"{self.floor.building.code}/{self.floor.code}/{self.code}"
        )

    @property
    def path_label(self) -> str:
        return f"{self.floor.path_label} / {self.name}"


class Rack(models.Model):
    """Rack inside a room."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="racks",
        verbose_name=_("room"),
    )
    code = models.CharField(_("code"), max_length=50)
    name = models.CharField(_("name"), max_length=255)
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="responsible_racks",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = [
            "room__floor__building__site__code",
            "room__floor__building__code",
            "room__floor__level",
            "room__code",
            "code",
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["room", "code"],
                name="locations_rack_room_code_unique",
            ),
        ]
        verbose_name = _("rack")
        verbose_name_plural = _("racks")

    def __str__(self) -> str:
        return (
            f"{self.room.floor.building.site.code}/"
            f"{self.room.floor.building.code}/"
            f"{self.room.floor.code}/{self.room.code}/{self.code}"
        )

    @property
    def path_label(self) -> str:
        return f"{self.room.path_label} / {self.name}"
