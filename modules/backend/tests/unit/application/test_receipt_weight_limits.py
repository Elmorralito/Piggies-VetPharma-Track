"""The delivery weight the user types is bounded before it reaches the arithmetic."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from piggies_vetpharma_track.presentation.api.schemas.receipt_imports import (
    MAX_DELIVERY_WEIGHT_KG,
    DraftReceiptPurchaseOrderRequestBody,
    ProvisionReceiptCatalogRequestBody,
)


def test_a_delivery_weight_up_to_the_cap_is_accepted() -> None:
    body = DraftReceiptPurchaseOrderRequestBody(total_weight_kg=MAX_DELIVERY_WEIGHT_KG)

    assert body.total_weight_kg == MAX_DELIVERY_WEIGHT_KG


@pytest.mark.parametrize("value", [Decimal("0"), Decimal("-1"), MAX_DELIVERY_WEIGHT_KG + 1, Decimal("1E+30")])
def test_a_delivery_weight_that_is_not_positive_or_beyond_the_cap_is_refused(value: Decimal) -> None:
    with pytest.raises(ValidationError):
        DraftReceiptPurchaseOrderRequestBody(total_weight_kg=value)


@pytest.mark.parametrize("value", [Decimal("0"), Decimal("1000.01")])
def test_a_confirmed_sack_weight_is_a_positive_sack_sized_number(value: Decimal) -> None:
    with pytest.raises(ValidationError):
        DraftReceiptPurchaseOrderRequestBody(confirmed_sack_weight_kg=value)
    with pytest.raises(ValidationError):
        ProvisionReceiptCatalogRequestBody(confirmed_sack_weight_kg=value)
