"""Service Desk workflow services."""

from __future__ import annotations

import secrets
import string
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError
from django.core.files.base import File
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.accounts.models import User
from apps.audit.services import record_audit_event
from apps.locations.models import Room
from apps.notifications.models import Notification
from apps.notifications.services import queue_notification
from apps.organizations.models import OrganizationUnit, Team
from apps.service_desk.models import (
    SlaEvent,
    SlaPolicy,
    Ticket,
    TicketAssignment,
    TicketAttachment,
    TicketCategory,
    TicketComment,
    TicketHistory,
    TicketPriority,
    TicketQueue,
    TicketStatus,
    TicketStatusCode,
)

ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    TicketStatusCode.NEW: {TicketStatusCode.TRIAGED, TicketStatusCode.CANCELLED},
    TicketStatusCode.TRIAGED: {
        TicketStatusCode.ASSIGNED,
        TicketStatusCode.IN_PROGRESS,
        TicketStatusCode.CANCELLED,
    },
    TicketStatusCode.ASSIGNED: {
        TicketStatusCode.IN_PROGRESS,
        TicketStatusCode.WAITING_FOR_USER,
        TicketStatusCode.WAITING_FOR_VENDOR,
        TicketStatusCode.RESOLVED,
        TicketStatusCode.CANCELLED,
    },
    TicketStatusCode.IN_PROGRESS: {
        TicketStatusCode.WAITING_FOR_USER,
        TicketStatusCode.WAITING_FOR_VENDOR,
        TicketStatusCode.RESOLVED,
        TicketStatusCode.CANCELLED,
    },
    TicketStatusCode.WAITING_FOR_USER: {
        TicketStatusCode.IN_PROGRESS,
        TicketStatusCode.RESOLVED,
        TicketStatusCode.CANCELLED,
    },
    TicketStatusCode.WAITING_FOR_VENDOR: {
        TicketStatusCode.IN_PROGRESS,
        TicketStatusCode.RESOLVED,
        TicketStatusCode.CANCELLED,
    },
    TicketStatusCode.RESOLVED: {TicketStatusCode.CLOSED, TicketStatusCode.REOPENED},
    TicketStatusCode.CLOSED: {TicketStatusCode.REOPENED},
    TicketStatusCode.REOPENED: {
        TicketStatusCode.ASSIGNED,
        TicketStatusCode.IN_PROGRESS,
    },
    TicketStatusCode.CANCELLED: set(),
}
PUBLIC_ACCESS_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


@dataclass(frozen=True)
class AttachmentInput:
    """Validated attachment input for ticket services."""

    file: File
    original_filename: str
    content_type: str
    size: int


@dataclass(frozen=True)
class PublicTicketResult:
    """Created public ticket and the one-time-visible lookup code."""

    ticket: Ticket
    access_code: str


@transaction.atomic
def create_ticket(
    *,
    actor: User | AnonymousUser | None,
    requester: User,
    title: str,
    description: str,
    category: TicketCategory,
    priority: TicketPriority,
    affected_user: User | None = None,
    queue: TicketQueue | None = None,
    organization_unit: OrganizationUnit | None = None,
    location_room: Room | None = None,
) -> Ticket:
    """Create a ticket with initial SLA targets, history and notifications."""
    status = get_status(TicketStatusCode.NEW)
    ticket = Ticket.objects.create(
        number=_generate_ticket_number(),
        title=title,
        description=description,
        requester=requester,
        affected_user=affected_user,
        category=category,
        priority=priority,
        status=status,
        queue=queue,
        organization_unit=organization_unit,
        location_room=location_room,
    )
    _apply_sla_targets(ticket)
    _record_history(
        ticket=ticket,
        actor=actor,
        event_type=TicketHistory.EventType.CREATED,
        new_values={"status": TicketStatusCode.NEW, "title": title},
        reason=_("Ticket created."),
    )
    record_audit_event(
        actor=actor,
        action="service_desk.ticket.created",
        object_type="service_desk.Ticket",
        object_id=str(ticket.pk),
        new_values={"number": ticket.number, "status": TicketStatusCode.NEW},
        reason=_("Ticket created."),
    )
    _notify_ticket_users(
        ticket=ticket,
        notification_type=Notification.NotificationType.TICKET_CREATED,
        subject=_("Ticket %(number)s created") % {"number": ticket.number},
        body=ticket.title,
        recipients=[requester],
    )
    return ticket


