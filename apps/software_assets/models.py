"""Software asset and license management models."""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.assets.models import Asset
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit
from apps.service_desk.models import Ticket


class SoftwareApprovalState(models.TextChoices):
    APPROVED = "APPROVED", _("Approved")
    RESTRICTED = "RESTRICTED", _("Restricted")
    PROHIBITED = "PROHIBITED", _("Prohibited")
    UNKNOWN = "UNKNOWN", _("Unknown")


class SoftwareSupportStatus(models.TextChoices):
    SUPPORTED = "SUPPORTED", _("Supported")
    ENDING_SOON = "ENDING_SOON", _("Ending soon")
    UNSUPPORTED = "UNSUPPORTED", _("Unsupported")
    UNKNOWN = "UNKNOWN", _("Unknown")


class SoftwareLicensingModel(models.TextChoices):
    COMMERCIAL = "COMMERCIAL", _("Commercial")
    FREEWARE = "FREEWARE", _("Freeware")
    OPEN_SOURCE = "OPEN_SOURCE", _("Open source")
    TRIAL = "TRIAL", _("Trial")
    INTERNAL = "INTERNAL", _("Internal")
    SAAS = "SAAS", _("SaaS")


class SoftwareLicenseType(models.TextChoices):
    PERPETUAL = "PERPETUAL", _("Perpetual")
    SUBSCRIPTION = "SUBSCRIPTION", _("Subscription")
    OEM = "OEM", _("OEM")
    VOLUME = "VOLUME", _("Volume")
    CONCURRENT = "CONCURRENT", _("Concurrent")
    NAMED_USER = "NAMED_USER", _("Named user")
    DEVICE = "DEVICE", _("Device")


class SoftwareLicenseStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    ACTIVE = "ACTIVE", _("Active")
    EXPIRING = "EXPIRING", _("Expiring")
    EXPIRED = "EXPIRED", _("Expired")
    SUSPENDED = "SUSPENDED", _("Suspended")
    TERMINATED = "TERMINATED", _("Terminated")


class SecretProvider(models.TextChoices):
    PASSWORD_MANAGER = "PASSWORD_MANAGER", _("Password manager")
    VAULT = "VAULT", _("Vault")
    FILE_SAFE = "FILE_SAFE", _("File safe")
    CONTRACT_PORTAL = "CONTRACT_PORTAL", _("Contract portal")
    OTHER = "OTHER", _("Other")


class SecretVerificationStatus(models.TextChoices):
    UNVERIFIED = "UNVERIFIED", _("Unverified")
    VERIFIED = "VERIFIED", _("Verified")
    BROKEN = "BROKEN", _("Broken")
    ROTATION_REQUIRED = "ROTATION_REQUIRED", _("Rotation required")


class InstallationType(models.TextChoices):
    INSTALLED = "INSTALLED", _("Installed")
    PORTABLE = "PORTABLE", _("Portable")
    CLOUD = "CLOUD", _("Cloud")
    SERVER_COMPONENT = "SERVER_COMPONENT", _("Server component")


class InstallationSource(models.TextChoices):
    MANUAL = "MANUAL", _("Manual")
    IMPORT = "IMPORT", _("Import")
    DISCOVERY = "DISCOVERY", _("Discovery")


class InstallationLifecycleState(models.TextChoices):
    PLANNED = "PLANNED", _("Planned")
    INSTALLED = "INSTALLED", _("Installed")
    VERIFIED = "VERIFIED", _("Verified")
    UNVERIFIED = "UNVERIFIED", _("Unverified")
    REMOVAL_PLANNED = "REMOVAL_PLANNED", _("Removal planned")
    REMOVED = "REMOVED", _("Removed")
    UNKNOWN = "UNKNOWN", _("Unknown")


def normalize_software_label(value: str) -> str:
    """Normalize software labels for stable duplicate checks."""
    return " ".join(value.strip().casefold().split())


