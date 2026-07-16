"""Work management app configuration."""

from __future__ import annotations

from django.apps import AppConfig


class WorkManagementConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.work_management"
