"""Seed Service Desk reference data."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.service_desk.models import (
    TicketCategory,
    TicketPriority,
    TicketStatus,
    TicketStatusCode,
)

DEFAULT_STATUSES = [
    (TicketStatusCode.NEW, "New", False, 10),
    (TicketStatusCode.TRIAGED, "Triaged", False, 20),
    (TicketStatusCode.ASSIGNED, "Assigned", False, 30),
    (TicketStatusCode.IN_PROGRESS, "In progress", False, 40),
    (TicketStatusCode.WAITING_FOR_USER, "Waiting for user", False, 50),
    (TicketStatusCode.WAITING_FOR_VENDOR, "Waiting for vendor", False, 60),
    (TicketStatusCode.RESOLVED, "Resolved", False, 70),
    (TicketStatusCode.CLOSED, "Closed", True, 80),
    (TicketStatusCode.CANCELLED, "Cancelled", True, 90),
    (TicketStatusCode.REOPENED, "Reopened", False, 100),
]

DEFAULT_PRIORITIES = [
    ("LOW", "Low", 1, 480, 4320),
    ("NORMAL", "Normal", 2, 240, 2880),
    ("HIGH", "High", 3, 60, 480),
    ("CRITICAL", "Critical", 4, 15, 240),
]

DEFAULT_CATEGORIES = [
    ("GENERAL", "General request"),
    ("INCIDENT", "Incident"),
    ("ACCESS", "Access request"),
]


class Command(BaseCommand):
    help = "Seed idempotent Service Desk reference statuses, priorities and categories."

    @transaction.atomic
    def handle(self, *args: object, **options: object) -> None:
        for status_code, name, is_terminal, sort_order in DEFAULT_STATUSES:
            TicketStatus.objects.update_or_create(
                code=status_code,
                defaults={
                    "name": name,
                    "is_terminal": is_terminal,
                    "is_active": True,
                    "sort_order": sort_order,
                },
            )

        for (
            priority_code,
            name,
            level,
            response_minutes,
            resolution_minutes,
        ) in DEFAULT_PRIORITIES:
            TicketPriority.objects.update_or_create(
                code=priority_code,
                defaults={
                    "name": name,
                    "level": level,
                    "response_target_minutes": response_minutes,
                    "resolution_target_minutes": resolution_minutes,
                    "is_active": True,
                },
            )

        for category_code, name in DEFAULT_CATEGORIES:
            TicketCategory.objects.update_or_create(
                code=category_code,
                defaults={"name": name, "is_active": True},
            )

        self.stdout.write(self.style.SUCCESS("Seeded Service Desk reference data."))
