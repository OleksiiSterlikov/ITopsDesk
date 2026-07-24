"""Service Desk models."""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.locations.models import Room
from apps.organizations.models import OrganizationUnit, Team

MAX_ATTACHMENT_SIZE_BYTES = 10 * 1024 * 1024
ALLOWED_ATTACHMENT_EXTENSIONS = ["pdf", "png", "jpg", "jpeg", "txt", "docx", "xlsx"]


class TicketStatusCode(models.TextChoices):
    NEW = "NEW", _("New")
    TRIAGED = "TRIAGED", _("Triaged")
    ASSIGNED = "ASSIGNED", _("Assigned")
    IN_PROGRESS = "IN_PROGRESS", _("In progress")
    WAITING_FOR_USER = "WAITING_FOR_USER", _("Waiting for user")
    WAITING_FOR_VENDOR = "WAITING_FOR_VENDOR", _("Waiting for vendor")
    RESOLVED = "RESOLVED", _("Resolved")
    CLOSED = "CLOSED", _("Closed")
    CANCELLED = "CANCELLED", _("Cancelled")
    REOPENED = "REOPENED", _("Reopened")


class TicketCategory(models.Model):
    """Service Desk ticket category."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="children",
        null=True,
        blank=True,
        verbose_name=_("parent category"),
    )
    description = models.TextField(_("description"), blank=True)
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(parent=models.F("id")),
                name="service_desk_category_not_own_parent",
            ),
        ]
        verbose_name = _("ticket category")
        verbose_name_plural = _("ticket categories")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class TicketPriority(models.Model):
    """Reference priority with ordering and default SLA targets."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=100)
    level = models.PositiveSmallIntegerField(
        _("level"), validators=[MinValueValidator(1)]
    )
    response_target_minutes = models.PositiveIntegerField(
        _("response target minutes"),
        default=240,
    )
    resolution_target_minutes = models.PositiveIntegerField(
        _("resolution target minutes"),
        default=2880,
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["level", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["level"],
                name="service_desk_priority_level_unique",
            ),
        ]
        verbose_name = _("ticket priority")
        verbose_name_plural = _("ticket priorities")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class TicketStatus(models.Model):
    """Reference ticket status controlled by service-layer transitions."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(
        _("code"),
        max_length=40,
        choices=TicketStatusCode.choices,
        unique=True,
    )
    name = models.CharField(_("name"), max_length=100)
    is_terminal = models.BooleanField(_("terminal"), default=False)
    is_active = models.BooleanField(_("active"), default=True)
    sort_order = models.PositiveSmallIntegerField(_("sort order"), default=100)

    class Meta:
        ordering = ["sort_order", "code"]
        verbose_name = _("ticket status")
        verbose_name_plural = _("ticket statuses")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class TicketQueue(models.Model):
    """Queue owned by a support team."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(_("code"), max_length=50, unique=True)
    name = models.CharField(_("name"), max_length=255)
    team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="ticket_queues",
        verbose_name=_("team"),
    )
    organization_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="ticket_queues",
        verbose_name=_("organization unit"),
    )
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["code"]
        verbose_name = _("ticket queue")
        verbose_name_plural = _("ticket queues")

    def __str__(self) -> str:
        return f"{self.code} - {self.name}"


