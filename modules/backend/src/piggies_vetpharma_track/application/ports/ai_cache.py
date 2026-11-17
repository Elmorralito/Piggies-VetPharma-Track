"""Port: TTL cache and single-flight deduplication for on-demand AI responses."""

from __future__ import annotations

from typing import Protocol


class AiAnalysisCachePort(Protocol):
    """Cache only full (non-degraded) AI payloads; never persist degraded fallbacks."""

    def get_json(self, key: str) -> str | None:
        """Return cached JSON string when present and unexpired, else ``None``."""

    def set_json(self, key: str, payload: str, *, ttl_seconds: int) -> None:
        """Store JSON payload for ``ttl_seconds``."""

    def acquire_flight(self, key: str, *, ttl_seconds: int) -> bool:
        """Acquire a short single-flight lock for ``key``."""

    def release_flight(self, key: str) -> None:
        """Release the single-flight lock for ``key``."""
