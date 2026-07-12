"""Location service functions."""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import AnonymousUser
from django.db import transaction

from apps.accounts.models import User
from apps.audit.services import record_audit_event
from apps.locations.models import Site
from apps.organizations.models import OrganizationUnit


def _tracked_changes(
    instance: object,
    field_values: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    previous_values = {
        field_name: getattr(instance, field_name) for field_name in field_values
    }
    new_values = {
        field_name: value
        for field_name, value in field_values.items()
        if previous_values[field_name] != value
    }
    changed_previous_values = {
        field_name: previous_values[field_name] for field_name in new_values
    }
    return changed_previous_values, new_values


@transaction.atomic
def update_site(
    *,
    actor: User | AnonymousUser | None,
    site: Site,
    reason: str,
    name: str | None = None,
    responsible_unit: OrganizationUnit | None = None,
    is_active: bool | None = None,
) -> Site:
    """Update controlled site fields and audit changed values."""
    locked_site = Site.objects.select_for_update().get(pk=site.pk)
    requested_values: dict[str, Any] = {}
    if name is not None:
        requested_values["name"] = name
    if responsible_unit is not None:
        requested_values["responsible_unit"] = responsible_unit
    if is_active is not None:
        requested_values["is_active"] = is_active

    previous_values, new_values = _tracked_changes(locked_site, requested_values)
    if not new_values:
        return locked_site

    for field_name, value in new_values.items():
        setattr(locked_site, field_name, value)
    locked_site.full_clean()
    locked_site.save()

    record_audit_event(
        actor=actor,
        action="locations.site.updated",
        object_type="locations.Site",
        object_id=str(locked_site.pk),
        previous_values={
            field_name: str(value) for field_name, value in previous_values.items()
        },
        new_values={field_name: str(value) for field_name, value in new_values.items()},
        reason=reason,
    )
    return locked_site
