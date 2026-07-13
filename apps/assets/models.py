"""Asset inventory models."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket

MAX_ASSET_ATTACHMENT_SIZE_BYTES = 10 * 1024 * 1024
ALLOWED_ASSET_ATTACHMENT_EXTENSIONS = [
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "txt",
    "docx",
    "xlsx",
]


class AssetLifecycleStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    IN_STOCK = "IN_STOCK", _("In stock")
    IN_USE = "IN_USE", _("In use")
    IN_REPAIR = "IN_REPAIR", _("In repair")
    RESERVED = "RESERVED", _("Reserved")
    RETIRED = "RETIRED", _("Retired")
    WRITTEN_OFF = "WRITTEN_OFF", _("Written off")
    LOST = "LOST", _("Lost")


class AssetCondition(models.TextChoices):
    UNKNOWN = "UNKNOWN", _("Unknown")
    NEW = "NEW", _("New")
    GOOD = "GOOD", _("Good")
    FAIR = "FAIR", _("Fair")
    POOR = "POOR", _("Poor")
    DAMAGED = "DAMAGED", _("Damaged")


class AssetCategory(models.Model):
    """Asset category with category-aware validation flags."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    description = models.TextField(_("description"), blank=True)
    require_inventory_number = models.BooleanField(
        _("require inventory number"),
        default=False,
    )
    require_serial_number = models.BooleanField(
        _("require serial number"),
        default=False,
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("asset category")
        verbose_name_plural = _("asset categories")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class Manufacturer(models.Model):
    """Asset manufacturer."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255, unique=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("manufacturer")
        verbose_name_plural = _("manufacturers")

    def __str__(self) -> str:
        return self.name


class AssetModel(models.Model):
    """Manufacturer model for an asset category."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    category = models.ForeignKey(
        AssetCategory,
        on_delete=models.PROTECT,
        related_name="models",
        verbose_name=_("category"),
    )
    manufacturer = models.ForeignKey(
        Manufacturer,
        on_delete=models.PROTECT,
        related_name="models",
        verbose_name=_("manufacturer"),
    )
    name = models.CharField(_("name"), max_length=255)
    model_number = models.CharField(_("model number"), max_length=120, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["manufacturer__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["category", "manufacturer", "name"],
                name="assets_model_category_manufacturer_name_unique",
            ),
        ]
        verbose_name = _("asset model")
        verbose_name_plural = _("asset models")

    def __str__(self) -> str:
        return f"{self.manufacturer} {self.name}"


def normalize_asset_identifier(value: str) -> str:
    """Normalize identifier values for duplicate checks."""
    return "".join(value.strip().upper().split())


