"""Shared HTTP header helpers for API tests."""

from __future__ import annotations

import uuid


def bearer_headers(token: str, *, idempotency_key: str | None = None) -> dict[str, str]:
    """Authorization + a fresh (or explicit) Idempotency-Key for one mutating call."""
    return {
        "Authorization": f"Bearer {token}",
        "Idempotency-Key": idempotency_key or str(uuid.uuid4()),
    }


def with_fresh_idempotency(
    headers: dict[str, str],
    *,
    idempotency_key: str | None = None,
) -> dict[str, str]:
    """Copy auth headers and attach a new Idempotency-Key (required per distinct payload)."""
    return {**headers, "Idempotency-Key": idempotency_key or str(uuid.uuid4())}