class SoftwareVendor(models.Model):
    """Software vendor or publisher."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255, unique=True)
    website = models.URLField(_("website"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("software vendor")
        verbose_name_plural = _("software vendors")

    def __str__(self) -> str:
        return self.name


class SoftwareProduct(models.Model):
    """Software product catalog entry."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    vendor = models.ForeignKey(
        SoftwareVendor,
        on_delete=models.PROTECT,
        related_name="products",
        verbose_name=_("vendor"),
    )
    name = models.CharField(_("name"), max_length=255)
    normalized_name = models.CharField(
        _("normalized name"),
        max_length=255,
        blank=True,
        editable=False,
    )
    category = models.CharField(_("category"), max_length=100, blank=True)
    purpose = models.TextField(_("purpose"), blank=True)
    licensing_model = models.CharField(
        _("licensing model"),
        max_length=30,
        choices=SoftwareLicensingModel.choices,
        default=SoftwareLicensingModel.COMMERCIAL,
    )
    support_status = models.CharField(
        _("support status"),
        max_length=30,
        choices=SoftwareSupportStatus.choices,
        default=SoftwareSupportStatus.UNKNOWN,
    )
    approval_state = models.CharField(
        _("approval state"),
        max_length=30,
        choices=SoftwareApprovalState.choices,
        default=SoftwareApprovalState.UNKNOWN,
    )
    notes = models.TextField(_("notes"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["vendor__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["vendor", "normalized_name"],
                name="software_assets_product_vendor_name_unique",
            ),
        ]
        verbose_name = _("software product")
        verbose_name_plural = _("software products")

    def __str__(self) -> str:
        return f"{self.vendor} {self.name}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalized_name = normalize_software_label(self.name)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.normalized_name = normalize_software_label(self.name)


class SoftwareEdition(models.Model):
    """Product edition, such as Standard, Pro or Enterprise."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        SoftwareProduct,
        on_delete=models.CASCADE,
        related_name="editions",
        verbose_name=_("product"),
    )
    name = models.CharField(_("name"), max_length=255)
    normalized_name = models.CharField(
        _("normalized name"),
        max_length=255,
        blank=True,
        editable=False,
    )
    notes = models.TextField(_("notes"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["product__name", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "normalized_name"],
                name="software_assets_edition_product_name_unique",
            ),
        ]
        verbose_name = _("software edition")
        verbose_name_plural = _("software editions")

    def __str__(self) -> str:
        return f"{self.product} {self.name}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalized_name = normalize_software_label(self.name)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.normalized_name = normalize_software_label(self.name)


class SoftwareVersion(models.Model):
    """Product version, optionally tied to an edition."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        SoftwareProduct,
        on_delete=models.CASCADE,
        related_name="versions",
        verbose_name=_("product"),
    )
    edition = models.ForeignKey(
        SoftwareEdition,
        on_delete=models.CASCADE,
        related_name="versions",
        null=True,
        blank=True,
        verbose_name=_("edition"),
    )
    version = models.CharField(_("version"), max_length=120)
    normalized_version = models.CharField(
        _("normalized version"),
        max_length=120,
        blank=True,
        editable=False,
    )
    release_date = models.DateField(_("release date"), null=True, blank=True)
    support_end_date = models.DateField(_("support end date"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["product__name", "version"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "edition", "normalized_version"],
                condition=Q(edition__isnull=False),
                name="software_assets_version_product_edition_unique",
            ),
            models.UniqueConstraint(
                fields=["product", "normalized_version"],
                condition=Q(edition__isnull=True),
                name="software_assets_version_product_unique",
            ),
        ]
        verbose_name = _("software version")
        verbose_name_plural = _("software versions")

    def __str__(self) -> str:
        return f"{self.product} {self.version}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.normalized_version = normalize_software_label(self.version)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.normalized_version = normalize_software_label(self.version)
        if self.edition is not None and self.edition.product_id != self.product_id:
            raise ValidationError(
                {"edition": _("Edition must belong to the selected product.")}
            )


