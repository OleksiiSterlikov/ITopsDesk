from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team
from apps.organizations.policies import (
    can_manage_organization_unit,
    has_business_role,
)
from apps.organizations.services import assign_role


@pytest.mark.django_db
def test_organization_unit_rejects_self_parent() -> None:
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    unit.parent = unit

    with pytest.raises(ValidationError):
        unit.full_clean()

    with pytest.raises(IntegrityError), transaction.atomic():
        unit.save()


@pytest.mark.django_db
def test_assign_role_records_audit_event_and_enforces_uniqueness() -> None:
    actor = User.objects.create_user(username="admin")
    user = User.objects.create_user(username="requester")

    assignment = assign_role(
        actor=actor,
        user=user,
        role=RoleAssignment.BusinessRole.REQUESTER,
        reason="Initial access",
    )

    assert assignment.scope_type == RoleAssignment.ScopeType.GLOBAL
    assert has_business_role(user, RoleAssignment.BusinessRole.REQUESTER)

    event = AuditEvent.objects.get()
    assert event.actor == actor
    assert event.action == "organizations.role_assignment.created"
    assert event.new_values["role"] == RoleAssignment.BusinessRole.REQUESTER

    with pytest.raises(ValidationError):
        assign_role(
            actor=actor,
            user=user,
            role=RoleAssignment.BusinessRole.REQUESTER,
            reason="Duplicate access",
        )


@pytest.mark.django_db
def test_role_assignment_scope_validation() -> None:
    user = User.objects.create_user(username="tech")
    assignment = RoleAssignment(
        user=user,
        role=RoleAssignment.BusinessRole.TECHNICIAN,
        scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
    )

    with pytest.raises(ValidationError):
        assignment.full_clean()


@pytest.mark.django_db
def test_organization_scoped_role_applies_to_descendant_units() -> None:
    user = User.objects.create_user(username="lead")
    root = OrganizationUnit.objects.create(code="IT", name="IT Department")
    child = OrganizationUnit.objects.create(
        code="IT-SD",
        name="Service Desk",
        parent=root,
    )

    assign_role(
        actor=None,
        user=user,
        role=RoleAssignment.BusinessRole.TEAM_LEAD,
        scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
        organization_unit=root,
        reason="Lead scope",
    )

    assert has_business_role(
        user,
        RoleAssignment.BusinessRole.TEAM_LEAD,
        organization_unit=child,
    )
    assert can_manage_organization_unit(user, child)


@pytest.mark.django_db
def test_team_scoped_role_does_not_apply_to_other_teams() -> None:
    user = User.objects.create_user(username="engineer")
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    team = Team.objects.create(code="OPS", name="Operations", organization_unit=unit)
    other_team = Team.objects.create(
        code="SD", name="Service Desk", organization_unit=unit
    )

    assign_role(
        actor=None,
        user=user,
        role=RoleAssignment.BusinessRole.ENGINEER,
        scope_type=RoleAssignment.ScopeType.TEAM,
        team=team,
        reason="Team assignment",
    )

    assert has_business_role(
        user,
        RoleAssignment.BusinessRole.ENGINEER,
        team=team,
    )
    assert not has_business_role(
        user,
        RoleAssignment.BusinessRole.ENGINEER,
        team=other_team,
    )
