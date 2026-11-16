"""Hatchet (or fallback) adapters for offloaded background workloads."""

from piggies_vetpharma_track.infrastructure.orchestrator.receipt_extract import (
    HatchetReceiptExtractionDispatcher,
    build_receipt_extract_task,
    run_orchestrator_heavy_worker,
)

__all__ = [
    "HatchetReceiptExtractionDispatcher",
    "build_receipt_extract_task",
    "run_orchestrator_heavy_worker",
]
