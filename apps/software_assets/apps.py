"""Software asset management app configuration."""

from __future__ import annotations

from django.apps import AppConfig


class SoftwareAssetsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.software_assets"
    verbose_name = "Software assets"
