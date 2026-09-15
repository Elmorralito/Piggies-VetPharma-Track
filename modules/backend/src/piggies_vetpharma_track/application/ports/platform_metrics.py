"""Process-local / exportable platform metrics (NFR-2.3 / NFR-3.1 / NFR-6.2)."""

from __future__ import annotations

from typing import Protocol


class PlatformMetrics(Protocol):
    """Record operational counters and timings without coupling to a vendor SDK."""

    def observe_duration(self, *, name: str, seconds: float, labels: dict[str, str] | None = None) -> None:
        """Record one duration sample (seconds)."""

    def increment(self, *, name: str, amount: float = 1.0, labels: dict[str, str] | None = None) -> None:
        """Increment a counter."""

    def set_gauge(self, *, name: str, value: float, labels: dict[str, str] | None = None) -> None:
        """Set a gauge to an absolute value."""

    def snapshot(self) -> dict[str, object]:
        """Return a JSON-serializable metrics snapshot for health/debug endpoints."""
