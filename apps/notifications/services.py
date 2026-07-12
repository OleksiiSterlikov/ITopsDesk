"""Notification service functions."""

from __future__ import annotations

from collections.abc import Iterable

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.notifications.models import Notification


def queue_notification(
    *,
    recipient: User,
    notification_type: str,
    subject: str,
    body: str = "",
    object_type: str = "",
    object_id: str = "",
    channels: Iterable[str] = (
        Notification.Channel.IN_APP,
        Notification.Channel.EMAIL,
    ),
) -> list[Notification]:
    """Create notification records and enqueue asynchronous delivery after commit."""
    notifications = [
        Notification.objects.create(
            recipient=recipient,
            channel=channel,
            notification_type=notification_type,
            subject=subject,
            body=body,
            object_type=object_type,
            object_id=object_id,
        )
        for channel in channels
    ]

    def enqueue() -> None:
        from apps.notifications.tasks import deliver_notification

        for notification in notifications:
            deliver_notification.delay(str(notification.pk))

    transaction.on_commit(enqueue)
    return notifications


def mark_notification_read(notification: Notification) -> Notification:
    """Mark an in-app notification as read."""
    notification.status = Notification.DeliveryStatus.READ
    notification.read_at = timezone.now()
    notification.save(update_fields=["status", "read_at"])
    return notification
