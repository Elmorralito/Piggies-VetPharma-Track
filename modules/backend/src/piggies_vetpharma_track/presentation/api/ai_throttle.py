"""Shared throttle for user-triggered AI inference endpoints."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, Request

from piggies_vetpharma_track.presentation.api.auth_rate_limit import allow_ai_inference_attempt


def client_key(request: Request) -> str:
    """Best-effort client identity for per-pod sliding windows."""
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",", 1)[0].strip()
    if forwarded:
        return forwarded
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
