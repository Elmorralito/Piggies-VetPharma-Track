"""ASGI middleware that binds correlation + idempotency into contextvars (NFR-7.1)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from piggies_vetpharma_track.infrastructure.observability.request_context import (
    CORRELATION_HEADER,
    IDEMPOTENCY_HEADER,
    ensure_correlation_id,
    reset_request_context,
    set_request_context,
)


class CorrelationMiddleware(BaseHTTPMiddleware):
    """Propagate X-Correlation-ID / Idempotency-Key across the request lifecycle."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        """function dispatch."""
        correlation_id = ensure_correlation_id(request.headers.get(CORRELATION_HEADER))
        idempotency_key = request.headers.get(IDEMPOTENCY_HEADER)
        if idempotency_key is not None:
            idempotency_key = idempotency_key.strip() or None
        tokens = set_request_context(
            correlation_id=correlation_id,
            idempotency_key=idempotency_key,
        )
        request.state.correlation_id = correlation_id
        request.state.idempotency_key = idempotency_key
        try:
            response = await call_next(request)
        finally:
            reset_request_context(tokens)
        response.headers.setdefault(CORRELATION_HEADER, correlation_id)
        return response
