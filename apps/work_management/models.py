"""Work order and completed work management models."""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.assets.models import Asset
from apps.locations.models import Rack, Room
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import Ticket


class WorkOrderStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Draft")
    OPEN = "OPEN", _("Open")
    ASSIGNED = "ASSIGNED", _("Assigned")
    IN_PROGRESS = "IN_PROGRESS", _("In progress")
    COMPLETED = "COMPLETED", _("Completed")
    CANCELLED = "CANCELLED", _("Cancelled")


class WorkOrderPriority(models.TextChoices):
    LOW = "LOW", _("Low")
    NORMAL = "NORMAL", _("Normal")
    HIGH = "HIGH", _("High")
    URGENT = "URGENT", _("Urgent")


class MaintenanceOccurrenceStatus(models.TextChoices):
    PLANNED = "PLANNED", _("Planned")
    WORK_ORDER_CREATED = "WORK_ORDER_CREATED", _("Work order created")
    COMPLETED = "COMPLETED", _("Completed")
    SKIPPED = "SKIPPED", _("Skipped")


class WorkType(models.Model):
    """Reference type of work performed by IT staff."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    description = models.TextField(_("description"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("work type")
        verbose_name_plural = _("work types")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class WorkOrder(models.Model):
    """Work order created from a ticket, maintenance plan or independent request."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    number = models.CharField(_("number"), max_length=32, unique=True)
    title = models.CharField(_("title"), max_length=255)
    description = models.TextField(_("description"), blank=True)
    work_type = models.ForeignKey(
        WorkType,
        on_delete=models.PROTECT,
        related_name="work_orders",
        verbose_name=_("work type"),
    )
    status = models.CharField(
        _("status"),
        max_length=30,
        choices=WorkOrderStatus.choices,
        default=WorkOrderStatus.OPEN,
    )
    priority = models.CharField(
        _("priority"),
        max_length=30,
        choices=WorkOrderPriority.choices,
        default=WorkOrderPriority.NORMAL,
    )
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.PROTECT,
        related_name="work_orders",
        null=True,
        blank=True,
        verbose_name=_("ticket"),
    )
    organization_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="work_orders",
        null=True,
        blank=True,
        verbose_name=_("organization unit"),
    )
    target_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="work_orders",
        null=True,
        blank=True,
        verbose_name=_("room"),
    )
    target_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="work_orders",
        null=True,
        blank=True,
        verbose_name=_("rack"),
    )
    related_assets = models.ManyToManyField(
        Asset,
        related_name="work_orders",
        blank=True,
        verbose_name=_("related assets"),
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_work_orders",
        null=True,
        blank=True,
        verbose_name=_("created by"),
    )
    due_at = models.DateTimeField(_("due at"), null=True, blank=True)
    started_at = models.DateTimeField(_("started at"), null=True, blank=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="completed_work_orders",
        null=True,
        blank=True,
        verbose_name=_("completed by"),
    )
    completion_summary = models.TextField(_("completion summary"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("work order")
        verbose_name_plural = _("work orders")

    def __str__(self) -> str:
        return f"{self.number} - {self.title}"

    def clean(self) -> None:
        super().clean()
        target_rack = self.target_rack if self.target_rack_id else None
        if (
            self.target_room_id
            and target_rack is not None
            and target_rack.room_id != self.target_room_id
        ):
            raise ValidationError(
                {"target_rack": _("Rack must belong to the selected room.")}
            )
        if self.status == WorkOrderStatus.COMPLETED and self.completed_at is None:
            raise ValidationError(
                {"completed_at": _("Completed work order requires completion time.")}
            )
        if self.completed_at is not None and self.completed_by is None:
            raise ValidationError(
                {"completed_by": _("Completed work order requires completion user.")}
            )


class WorkOrderAssignment(models.Model):
    """Assignment history for a work order."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name=_("work order"),
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_assignments",
        null=True,
        blank=True,
        verbose_name=_("assigned to"),
    )
    assigned_team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="work_order_assignments",
        null=True,
        blank=True,
        verbose_name=_("assigned team"),
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_order_assignments_made",
        verbose_name=_("assigned by"),
    )
    assigned_at = models.DateTimeField(_("assigned at"), auto_now_add=True)
    unassigned_at = models.DateTimeField(_("unassigned at"), null=True, blank=True)
    reason = models.TextField(_("reason"), blank=True)

    class Meta:
        ordering = ["-assigned_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(assigned_to__isnull=False) | Q(assigned_team__isnull=False),
                name="work_management_assignment_target_required",
            ),
            models.UniqueConstraint(
                fields=["work_order", "assigned_to"],
                condition=Q(assigned_to__isnull=False, unassigned_at__isnull=True),
                name="work_management_active_user_assignment_unique",
            ),
            models.UniqueConstraint(
                fields=["work_order", "assigned_team"],
                condition=Q(assigned_team__isnull=False, unassigned_at__isnull=True),
                name="work_management_active_team_assignment_unique",
            ),
        ]
        verbose_name = _("work order assignment")
        verbose_name_plural = _("work order assignments")

    def __str__(self) -> str:
        return f"{self.work_order} assignment"

    def clean(self) -> None:
        super().clean()
        if self.assigned_to is None and self.assigned_team is None:
            raise ValidationError(_("Assignment target is required."))
        if (
            self.unassigned_at is not None
            and self.assigned_at is not None
            and self.assigned_at > self.unassigned_at
        ):
            raise ValidationError(
                {"unassigned_at": _("Unassignment time cannot precede assignment.")}
            )


class WorkLog(models.Model):
    """Auditable completed work record or amendment."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="work_logs",
        null=True,
        blank=True,
        verbose_name=_("work order"),
    )
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.PROTECT,
        related_name="work_logs",
        null=True,
        blank=True,
        verbose_name=_("ticket"),
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="work_logs",
        verbose_name=_("author"),
    )
    work_date = models.DateField(_("work date"))
    duration_minutes = models.PositiveIntegerField(
        _("duration minutes"),
        validators=[MinValueValidator(1)],
    )
    performed_action = models.TextField(_("performed action"))
    result = models.TextField(_("result"))
    related_assets = models.ManyToManyField(
        Asset,
        related_name="work_logs",
        blank=True,
        verbose_name=_("related assets"),
    )
    location_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="work_logs",
        null=True,
        blank=True,
        verbose_name=_("room"),
    )
    location_rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="work_logs",
        null=True,
        blank=True,
        verbose_name=_("rack"),
    )
    amended_log = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="amendments",
        null=True,
        blank=True,
        verbose_name=_("amended log"),
    )
    amendment_reason = models.TextField(_("amendment reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["-work_date", "-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(work_order__isnull=False) | Q(ticket__isnull=False),
                name="work_management_log_parent_required",
            ),
            models.CheckConstraint(
                condition=Q(duration_minutes__gte=1),
                name="work_management_log_duration_positive",
            ),
        ]
        verbose_name = _("work log")
        verbose_name_plural = _("work logs")

    def __str__(self) -> str:
        return f"{self.author} - {self.work_date}"

    def clean(self) -> None:
        super().clean()
        if self.work_order is None and self.ticket is None:
            raise ValidationError(
                _("Work log must be linked to a work order or ticket.")
            )
        location_rack = self.location_rack if self.location_rack_id else None
        if (
            self.location_room_id
            and location_rack is not None
            and location_rack.room_id != self.location_room_id
        ):
            raise ValidationError(
                {"location_rack": _("Rack must belong to the selected room.")}
            )
        if self.amended_log is not None and not self.amendment_reason:
            raise ValidationError(
                {"amendment_reason": _("Amendment reason is required.")}
            )


