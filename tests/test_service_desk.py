from __future__ import annotations

from dataclasses import dataclass

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.notifications.models import Notification
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team
from apps.organizations.services import assign_role
from apps.service_desk.models import (
    SlaEvent,
    TicketAssignment,
    TicketCategory,
    TicketComment,
    TicketPriority,
    TicketQueue,
    TicketStatus,
    TicketStatusCode,
)
from apps.service_desk.policies import (
    can_assign_ticket,
    can_view_ticket,
    can_work_ticket,
)
from apps.service_desk.selectors import tickets_visible_to_user
from apps.service_desk.services import (
    AttachmentInput,
    add_ticket_comment,
    assign_ticket,
    attach_ticket_file,
    change_ticket_status,
    create_public_ticket,
    create_ticket,
    get_public_ticket_by_access_code,
)


@dataclass(frozen=True)
class TicketSetup:
    unit: OrganizationUnit
    team: Team
    queue: TicketQueue
    requester: User
    technician: User
    manager: User
    category: TicketCategory
    priority: TicketPriority


@pytest.fixture
def service_desk_reference_data() -> None:
    call_command("seed_service_desk_reference_data")


@pytest.fixture
def ticket_setup(service_desk_reference_data: None) -> TicketSetup:
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    team = Team.objects.create(code="SD", name="Service Desk", organization_unit=unit)
    queue = TicketQueue.objects.create(
        code="HELP",
        name="Helpdesk",
        team=team,
        organization_unit=unit,
    )
    requester = User.objects.create_user(
        username="requester",
        email="requester@example.local",
    )
    technician = User.objects.create_user(
        username="technician",
        email="technician@example.local",
    )
    manager = User.objects.create_user(
        username="manager", email="manager@example.local"
    )
    category = TicketCategory.objects.get(code="GENERAL")
    priority = TicketPriority.objects.get(code="NORMAL")
    return TicketSetup(
        unit=unit,
        team=team,
        queue=queue,
        requester=requester,
        technician=technician,
        manager=manager,
        category=category,
        priority=priority,
    )


@pytest.mark.django_db
def test_seed_service_desk_reference_data_is_idempotent() -> None:
    call_command("seed_service_desk_reference_data")
    first_status_count = TicketStatus.objects.count()
    first_priority_count = TicketPriority.objects.count()

    call_command("seed_service_desk_reference_data")

    assert TicketStatus.objects.count() == first_status_count
    assert TicketPriority.objects.count() == first_priority_count
    assert TicketCategory.objects.filter(code="GENERAL").exists()


@pytest.mark.django_db
def test_create_ticket_records_sla_history_audit_and_notifications(
    ticket_setup: TicketSetup,
) -> None:
    requester = ticket_setup.requester

    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="Cannot print",
        description="Printer does not respond",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
        queue=ticket_setup.queue,
        organization_unit=ticket_setup.unit,
    )

    assert ticket.status.code == TicketStatusCode.NEW
    assert ticket.first_response_due_at is not None
    assert ticket.resolution_due_at is not None
    assert ticket.history.filter(event_type="CREATED").exists()
    assert SlaEvent.objects.filter(ticket=ticket).count() == 2
    assert AuditEvent.objects.filter(action="service_desk.ticket.created").exists()
    assert (
        Notification.objects.filter(
            notification_type=Notification.NotificationType.TICKET_CREATED,
            object_id=str(ticket.pk),
        ).count()
        == 2
    )


@pytest.mark.django_db
@override_settings(SERVICE_DESK_PUBLIC_REQUESTER_USERNAME="public.requester")
def test_create_public_ticket_hashes_access_code(ticket_setup: TicketSetup) -> None:
    result = create_public_ticket(
        requester_name="Олена Петренко",
        requester_contact="room 42",
        title="Cannot print from lab",
        description="Printer is not available.",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
    )
    ticket = result.ticket

    assert ticket.requester.username == "public.requester"
    assert not ticket.requester.is_active
    assert ticket.public_requester_name == "Олена Петренко"
    assert ticket.public_requester_contact == "room 42"
    assert result.access_code not in ticket.public_access_code_hash
    assert (
        get_public_ticket_by_access_code(
            ticket_number=ticket.number.lower(),
            access_code=result.access_code.replace("-", ""),
        )
        == ticket
    )
    assert (
        get_public_ticket_by_access_code(
            ticket_number=ticket.number,
            access_code="wrong-code",
        )
        is None
    )


@pytest.mark.django_db
def test_assign_ticket_updates_status_records_audit_and_notifications(
    ticket_setup: TicketSetup,
) -> None:
    requester = ticket_setup.requester
    technician = ticket_setup.technician
    manager = ticket_setup.manager
    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="VPN issue",
        description="VPN connection fails",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
        queue=ticket_setup.queue,
    )

    assignment = assign_ticket(
        actor=manager,
        ticket=ticket,
        assigned_to=technician,
        assigned_team=ticket_setup.team,
        queue=ticket_setup.queue,
        reason="Assign to helpdesk",
    )

    ticket.refresh_from_db()
    assert isinstance(assignment, TicketAssignment)
    assert ticket.status.code == TicketStatusCode.ASSIGNED
    assert ticket.assigned_to == technician
    assert AuditEvent.objects.filter(action="service_desk.ticket.assigned").exists()
    assert (
        Notification.objects.filter(
            notification_type=Notification.NotificationType.TICKET_ASSIGNED,
            object_id=str(ticket.pk),
        ).count()
        == 4
    )


