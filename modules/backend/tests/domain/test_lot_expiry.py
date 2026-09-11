"""Domain unit tests for medical lot expiry (FR-3.2)."""

from __future__ import annotations

from datetime import date

import pytest

from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPPLY,
)
from piggies_vetpharma_track.domain.lots import (
    MedicalLotExpiryRequiredError,
    require_medical_lot_expiry,
)


def test_medical_lot_requires_expiry() -> None:
    with pytest.raises(MedicalLotExpiryRequiredError):
        require_medical_lot_expiry(
            item_class=ITEM_CLASS_MEDICAL_PRODUCT,
            expiry_date=None,
        )
    require_medical_lot_expiry(
        item_class=ITEM_CLASS_MEDICAL_PRODUCT,
        expiry_date=date(2027, 1, 1),
    )


def test_non_medical_lot_allows_missing_expiry() -> None:
    require_medical_lot_expiry(item_class=ITEM_CLASS_SUPPLY, expiry_date=None)
