from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction

from apps.locations.models import Building, Floor, Rack, Room, Site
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
