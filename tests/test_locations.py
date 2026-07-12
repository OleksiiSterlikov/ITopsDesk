from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from apps.audit.models import AuditEvent
from apps.locations.models import Building, Floor, Rack, Room, Site
from apps.locations.selectors import get_location_tree
from apps.locations.services import update_site
from apps.organizations.models import OrganizationUnit


@pytest.mark.django_db
def test_location_hierarchy_keeps_structured_path() -> None:
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    site = Site.objects.create(code="HQ", name="Headquarters", responsible_unit=unit)
    building = Building.objects.create(site=site, code="A", name="Main Building")
    floor = Floor.objects.create(
        building=building, code="02", name="Second Floor", level=2
    )
    room = Room.objects.create(floor=floor, code="201", name="Service Room")
    rack = Rack.objects.create(room=room, code="R1", name="Rack 1")

    assert rack.path_label == (
        "Headquarters / Main Building / Second Floor / Service Room / Rack 1"
    )
    assert str(rack) == "HQ/A/02/201/R1"


@pytest.mark.django_db
def test_building_code_must_be_unique_inside_site_only() -> None:
    site = Site.objects.create(code="HQ", name="Headquarters")
    other_site = Site.objects.create(code="BR", name="Branch")
    Building.objects.create(site=site, code="A", name="Main Building")

    Building.objects.create(site=other_site, code="A", name="Branch Building")

    with pytest.raises(IntegrityError), transaction.atomic():
        Building.objects.create(site=site, code="A", name="Duplicate Building")


@pytest.mark.django_db
def test_update_site_records_audit_event() -> None:
    unit = OrganizationUnit.objects.create(code="IT", name="IT Department")
    site = Site.objects.create(code="HQ", name="Headquarters")

    updated_site = update_site(
        actor=None,
        site=site,
        name="Main Headquarters",
        responsible_unit=unit,
        reason="Clarify site ownership",
    )

    assert updated_site.name == "Main Headquarters"

    event = AuditEvent.objects.get()
    assert event.action == "locations.site.updated"
    assert event.previous_values["name"] == "Headquarters"
    assert event.new_values["name"] == "Main Headquarters"
    assert event.new_values["responsible_unit"] == str(unit)


@pytest.mark.django_db
def test_location_tree_selector_returns_nested_active_locations() -> None:
    site = Site.objects.create(code="HQ", name="Headquarters")
    building = Building.objects.create(site=site, code="A", name="Main Building")
    inactive_building = Building.objects.create(
        site=site,
        code="B",
        name="Inactive Building",
        is_active=False,
    )
    floor = Floor.objects.create(
        building=building, code="01", name="First Floor", level=1
    )
    room = Room.objects.create(floor=floor, code="101", name="Helpdesk")
    Rack.objects.create(room=room, code="R1", name="Rack 1")

    tree = get_location_tree()

    assert len(tree) == 1
    assert tree[0].kind == "site"
    assert tree[0].children[0].code == "A"
    assert tree[0].children[0].children[0].children[0].children[0].code == "R1"
    assert inactive_building.code not in {node.code for node in tree[0].children}
