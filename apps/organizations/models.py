"""Organization, team, profile and business role models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


class OrganizationUnit(models.Model):
    """Hierarchical organizational unit."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="children",
        null=True,
        blank=True,
        verbose_name=_("parent unit"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(parent=models.F("id")),
                name="organizations_unit_not_own_parent",
            ),
        ]
        verbose_name = _("organization unit")
        verbose_name_plural = _("organization units")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"

    def clean(self) -> None:
        super().clean()
        if self.parent_id is not None and self.pk == self.parent_id:
            raise ValidationError({"parent": _("A unit cannot be its own parent.")})

        parent = self.parent
        seen_ids = {self.pk}
        while parent is not None:
            if parent.pk in seen_ids:
                raise ValidationError(
                    {"parent": _("Organization unit hierarchy cannot contain cycles.")}
                )
            seen_ids.add(parent.pk)
            parent = parent.parent

    def self_and_ancestor_ids(self) -> list[uuid.UUID]:
        ids = [self.pk]
        parent = self.parent
        while parent is not None:
            ids.append(parent.pk)
            parent = parent.parent
        return ids


class Position(models.Model):
    """Position held by a user inside the organization."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    description = models.TextField(_("description"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("position")
        verbose_name_plural = _("positions")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Team(models.Model):
    """Operational team that can receive role assignments or future queues."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    organization_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="teams",
        verbose_name=_("organization unit"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("team")
        verbose_name_plural = _("teams")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class UserProfile(models.Model):
    """Explicit business profile for the custom user model."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
        verbose_name=_("user"),
    )
    organization_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="user_profiles",
        null=True,
        blank=True,
        verbose_name=_("organization unit"),
    )
    position = models.ForeignKey(
        Position,
        on_delete=models.PROTECT,
        related_name="user_profiles",
        null=True,
        blank=True,
        verbose_name=_("position"),
    )
    phone = models.CharField(_("phone"), max_length=40, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        verbose_name = _("user profile")
        verbose_name_plural = _("user profiles")

    def __str__(self) -> str:
        return str(self.user)


class RoleAssignment(models.Model):
    """Explicit business role assignment with controlled scope."""

    class BusinessRole(models.TextChoices):
        REQUESTER = "REQUESTER", _("Requester")
        TECHNICIAN = "TECHNICIAN", _("Technician")
        ENGINEER = "ENGINEER", _("Engineer")
        TEAM_LEAD = "TEAM_LEAD", _("Team lead")
        ASSET_MANAGER = "ASSET_MANAGER", _("Asset manager")
        SOFTWARE_MANAGER = "SOFTWARE_MANAGER", _("Software manager")
        SERVICE_DESK_MANAGER = "SERVICE_DESK_MANAGER", _("Service desk manager")
        AUDITOR = "AUDITOR", _("Auditor")
        SYSTEM_ADMIN = "SYSTEM_ADMIN", _("System administrator")

    class ScopeType(models.TextChoices):
        GLOBAL = "GLOBAL", _("Global")
        ORGANIZATION_UNIT = "ORGANIZATION_UNIT", _("Organization unit")
        TEAM = "TEAM", _("Team")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="role_assignments",
        verbose_name=_("user"),
    )
    role = models.CharField(_("role"), max_length=40, choices=BusinessRole.choices)
    scope_type = models.CharField(
        _("scope type"),
        max_length=30,
        choices=ScopeType.choices,
        default=ScopeType.GLOBAL,
    )
    organization_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="role_assignments",
        null=True,
        blank=True,
        verbose_name=_("organization unit"),
    )
    team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="role_assignments",
        null=True,
        blank=True,
        verbose_name=_("team"),
    )
    starts_at = models.DateTimeField(_("starts at"), default=timezone.now)
    ends_at = models.DateTimeField(_("ends at"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    reason = models.TextField(_("reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["user", "role", "scope_type"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        scope_type="GLOBAL",
                        organization_unit__isnull=True,
                        team__isnull=True,
                    )
                    | Q(
                        scope_type="ORGANIZATION_UNIT",
                        organization_unit__isnull=False,
                        team__isnull=True,
                    )
                    | Q(
                        scope_type="TEAM",
                        organization_unit__isnull=True,
                        team__isnull=False,
                    )
                ),
                name="organizations_role_assignment_scope_valid",
            ),
            models.CheckConstraint(
                condition=Q(ends_at__isnull=True)
                | Q(ends_at__gt=models.F("starts_at")),
                name="organizations_role_assignment_dates_valid",
            ),
            models.UniqueConstraint(
                fields=["user", "role"],
                condition=Q(is_active=True, scope_type="GLOBAL"),
                name="organizations_unique_active_global_role",
            ),
            models.UniqueConstraint(
                fields=["user", "role", "organization_unit"],
                condition=Q(is_active=True, scope_type="ORGANIZATION_UNIT"),
                name="organizations_unique_active_unit_role",
            ),
            models.UniqueConstraint(
                fields=["user", "role", "team"],
                condition=Q(is_active=True, scope_type="TEAM"),
                name="organizations_unique_active_team_role",
            ),
        ]
        verbose_name = _("role assignment")
        verbose_name_plural = _("role assignments")

    def __str__(self) -> str:
        return f"{self.user} - {self.role} ({self.scope_label})"

    @property
    def scope_label(self) -> str:
        if self.scope_type == self.ScopeType.ORGANIZATION_UNIT:
            return str(self.organization_unit)
        if self.scope_type == self.ScopeType.TEAM:
            return str(self.team)
        return str(self.ScopeType.GLOBAL.label)

    def clean(self) -> None:
        super().clean()
        has_unit = self.organization_unit_id is not None
        has_team = self.team_id is not None

        if self.scope_type == self.ScopeType.GLOBAL and (has_unit or has_team):
            raise ValidationError(
                _("Global role assignments cannot have a unit or team scope.")
            )
        if self.scope_type == self.ScopeType.ORGANIZATION_UNIT and (
            not has_unit or has_team
        ):
            raise ValidationError(
                _("Organization-scoped assignments require one unit and no team.")
            )
        if self.scope_type == self.ScopeType.TEAM and (has_unit or not has_team):
            raise ValidationError(_("Team-scoped assignments require one team only."))
        if self.ends_at is not None and self.ends_at <= self.starts_at:
            raise ValidationError(
                _("Role assignment end time must be after start time.")
            )