class Asset(models.Model):
    """Equipment or technical asset card."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    inventory_number = models.CharField(
        _("inventory number"),
        max_length=100,
        blank=True,
    )
    serial_number = models.CharField(_("serial number"), max_length=120, blank=True)
    normalized_serial_number = models.CharField(
        _("normalized serial number"),
        max_length=120,
        blank=True,
        db_index=True,
    )
    category = models.ForeignKey(
        AssetCategory,
        on_delete=models.PROTECT,
        related_name="assets",
        verbose_name=_("category"),
    )
    manufacturer = models.ForeignKey(
        Manufacturer,
        on_delete=models.PROTECT,
        related_name="assets",
        verbose_name=_("manufacturer"),
    )
    model = models.ForeignKey(
        AssetModel,
        on_delete=models.PROTECT,
        related_name="assets",
        null=True,
        blank=True,
        verbose_name=_("model"),
    )
    lifecycle_status = models.CharField(
        _("lifecycle status"),
        max_length=30,
        choices=AssetLifecycleStatus.choices,
        default=AssetLifecycleStatus.DRAFT,
    )
    condition = models.CharField(
        _("condition"),
        max_length=30,
        choices=AssetCondition.choices,
        default=AssetCondition.UNKNOWN,
    )
    current_location_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="assets",
        null=True,
        blank=True,
        verbose_name=_("room"),
    )
    current_location_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="assets",
        null=True,
        blank=True,
        verbose_name=_("rack"),
    )
    responsible_person = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="responsible_assets",
        null=True,
        blank=True,
        verbose_name=_("responsible person"),
    )
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="responsible_assets",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_assets",
        null=True,
        blank=True,
        verbose_name=_("assigned user"),
    )
    acquisition_date = models.DateField(_("acquisition date"), null=True, blank=True)
    commissioning_date = models.DateField(
        _("commissioning date"),
        null=True,
        blank=True,
    )
    warranty_end_date = models.DateField(_("warranty end date"), null=True, blank=True)
    purchase_cost = models.DecimalField(
        _("purchase cost"),
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    hostname = models.CharField(_("hostname"), max_length=255, blank=True)
    mac_address = models.CharField(_("MAC address"), max_length=64, blank=True)
    ip_address = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["inventory_number", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["inventory_number"],
                condition=~Q(inventory_number=""),
                name="assets_inventory_number_unique",
            ),
            models.CheckConstraint(
                condition=Q(purchase_cost__isnull=True) | Q(purchase_cost__gte=0),
                name="assets_purchase_cost_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(warranty_end_date__isnull=True)
                | Q(acquisition_date__isnull=True)
                | Q(warranty_end_date__gte=models.F("acquisition_date")),
                name="assets_warranty_after_acquisition",
            ),
        ]
        verbose_name = _("asset")
        verbose_name_plural = _("assets")

    def __str__(self) -> str:
        label = self.inventory_number or str(self.public_id)
        return f"{label} - {self.category.name}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalized_serial_number = normalize_asset_identifier(self.serial_number)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        if self.category_id is not None:
            if self.category.require_inventory_number and not self.inventory_number:
                raise ValidationError(
                    {"inventory_number": _("Inventory number is required.")}
                )
            if self.category.require_serial_number and not self.serial_number:
                raise ValidationError(
                    {"serial_number": _("Serial number is required.")}
                )
        asset_model = self.model
        if asset_model is not None:
            if asset_model.category_id != self.category_id:
                raise ValidationError(
                    {"model": _("Asset model must belong to the selected category.")}
                )
            if asset_model.manufacturer_id != self.manufacturer_id:
                raise ValidationError(
                    {
                        "model": _(
                            "Asset model must belong to the selected manufacturer."
                        )
                    }
                )
        self.normalized_serial_number = normalize_asset_identifier(self.serial_number)

    @property
    def qr_payload(self) -> str:
        return str(self.public_id)


class AssetIdentifier(models.Model):
    """Additional asset identifier with normalized duplicate detection."""

    class IdentifierType(models.TextChoices):
        INVENTORY = "INVENTORY", _("Inventory")
        SERIAL = "SERIAL", _("Serial")
        HOSTNAME = "HOSTNAME", _("Hostname")
        MAC = "MAC", _("MAC")
        IP = "IP", _("IP")
        QR = "QR", _("QR")
        EXTERNAL = "EXTERNAL", _("External")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="identifiers",
        verbose_name=_("asset"),
    )
    identifier_type = models.CharField(
        _("identifier type"),
        max_length=30,
        choices=IdentifierType.choices,
    )
    value = models.CharField(_("value"), max_length=255)
    normalized_value = models.CharField(
        _("normalized value"),
        max_length=255,
        blank=True,
        editable=False,
    )
    is_primary = models.BooleanField(_("primary"), default=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["identifier_type", "value"]
        constraints = [
            models.UniqueConstraint(
                fields=["identifier_type", "normalized_value"],
                name="assets_identifier_type_value_unique",
            ),
        ]
        verbose_name = _("asset identifier")
        verbose_name_plural = _("asset identifiers")

    def __str__(self) -> str:
        return f"{self.identifier_type}: {self.value}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalized_value = normalize_asset_identifier(self.value)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.normalized_value = normalize_asset_identifier(self.value)


class AssetAssignment(models.Model):
    """Asset assignment history."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name=_("asset"),
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_assignments_made",
        verbose_name=_("assigned by"),
    )
    assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_assignment_history",
        null=True,
        blank=True,
        verbose_name=_("assigned user"),
    )
    responsible_person = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_responsibility_history",
        null=True,
        blank=True,
        verbose_name=_("responsible person"),
    )
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="asset_assignment_history",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    location_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="asset_assignment_history",
        null=True,
        blank=True,
        verbose_name=_("room"),
    )
    location_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="asset_assignment_history",
        null=True,
        blank=True,
        verbose_name=_("rack"),
    )
    reason = models.TextField(_("reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(assigned_user__isnull=False)
                    | Q(responsible_person__isnull=False)
                    | Q(responsible_unit__isnull=False)
                    | Q(location_room__isnull=False)
                    | Q(location_rack__isnull=False)
                ),
                name="assets_assignment_target_required",
            ),
        ]
        verbose_name = _("asset assignment")
        verbose_name_plural = _("asset assignments")

    def __str__(self) -> str:
        return f"{self.asset} assigned at {self.created_at:%Y-%m-%d %H:%M}"


