"""Process-local / exportable platform metrics (NFR-2.3 / NFR-3.1 / NFR-6.2).

Shared mutable process state is limited to observability samples. Domain and
session state live in PostgreSQL so API workers remain horizontally scalable.

``InMemoryPlatformMetrics`` satisfies ``PlatformMetrics`` and can also act as a
``QueryLatencyRecorder`` via ``as_query_latency_recorder``.
"""

from __future__ import annotations

import math
import threading
from collections import defaultdict

from piggies_vetpharma_track.application.ports.platform_metrics import PlatformMetrics


class InMemoryPlatformMetrics:
    """Thread-safe counters, gauges, and duration samples for SLI export."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counters: dict[str, float] = defaultdict(float)
        self._gauges: dict[str, float] = {}
        self._durations: dict[str, list[float]] = defaultdict(list)

    @staticmethod
    def _key(name: str, labels: dict[str, str] | None) -> str:
        if not labels:
            return name
        suffix = ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
        return f"{name}|{suffix}"

    def observe_duration(
        self,
        *,
        name: str,
        seconds: float,
        labels: dict[str, str] | None = None,
    ) -> None:
        """function observe_duration."""
        key = self._key(name, labels)
        with self._lock:
            samples = self._durations[key]
            samples.append(max(0.0, seconds))
            if len(samples) > 2000:
                del samples[:1000]

    def increment(
        self,
        *,
        name: str,
        amount: float = 1.0,
        labels: dict[str, str] | None = None,
    ) -> None:
        """function increment."""
        key = self._key(name, labels)
        with self._lock:
            self._counters[key] += amount

    def set_gauge(
        self,
        *,
        name: str,
        value: float,
        labels: dict[str, str] | None = None,
    ) -> None:
        """function set_gauge."""
        key = self._key(name, labels)
        with self._lock:
            self._gauges[key] = value

    def p95_seconds(self, *, name: str, labels: dict[str, str] | None = None) -> float | None:
        """function p95_seconds."""
        key = self._key(name, labels)
        with self._lock:
            values = list(self._durations.get(key, ()))
        if not values:
            return None
        ordered = sorted(values)
        index = max(0, math.ceil(0.95 * len(ordered)) - 1)
        return ordered[index]

    def snapshot(self) -> dict[str, object]:
        """function snapshot."""
        with self._lock:
            durations = {
                key: {
                    "count": len(samples),
                    "p95_seconds": (sorted(samples)[max(0, math.ceil(0.95 * len(samples)) - 1)] if samples else None),
                }
                for key, samples in self._durations.items()
            }
            return {
                "counters": dict(self._counters),
                "gauges": dict(self._gauges),
                "durations": durations,
            }

    def as_query_latency_recorder(self) -> QueryLatencyMetricsAdapter:
        """Adapt this registry to the stock-query ``QueryLatencyRecorder`` port."""
        return QueryLatencyMetricsAdapter(self)


class QueryLatencyMetricsAdapter:
    """Bridge ``PlatformMetrics`` duration samples to ``QueryLatencyRecorder``."""

    def __init__(self, metrics: PlatformMetrics) -> None:
        self._metrics = metrics

    def record(self, *, query_name: str, duration_ms: float) -> None:
        """function record."""
        self._metrics.observe_duration(
            name="query_duration_seconds",
            seconds=duration_ms / 1000.0,
            labels={"query": query_name},
        )

    def p95_ms(self, *, query_name: str | None = None) -> float | None:
        """function p95_ms."""
        if query_name is None:
            return None
        if not isinstance(self._metrics, InMemoryPlatformMetrics):
            return None
        seconds = self._metrics.p95_seconds(
            name="query_duration_seconds",
            labels={"query": query_name},
        )
        return None if seconds is None else seconds * 1000.0


_default_metrics = InMemoryPlatformMetrics()


def get_platform_metrics() -> InMemoryPlatformMetrics:
    """Return the process-wide metrics singleton."""
    return _default_metrics