@pytest.mark.django_db
def test_status_workflow_rejects_invalid_transition(
    ticket_setup: TicketSetup,
) -> None:
    requester = ticket_setup.requester
    manager = ticket_setup.manager
    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="New laptop",
        description="Need a laptop",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
    )

    with pytest.raises(ValidationError):
        change_ticket_status(
            actor=manager,
            ticket=ticket,
            new_status_code=TicketStatusCode.CLOSED,
            reason="Cannot close directly",
        )


@pytest.mark.django_db
def test_comment_records_first_response(ticket_setup: TicketSetup) -> None:
    requester = ticket_setup.requester
    technician = ticket_setup.technician
    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="Email problem",
        description="Mailbox is full",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
    )

    comment = add_ticket_comment(
        actor=technician,
        ticket=ticket,
        body="We are checking this.",
    )

    ticket.refresh_from_db()
    assert isinstance(comment, TicketComment)
    assert ticket.first_response_at is not None
    assert SlaEvent.objects.filter(
        ticket=ticket,
        event_type=SlaEvent.EventType.FIRST_RESPONSE_MET,
    ).exists()


@pytest.mark.django_db
def test_attachment_validation_rejects_disallowed_extension(
    ticket_setup: TicketSetup,
) -> None:
    requester = ticket_setup.requester
    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="Suspicious file",
        description="Need to attach file",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
    )
    upload = SimpleUploadedFile(
        "payload.exe", b"binary", content_type="application/octet"
    )

    with pytest.raises(ValidationError):
        attach_ticket_file(
            actor=requester,
            ticket=ticket,
            attachment=AttachmentInput(
                file=upload,
                original_filename="payload.exe",
                content_type="application/octet",
                size=len(upload.read()),
            ),
        )


@pytest.mark.django_db
def test_ticket_cannot_be_deleted_after_assignment(
    ticket_setup: TicketSetup,
) -> None:
    requester = ticket_setup.requester
    manager = ticket_setup.manager
    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="Delete guard",
        description="Assignment starts work",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
    )
    assign_ticket(
        actor=manager,
        ticket=ticket,
        assigned_team=ticket_setup.team,
        reason="Start work",
    )

    with pytest.raises(ValidationError):
        ticket.delete()


@pytest.mark.django_db
def test_service_desk_policies_and_selector_scope_ticket_visibility(
    ticket_setup: TicketSetup,
) -> None:
    requester = ticket_setup.requester
    technician = ticket_setup.technician
    manager = ticket_setup.manager
    outsider = User.objects.create_user(username="outsider")
    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="Scoped ticket",
        description="Only scoped users should see it",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
        queue=ticket_setup.queue,
        organization_unit=ticket_setup.unit,
    )
    assign_role(
        actor=None,
        user=technician,
        role=RoleAssignment.BusinessRole.TECHNICIAN,
        scope_type=RoleAssignment.ScopeType.TEAM,
        team=ticket_setup.team,
        reason="Technician scope",
    )
    assign_role(
        actor=None,
        user=manager,
        role=RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
        reason="Global manager",
    )

    assert can_view_ticket(requester, ticket)
    assert can_view_ticket(technician, ticket)
    assert can_assign_ticket(manager, ticket)
    assert can_work_ticket(technician, ticket)
    assert not can_view_ticket(outsider, ticket)
    assert list(tickets_visible_to_user(outsider)) == []
    assert ticket in tickets_visible_to_user(technician)


@pytest.mark.django_db
@override_settings(CELERY_TASK_ALWAYS_EAGER=True)
def test_successful_status_workflow_to_resolution(
    ticket_setup: TicketSetup,
) -> None:
    requester = ticket_setup.requester
    technician = ticket_setup.technician
    manager = ticket_setup.manager
    ticket = create_ticket(
        actor=requester,
        requester=requester,
        title="Resolved workflow",
        description="Move through workflow",
        category=ticket_setup.category,
        priority=ticket_setup.priority,
    )
    assign_ticket(
        actor=manager,
        ticket=ticket,
        assigned_to=technician,
        reason="Assign technician",
    )
    change_ticket_status(
        actor=technician,
        ticket=ticket,
        new_status_code=TicketStatusCode.IN_PROGRESS,
        reason="Starting work",
    )
    resolved_ticket = change_ticket_status(
        actor=technician,
        ticket=ticket,
        new_status_code=TicketStatusCode.RESOLVED,
        reason="Fixed",
    )

    assert resolved_ticket.status.code == TicketStatusCode.RESOLVED
    assert resolved_ticket.resolved_at is not None
    assert resolved_ticket.history.filter(event_type="STATUS_CHANGED").count() == 2
