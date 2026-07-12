"""Audit-related request middleware."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import cast

from django.http import HttpRequest, HttpResponse

from apps.audit.context import reset_correlation_id, set_correlation_id

REQUEST_ID_HEADER = "HTTP_X_REQUEST_ID"
RESPONSE_ID_HEADER = "X-Request-ID"


class CorrelatedHttpRequest(HttpRequest):
    correlation_id: uuid.UUID


class CorrelationIdMiddleware:
    """Attach a stable correlation identifier to each request."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        correlation_id = self._resolve_correlation_id(request)
        correlated_request = cast(CorrelatedHttpRequest, request)
        correlated_request.correlation_id = correlation_id
        token = set_correlation_id(correlation_id)
        try:
            response = self.get_response(request)
        finally:
            reset_correlation_id(token)
        response[RESPONSE_ID_HEADER] = str(correlation_id)
        return response

    def _resolve_correlation_id(self, request: HttpRequest) -> uuid.UUID:
        raw_value = request.META.get(REQUEST_ID_HEADER, "")
        try:
            return uuid.UUID(raw_value)
        except (TypeError, ValueError):
            return uuid.uuid4()
