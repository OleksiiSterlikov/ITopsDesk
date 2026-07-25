"""Service Desk authorization policy helpers."""

from __future__ import annotations

from django.conf import settings
from django.contrib.auth.models import AnonymousUser

from apps.accounts.models import User
from apps.organizations.models import RoleAssignment
from apps.organizations.policies import has_business_role
from apps.service_desk.models import Ticket, TicketQueue


def public_ticket_intake_enabled() -> bool:
    """Return whether anonymous internal-network ticket intake is enabled."""
    return bool(settings.SERVICE_DESK_PUBLIC_INTAKE_ENABLED)


def can_create_ticket(user: User | AnonymousUser) -> bool:
    """Any authenticated user can create a requester ticket."""
    return isinstance(user, User) and user.is_authenticated


def can_view_ticket(user: User | AnonymousUser, ticket: Ticket) -> bool:
    """Return whether a user can view a ticket."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if ticket.requester_id == user.pk or ticket.affected_user_id == user.pk:
        return True
    if ticket.assigned_to_id == user.pk:
        return True
    if ticket.queue is not None and _has_service_desk_scope(user, ticket.queue):
        return True
    if ticket.organization_unit is not None and (
        has_business_role(
            user,
            RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
            organization_unit=ticket.organization_unit,
        )
        or has_business_role(
            user,
            RoleAssignment.BusinessRole.TEAM_LEAD,
            organization_unit=ticket.organization_unit,
        )
    ):
        return True
    if ticket.assigned_team is not None and has_business_role(
        user,
        RoleAssignment.BusinessRole.TEAM_LEAD,
        team=ticket.assigned_team,
    ):
        return True
    return has_business_role(user, RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER)


def can_assign_ticket(user: User | AnonymousUser, ticket: Ticket) -> bool:
    """Return whether a user can assign a ticket."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if has_business_role(user, RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER):
        return True
    if ticket.queue is not None:
        return _has_service_desk_scope(user, ticket.queue)
    if ticket.organization_unit is not None:
        return has_business_role(
            user,
            RoleAssignment.BusinessRole.TEAM_LEAD,
            organization_unit=ticket.organization_unit,
        ) or has_business_role(
            user,
            RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
            organization_unit=ticket.organization_unit,
        )
    return False


def can_work_ticket(user: User | AnonymousUser, ticket: Ticket) -> bool:
    """Return whether a user can work on a ticket."""
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    if ticket.assigned_to_id == user.pk:
        return True
    if ticket.queue is not None:
        return _has_service_desk_scope(user, ticket.queue)
    return False


def can_requester_close_ticket(user: User | AnonymousUser, ticket: Ticket) -> bool:
    """Return whether a requester can confirm a resolved ticket."""
    return _is_ticket_requester(user, ticket) and ticket.status.code == "RESOLVED"


def can_requester_reopen_ticket(user: User | AnonymousUser, ticket: Ticket) -> bool:
    """Return whether a requester can reopen a resolved or closed ticket."""
    return _is_ticket_requester(user, ticket) and ticket.status.code in {
        "RESOLVED",
        "CLOSED",
    }


def _has_service_desk_scope(user: User, queue: TicketQueue) -> bool:
    return (
        has_business_role(
            user,
            RoleAssignment.BusinessRole.TECHNICIAN,
            team=queue.team,
        )
        or has_business_role(
            user,
            RoleAssignment.BusinessRole.ENGINEER,
            team=queue.team,
        )
        or has_business_role(
            user,
            RoleAssignment.BusinessRole.TEAM_LEAD,
            team=queue.team,
        )
        or has_business_role(
            user,
            RoleAssignment.BusinessRole.SERVICE_DESK_MANAGER,
            organization_unit=queue.organization_unit,
        )
    )


def _is_ticket_requester(user: User | AnonymousUser, ticket: Ticket) -> bool:
    if not isinstance(user, User) or not user.is_authenticated:
        return False
    return ticket.requester_id == user.pk or ticket.affected_user_id == user.pk
