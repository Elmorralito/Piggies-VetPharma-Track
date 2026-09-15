"""Shared scheduled-scan metric recording (NFR-2.3)."""

from __future__ import annotations

from piggies_vetpharma_track.application.ports.platform_metrics import PlatformMetrics
from piggies_vetpharma_track.domain.platform.scan_headroom import evaluate_scan_headroom
from piggies_vetpharma_track.infrastructure.observability.metrics import get_platform_metrics


def record_scheduled_scan_metrics(
    *,
    job_name: str,
    duration_seconds: float,
    interval_seconds: int,
    failure_count: int,
    metrics: PlatformMetrics | None = None,
) -> None:
    """Emit duration, failure, and ≥50% headroom gauges for one full-tenant pass."""
    recorder = metrics or get_platform_metrics()
    recorder.observe_duration(
        name="scheduled_scan_duration_seconds",
        seconds=duration_seconds,
        labels={"job": job_name},
    )
    if failure_count:
        recorder.increment(
            name="scheduled_scan_failures",
            amount=float(failure_count),
            labels={"job": job_name},
        )
    headroom = evaluate_scan_headroom(
        duration_seconds=duration_seconds,
        interval_seconds=interval_seconds,
    )
    recorder.set_gauge(
        name="scheduled_scan_headroom_ratio",
        value=headroom.headroom_ratio,
        labels={"job": job_name},
    )
    if not headroom.meets_target:
        recorder.increment(
            name="scheduled_scan_headroom_misses",
            labels={"job": job_name},
        )
    recorder.increment(
        name="scheduled_scan_runs",
        labels={
            "job": job_name,
            "status": "failed" if failure_count else "succeeded",
        },
    )
