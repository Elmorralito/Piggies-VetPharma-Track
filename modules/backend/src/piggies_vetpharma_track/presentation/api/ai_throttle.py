"""Shared throttle for user-triggered AI inference endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, Request

from piggies_vetpharma_track.presentation.api.auth_rate_limit import allow_ai_inference_attempt


def client_key(request: Request, *, trusted_proxy_hops: int = 1) -> str:
    """Best-effort client identity for per-pod sliding windows.

    Reads the rightmost untrusted hop from ``X-Forwarded-For`` (appended by the
    trusted edge proxy) rather than the client-spoofable leftmost entry.
    """
    raw = request.headers.get("x-forwarded-for") or ""
    parts = [part.strip() for part in raw.split(",") if part.strip()]
    if parts:
        idx = max(0, len(parts) - max(1, trusted_proxy_hops))
        return parts[idx]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def require_ai_inference_budget(
    *,
    request: Request,
    tenant_id: UUID,
    user_id: UUID,
    route: str,
) -> None:
    """Raise HTTP 429 when the caller exceeds the AI inference budget."""
    key = f"ai:{route}:{tenant_id}:{user_id}:{client_key(request)}"
    if not allow_ai_inference_attempt(key):
        raise HTTPException(status_code=429, detail="Too many AI requests; try again shortly")
