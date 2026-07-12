"""Notification models."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Notification(models.Model):
    """Retry-safe notification record for in-app and email channels."""

    class Channel(models.TextChoices):
        IN_APP = "IN_APP", _("In application")
        EMAIL = "EMAIL", _("Email")

    class NotificationType(models.TextChoices):
        TICKET_CREATED = "TICKET_CREATED", _("Ticket created")
        TICKET_ASSIGNED = "TICKET_ASSIGNED", _("Ticket assigned")
        TICKET_COMMENT_ADDED = "TICKET_COMMENT_ADDED", _("Ticket comment added")
        TICKET_STATUS_CHANGED = "TICKET_STATUS_CHANGED", _("Ticket status changed")
        SLA_WARNING = "SLA_WARNING", _("SLA warning")

    class DeliveryStatus(models.TextChoices):
        PENDING = "PENDING", _("Pending")
        SENT = "SENT", _("Sent")
        FAILED = "FAILED", _("Failed")
        READ = "READ", _("Read")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name=_("recipient"),
    )
    channel = models.CharField(_("channel"), max_length=20, choices=Channel.choices)
    notification_type = models.CharField(
        _("notification type"),
        max_length=40,
        choices=NotificationType.choices,
    )
    subject = models.CharField(_("subject"), max_length=255)
    body = models.TextField(_("body"), blank=True)
    object_type = models.CharField(_("object type"), max_length=120, blank=True)
    object_id = models.CharField(_("object identifier"), max_length=120, blank=True)
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=DeliveryStatus.choices,
        default=DeliveryStatus.PENDING,
    )
    error_message = models.TextField(_("error message"), blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    sent_at = models.DateTimeField(_("sent at"), null=True, blank=True)
    read_at = models.DateTimeField(_("read at"), null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["recipient", "status"], name="notif_recipient_status_idx"
            ),
            models.Index(fields=["object_type", "object_id"], name="notif_object_idx"),
        ]
        verbose_name = _("notification")
        verbose_name_plural = _("notifications")

    def __str__(self) -> str:
        return f"{self.recipient} - {self.subject}"
