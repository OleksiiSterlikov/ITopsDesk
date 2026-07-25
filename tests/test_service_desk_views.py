from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team
from apps.organizations.services import assign_role
from apps.service_desk.models import Ticket, TicketCategory, TicketPriority, TicketQueue
from apps.service_desk.policies import can_view_ticket
from apps.service_desk.selectors import tickets_visible_to_user
from apps.service_desk.services import (
    AttachmentInput,
    assign_ticket,
    attach_ticket_file,
    change_ticket_status,
    create_public_ticket,
    create_ticket,
)


@dataclass(frozen=True)
class ServiceDeskViewSetup:
    unit: OrganizationUnit
    team: Team
    queue: TicketQueue
    requester: User
    technician: User
    manager: User
    category: TicketCategory
    priority: TicketPriority


@pytest.fixture
def service_desk_view_setup() -> ServiceDeskViewSetup:
    call_command("seed_service_desk_reference_data")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    team = Team.objects.create(code="SD", name="Service Desk", organization_unit=unit)
    queue = TicketQueue.objects.create(
        code="HELP",
        name="Helpdesk",
        team=team,
        organization_unit=unit,
    )
    requester = User.objects.create_user(username="requester")
    technician = User.objects.create_user(username="technician")
    manager = User.objects.create_user(username="manager")
    category = TicketCategory.objects.get(code="GENERAL")
    priority = TicketPriority.objects.get(code="NORMAL")
    return ServiceDeskViewSetup(
        unit=unit,
        team=team,
        queue=queue,
        requester=requester,
        technician=technician,
        manager=manager,
        category=category,
        priority=priority,
    )


def _create_ticket(setup: ServiceDeskViewSetup, title: str = "Printer down") -> Ticket:
    return create_ticket(
        actor=setup.requester,
        requester=setup.requester,
        title=title,
        description="The printer does not respond.",
        category=setup.category,
        priority=setup.priority,
        queue=setup.queue,
        organization_unit=setup.unit,
    )


@pytest.mark.django_db
def test_service_desk_redirects_to_available_login_page(client: Client) -> None:
    response = client.get(reverse("service_desk:ticket_list"))
    login_response = client.get(reverse("login"))

    assert response.status_code == 302
    assert response["Location"].startswith("/accounts/login/")
    assert login_response.status_code == 200


