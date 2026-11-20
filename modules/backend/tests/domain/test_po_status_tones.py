"""PO header status tone normalization."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.procurement.po_status_tones import (
    DEFAULT_PO_STATUS_TONES,
    normalize_po_status_tones,
)
from piggies_vetpharma_track.domain.procurement.status_highlight_mode import (
    normalize_procurement_status_highlight_mode,
)


def test_po_status_tones_defaults() -> None:
    assert normalize_po_status_tones({}) == DEFAULT_PO_STATUS_TONES
    assert normalize_po_status_tones(None) == DEFAULT_PO_STATUS_TONES


def test_po_status_tones_override() -> None:
    result = normalize_po_status_tones({"FULLY_RECEIVED": "danger"})
    assert result["FULLY_RECEIVED"] == "danger"
    assert result["CONFIRMED"] == DEFAULT_PO_STATUS_TONES["CONFIRMED"]


def test_po_status_tones_rejects_unknown() -> None:
    with pytest.raises(ValueError):
        normalize_po_status_tones({"NOT_A_STATUS": "warn"})
    with pytest.raises(ValueError):
        normalize_po_status_tones({"CONFIRMED": "purple"})


def test_highlight_mode() -> None:
    assert normalize_procurement_status_highlight_mode(None) == "chip"
    assert normalize_procurement_status_highlight_mode("row") == "row"
    with pytest.raises(ValueError):
        normalize_procurement_status_highlight_mode("bold")