class AssetMovement(models.Model):
    """Asset location or assignee movement history."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="movements",
        verbose_name=_("asset"),
    )
    moved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_movements_made",
        verbose_name=_("moved by"),
    )
    from_location_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="asset_movements_from_room",
        null=True,
        blank=True,
        verbose_name=_("from room"),
    )
    to_location_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="asset_movements_to_room",
        null=True,
        blank=True,
        verbose_name=_("to room"),
    )
    from_location_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="asset_movements_from_rack",
        null=True,
        blank=True,
        verbose_name=_("from rack"),
    )
    to_location_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="asset_movements_to_rack",
        null=True,
        blank=True,
        verbose_name=_("to rack"),
    )
    from_assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_movements_from_user",
        null=True,
        blank=True,
        verbose_name=_("from assigned user"),
    )
    to_assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_movements_to_user",
        null=True,
        blank=True,
        verbose_name=_("to assigned user"),
    )
    reason = models.TextField(_("reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("asset movement")
        verbose_name_plural = _("asset movements")

    def __str__(self) -> str:
        return f"{self.asset} moved at {self.created_at:%Y-%m-%d %H:%M}"


class AssetStatusHistory(models.Model):
    """Asset lifecycle status history."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="status_history",
        verbose_name=_("asset"),
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_status_changes_made",
        null=True,
        blank=True,
        verbose_name=_("changed by"),
    )
    previous_status = models.CharField(
        _("previous status"),
        max_length=30,
        choices=AssetLifecycleStatus.choices,
        blank=True,
    )
    new_status = models.CharField(
        _("new status"),
        max_length=30,
        choices=AssetLifecycleStatus.choices,
    )
    reason = models.TextField(_("reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("asset status history")
        verbose_name_plural = _("asset status history")

    def __str__(self) -> str:
        return f"{self.asset} {self.previous_status} -> {self.new_status}"


class AssetAttachment(models.Model):
    """Protected asset attachment metadata."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name=_("asset"),
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_attachments",
        verbose_name=_("uploaded by"),
    )
    file = models.FileField(
        _("file"),
        upload_to="asset_attachments/%Y/%m/",
        validators=[FileExtensionValidator(ALLOWED_ASSET_ATTACHMENT_EXTENSIONS)],
    )
    original_filename = models.CharField(_("original filename"), max_length=255)
    content_type = models.CharField(_("content type"), max_length=120)
    size = models.PositiveIntegerField(_("size"))
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("asset attachment")
        verbose_name_plural = _("asset attachments")

    def __str__(self) -> str:
        return f"{self.asset} - {self.original_filename}"

    def clean(self) -> None:
        super().clean()
        extension = Path(self.original_filename).suffix.lower().lstrip(".")
        if extension not in ALLOWED_ASSET_ATTACHMENT_EXTENSIONS:
            raise ValidationError(
                {"original_filename": _("Attachment file type is not allowed.")}
            )
        if self.size > MAX_ASSET_ATTACHMENT_SIZE_BYTES:
            raise ValidationError({"size": _("Attachment exceeds the size limit.")})


class AssetRelation(models.Model):
    """Relation between two assets."""

    class RelationType(models.TextChoices):
        RELATED = "RELATED", _("Related")
        PART_OF = "PART_OF", _("Part of")
        REPLACES = "REPLACES", _("Replaces")
        DEPENDS_ON = "DEPENDS_ON", _("Depends on")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="outgoing_relations",
        verbose_name=_("from asset"),
    )
    to_asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="incoming_relations",
        verbose_name=_("to asset"),
    )
    relation_type = models.CharField(
        _("relation type"),
        max_length=30,
        choices=RelationType.choices,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_relations_created",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(from_asset=models.F("to_asset")),
                name="assets_relation_not_self",
            ),
            models.UniqueConstraint(
                fields=["from_asset", "to_asset", "relation_type"],
                name="assets_relation_unique",
            ),
        ]
        verbose_name = _("asset relation")
        verbose_name_plural = _("asset relations")

    def __str__(self) -> str:
        return f"{self.from_asset} {self.relation_type} {self.to_asset}"


class AssetTicketLink(models.Model):
    """Link between an asset and a Service Desk ticket."""

    class LinkType(models.TextChoices):
        AFFECTS = "AFFECTS", _("Affects")
        REQUESTED_FOR = "REQUESTED_FOR", _("Requested for")
        WORK_PERFORMED = "WORK_PERFORMED", _("Work performed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    asset = models.ForeignKey(
        Asset,
        on_delete=models.CASCADE,
        related_name="ticket_links",
        verbose_name=_("asset"),
    )
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="asset_links",
        verbose_name=_("ticket"),
    )
    link_type = models.CharField(
        _("link type"),
        max_length=30,
        choices=LinkType.choices,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="asset_ticket_links_created",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["asset", "ticket", "link_type"],
                name="assets_ticket_link_unique",
            ),
        ]
        verbose_name = _("asset ticket link")
        verbose_name_plural = _("asset ticket links")

    def __str__(self) -> str:
        return f"{self.asset} - {self.ticket}"
