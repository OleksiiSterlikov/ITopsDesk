from __future__ import annotations

from datetime import timedelta
from io import StringIO

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.organizations.models import OrganizationUnit, RoleAssignment, Team
from apps.organizations.policies import (
    can_manage_organization_unit,
    has_business_role,
)
from apps.organizations.selectors import get_organization_unit_tree
from apps.organizations.services import (
    assign_role,
    expire_role_assignments,
    revoke_role_assignment,
    update_organization_unit,
)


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


@pytest.mark.django_db
def test_revoke_role_assignment_deactivates_and_audits() -> None:
    actor = User.objects.create_user(username="admin")
    user = User.objects.create_user(username="requester")
    assignment = assign_role(
        actor=actor,
        user=user,
        role=RoleAssignment.BusinessRole.REQUESTER,
        reason="Initial access",
    )

    revoked_assignment = revoke_role_assignment(
        actor=actor,
        assignment=assignment,
        reason="Access no longer needed",
    )

    assert not revoked_assignment.is_active
    assert not has_business_role(user, RoleAssignment.BusinessRole.REQUESTER)
    assert AuditEvent.objects.filter(
        action="organizations.role_assignment.revoked"
    ).exists()


@pytest.mark.django_db
def test_expire_role_assignments_deactivates_due_assignments() -> None:
    now = timezone.now()
    user = User.objects.create_user(username="temp")
    assignment = RoleAssignment.objects.create(
        user=user,
        role=RoleAssignment.BusinessRole.AUDITOR,
        starts_at=now - timedelta(days=2),
        ends_at=now - timedelta(days=1),
        is_active=True,
    )

    count = expire_role_assignments(now=now, reason="Scheduled expiry")

    assignment.refresh_from_db()
    assert count == 1
    assert not assignment.is_active
    assert AuditEvent.objects.filter(
        action="organizations.role_assignment.expired"
    ).exists()


@pytest.mark.django_db
def test_update_organization_unit_records_audit_event() -> None:
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")

    updated_unit = update_organization_unit(
        actor=None,
        organization_unit=unit,
        name="Information Technology",
        reason="Use formal unit name",
    )

    assert updated_unit.name == "Information Technology"

    event = AuditEvent.objects.get()
    assert event.action == "organizations.organization_unit.updated"
    assert event.previous_values["name"] == "IT Department"
    assert event.new_values["name"] == "Information Technology"


@pytest.mark.django_db
def test_organization_unit_tree_selector_returns_active_hierarchy() -> None:
    root = OrganizationUnit.objects.create(code="IT", name="IT Department")
    OrganizationUnit.objects.create(code="IT-SD", name="Service Desk", parent=root)
    OrganizationUnit.objects.create(
        code="OLD",
        name="Inactive Unit",
        parent=root,
        is_active=False,
    )

    tree = get_organization_unit_tree()

    assert len(tree) == 1
    assert tree[0].code == "IT"
    assert [child.code for child in tree[0].children] == ["IT-SD"]


@pytest.mark.django_db
def test_seed_demo_data_is_idempotent() -> None:
    call_command("seed_demo_data")
    first_role_count = RoleAssignment.objects.count()
    first_audit_count = AuditEvent.objects.count()

    call_command("seed_demo_data")

    assert OrganizationUnit.objects.filter(code="IT").exists()
    assert Team.objects.filter(code="SD").exists()
    assert User.objects.filter(username="demo.technician").exists()
    assert RoleAssignment.objects.count() == first_role_count
    assert AuditEvent.objects.count() == first_audit_count


def test_verify_permission_matrix_command_passes() -> None:
    output = StringIO()

    call_command("verify_permission_matrix", stdout=output)

    assert "Permission matrix verification passed" in output.getvalue()
