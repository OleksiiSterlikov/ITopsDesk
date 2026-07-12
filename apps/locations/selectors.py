"""Location read selectors."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db.models import QuerySet

from apps.locations.models import Building, Floor, Rack, Room, Site


@dataclass(frozen=True)
class LocationTreeNode:
    """Tree node for a structured location."""

    id: uuid.UUID
    kind: str
    code: str
    name: str
    path_label: str
    is_active: bool
    children: tuple[LocationTreeNode, ...]


def get_location_tree(
    *, include_inactive: bool = False
) -> tuple[LocationTreeNode, ...]:
    """Return the full site/building/floor/room/rack hierarchy."""
    sites = list(_active_filter(Site.objects.order_by("code"), include_inactive))
    buildings = list(
        _active_filter(
            Building.objects.select_related("site").order_by("site__code", "code"),
            include_inactive,
        )
    )
    floors = list(
        _active_filter(
            Floor.objects.select_related("building", "building__site").order_by(
                "building__site__code",
                "building__code",
                "level",
                "code",
            ),
            include_inactive,
        )
    )
    rooms = list(
        _active_filter(
            Room.objects.select_related(
                "floor",
                "floor__building",
                "floor__building__site",
            ).order_by(
                "floor__building__site__code",
                "floor__building__code",
                "floor__level",
                "code",
            ),
            include_inactive,
        )
    )
    racks = list(
        _active_filter(
            Rack.objects.select_related(
                "room",
                "room__floor",
                "room__floor__building",
                "room__floor__building__site",
            ).order_by(
                "room__floor__building__site__code",
                "room__floor__building__code",
                "room__floor__level",
                "room__code",
                "code",
            ),
            include_inactive,
        )
    )

    buildings_by_site = _group_by_parent(buildings, "site_id")
    floors_by_building = _group_by_parent(floors, "building_id")
    rooms_by_floor = _group_by_parent(rooms, "floor_id")
    racks_by_room = _group_by_parent(racks, "room_id")

    def build_rack_node(rack: Rack) -> LocationTreeNode:
        return _node(rack, kind="rack", children=())

    def build_room_node(room: Room) -> LocationTreeNode:
        return _node(
            room,
            kind="room",
            children=tuple(
                build_rack_node(rack) for rack in racks_by_room.get(room.pk, [])
            ),
        )

    def build_floor_node(floor: Floor) -> LocationTreeNode:
        return _node(
            floor,
            kind="floor",
            children=tuple(
                build_room_node(room) for room in rooms_by_floor.get(floor.pk, [])
            ),
        )

    def build_building_node(building: Building) -> LocationTreeNode:
        return _node(
            building,
            kind="building",
            children=tuple(
                build_floor_node(floor)
                for floor in floors_by_building.get(building.pk, [])
            ),
        )

    return tuple(
        _node(
            site,
            kind="site",
            children=tuple(
                build_building_node(building)
                for building in buildings_by_site.get(site.pk, [])
            ),
        )
        for site in sites
    )


def _active_filter[LocationModel: Site | Building | Floor | Room | Rack](
    queryset: QuerySet[LocationModel],
    include_inactive: bool,
) -> QuerySet[LocationModel]:
    if include_inactive:
        return queryset
    return queryset.filter(is_active=True)


def _group_by_parent[LocationModel: Site | Building | Floor | Room | Rack](
    items: list[LocationModel],
    field_name: str,
) -> dict[uuid.UUID, list[LocationModel]]:
    grouped: dict[uuid.UUID, list[LocationModel]] = {}
    for item in items:
        grouped.setdefault(getattr(item, field_name), []).append(item)
    return grouped


def _node(
    instance: Site | Building | Floor | Room | Rack,
    *,
    kind: str,
    children: tuple[LocationTreeNode, ...],
) -> LocationTreeNode:
    return LocationTreeNode(
        id=instance.pk,
        kind=kind,
        code=instance.code,
        name=instance.name,
        path_label=instance.path_label,
        is_active=instance.is_active,
        children=children,
    )
