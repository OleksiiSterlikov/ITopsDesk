"""Application configuration for Service Desk."""

from __future__ import annotations

from django.apps import AppConfig


class ServiceDeskConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.service_desk"
    label = "service_desk"