class MaterialUsage(models.Model):
    """Free-text material usage evidence attached to a work log."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    work_log = models.ForeignKey(
        WorkLog,
        on_delete=models.PROTECT,
        related_name="material_usages",
        verbose_name=_("work log"),
    )
    name = models.CharField(_("name"), max_length=255)
    quantity = models.DecimalField(
        _("quantity"),
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    unit = models.CharField(_("unit"), max_length=50)
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gt=0),
                name="work_management_material_quantity_positive",
            ),
        ]
        verbose_name = _("material usage")
        verbose_name_plural = _("material usages")

    def __str__(self) -> str:
        return f"{self.name} ({self.quantity} {self.unit})"


class MaintenancePlan(models.Model):
    """Preventive maintenance plan foundation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_("name"), max_length=255)
    work_type = models.ForeignKey(
        WorkType,
        on_delete=models.PROTECT,
        related_name="maintenance_plans",
        verbose_name=_("work type"),
    )
    description = models.TextField(_("description"), blank=True)
    asset = models.ForeignKey(
        Asset,
        on_delete=models.PROTECT,
        related_name="maintenance_plans",
        null=True,
        blank=True,
        verbose_name=_("asset"),
    )
    organization_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="maintenance_plans",
        null=True,
        blank=True,
        verbose_name=_("organization unit"),
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="maintenance_plans",
        null=True,
        blank=True,
        verbose_name=_("room"),
    )
    rack = models.ForeignKey(
        Rack,
        on_delete=models.PROTECT,
        related_name="maintenance_plans",
        null=True,
        blank=True,
        verbose_name=_("rack"),
    )
    interval_days = models.PositiveIntegerField(
        _("interval days"),
        validators=[MinValueValidator(1)],
    )
    next_due_at = models.DateTimeField(_("next due at"), null=True, blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_maintenance_plans",
        null=True,
        blank=True,
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("maintenance plan")
        verbose_name_plural = _("maintenance plans")

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        super().clean()
        if not any([self.asset, self.organization_unit, self.room, self.rack]):
            raise ValidationError(_("Maintenance plan target is required."))
        rack = self.rack if self.rack_id else None
        if self.room_id and rack is not None and rack.room_id != self.room_id:
            raise ValidationError({"rack": _("Rack must belong to the selected room.")})


class MaintenanceOccurrence(models.Model):
    """Planned or generated maintenance occurrence."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(
        MaintenancePlan,
        on_delete=models.PROTECT,
        related_name="occurrences",
        verbose_name=_("plan"),
    )
    work_order = models.ForeignKey(
        WorkOrder,
        on_delete=models.PROTECT,
        related_name="maintenance_occurrences",
        null=True,
        blank=True,
        verbose_name=_("work order"),
    )
    status = models.CharField(
        _("status"),
        max_length=30,
        choices=MaintenanceOccurrenceStatus.choices,
        default=MaintenanceOccurrenceStatus.PLANNED,
    )
    scheduled_for = models.DateTimeField(_("scheduled for"))
    generated_at = models.DateTimeField(_("generated at"), null=True, blank=True)
    completed_at = models.DateTimeField(_("completed at"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["scheduled_for"]
        constraints = [
            models.UniqueConstraint(
                fields=["plan", "scheduled_for"],
                name="work_management_occurrence_plan_schedule_unique",
            ),
        ]
        verbose_name = _("maintenance occurrence")
        verbose_name_plural = _("maintenance occurrences")

    def __str__(self) -> str:
        return f"{self.plan} - {self.scheduled_for}"

    def clean(self) -> None:
        super().clean()
        if (
            self.status == MaintenanceOccurrenceStatus.WORK_ORDER_CREATED
            and self.work_order is None
        ):
            raise ValidationError(
                {"work_order": _("Work order is required for generated occurrence.")}
            )
