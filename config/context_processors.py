"""Template context shared across the server-rendered UI."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.http import HttpRequest


def public_access(request: HttpRequest) -> dict[str, Any]:
    """Expose public access feature flags to templates."""
    return {
        "service_desk_public_intake_enabled": bool(
            settings.SERVICE_DESK_PUBLIC_INTAKE_ENABLED
        )
    }