@pytest.mark.django_db
def test_ticket_list_shows_only_visible_tickets(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    ticket = _create_ticket(service_desk_view_setup, title="Visible ticket")
    outsider = User.objects.create_user(username="outsider")

    client.force_login(service_desk_view_setup.requester)
    requester_response = client.get(reverse("service_desk:ticket_list"))

    client.force_login(outsider)
    outsider_response = client.get(reverse("service_desk:ticket_list"))

    assert requester_response.status_code == 200
    assert ticket.number.encode() in requester_response.content
    assert outsider_response.status_code == 200
    assert ticket.number.encode() not in outsider_response.content


@pytest.mark.django_db
def test_ticket_create_view_uses_service_layer(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
    settings: Any,
    tmp_path: Path,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    client.force_login(service_desk_view_setup.requester)
    screenshot = SimpleUploadedFile(
        "screenshot.png",
        b"fake image bytes",
        content_type="image/png",
    )

    response = client.post(
        reverse("service_desk:ticket_create"),
        data={
            "title": "Cannot connect VPN",
            "description": "VPN client fails during login.",
            "description_image": screenshot,
            "category": str(service_desk_view_setup.category.pk),
            "priority": str(service_desk_view_setup.priority.pk),
            "queue": str(service_desk_view_setup.queue.pk),
            "organization_unit": str(service_desk_view_setup.unit.pk),
        },
    )

    ticket = Ticket.objects.get(title="Cannot connect VPN")
    assert response.status_code == 302
    assert response["Location"] == reverse(
        "service_desk:ticket_detail",
        args=[ticket.pk],
    )
    assert ticket.history.filter(event_type="CREATED").exists()
    assert ticket.attachments.filter(original_filename="screenshot.png").exists()


@pytest.mark.django_db
@override_settings(SERVICE_DESK_PUBLIC_REQUESTER_USERNAME="public.view.requester")
def test_public_ticket_create_view_allows_anonymous_when_enabled(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    response = client.post(
        reverse("service_desk:ticket_create"),
        data={
            "requester_name": "Іван Іваненко",
            "requester_contact": "ivan@example.local",
            "title": "Не працює монітор",
            "description": "Екран не вмикається.",
            "category": str(service_desk_view_setup.category.pk),
            "priority": str(service_desk_view_setup.priority.pk),
        },
    )

    ticket = Ticket.objects.get(title="Не працює монітор")
    assert response.status_code == 200
    assert "Код доступу".encode() in response.content
    assert ticket.requester.username == "public.view.requester"
    assert ticket.public_requester_name == "Іван Іваненко"
    assert ticket.public_requester_contact == "ivan@example.local"
    assert ticket.public_access_code_hash


@pytest.mark.django_db
def test_public_ticket_detail_shows_public_requester_to_staff(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    result = create_public_ticket(
        requester_name="Петро",
        requester_contact="room 12",
        title="Публічна заявка",
        description="Потрібна допомога.",
        category=service_desk_view_setup.category,
        priority=service_desk_view_setup.priority,
    )
    assign_role(
        actor=None,
        user=service_desk_view_setup.manager,
        role=RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
        reason="Service desk manager",
    )

    client.force_login(service_desk_view_setup.manager)
    response = client.get(
        reverse("service_desk:ticket_detail", args=[result.ticket.pk])
    )

    assert response.status_code == 200
    assert "Петро".encode() in response.content
    assert b"room 12" in response.content


@pytest.mark.django_db
def test_public_ticket_lookup_requires_access_code(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    result = create_public_ticket(
        requester_name="Марія",
        requester_contact="101",
        title="Потрібна допомога",
        description="Не відкривається програма.",
        category=service_desk_view_setup.category,
        priority=service_desk_view_setup.priority,
    )
    url = reverse("service_desk:public_ticket_lookup")

    wrong_response = client.post(
        url,
        data={"ticket_number": result.ticket.number, "access_code": "WRONG"},
    )
    correct_response = client.post(
        url,
        data={"ticket_number": result.ticket.number, "access_code": result.access_code},
    )

    assert wrong_response.status_code == 200
    assert "код доступу неправильний".encode() in wrong_response.content
    assert correct_response.status_code == 200
    assert result.ticket.number.encode() in correct_response.content
    assert "Новий".encode() in correct_response.content
    assert "Марія".encode() not in correct_response.content


@pytest.mark.django_db
def test_authenticated_requester_can_confirm_and_reopen_resolved_ticket(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    ticket = _create_ticket(service_desk_view_setup)
    for status_code in ["TRIAGED", "IN_PROGRESS", "RESOLVED"]:
        ticket = change_ticket_status(
            actor=service_desk_view_setup.manager,
            ticket=ticket,
            new_status_code=status_code,
            reason="Prepare requester flow",
        )

    client.force_login(service_desk_view_setup.requester)
    close_response = client.post(
        reverse("service_desk:ticket_requester_close", args=[ticket.pk]),
        data={"reason": "Виконано."},
    )
    ticket.refresh_from_db()
    reopen_response = client.post(
        reverse("service_desk:ticket_requester_reopen", args=[ticket.pk]),
        data={"reason": "Проблема повторилась."},
    )

    ticket.refresh_from_db()
    assert close_response.status_code == 302
    assert reopen_response.status_code == 302
    assert ticket.status.code == "REOPENED"
    assert ticket.history.filter(event_type="STATUS_CHANGED").count() >= 2


@pytest.mark.django_db
def test_public_ticket_holder_can_confirm_and_reopen_by_access_code(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    result = create_public_ticket(
        requester_name="Олена",
        requester_contact="202",
        title="Публічна заявка для підтвердження",
        description="Перевірка публічного flow.",
        category=service_desk_view_setup.category,
        priority=service_desk_view_setup.priority,
    )
    ticket = result.ticket
    for status_code in ["TRIAGED", "IN_PROGRESS", "RESOLVED"]:
        ticket = change_ticket_status(
            actor=service_desk_view_setup.manager,
            ticket=ticket,
            new_status_code=status_code,
            reason="Prepare public requester flow",
        )

    close_response = client.post(
        reverse("service_desk:public_ticket_resolution_action"),
        data={
            "ticket_number": ticket.number,
            "access_code": result.access_code,
            "action": "close",
        },
    )
    ticket.refresh_from_db()
    reopen_response = client.post(
        reverse("service_desk:public_ticket_resolution_action"),
        data={
            "ticket_number": ticket.number,
            "access_code": result.access_code,
            "action": "reopen",
            "reason": "Не працює після перевірки.",
        },
    )

    ticket.refresh_from_db()
    assert close_response.status_code == 200
    assert reopen_response.status_code == 200
    assert ticket.status.code == "REOPENED"


@pytest.mark.django_db
@override_settings(SERVICE_DESK_PUBLIC_INTAKE_ENABLED=False)
def test_public_ticket_create_and_lookup_redirect_when_disabled(
    client: Client,
) -> None:
    create_response = client.get(reverse("service_desk:ticket_create"))
    lookup_response = client.get(reverse("service_desk:public_ticket_lookup"))

    assert create_response.status_code == 302
    assert create_response["Location"].startswith("/accounts/login/")
    assert lookup_response.status_code == 302
    assert lookup_response["Location"].startswith("/accounts/login/")


@pytest.mark.django_db
def test_ticket_detail_denies_invisible_ticket(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    ticket = _create_ticket(service_desk_view_setup)
    outsider = User.objects.create_user(username="outsider")
    client.force_login(outsider)

    response = client.get(reverse("service_desk:ticket_detail", args=[ticket.pk]))

    assert response.status_code == 404


@pytest.mark.django_db
def test_assignment_status_and_comment_views_use_permissions(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    ticket = _create_ticket(service_desk_view_setup)
    assign_role(
        actor=None,
        user=service_desk_view_setup.manager,
        role=RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
        reason="Service desk manager",
    )
    assign_role(
        actor=None,
        user=service_desk_view_setup.technician,
        role=RoleAssignment.BusinessRole.TECHNICIAN,
        scope_type=RoleAssignment.ScopeType.TEAM,
        team=service_desk_view_setup.team,
        reason="Technician scope",
    )

    client.force_login(service_desk_view_setup.manager)
    assign_response = client.post(
        reverse("service_desk:ticket_assign", args=[ticket.pk]),
        data={
            "assigned_to": str(service_desk_view_setup.technician.pk),
            "assigned_team": str(service_desk_view_setup.team.pk),
            "queue": str(service_desk_view_setup.queue.pk),
            "reason": "Take ownership",
        },
    )

    client.force_login(service_desk_view_setup.technician)
    status_response = client.post(
        reverse("service_desk:ticket_status_change", args=[ticket.pk]),
        data={"new_status_code": "IN_PROGRESS", "reason": "Starting work"},
    )
    comment_response = client.post(
        reverse("service_desk:ticket_comment", args=[ticket.pk]),
        data={"body": "Work started.", "is_internal": ""},
    )

    ticket.refresh_from_db()
    assert assign_response.status_code == 302
    assert status_response.status_code == 302
    assert comment_response.status_code == 302
    assert ticket.status.code == "IN_PROGRESS"
    assert ticket.comments.filter(body="Work started.").exists()


@pytest.mark.django_db
def test_attachment_download_is_protected(
    client: Client,
    service_desk_view_setup: ServiceDeskViewSetup,
    tmp_path: Path,
    settings: Any,
) -> None:
    settings.MEDIA_ROOT = tmp_path
    ticket = _create_ticket(service_desk_view_setup)
    upload = SimpleUploadedFile("note.txt", b"hello", content_type="text/plain")
    attachment = attach_ticket_file(
        actor=service_desk_view_setup.requester,
        ticket=ticket,
        attachment=AttachmentInput(
            file=upload,
            original_filename="note.txt",
            content_type="text/plain",
            size=upload.size or 0,
        ),
    )
    url = reverse(
        "service_desk:ticket_attachment_download",
        args=[ticket.pk, attachment.pk],
    )

    client.force_login(service_desk_view_setup.requester)
    allowed_response = client.get(url)

    outsider = User.objects.create_user(username="outsider")
    client.force_login(outsider)
    denied_response = client.get(url)

    assert allowed_response.status_code == 200
    assert "attachment" in allowed_response["Content-Disposition"]
    assert denied_response.status_code == 403


@pytest.mark.django_db
def test_org_scoped_manager_sees_descendant_unit_ticket(
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    child_unit = OrganizationUnit.objects.create(
        code="IT-SD",
        name="Service Desk Unit",
        parent=service_desk_view_setup.unit,
    )
    ticket = create_ticket(
        actor=service_desk_view_setup.requester,
        requester=service_desk_view_setup.requester,
        title="Descendant scoped ticket",
        description="Ticket belongs to a child unit.",
        category=service_desk_view_setup.category,
        priority=service_desk_view_setup.priority,
        organization_unit=child_unit,
    )
    assign_role(
        actor=None,
        user=service_desk_view_setup.manager,
        role=RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
        scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
        organization_unit=service_desk_view_setup.unit,
        reason="Manage parent unit",
    )

    assert can_view_ticket(service_desk_view_setup.manager, ticket)
    assert ticket in tickets_visible_to_user(service_desk_view_setup.manager)


@pytest.mark.django_db
def test_team_scoped_technician_selector_matches_assigned_team_policy(
    service_desk_view_setup: ServiceDeskViewSetup,
) -> None:
    ticket = create_ticket(
        actor=service_desk_view_setup.requester,
        requester=service_desk_view_setup.requester,
        title="Assigned team only",
        description="Ticket has no queue.",
        category=service_desk_view_setup.category,
        priority=service_desk_view_setup.priority,
    )
    assign_ticket(
        actor=service_desk_view_setup.manager,
        ticket=ticket,
        assigned_team=service_desk_view_setup.team,
        reason="Team assignment",
    )
    assign_role(
        actor=None,
        user=service_desk_view_setup.technician,
        role=RoleAssignment.BusinessRole.TECHNICIAN,
        scope_type=RoleAssignment.ScopeType.TEAM,
        team=service_desk_view_setup.team,
        reason="Technician scope",
    )

    assert not can_view_ticket(service_desk_view_setup.technician, ticket)
    assert ticket not in tickets_visible_to_user(service_desk_view_setup.technician)