class SoftwareLicense(models.Model):
    """Software license agreement or entitlement container."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    license_identifier = models.CharField(
        _("license identifier"),
        max_length=120,
        unique=True,
    )
    product = models.ForeignKey(
        SoftwareProduct,
        on_delete=models.PROTECT,
        related_name="licenses",
        verbose_name=_("product"),
    )
    edition = models.ForeignKey(
        SoftwareEdition,
        on_delete=models.PROTECT,
        related_name="licenses",
        null=True,
        blank=True,
        verbose_name=_("edition"),
    )
    license_type = models.CharField(
        _("license type"),
        max_length=30,
        choices=SoftwareLicenseType.choices,
        default=SoftwareLicenseType.SUBSCRIPTION,
    )
    status = models.CharField(
        _("status"),
        max_length=30,
        choices=SoftwareLicenseStatus.choices,
        default=SoftwareLicenseStatus.DRAFT,
    )
    valid_from = models.DateField(_("valid from"), null=True, blank=True)
    valid_until = models.DateField(_("valid until"), null=True, blank=True)
    support_end_date = models.DateField(_("support end date"), null=True, blank=True)
    supplier = models.CharField(_("supplier"), max_length=255, blank=True)
    contract_reference = models.CharField(
        _("contract reference"),
        max_length=255,
        blank=True,
    )
    cost = models.DecimalField(
        _("cost"),
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="software_licenses",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["license_identifier"]
        constraints = [
            models.CheckConstraint(
                condition=Q(cost__isnull=True) | Q(cost__gte=0),
                name="software_assets_license_cost_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(valid_from__isnull=True)
                | Q(valid_until__isnull=True)
                | Q(valid_until__gte=models.F("valid_from")),
                name="software_assets_license_dates_valid",
            ),
        ]
        verbose_name = _("software license")
        verbose_name_plural = _("software licenses")

    def __str__(self) -> str:
        return self.license_identifier

    def clean(self) -> None:
        super().clean()
        if self.edition is not None and self.edition.product_id != self.product_id:
            raise ValidationError(
                {"edition": _("Edition must belong to the selected product.")}
            )


class LicenseSecretReference(models.Model):
    """External reference to a license secret stored outside ITOps Desk."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    license = models.OneToOneField(
        SoftwareLicense,
        on_delete=models.CASCADE,
        related_name="secret_reference",
        verbose_name=_("license"),
    )
    provider = models.CharField(
        _("provider"),
        max_length=30,
        choices=SecretProvider.choices,
        default=SecretProvider.PASSWORD_MANAGER,
    )
    provider_name = models.CharField(
        _("provider name"),
        max_length=120,
        default="KeePassXC",
    )
    external_identifier = models.CharField(_("external identifier"), max_length=500)
    masked_value = models.CharField(_("masked value"), max_length=120, blank=True)
    responsible_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="license_secret_references",
        null=True,
        blank=True,
        verbose_name=_("responsible unit"),
    )
    owner_contact = models.CharField(_("owner contact"), max_length=255, blank=True)
    verification_status = models.CharField(
        _("verification status"),
        max_length=30,
        choices=SecretVerificationStatus.choices,
        default=SecretVerificationStatus.UNVERIFIED,
    )
    last_verified_at = models.DateTimeField(
        _("last verified at"),
        null=True,
        blank=True,
    )
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="license_secret_references_verified",
        null=True,
        blank=True,
        verbose_name=_("verified by"),
    )
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["license__license_identifier"]
        verbose_name = _("license secret reference")
        verbose_name_plural = _("license secret references")

    def __str__(self) -> str:
        return f"{self.license} - {self.provider_name}"

    def clean(self) -> None:
        super().clean()
        if self.provider == SecretProvider.OTHER and not self.notes:
            raise ValidationError(
                {"notes": _("Notes are required for OTHER provider.")}
            )
        if self.external_identifier.strip() == self.masked_value.strip():
            raise ValidationError(
                {
                    "external_identifier": _(
                        "External identifier must not duplicate the masked value."
                    )
                }
            )


