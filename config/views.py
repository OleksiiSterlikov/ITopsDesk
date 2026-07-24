"""Project-level lightweight views."""

from __future__ import annotations

import tempfile
from pathlib import Path

from django.conf import settings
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
        "media": _media_storage_status(),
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


def _media_storage_status() -> str:
    temporary_path: Path | None = None
    try:
        media_root = Path(settings.MEDIA_ROOT)
        media_root.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            prefix=".itopsdesk-readiness-",
            dir=media_root,
            delete=False,
        ) as temporary_file:
            temporary_file.write(b"ok")
            temporary_path = Path(temporary_file.name)
        if temporary_path.read_bytes() != b"ok":
            return "unavailable"
    except Exception:
        return "unavailable"
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError:
                pass
    return "ok"
