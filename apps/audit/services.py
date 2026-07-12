"""Audit service functions."""

from __future__ import annotations

import uuid
from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.db import transaction

from apps.accounts.models import User
from apps.audit.context import get_correlation_id
from apps.audit.models import AuditEvent


@transaction.atomic
def record_audit_event(
    *,
    actor: User | AnonymousUser | None,
    action: str,
    object_type: str,
    object_id: str,
    previous_values: dict[str, Any] | None = None,
    new_values: dict[str, Any] | None = None,
    reason: str = "",
    correlation_id: uuid.UUID | None = None,
    source_ip: str | None = None,
) -> AuditEvent:
    """Create an append-only audit event."""
    normalized_actor = (
        actor if isinstance(actor, User) and actor.is_authenticated else None
    )
    resolved_correlation_id = correlation_id or get_correlation_id()
    return AuditEvent.objects.create(
        actor=normalized_actor,
        action=action,
        object_type=object_type,
        object_id=object_id,
        previous_values=previous_values or {},
        new_values=new_values or {},
        reason=reason,
        correlation_id=resolved_correlation_id,
        source_ip=source_ip,
    )
