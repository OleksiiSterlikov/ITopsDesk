from __future__ import annotations

from typing import Any, cast

import pytest
from django.core import mail

from apps.accounts.models import User
from apps.notifications.models import Notification
from apps.notifications.services import mark_notification_read
from apps.notifications.tasks import deliver_notification


@pytest.mark.django_db
def test_deliver_email_notification_marks_sent() -> None:
    user = User.objects.create_user(
        username="recipient",
        email="recipient@example.local",
    )
    notification = Notification.objects.create(
        recipient=user,
        channel=Notification.Channel.EMAIL,
        notification_type=Notification.NotificationType.TICKET_CREATED,
        subject="Ticket created",
        body="A ticket was created.",
    )

    deliver_notification.apply(args=[str(notification.pk)]).get()

    notification.refresh_from_db()
    outbox = cast(Any, mail).outbox
    assert notification.status == Notification.DeliveryStatus.SENT
    assert notification.sent_at is not None
    assert len(outbox) == 1


@pytest.mark.django_db
def test_deliver_email_notification_without_recipient_email_marks_failed() -> None:
    user = User.objects.create_user(username="recipient-without-email")
    notification = Notification.objects.create(
        recipient=user,
        channel=Notification.Channel.EMAIL,
        notification_type=Notification.NotificationType.TICKET_CREATED,
        subject="Ticket created",
        body="A ticket was created.",
    )

    deliver_notification.apply(args=[str(notification.pk)]).get()

    notification.refresh_from_db()
    assert notification.status == Notification.DeliveryStatus.FAILED
    assert notification.error_message


@pytest.mark.django_db
def test_mark_notification_read_sets_read_timestamp() -> None:
    user = User.objects.create_user(username="reader")
    notification = Notification.objects.create(
        recipient=user,
        channel=Notification.Channel.IN_APP,
        notification_type=Notification.NotificationType.TICKET_ASSIGNED,
        subject="Ticket assigned",
    )

    read_notification = mark_notification_read(notification)

    assert read_notification.status == Notification.DeliveryStatus.READ
    assert read_notification.read_at is not None
