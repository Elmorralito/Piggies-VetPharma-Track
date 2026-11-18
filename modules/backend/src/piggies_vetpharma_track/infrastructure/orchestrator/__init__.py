"""Hatchet (or fallback) adapters for offloaded background workloads."""

from piggies_vetpharma_track.infrastructure.orchestrator.insights_jobs import (
    HatchetInsightsJobDispatcher,
    build_insights_job_task,
)
from piggies_vetpharma_track.infrastructure.orchestrator.outbox_projector import (
    build_outbox_projector_tasks,
)
from piggies_vetpharma_track.infrastructure.orchestrator.realtime import (
    run_orchestrator_realtime_worker,
)
from piggies_vetpharma_track.infrastructure.orchestrator.receipt_extract import (
    HatchetReceiptExtractionDispatcher,
    build_receipt_extract_reconcile_task,
    build_receipt_extract_task,
    run_orchestrator_heavy_worker,
)
from piggies_vetpharma_track.infrastructure.orchestrator.scans import build_scan_tasks

__all__ = [
    "HatchetInsightsJobDispatcher",
    "HatchetReceiptExtractionDispatcher",
    "build_insights_job_task",
    "build_outbox_projector_tasks",
    "build_receipt_extract_reconcile_task",
    "build_receipt_extract_task",
    "build_scan_tasks",
    "run_orchestrator_heavy_worker",
    "run_orchestrator_realtime_worker",
]
