"""Notification Celery tasks."""

from __future__ import annotations

from typing import Any

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.notifications.models import Notification


@shared_task(bind=True, autoretry_for=(Exception,), retry_backoff=True, max_retries=3)
def deliver_notification(self: Any, notification_id: str) -> None:
    """Deliver a queued notification in a retry-safe way."""
    notification = Notification.objects.select_related("recipient").get(
        pk=notification_id
    )
    if notification.status in {
        Notification.DeliveryStatus.SENT,
        Notification.DeliveryStatus.READ,
    }:
        return

    if notification.channel == Notification.Channel.EMAIL:
        email = notification.recipient.email
        if not email:
            notification.status = Notification.DeliveryStatus.FAILED
            notification.error_message = _("Recipient has no email address.")
            notification.save(update_fields=["status", "error_message"])
            return
        send_mail(
            subject=notification.subject,
            message=notification.body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )

    notification.status = Notification.DeliveryStatus.SENT
    notification.sent_at = timezone.now()
    notification.error_message = ""
    notification.save(update_fields=["status", "sent_at", "error_message"])