class LicenseEntitlement(models.Model):
    """Purchased or granted license quantity."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    license = models.ForeignKey(
        SoftwareLicense,
        on_delete=models.CASCADE,
        related_name="entitlements",
        verbose_name=_("license"),
    )
    quantity = models.PositiveIntegerField(
        _("quantity"), validators=[MinValueValidator(1)]
    )
    valid_from = models.DateField(_("valid from"), null=True, blank=True)
    valid_until = models.DateField(_("valid until"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["license__license_identifier", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(valid_from__isnull=True)
                | Q(valid_until__isnull=True)
                | Q(valid_until__gte=models.F("valid_from")),
                name="software_assets_entitlement_dates_valid",
            ),
        ]
        verbose_name = _("license entitlement")
        verbose_name_plural = _("license entitlements")

    def __str__(self) -> str:
        return f"{self.license} ({self.quantity})"


class LicenseAllocation(models.Model):
    """Allocation of license entitlement to an asset, user, unit or location."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entitlement = models.ForeignKey(
        LicenseEntitlement,
        on_delete=models.CASCADE,
        related_name="allocations",
        verbose_name=_("entitlement"),
    )
    quantity = models.PositiveIntegerField(_("quantity"), default=1)
    allocated_to_asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name="software_license_allocations",
        null=True,
        blank=True,
        verbose_name=_("allocated to asset"),
    )
    allocated_to_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_license_allocations",
        null=True,
        blank=True,
        verbose_name=_("allocated to user"),
    )
    allocated_to_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="software_license_allocations",
        null=True,
        blank=True,
        verbose_name=_("allocated to unit"),
    )
    allocated_to_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="software_license_allocations",
        null=True,
        blank=True,
        verbose_name=_("allocated to room"),
    )
    allocated_to_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="software_license_allocations",
        null=True,
        blank=True,
        verbose_name=_("allocated to rack"),
    )
    allocated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_license_allocations_made",
        verbose_name=_("allocated by"),
    )
    override_allowed = models.BooleanField(_("override allowed"), default=False)
    override_reason = models.TextField(_("override reason"), blank=True)
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    revoked_at = models.DateTimeField(_("revoked at"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1),
                name="software_assets_allocation_quantity_positive",
            ),
            models.CheckConstraint(
                condition=(
                    Q(allocated_to_asset__isnull=False)
                    | Q(allocated_to_user__isnull=False)
                    | Q(allocated_to_unit__isnull=False)
                    | Q(allocated_to_room__isnull=False)
                    | Q(allocated_to_rack__isnull=False)
                ),
                name="software_assets_allocation_target_required",
            ),
        ]
        verbose_name = _("license allocation")
        verbose_name_plural = _("license allocations")

    def __str__(self) -> str:
        return f"{self.entitlement} allocation"


