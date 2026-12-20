"""Hatchet realtime worker entrypoint (#173 / #174 / PVT-004)."""

from __future__ import annotations

from piggies_vetpharma_track.infrastructure.config.settings import get_settings
from piggies_vetpharma_track.infrastructure.orchestrator.adapter import build_hatchet_adapter
from piggies_vetpharma_track.infrastructure.orchestrator.outbox_projector import (
    build_outbox_projector_tasks,
)
from piggies_vetpharma_track.infrastructure.orchestrator.scans import build_scan_tasks


def run_orchestrator_realtime_worker(*, slots: int = 2) -> int:
    """Block as a Hatchet worker for cron scans + outbox/projector."""
    hatchet = build_hatchet_adapter(worker_slots=slots)
    settings = get_settings()
    workflows = [
        *build_scan_tasks(hatchet, settings=settings),
        *build_outbox_projector_tasks(hatchet, settings=settings),
    ]
    worker = hatchet.worker(
        "piggies-worker-realtime",
        workflows,
        slots=slots,
        labels={"workload": "realtime", "app": "piggies-vetpharma-track"},
    )
    worker.start()
    return 0
