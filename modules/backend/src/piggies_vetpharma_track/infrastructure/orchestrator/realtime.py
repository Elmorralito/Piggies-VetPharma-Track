"""Hatchet realtime worker entrypoint (#173 / #174)."""

from __future__ import annotations

from hatchet_sdk import Hatchet

from piggies_vetpharma_track.infrastructure.config.settings import get_settings
from piggies_vetpharma_track.infrastructure.orchestrator.outbox_projector import (
    build_outbox_projector_tasks,
)
from piggies_vetpharma_track.infrastructure.orchestrator.scans import build_scan_tasks


def run_orchestrator_realtime_worker(*, slots: int = 2) -> int:
    """Block as a Hatchet worker for cron scans + outbox/projector."""
    hatchet = Hatchet()
    settings = get_settings()
    workflows = [
        *build_scan_tasks(hatchet, settings=settings),
        *build_outbox_projector_tasks(hatchet, settings=settings),
    ]
    worker = hatchet.worker(
        name="piggies-worker-realtime",
        slots=slots,
        labels={"workload": "realtime", "app": "piggies-vetpharma-track"},
        workflows=workflows,
    )
    worker.start()
    return 0
