"""Request-scoped audit context."""

from __future__ import annotations

import uuid
from contextvars import ContextVar, Token

_correlation_id: ContextVar[uuid.UUID | None] = ContextVar(
    "correlation_id",
    default=None,
)


def get_correlation_id() -> uuid.UUID | None:
    """Return the current request correlation identifier, if any."""
    return _correlation_id.get()


def set_correlation_id(correlation_id: uuid.UUID) -> Token[uuid.UUID | None]:
    """Set the current request correlation identifier."""
    return _correlation_id.set(correlation_id)


def reset_correlation_id(token: Token[uuid.UUID | None]) -> None:
    """Reset the request correlation identifier after a request finishes."""
    _correlation_id.reset(token)
