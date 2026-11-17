"""Port: dispatch heavy background work to an external orchestrator."""

from __future__ import annotations

from typing import Protocol
from uuid import UUID


class ReceiptExtractionDispatcher(Protocol):
    """Enqueue receipt PDF extraction after the API has persisted a pending run.

    Implementations must be non-blocking for the request path (fire-and-forget).
    Extraction must never write PO, lot, or ledger rows.
    """

    def enqueue_receipt_extraction(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        """Schedule extract for a queued ``receipt_import_id`` (tenant-scoped)."""


class NoOpReceiptExtractionDispatcher:
    """Default when orchestrator offload is disabled (legacy poller owns the queue)."""

    def enqueue_receipt_extraction(self, *, tenant_id: UUID, receipt_import_id: UUID) -> None:
        return None


class InsightsJobDispatcher(Protocol):
    """Enqueue Insights export/import after the API persists ``insights_async_job``."""

    def enqueue_insights_job(self, *, tenant_id: UUID, job_id: UUID) -> None:
        """Schedule processing for a queued job id (tenant-scoped)."""


class NoOpInsightsJobDispatcher:
    """Default when Insights async jobs are disabled."""

    def enqueue_insights_job(self, *, tenant_id: UUID, job_id: UUID) -> None:
        return None
