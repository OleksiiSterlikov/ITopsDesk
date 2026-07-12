"""Organization read selectors."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from apps.organizations.models import OrganizationUnit


@dataclass(frozen=True)
class OrganizationUnitNode:
    """Tree node for an organization unit."""

    id: uuid.UUID
    code: str
    name: str
    is_active: bool
    children: tuple[OrganizationUnitNode, ...]


def get_organization_unit_tree(
    *, include_inactive: bool = False
) -> tuple[
    OrganizationUnitNode,
    ...,
]:
    """Return the organization unit hierarchy as immutable tree nodes."""
    queryset = OrganizationUnit.objects.select_related("parent").order_by("code")
    if not include_inactive:
        queryset = queryset.filter(is_active=True)

    units = list(queryset)
    units_by_parent: dict[uuid.UUID | None, list[OrganizationUnit]] = {}
    for unit in units:
        units_by_parent.setdefault(unit.parent_id, []).append(unit)

    def build_node(unit: OrganizationUnit) -> OrganizationUnitNode:
        return OrganizationUnitNode(
            id=unit.pk,
            code=unit.code,
            name=unit.name,
            is_active=unit.is_active,
            children=tuple(
                build_node(child) for child in units_by_parent.get(unit.pk, [])
            ),
        )

    return tuple(build_node(unit) for unit in units_by_parent.get(None, []))