@transaction.atomic
def create_public_ticket(
    *,
    requester_name: str,
    requester_contact: str,
    title: str,
    description: str,
    category: TicketCategory,
    priority: TicketPriority,
) -> PublicTicketResult:
    """Create an anonymous-network ticket with a hashed lookup code."""
    access_code = _generate_public_access_code()
    public_requester = get_public_requester_user()
    ticket = create_ticket(
        actor=None,
        requester=public_requester,
        title=title,
        description=description,
        category=category,
        priority=priority,
    )
    ticket.public_requester_name = requester_name
    ticket.public_requester_contact = requester_contact
    ticket.public_access_code_hash = make_password(access_code)
    ticket.full_clean()
    ticket.save(
        update_fields=[
            "public_requester_name",
            "public_requester_contact",
            "public_access_code_hash",
            "updated_at",
        ]
    )
    record_audit_event(
        actor=None,
        action="service_desk.ticket.public_created",
        object_type="service_desk.Ticket",
        object_id=str(ticket.pk),
        new_values={"number": ticket.number},
        reason=_("Public ticket created."),
    )
    return PublicTicketResult(ticket=ticket, access_code=access_code)


def get_public_requester_user() -> User:
    """Return the configured system user used as requester for public tickets."""
    username = settings.SERVICE_DESK_PUBLIC_REQUESTER_USERNAME
    user, created = User.objects.get_or_create(
        username=username,
        defaults={
            "is_active": False,
            "first_name": "Public",
            "last_name": "Requester",
        },
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    return user


def get_public_ticket_by_access_code(
    *,
    ticket_number: str,
    access_code: str,
) -> Ticket | None:
    """Return a public ticket only when the number and access code match."""
    normalized_number = ticket_number.strip().upper()
    normalized_access_code = normalize_public_access_code(access_code)
    ticket = (
        Ticket.objects.select_related(
            "status",
            "priority",
            "queue",
            "assigned_to",
        )
        .filter(number=normalized_number)
        .first()
    )
    if ticket is None or not ticket.public_access_code_hash:
        return None
    if not check_password(normalized_access_code, ticket.public_access_code_hash):
        return None
    return ticket


def confirm_ticket_resolution(
    *,
    actor: User | AnonymousUser | None,
    ticket: Ticket,
    reason: str = "",
) -> Ticket:
    """Confirm a resolved ticket and close it."""
    return change_ticket_status(
        actor=actor if actor is not None else AnonymousUser(),
        ticket=ticket,
        new_status_code=TicketStatusCode.CLOSED,
        reason=reason or str(_("Requester confirmed resolution.")),
    )


def reopen_ticket_for_requester(
    *,
    actor: User | AnonymousUser | None,
    ticket: Ticket,
    reason: str,
) -> Ticket:
    """Reopen a resolved or closed ticket by requester request."""
    if not reason.strip():
        raise ValidationError(_("Reopen reason is required."))
    return change_ticket_status(
        actor=actor if actor is not None else AnonymousUser(),
        ticket=ticket,
        new_status_code=TicketStatusCode.REOPENED,
        reason=reason,
    )


@transaction.atomic
def assign_ticket(
    *,
    actor: User,
    ticket: Ticket,
    assigned_to: User | None = None,
    assigned_team: Team | None = None,
    queue: TicketQueue | None = None,
    reason: str = "",
) -> TicketAssignment:
    """Assign a ticket and move it into ASSIGNED when needed."""
    if assigned_to is None and assigned_team is None and queue is None:
        raise ValidationError(_("At least one assignment target is required."))

    locked_ticket = Ticket.objects.select_for_update().get(pk=ticket.pk)
    previous_values = _ticket_assignment_values(locked_ticket)
    assignment = TicketAssignment.objects.create(
        ticket=locked_ticket,
        assigned_by=actor,
        assigned_to=assigned_to,
        assigned_team=assigned_team,
        queue=queue,
        reason=reason,
    )
    locked_ticket.assigned_to = assigned_to
    locked_ticket.assigned_team = assigned_team
    locked_ticket.queue = queue or locked_ticket.queue

    if locked_ticket.status.code in {TicketStatusCode.NEW, TicketStatusCode.TRIAGED}:
        locked_ticket.status = get_status(TicketStatusCode.ASSIGNED)
    locked_ticket.full_clean()
    locked_ticket.save()

    new_values = _ticket_assignment_values(locked_ticket)
    _record_history(
        ticket=locked_ticket,
        actor=actor,
        event_type=TicketHistory.EventType.ASSIGNED,
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    record_audit_event(
        actor=actor,
        action="service_desk.ticket.assigned",
        object_type="service_desk.Ticket",
        object_id=str(locked_ticket.pk),
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    recipients = [
        recipient for recipient in [assigned_to, locked_ticket.requester] if recipient
    ]
    _notify_ticket_users(
        ticket=locked_ticket,
        notification_type=Notification.NotificationType.TICKET_ASSIGNED,
        subject=_("Ticket %(number)s assigned") % {"number": locked_ticket.number},
        body=reason or locked_ticket.title,
        recipients=recipients,
    )
    return assignment


@transaction.atomic
def change_ticket_status(
    *,
    actor: User | AnonymousUser,
    ticket: Ticket,
    new_status_code: str,
    reason: str,
) -> Ticket:
    """Validate and apply a ticket status transition."""
    locked_ticket = (
        Ticket.objects.select_for_update().select_related("status").get(pk=ticket.pk)
    )
    old_status_code = locked_ticket.status.code
    if new_status_code == old_status_code:
        return locked_ticket
    allowed_statuses = ALLOWED_STATUS_TRANSITIONS.get(old_status_code, set())
    if new_status_code not in allowed_statuses:
        raise ValidationError(
            _("Cannot transition ticket from %(old_status)s to %(new_status)s.")
            % {"old_status": old_status_code, "new_status": new_status_code}
        )

    locked_ticket.status = get_status(new_status_code)
    now = timezone.now()
    if new_status_code == TicketStatusCode.RESOLVED:
        locked_ticket.resolved_at = now
        SlaEvent.objects.create(
            ticket=locked_ticket,
            event_type=SlaEvent.EventType.RESOLUTION_MET,
            occurred_at=now,
            is_breached=(
                locked_ticket.resolution_due_at is not None
                and now > locked_ticket.resolution_due_at
            ),
        )
    elif new_status_code == TicketStatusCode.CLOSED:
        locked_ticket.closed_at = now
    elif new_status_code == TicketStatusCode.CANCELLED:
        locked_ticket.cancelled_at = now
    elif new_status_code == TicketStatusCode.REOPENED:
        locked_ticket.resolved_at = None
        locked_ticket.closed_at = None

    locked_ticket.full_clean()
    locked_ticket.save()

    previous_values = {"status": old_status_code}
    new_values = {"status": new_status_code}
    _record_history(
        ticket=locked_ticket,
        actor=actor,
        event_type=TicketHistory.EventType.STATUS_CHANGED,
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    record_audit_event(
        actor=actor,
        action="service_desk.ticket.status_changed",
        object_type="service_desk.Ticket",
        object_id=str(locked_ticket.pk),
        previous_values=previous_values,
        new_values=new_values,
        reason=reason,
    )
    _notify_ticket_users(
        ticket=locked_ticket,
        notification_type=Notification.NotificationType.TICKET_STATUS_CHANGED,
        subject=_("Ticket %(number)s status changed")
        % {"number": locked_ticket.number},
        body=f"{old_status_code} -> {new_status_code}",
        recipients=[locked_ticket.requester, locked_ticket.assigned_to],
    )
    return locked_ticket


@transaction.atomic
def add_ticket_comment(
    *,
    actor: User,
    ticket: Ticket,
    body: str,
    is_internal: bool = False,
) -> TicketComment:
    """Add a ticket comment and record first response when applicable."""
    locked_ticket = Ticket.objects.select_for_update().get(pk=ticket.pk)
    comment = TicketComment.objects.create(
        ticket=locked_ticket,
        author=actor,
        body=body,
        is_internal=is_internal,
    )
    if (
        locked_ticket.first_response_at is None
        and actor != locked_ticket.requester
        and not is_internal
    ):
        locked_ticket.first_response_at = timezone.now()
        locked_ticket.save(update_fields=["first_response_at", "updated_at"])
        SlaEvent.objects.create(
            ticket=locked_ticket,
            event_type=SlaEvent.EventType.FIRST_RESPONSE_MET,
            occurred_at=locked_ticket.first_response_at,
            is_breached=(
                locked_ticket.first_response_due_at is not None
                and locked_ticket.first_response_at
                > locked_ticket.first_response_due_at
            ),
        )

    _record_history(
        ticket=locked_ticket,
        actor=actor,
        event_type=TicketHistory.EventType.COMMENT_ADDED,
        new_values={"comment_id": str(comment.pk), "is_internal": is_internal},
    )
    if not is_internal and actor != locked_ticket.requester:
        _notify_ticket_users(
            ticket=locked_ticket,
            notification_type=Notification.NotificationType.TICKET_COMMENT_ADDED,
            subject=_("New comment on ticket %(number)s")
            % {"number": locked_ticket.number},
            body=body,
            recipients=[locked_ticket.requester],
        )
    return comment


@transaction.atomic
def attach_ticket_file(
    *,
    actor: User,
    ticket: Ticket,
    attachment: AttachmentInput,
) -> TicketAttachment:
    """Attach a protected file to a ticket."""
    ticket_attachment = TicketAttachment(
        ticket=ticket,
        uploaded_by=actor,
        file=attachment.file,
        original_filename=attachment.original_filename,
        content_type=attachment.content_type,
        size=attachment.size,
    )
    ticket_attachment.full_clean()
    ticket_attachment.save()
    _record_history(
        ticket=ticket,
        actor=actor,
        event_type=TicketHistory.EventType.ATTACHMENT_ADDED,
        new_values={
            "attachment_id": str(ticket_attachment.pk),
            "filename": ticket_attachment.original_filename,
        },
    )
    return ticket_attachment


def get_status(code: str) -> TicketStatus:
    """Return an active ticket status by stable code."""
    return TicketStatus.objects.get(code=code, is_active=True)


def _apply_sla_targets(ticket: Ticket) -> None:
    policy = _find_sla_policy(ticket)
    first_response_minutes = (
        policy.first_response_minutes
        if policy is not None
        else ticket.priority.response_target_minutes
    )
    resolution_minutes = (
        policy.resolution_minutes
        if policy is not None
        else ticket.priority.resolution_target_minutes
    )
    created_at = ticket.created_at or timezone.now()
    ticket.first_response_due_at = created_at + timedelta(
        minutes=first_response_minutes
    )
    ticket.resolution_due_at = created_at + timedelta(minutes=resolution_minutes)
    ticket.save(update_fields=["first_response_due_at", "resolution_due_at"])
    SlaEvent.objects.bulk_create(
        [
            SlaEvent(
                ticket=ticket,
                event_type=SlaEvent.EventType.FIRST_RESPONSE_DUE,
                due_at=ticket.first_response_due_at,
            ),
            SlaEvent(
                ticket=ticket,
                event_type=SlaEvent.EventType.RESOLUTION_DUE,
                due_at=ticket.resolution_due_at,
            ),
        ]
    )


def _find_sla_policy(ticket: Ticket) -> SlaPolicy | None:
    return (
        SlaPolicy.objects.filter(is_active=True)
        .filter(Q(queue=ticket.queue) | Q(queue__isnull=True))
        .filter(Q(category=ticket.category) | Q(category__isnull=True))
        .filter(Q(priority=ticket.priority) | Q(priority__isnull=True))
        .order_by(
            "-queue",
            "-category",
            "-priority",
            "created_at",
        )
        .first()
    )


def _generate_ticket_number() -> str:
    date_part = timezone.localdate().strftime("%Y%m%d")
    for _attempt_number in range(10):
        number = f"SD-{date_part}-{secrets.token_hex(3).upper()}"
        if not Ticket.objects.filter(number=number).exists():
            return number
    raise RuntimeError(_("Could not generate a unique ticket number."))


def _generate_public_access_code() -> str:
    left = "".join(secrets.choice(PUBLIC_ACCESS_CODE_ALPHABET) for _ in range(4))
    right = "".join(secrets.choice(PUBLIC_ACCESS_CODE_ALPHABET) for _ in range(4))
    return f"{left}-{right}"


def normalize_public_access_code(value: str) -> str:
    compact_value = "".join(
        character
        for character in value.upper()
        if character in string.ascii_uppercase + string.digits
    )
    if len(compact_value) == 8:
        return f"{compact_value[:4]}-{compact_value[4:]}"
    return value.strip().upper()


def _record_history(
    *,
    ticket: Ticket,
    actor: User | AnonymousUser | None,
    event_type: str,
    previous_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    reason: str = "",
) -> TicketHistory:
    normalized_actor = (
        actor if isinstance(actor, User) and actor.is_authenticated else None
    )
    return TicketHistory.objects.create(
        ticket=ticket,
        actor=normalized_actor,
        event_type=event_type,
        previous_values=previous_values or {},
        new_values=new_values or {},
        reason=reason,
    )


def _ticket_assignment_values(ticket: Ticket) -> dict[str, str | None]:
    return {
        "status": ticket.status.code,
        "assigned_to_id": str(ticket.assigned_to_id)
        if ticket.assigned_to_id is not None
        else None,
        "assigned_team_id": str(ticket.assigned_team_id)
        if ticket.assigned_team_id is not None
        else None,
        "queue_id": str(ticket.queue_id) if ticket.queue_id is not None else None,
    }


def _notify_ticket_users(
    *,
    ticket: Ticket,
    notification_type: str,
    subject: str,
    body: str,
    recipients: Sequence[User | None],
) -> None:
    seen: set[str] = set()
    for recipient in recipients:
        if recipient is None or str(recipient.pk) in seen:
            continue
        seen.add(str(recipient.pk))
        queue_notification(
            recipient=recipient,
            notification_type=notification_type,
            subject=subject,
            body=body,
            object_type="service_desk.Ticket",
            object_id=str(ticket.pk),
        )
