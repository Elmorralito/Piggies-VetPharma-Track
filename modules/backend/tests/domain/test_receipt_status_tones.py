"""Receipt status row tone map normalization."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.procurement.receipt_status_tones import (
    DEFAULT_RECEIPT_STATUS_ROW_TONES,
    normalize_receipt_status_row_tones,
)


def test_defaults_when_empty() -> None:
    assert normalize_receipt_status_row_tones({}) == DEFAULT_RECEIPT_STATUS_ROW_TONES
    assert normalize_receipt_status_row_tones(None) == DEFAULT_RECEIPT_STATUS_ROW_TONES


def test_partial_override_merges() -> None:
    result = normalize_receipt_status_row_tones({"needs_review": "danger"})
    assert result["needs_review"] == "danger"
    assert result["pending_approval"] == DEFAULT_RECEIPT_STATUS_ROW_TONES["pending_approval"]


def test_rejects_unknown_state_or_tone() -> None:
    with pytest.raises(ValueError, match="unknown receipt import state"):
        normalize_receipt_status_row_tones({"not_a_state": "warn"})
    with pytest.raises(ValueError, match="tone for needs_review"):
        normalize_receipt_status_row_tones({"needs_review": "purple"})