class SoftwareInstallation(models.Model):
    """Registered software installation on an asset, user, unit or location."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    product = models.ForeignKey(
        SoftwareProduct,
        on_delete=models.PROTECT,
        related_name="installations",
        verbose_name=_("product"),
    )
    version = models.ForeignKey(
        SoftwareVersion,
        on_delete=models.PROTECT,
        related_name="installations",
        null=True,
        blank=True,
        verbose_name=_("version"),
    )
    target_asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name="software_installations",
        null=True,
        blank=True,
        verbose_name=_("target asset"),
    )
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_installations",
        null=True,
        blank=True,
        verbose_name=_("target user"),
    )
    target_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="software_installations",
        null=True,
        blank=True,
        verbose_name=_("target unit"),
    )
    target_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="software_installations",
        null=True,
        blank=True,
        verbose_name=_("target room"),
    )
    target_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="software_installations",
        null=True,
        blank=True,
        verbose_name=_("target rack"),
    )
    installation_type = models.CharField(
        _("installation type"),
        max_length=30,
        choices=InstallationType.choices,
        default=InstallationType.INSTALLED,
    )
    source = models.CharField(
        _("source"),
        max_length=30,
        choices=InstallationSource.choices,
        default=InstallationSource.MANUAL,
    )
    lifecycle_state = models.CharField(
        _("lifecycle state"),
        max_length=30,
        choices=InstallationLifecycleState.choices,
        default=InstallationLifecycleState.INSTALLED,
    )
    license_allocation = models.ForeignKey(
        LicenseAllocation,
        on_delete=models.PROTECT,
        related_name="installations",
        null=True,
        blank=True,
        verbose_name=_("license allocation"),
    )
    installed_at = models.DateField(_("installed at"), null=True, blank=True)
    last_verified_at = models.DateField(_("last verified at"), null=True, blank=True)
    removed_at = models.DateField(_("removed at"), null=True, blank=True)
    confidence = models.PositiveSmallIntegerField(
        _("confidence"),
        default=100,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    verification_notes = models.TextField(_("verification notes"), blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_installations_created",
        null=True,
        blank=True,
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["product__name", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(target_asset__isnull=False)
                    | Q(target_user__isnull=False)
                    | Q(target_unit__isnull=False)
                    | Q(target_room__isnull=False)
                    | Q(target_rack__isnull=False)
                ),
                name="software_assets_installation_target_required",
            ),
            models.CheckConstraint(
                condition=Q(confidence__gte=0) & Q(confidence__lte=100),
                name="software_assets_installation_confidence_range",
            ),
        ]
        verbose_name = _("software installation")
        verbose_name_plural = _("software installations")

    def __str__(self) -> str:
        return f"{self.product} installation"

    def clean(self) -> None:
        super().clean()
        if self.version is not None and self.version.product_id != self.product_id:
            raise ValidationError(
                {"version": _("Version must belong to the selected product.")}
            )
        if (
            self.license_allocation is not None
            and self.license_allocation.entitlement.license.product_id
            != self.product_id
        ):
            raise ValidationError(
                {
                    "license_allocation": _(
                        "License allocation must belong to the selected product."
                    )
                }
            )

    @property
    def is_active(self) -> bool:
        return self.lifecycle_state not in {
            InstallationLifecycleState.REMOVED,
            InstallationLifecycleState.UNKNOWN,
        }


class SoftwareInstallationHistory(models.Model):
    """Append-only software installation history."""

    class EventType(models.TextChoices):
        CREATED = "CREATED", _("Created")
        VERIFIED = "VERIFIED", _("Verified")
        REMOVED = "REMOVED", _("Removed")
        UPDATED = "UPDATED", _("Updated")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    installation = models.ForeignKey(
        SoftwareInstallation,
        on_delete=models.CASCADE,
        related_name="history",
        verbose_name=_("installation"),
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_installation_history_events",
        null=True,
        blank=True,
        verbose_name=_("actor"),
    )
    event_type = models.CharField(
        _("event type"),
        max_length=30,
        choices=EventType.choices,
    )
    previous_values = models.JSONField(_("previous values"), default=dict, blank=True)
    new_values = models.JSONField(_("new values"), default=dict, blank=True)
    reason = models.TextField(_("reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("software installation history")
        verbose_name_plural = _("software installation history")

    def __str__(self) -> str:
        return f"{self.installation} {self.event_type}"


class SoftwareRelation(models.Model):
    """Relation between software products."""

    class RelationType(models.TextChoices):
        RELATED = "RELATED", _("Related")
        REPLACES = "REPLACES", _("Replaces")
        DEPENDS_ON = "DEPENDS_ON", _("Depends on")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_product = models.ForeignKey(
        SoftwareProduct,
        on_delete=models.CASCADE,
        related_name="outgoing_relations",
        verbose_name=_("from product"),
    )
    to_product = models.ForeignKey(
        SoftwareProduct,
        on_delete=models.CASCADE,
        related_name="incoming_relations",
        verbose_name=_("to product"),
    )
    relation_type = models.CharField(
        _("relation type"),
        max_length=30,
        choices=RelationType.choices,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_relations_created",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(from_product=models.F("to_product")),
                name="software_assets_relation_not_self",
            ),
            models.UniqueConstraint(
                fields=["from_product", "to_product", "relation_type"],
                name="software_assets_relation_unique",
            ),
        ]
        verbose_name = _("software relation")
        verbose_name_plural = _("software relations")

    def __str__(self) -> str:
        return f"{self.from_product} {self.relation_type} {self.to_product}"


class SoftwareTicketLink(models.Model):
    """Link between software records and Service Desk tickets."""

    class LinkType(models.TextChoices):
        AFFECTS = "AFFECTS", _("Affects")
        REQUESTED_FOR = "REQUESTED_FOR", _("Requested for")
        WORK_PERFORMED = "WORK_PERFORMED", _("Work performed")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        SoftwareProduct,
        on_delete=models.CASCADE,
        related_name="ticket_links",
        null=True,
        blank=True,
        verbose_name=_("product"),
    )
    license = models.ForeignKey(
        SoftwareLicense,
        on_delete=models.CASCADE,
        related_name="ticket_links",
        null=True,
        blank=True,
        verbose_name=_("license"),
    )
    installation = models.ForeignKey(
        SoftwareInstallation,
        on_delete=models.CASCADE,
        related_name="ticket_links",
        null=True,
        blank=True,
        verbose_name=_("installation"),
    )
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="software_links",
        verbose_name=_("ticket"),
    )
    link_type = models.CharField(
        _("link type"),
        max_length=30,
        choices=LinkType.choices,
        default=LinkType.AFFECTS,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="software_ticket_links_created",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(product__isnull=False)
                    | Q(license__isnull=False)
                    | Q(installation__isnull=False)
                ),
                name="software_assets_ticket_link_target_required",
            ),
        ]
        verbose_name = _("software ticket link")
        verbose_name_plural = _("software ticket links")

    def __str__(self) -> str:
        return f"{self.ticket} software link"
