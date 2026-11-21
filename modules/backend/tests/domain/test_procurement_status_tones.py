"""PO + receipt status tone normalization (shared defaults / override / reject shape)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

import pytest

from piggies_vetpharma_track.domain.procurement.po_status_tones import (
    DEFAULT_PO_STATUS_TONES,
    normalize_po_status_tones,
)
from piggies_vetpharma_track.domain.procurement.receipt_status_tones import (
    DEFAULT_RECEIPT_STATUS_ROW_TONES,
    normalize_receipt_status_row_tones,
)
from piggies_vetpharma_track.domain.procurement.status_highlight_mode import (
    normalize_procurement_status_highlight_mode,
)

_Normalize = Callable[[Mapping[str, Any] | None], dict[str, str]]


@pytest.mark.parametrize(
    ("normalize", "defaults", "override_key", "keep_key"),
    [
        (normalize_po_status_tones, DEFAULT_PO_STATUS_TONES, "FULLY_RECEIVED", "CONFIRMED"),
        (
            normalize_receipt_status_row_tones,
            DEFAULT_RECEIPT_STATUS_ROW_TONES,
            "needs_review",
            "pending_approval",
        ),
    ],
)
def test_status_tones_defaults_override_and_reject(
    normalize: _Normalize,
    defaults: Mapping[str, str],
    override_key: str,
    keep_key: str,
) -> None:
    assert normalize({}) == defaults
    assert normalize(None) == defaults
    result = normalize({override_key: "danger"})
    assert result[override_key] == "danger"
    assert result[keep_key] == defaults[keep_key]
    with pytest.raises(ValueError):
        normalize({"NOT_A_STATUS": "warn"})
    with pytest.raises(ValueError):
        normalize({override_key: "purple"})


def test_highlight_mode() -> None:
    assert normalize_procurement_status_highlight_mode(None) == "chip"
    assert normalize_procurement_status_highlight_mode("row") == "row"
    with pytest.raises(ValueError):
        normalize_procurement_status_highlight_mode("bold")
