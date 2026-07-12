"""Project-level lightweight views."""

from __future__ import annotations

from django.http import HttpRequest, JsonResponse


def health(request: HttpRequest) -> JsonResponse:
    """Return a minimal liveness response without environment details."""
    return JsonResponse({"status": "ok"})
