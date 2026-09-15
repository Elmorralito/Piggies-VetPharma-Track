"""Scheduled-scan metric recording covers all full-tenant workers (NFR-2.3)."""

from __future__ import annotations

import uuid

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.infrastructure.observability.metrics import InMemoryPlatformMetrics
from piggies_vetpharma_track.infrastructure.workers.lot_expiry_scan import (
    run_lot_expiry_scan_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.reorder_policy_eval import (
    run_reorder_policy_eval_all_tenants,
)
from piggies_vetpharma_track.infrastructure.workers.scan_metrics import record_scheduled_scan_metrics
from piggies_vetpharma_track.infrastructure.workers.vfd_expiry_scan import (
    run_vfd_expiry_scan_all_tenants,
)


def _seed_tenant(engine: Engine) -> None:
    tenant_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": "scan", "slug": f"scan-{tenant_id.hex[:8]}"},
        )


def test_record_scheduled_scan_metrics_headroom() -> None:
    metrics = InMemoryPlatformMetrics()
    record_scheduled_scan_metrics(
        job_name="unit_job",
        duration_seconds=100.0,
        interval_seconds=3600,
        failure_count=0,
        metrics=metrics,
    )
    snap = metrics.snapshot()
    assert "scheduled_scan_duration_seconds|job=unit_job" in snap["durations"]
    assert snap["gauges"]["scheduled_scan_headroom_ratio|job=unit_job"] > 0.5


def test_all_tenant_scanners_emit_metrics(db_engine: Engine) -> None:
    _seed_tenant(db_engine)
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False)
    metrics = InMemoryPlatformMetrics()

    # Patch process metrics by passing through record helper via monkeypatch of get_platform_metrics.
    from piggies_vetpharma_track.infrastructure.workers import scan_metrics as scan_metrics_mod

    original = scan_metrics_mod.get_platform_metrics
    scan_metrics_mod.get_platform_metrics = lambda: metrics  # type: ignore[assignment]
    try:
        run_lot_expiry_scan_all_tenants(session_factory=factory, interval_seconds=3600)
        run_vfd_expiry_scan_all_tenants(session_factory=factory, interval_seconds=3600)
        run_reorder_policy_eval_all_tenants(session_factory=factory, interval_seconds=86400)
    finally:
        scan_metrics_mod.get_platform_metrics = original  # type: ignore[assignment]

    snap = metrics.snapshot()
    for job in ("lot_expiry_scan", "vfd_expiry_scan", "reorder_policy_eval"):
        assert f"scheduled_scan_duration_seconds|job={job}" in snap["durations"]
        assert f"scheduled_scan_headroom_ratio|job={job}" in snap["gauges"]
