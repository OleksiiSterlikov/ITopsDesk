from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.audit.services import record_audit_event


@pytest.mark.django_db
def test_record_audit_event_creates_append_only_event() -> None:
    actor = User.objects.create_user(username="auditor")

    event = record_audit_event(
        actor=actor,
        action="test.created",
        object_type="tests.Object",
        object_id="object-1",
        new_values={"status": "created"},
        reason="Test event",
    )

    assert event.actor == actor
    assert event.new_values == {"status": "created"}
    assert AuditEvent.objects.count() == 1


@pytest.mark.django_db
def test_audit_event_cannot_be_updated_or_deleted() -> None:
    event = record_audit_event(
        actor=None,
        action="test.created",
        object_type="tests.Object",
        object_id="object-1",
    )

    event.reason = "Changed"

    with pytest.raises(ValidationError):
        event.save()

    with pytest.raises(ValidationError):
        event.delete()