class SlaPolicy(models.Model):
    """SLA target policy for queue/category/priority combinations."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_("name"), max_length=255)
    queue = models.ForeignKey(
        TicketQueue,
        on_delete=models.PROTECT,
        related_name="sla_policies",
        null=True,
        blank=True,
        verbose_name=_("queue"),
    )
    category = models.ForeignKey(
        TicketCategory,
        on_delete=models.PROTECT,
        related_name="sla_policies",
        null=True,
        blank=True,
        verbose_name=_("category"),
    )
    priority = models.ForeignKey(
        TicketPriority,
        on_delete=models.PROTECT,
        related_name="sla_policies",
        null=True,
        blank=True,
        verbose_name=_("priority"),
    )
    first_response_minutes = models.PositiveIntegerField(_("first response minutes"))
    resolution_minutes = models.PositiveIntegerField(_("resolution minutes"))
    is_active = models.BooleanField(_("active"), default=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = _("SLA policy")
        verbose_name_plural = _("SLA policies")

    def __str__(self) -> str:
        return self.name


class Ticket(models.Model):
    """Service Desk ticket."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    number = models.CharField(_("number"), max_length=32, unique=True)
    title = models.CharField(_("title"), max_length=255)
    description = models.TextField(_("description"))
    public_requester_name = models.CharField(
        _("public requester name"),
        max_length=255,
        blank=True,
    )
    public_requester_contact = models.CharField(
        _("public requester contact"),
        max_length=255,
        blank=True,
    )
    public_access_code_hash = models.CharField(
        _("public access code hash"),
        max_length=128,
        blank=True,
    )
    requester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="requested_tickets",
        verbose_name=_("requester"),
    )
    affected_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="affected_tickets",
        null=True,
        blank=True,
        verbose_name=_("affected user"),
    )
    category = models.ForeignKey(
        TicketCategory,
        on_delete=models.PROTECT,
        related_name="tickets",
        verbose_name=_("category"),
    )
    priority = models.ForeignKey(
        TicketPriority,
        on_delete=models.PROTECT,
        related_name="tickets",
        verbose_name=_("priority"),
    )
    status = models.ForeignKey(
        TicketStatus,
        on_delete=models.PROTECT,
        related_name="tickets",
        verbose_name=_("status"),
    )
    queue = models.ForeignKey(
        TicketQueue,
        on_delete=models.PROTECT,
        related_name="tickets",
        null=True,
        blank=True,
        verbose_name=_("queue"),
    )
    assigned_team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="assigned_tickets",
        null=True,
        blank=True,
        verbose_name=_("assigned team"),
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_tickets",
        null=True,
        blank=True,
        verbose_name=_("assigned technician"),
    )
    organization_unit = models.ForeignKey(
        OrganizationUnit,
        on_delete=models.PROTECT,
        related_name="tickets",
        null=True,
        blank=True,
        verbose_name=_("organization unit"),
    )
    location_room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="tickets",
        null=True,
        blank=True,
        verbose_name=_("room"),
    )
    first_response_due_at = models.DateTimeField(
        _("first response due at"),
        null=True,
        blank=True,
    )
    resolution_due_at = models.DateTimeField(
        _("resolution due at"),
        null=True,
        blank=True,
    )
    first_response_at = models.DateTimeField(
        _("first response at"),
        null=True,
        blank=True,
    )
    resolved_at = models.DateTimeField(_("resolved at"), null=True, blank=True)
    closed_at = models.DateTimeField(_("closed at"), null=True, blank=True)
    cancelled_at = models.DateTimeField(_("cancelled at"), null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["number"], name="ticket_number_idx"),
            models.Index(
                fields=["status", "priority"], name="ticket_status_priority_idx"
            ),
            models.Index(
                fields=["queue", "assigned_to"], name="ticket_queue_assignee_idx"
            ),
            models.Index(
                fields=["requester", "created_at"], name="ticket_requester_idx"
            ),
        ]
        verbose_name = _("ticket")
        verbose_name_plural = _("tickets")

    def __str__(self) -> str:
        return f"{self.number} - {self.title}"

    @property
    def requester_display_name(self) -> str:
        return (
            self.public_requester_name
            or self.requester.get_full_name()
            or self.requester.username
        )

    @property
    def requester_contact_display(self) -> str:
        return self.public_requester_contact or self.requester.email

    def delete(
        self,
        using: str | None = None,
        keep_parents: bool = False,
    ) -> tuple[int, dict[str, int]]:
        if self.work_has_started:
            raise ValidationError(
                _("Tickets cannot be deleted after work has started.")
            )
        return super().delete(using=using, keep_parents=keep_parents)

    @property
    def work_has_started(self) -> bool:
        if self.status.code not in {
            TicketStatusCode.NEW,
            TicketStatusCode.TRIAGED,
            TicketStatusCode.CANCELLED,
        }:
            return True
        return self.assignments.exists() or self.comments.exists()


