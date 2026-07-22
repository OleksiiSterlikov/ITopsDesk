"""Seed work management reference data."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.work_management.models import WorkType

DEFAULT_WORK_TYPES = [
    ("INCIDENT", "Робота за інцидентом", "Робота під час вирішення інциденту."),
    ("INSTALLATION", "Встановлення", "Встановлення або введення в експлуатацію."),
    (
        "MAINTENANCE",
        "Обслуговування",
        "Планове або коригувальне обслуговування.",
    ),
    ("INSPECTION", "Огляд", "Огляд, перевірка або аудит."),
]


class Command(BaseCommand):
    help = "Seed idempotent work management reference data."

    @transaction.atomic
    def handle(self, *args: object, **options: object) -> None:
        for code, name, description in DEFAULT_WORK_TYPES:
            WorkType.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "description": description,
                    "is_active": True,
                },
            )

        self.stdout.write(self.style.SUCCESS("Seeded work management reference data."))
