"""Unit tests for orchestrator handoff after queue_extraction commits."""

from __future__ import annotations

from uuid import uuid4

import pytest
from papita.jobs import InvalidJobInputError

from piggies_vetpharma_track.application.ports.orchestrator import NoOpReceiptExtractionDispatcher
from piggies_vetpharma_track.infrastructure.orchestrator.receipt_extract import (
    HatchetReceiptExtractionDispatcher,
    ReceiptExtractInput,
    parse_receipt_extract_input,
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


def test_hatchet_dispatcher_passes_json_dict_payload() -> None:
    seen: dict[str, object] = {}

    class _Ref:
        workflow_run_id = "run-123"

    class _Capture:
        def run(self, payload, **kwargs):  # noqa: ANN001
            seen["payload"] = payload
            seen["kwargs"] = kwargs
            return _Ref()

    tenant_id = uuid4()
    receipt_import_id = uuid4()
    HatchetReceiptExtractionDispatcher(task=_Capture()).enqueue_receipt_extraction(
        tenant_id=tenant_id,
        receipt_import_id=receipt_import_id,
    )
    assert seen["payload"] == {
        "tenant_id": str(tenant_id),
        "receipt_import_id": str(receipt_import_id),
    }
    assert seen["kwargs"] == {"wait_for_result": False}


def test_parse_receipt_extract_input_accepts_model_and_dict() -> None:
    tenant_id = uuid4()
    receipt_import_id = uuid4()
    model = ReceiptExtractInput(tenant_id=str(tenant_id), receipt_import_id=str(receipt_import_id))
    assert parse_receipt_extract_input(model) is model
    assert (
        parse_receipt_extract_input({"tenant_id": str(tenant_id), "receipt_import_id": str(receipt_import_id)}) == model
    )


def test_parse_receipt_extract_input_empty_is_non_retryable() -> None:
    with pytest.raises(InvalidJobInputError, match="tenant_id"):
        parse_receipt_extract_input({})
    with pytest.raises(InvalidJobInputError, match="tenant_id"):
        parse_receipt_extract_input(None)


def test_parse_receipt_extract_input_bad_uuid_is_non_retryable() -> None:
    with pytest.raises(InvalidJobInputError, match="UUID"):
        parse_receipt_extract_input({"tenant_id": "not-a-uuid", "receipt_import_id": str(uuid4())})