class TicketAssignment(models.Model):
    """Ticket assignment history."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="assignments",
        verbose_name=_("ticket"),
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ticket_assignments_made",
        verbose_name=_("assigned by"),
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ticket_assignment_history",
        null=True,
        blank=True,
        verbose_name=_("assigned technician"),
    )
    assigned_team = models.ForeignKey(
        Team,
        on_delete=models.PROTECT,
        related_name="ticket_assignment_history",
        null=True,
        blank=True,
        verbose_name=_("assigned team"),
    )
    queue = models.ForeignKey(
        TicketQueue,
        on_delete=models.PROTECT,
        related_name="assignment_history",
        null=True,
        blank=True,
        verbose_name=_("queue"),
    )
    reason = models.TextField(_("reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(assigned_to__isnull=False)
                    | Q(assigned_team__isnull=False)
                    | Q(queue__isnull=False)
                ),
                name="service_desk_assignment_target_required",
            ),
        ]
        verbose_name = _("ticket assignment")
        verbose_name_plural = _("ticket assignments")

    def __str__(self) -> str:
        return f"{self.ticket} assigned at {self.created_at:%Y-%m-%d %H:%M}"


class TicketComment(models.Model):
    """Ticket comment."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="comments",
        verbose_name=_("ticket"),
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ticket_comments",
        verbose_name=_("author"),
    )
    body = models.TextField(_("body"))
    is_internal = models.BooleanField(_("internal"), default=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = _("ticket comment")
        verbose_name_plural = _("ticket comments")

    def __str__(self) -> str:
        return f"{self.ticket} comment by {self.author}"


class TicketAttachment(models.Model):
    """Protected ticket attachment metadata."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="attachments",
        verbose_name=_("ticket"),
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ticket_attachments",
        verbose_name=_("uploaded by"),
    )
    file = models.FileField(
        _("file"),
        upload_to="ticket_attachments/%Y/%m/",
        validators=[FileExtensionValidator(ALLOWED_ATTACHMENT_EXTENSIONS)],
    )
    original_filename = models.CharField(_("original filename"), max_length=255)
    content_type = models.CharField(_("content type"), max_length=120)
    size = models.PositiveIntegerField(_("size"))
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = _("ticket attachment")
        verbose_name_plural = _("ticket attachments")

    def __str__(self) -> str:
        return f"{self.ticket} - {self.original_filename}"

    def clean(self) -> None:
        super().clean()
        extension = Path(self.original_filename).suffix.lower().lstrip(".")
        if extension not in ALLOWED_ATTACHMENT_EXTENSIONS:
            raise ValidationError(
                {"original_filename": _("Attachment file type is not allowed.")}
            )
        if self.size > MAX_ATTACHMENT_SIZE_BYTES:
            raise ValidationError({"size": _("Attachment exceeds the size limit.")})


class SlaEvent(models.Model):
    """SLA event created from ticket targets."""

    class EventType(models.TextChoices):
        FIRST_RESPONSE_DUE = "FIRST_RESPONSE_DUE", _("First response due")
        RESOLUTION_DUE = "RESOLUTION_DUE", _("Resolution due")
        FIRST_RESPONSE_MET = "FIRST_RESPONSE_MET", _("First response met")
        RESOLUTION_MET = "RESOLUTION_MET", _("Resolution met")
        FIRST_RESPONSE_BREACHED = (
            "FIRST_RESPONSE_BREACHED",
            _("First response breached"),
        )
        RESOLUTION_BREACHED = "RESOLUTION_BREACHED", _("Resolution breached")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="sla_events",
        verbose_name=_("ticket"),
    )
    event_type = models.CharField(
        _("event type"),
        max_length=40,
        choices=EventType.choices,
    )
    due_at = models.DateTimeField(_("due at"), null=True, blank=True)
    occurred_at = models.DateTimeField(_("occurred at"), null=True, blank=True)
    is_breached = models.BooleanField(_("breached"), default=False)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = _("SLA event")
        verbose_name_plural = _("SLA events")

    def __str__(self) -> str:
        return f"{self.ticket} - {self.event_type}"


class TicketRelation(models.Model):
    """Relation between two tickets."""

    class RelationType(models.TextChoices):
        RELATED = "RELATED", _("Related")
        DUPLICATES = "DUPLICATES", _("Duplicates")
        BLOCKS = "BLOCKS", _("Blocks")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    from_ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="outgoing_relations",
        verbose_name=_("from ticket"),
    )
    to_ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="incoming_relations",
        verbose_name=_("to ticket"),
    )
    relation_type = models.CharField(
        _("relation type"),
        max_length=30,
        choices=RelationType.choices,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="ticket_relations_created",
        verbose_name=_("created by"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(from_ticket=models.F("to_ticket")),
                name="service_desk_relation_not_self",
            ),
            models.UniqueConstraint(
                fields=["from_ticket", "to_ticket", "relation_type"],
                name="service_desk_relation_unique",
            ),
        ]
        verbose_name = _("ticket relation")
        verbose_name_plural = _("ticket relations")

    def __str__(self) -> str:
        return f"{self.from_ticket} {self.relation_type} {self.to_ticket}"


class TicketHistory(models.Model):
    """Readable ticket history for workflow changes."""

    class EventType(models.TextChoices):
        CREATED = "CREATED", _("Created")
        ASSIGNED = "ASSIGNED", _("Assigned")
        STATUS_CHANGED = "STATUS_CHANGED", _("Status changed")
        COMMENT_ADDED = "COMMENT_ADDED", _("Comment added")
        ATTACHMENT_ADDED = "ATTACHMENT_ADDED", _("Attachment added")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(
        Ticket,
        on_delete=models.CASCADE,
        related_name="history",
        verbose_name=_("ticket"),
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="ticket_history_events",
        null=True,
        blank=True,
        verbose_name=_("actor"),
    )
    event_type = models.CharField(
        _("event type"),
        max_length=40,
        choices=EventType.choices,
    )
    previous_values = models.JSONField(_("previous values"), default=dict, blank=True)
    new_values = models.JSONField(_("new values"), default=dict, blank=True)
    reason = models.TextField(_("reason"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        verbose_name = _("ticket history")
        verbose_name_plural = _("ticket history")

    def __str__(self) -> str:
        return f"{self.ticket} - {self.event_type}"
