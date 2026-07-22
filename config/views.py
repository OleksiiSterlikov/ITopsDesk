"""Project-level lightweight views."""

from __future__ import annotations

from django.core.cache import cache
from django.db import DEFAULT_DB_ALIAS, connections
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET


@require_GET
def home(request: HttpRequest) -> HttpResponse:
    """Render the public entry point for requesters and staff."""
    return render(request, "home.html")


@require_GET
def health(request: HttpRequest) -> JsonResponse:
    """Return a minimal liveness response without environment details."""
    return JsonResponse({"status": "ok"})


@require_GET
def readiness(request: HttpRequest) -> JsonResponse:
    """Return dependency readiness without exposing configuration details."""
    checks = {
        "database": _database_status(),
        "cache": _cache_status(),
    }
    is_ready = all(status == "ok" for status in checks.values())
    return JsonResponse(
        {
            "status": "ok" if is_ready else "unavailable",
            "checks": checks,
        },
        status=200 if is_ready else 503,
    )


def _database_status() -> str:
    try:
        connection = connections[DEFAULT_DB_ALIAS]
        connection.ensure_connection()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return "unavailable"
    return "ok"


def _cache_status() -> str:
    key = "itopsdesk:readiness"
    try:
        cache.set(key, "ok", timeout=5)
        if cache.get(key) != "ok":
            return "unavailable"
    except Exception:
        return "unavailable"
    return "ok"
