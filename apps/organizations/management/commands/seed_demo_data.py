"""Seed local demo data for early development."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.locations.models import Building, Floor, Rack, Room, Site
from apps.organizations.models import (
    OrganizationUnit,
    Position,
    RoleAssignment,
    Team,
    UserProfile,
)
from apps.organizations.services import assign_role


class Command(BaseCommand):
    help = "Seed idempotent local demo data for Phase 1 foundations."

    @transaction.atomic
    def handle(self, *args: object, **options: object) -> None:
        it_unit = _organization_unit("IT", "IT-відділ")
        service_desk_unit = _organization_unit(
            "IT-SD", "Служба підтримки", parent=it_unit
        )
        infrastructure_unit = _organization_unit(
            "IT-INF",
            "Інфраструктура",
            parent=it_unit,
        )

        technician_position = _position("TECH", "Технік")
        manager_position = _position("MGR", "Менеджер")

        service_desk_team = _team("SD", "Служба підтримки", service_desk_unit)
        _team("INF", "Інфраструктура", infrastructure_unit)

        requester = _user("demo.requester", "requester@example.local")
        technician = _user("demo.technician", "technician@example.local")
        manager = _user("demo.manager", "manager@example.local")

        requester_profile = _profile(requester)
        requester_profile.organization_unit = service_desk_unit
        requester_profile.position = technician_position
        requester_profile.save(
            update_fields=["organization_unit", "position", "updated_at"]
        )

        technician_profile = _profile(technician)
        technician_profile.organization_unit = service_desk_unit
        technician_profile.position = technician_position
        technician_profile.save(
            update_fields=["organization_unit", "position", "updated_at"]
        )

        manager_profile = _profile(manager)
        manager_profile.organization_unit = it_unit
        manager_profile.position = manager_position
        manager_profile.save(
            update_fields=["organization_unit", "position", "updated_at"]
        )

        _assign_role_once(
            user=requester,
            role=RoleAssignment.BusinessRole.REQUESTER,
            reason="Demo requester access.",
        )
        _assign_role_once(
            user=technician,
            role=RoleAssignment.BusinessRole.TECHNICIAN,
            scope_type=RoleAssignment.ScopeType.TEAM,
            team=service_desk_team,
            reason="Demo technician team access.",
        )
        _assign_role_once(
            user=manager,
            role=RoleAssignment.BusinessRole.TEAM_LEAD,
            scope_type=RoleAssignment.ScopeType.ORGANIZATION_UNIT,
            organization_unit=it_unit,
            reason="Demo team lead scope.",
        )

        site = _site("HQ", "Головний офіс", it_unit)
        building = _building(site, "A", "Головний корпус", it_unit)
        floor = _floor(building, "02", "Другий поверх", 2)
        room = _room(floor, "201", "Сервісна кімната", service_desk_unit)
        _rack(room, "R1", "Стійка 1", infrastructure_unit)
        _team("OPS", "Операції", infrastructure_unit)

        self.stdout.write(
            self.style.SUCCESS(
                "Seeded demo organizations, roles, locations and users with "
                "unusable passwords.",
            )
        )
        self.stdout.write(
            "Create a real admin with `python manage.py createsuperuser` when needed."
        )


def _organization_unit(
    code: str,
    name: str,
    parent: OrganizationUnit | None = None,
) -> OrganizationUnit:
    unit, _ = OrganizationUnit.objects.update_or_create(
        code=code,
        defaults={"name": name, "parent": parent, "is_active": True},
    )
    return unit


def _position(code: str, name: str) -> Position:
    position, _ = Position.objects.update_or_create(
        code=code,
        defaults={"name": name, "is_active": True},
    )
    return position


def _team(code: str, name: str, organization_unit: OrganizationUnit) -> Team:
    team, _ = Team.objects.update_or_create(
        code=code,
        defaults={
            "name": name,
            "organization_unit": organization_unit,
            "is_active": True,
        },
    )
    return team


def _user(username: str, email: str) -> User:
    user, created = User.objects.get_or_create(
        username=username,
        defaults={"email": email, "is_active": True},
    )
    if created:
        user.set_unusable_password()
        user.save(update_fields=["password"])
    _profile(user)
    return user


def _profile(user: User) -> UserProfile:
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return profile


def _assign_role_once(
    *,
    user: User,
    role: str,
    reason: str,
    scope_type: str = RoleAssignment.ScopeType.GLOBAL,
    organization_unit: OrganizationUnit | None = None,
    team: Team | None = None,
) -> None:
    exists = RoleAssignment.objects.filter(
        user=user,
        role=role,
        scope_type=scope_type,
        organization_unit=organization_unit,
        team=team,
        is_active=True,
    ).exists()
    if exists:
        return
    assign_role(
        actor=None,
        user=user,
        role=role,
        scope_type=scope_type,
        organization_unit=organization_unit,
        team=team,
        reason=reason,
    )


def _site(code: str, name: str, responsible_unit: OrganizationUnit) -> Site:
    site, _ = Site.objects.update_or_create(
        code=code,
        defaults={
            "name": name,
            "responsible_unit": responsible_unit,
            "is_active": True,
        },
    )
    return site


def _building(
    site: Site,
    code: str,
    name: str,
    responsible_unit: OrganizationUnit,
) -> Building:
    building, _ = Building.objects.update_or_create(
        site=site,
        code=code,
        defaults={
            "name": name,
            "responsible_unit": responsible_unit,
            "is_active": True,
        },
    )
    return building


def _floor(building: Building, code: str, name: str, level: int) -> Floor:
    floor, _ = Floor.objects.update_or_create(
        building=building,
        code=code,
        defaults={"name": name, "level": level, "is_active": True},
    )
    return floor


def _room(
    floor: Floor,
    code: str,
    name: str,
    responsible_unit: OrganizationUnit,
) -> Room:
    room, _ = Room.objects.update_or_create(
        floor=floor,
        code=code,
        defaults={
            "name": name,
            "responsible_unit": responsible_unit,
            "is_active": True,
        },
    )
    return room


def _rack(
    room: Room,
    code: str,
    name: str,
    responsible_unit: OrganizationUnit,
) -> Rack:
    rack, _ = Rack.objects.update_or_create(
        room=room,
        code=code,
        defaults={
            "name": name,
            "responsible_unit": responsible_unit,
            "is_active": True,
        },
    )
    return rack
