"""Seed asset inventory reference data."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.assets.models import AssetCategory, AssetModel, Manufacturer

DEFAULT_CATEGORIES = [
    ("LAPTOP", "Ноутбук", True, True),
    ("DESKTOP", "Настільний ПК", True, True),
    ("MONITOR", "Монітор", True, True),
    ("PRINTER", "Принтер", True, True),
    ("NETWORK", "Мережеве обладнання", True, True),
]

DEFAULT_MANUFACTURERS = [
    ("DELL", "Dell"),
    ("HP", "HP"),
    ("LENOVO", "Lenovo"),
    ("CISCO", "Cisco"),
]

DEFAULT_MODELS = [
    ("LAPTOP", "DELL", "Latitude"),
    ("DESKTOP", "HP", "EliteDesk"),
    ("MONITOR", "LENOVO", "ThinkVision"),
    ("NETWORK", "CISCO", "Catalyst"),
]


class Command(BaseCommand):
    help = "Seed idempotent asset categories, manufacturers and starter models."

    @transaction.atomic
    def handle(self, *args: object, **options: object) -> None:
        for code, name, require_inventory, require_serial in DEFAULT_CATEGORIES:
            AssetCategory.objects.update_or_create(
                code=code,
                defaults={
                    "name": name,
                    "require_inventory_number": require_inventory,
                    "require_serial_number": require_serial,
                    "is_active": True,
                },
            )

        for code, name in DEFAULT_MANUFACTURERS:
            Manufacturer.objects.update_or_create(
                code=code,
                defaults={"name": name, "is_active": True},
            )

        for category_code, manufacturer_code, name in DEFAULT_MODELS:
            category = AssetCategory.objects.get(code=category_code)
            manufacturer = Manufacturer.objects.get(code=manufacturer_code)
            AssetModel.objects.update_or_create(
                category=category,
                manufacturer=manufacturer,
                name=name,
                defaults={"is_active": True},
            )

        self.stdout.write(self.style.SUCCESS("Seeded asset reference data."))
