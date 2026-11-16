"""Unit tests for orchestrator handoff after queue_extraction commits."""

from __future__ import annotations

from uuid import uuid4

from piggies_vetpharma_track.application.ports.orchestrator import NoOpReceiptExtractionDispatcher
from piggies_vetpharma_track.infrastructure.orchestrator.receipt_extract import (
    HatchetReceiptExtractionDispatcher,
)


def test_noop_dispatcher_is_silent() -> None:
    NoOpReceiptExtractionDispatcher().enqueue_receipt_extraction(
        tenant_id=uuid4(),
        receipt_import_id=uuid4(),
    )


def test_hatchet_dispatcher_swallows_trigger_errors() -> None:
    class _Boom:
        def run(self, *_args, **_kwargs):  # noqa: ANN001
            raise RuntimeError("hatchet down")

    HatchetReceiptExtractionDispatcher(task=_Boom()).enqueue_receipt_extraction(
        tenant_id=uuid4(),
        receipt_import_id=uuid4(),
    )
