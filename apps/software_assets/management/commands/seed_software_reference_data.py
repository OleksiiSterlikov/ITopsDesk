"""Seed software asset reference data."""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.software_assets.models import (
    SoftwareApprovalState,
    SoftwareLicensingModel,
    SoftwareProduct,
    SoftwareSupportStatus,
    SoftwareVendor,
    normalize_software_label,
)

DEFAULT_VENDORS = [
    ("MICROSOFT", "Microsoft"),
    ("ADOBE", "Adobe"),
    ("JETBRAINS", "JetBrains"),
    ("ESET", "ESET"),
]

DEFAULT_PRODUCTS = [
    ("MICROSOFT", "Windows Server", "Операційна система"),
    ("MICROSOFT", "Microsoft 365 Apps", "Офісна продуктивність"),
    ("ADOBE", "Acrobat", "Документообіг"),
    ("JETBRAINS", "PyCharm", "Інструменти розробки"),
    ("ESET", "Endpoint Security", "Безпека"),
]


class Command(BaseCommand):
    help = "Seed idempotent software vendors and starter products."

    @transaction.atomic
    def handle(self, *args: object, **options: object) -> None:
        for code, name in DEFAULT_VENDORS:
            SoftwareVendor.objects.update_or_create(
                code=code,
                defaults={"name": name, "is_active": True},
            )

        for vendor_code, name, category in DEFAULT_PRODUCTS:
            vendor = SoftwareVendor.objects.get(code=vendor_code)
            product, _ = SoftwareProduct.objects.update_or_create(
                vendor=vendor,
                normalized_name=normalize_software_label(name),
                defaults={
                    "name": name,
                    "category": category,
                    "licensing_model": SoftwareLicensingModel.COMMERCIAL,
                    "support_status": SoftwareSupportStatus.UNKNOWN,
                    "approval_state": SoftwareApprovalState.UNKNOWN,
                    "is_active": True,
                },
            )
            product.full_clean()

        self.stdout.write(self.style.SUCCESS("Seeded software reference data."))
