"""Schema coverage for CEBA catalog enrichment and product/item split."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from piggies_vetpharma_track.presentation.api.schemas.catalog import (
    CreateInventoryItemRequestBody,
    CreateReferenceProductRequestBody,
)
from piggies_vetpharma_track.presentation.api.schemas.procurement_ops import (
    CreatePurchaseOrderRequestBody,
)
from piggies_vetpharma_track.presentation.api.schemas.stock import ConsumptionResponse


def test_create_product_accepts_ceba_enrichment_fields() -> None:
    body = CreateReferenceProductRequestBody.model_validate(
        {
            "name": "Baytril Max",
            "item_class": "medical_product",
            "base_uom": "ml",
            "presentation": "100 ML",
            "stage_applicability": "ceba",
            "characteristics": "Solución inyectable",
            "how_to_apply": "Vía intramuscular",
            "warnings": "No usar en gestación",
            "medical": {
                "requires_vfd": True,
                "withdrawal_days": 14,
                "storage_condition": "ambient",
                "active_ingredient": "Enrofloxacina",
            },
        },
    )
    assert body.presentation == "100 ML"
    assert body.stage_applicability == "ceba"
    assert body.characteristics == "Solución inyectable"
    assert body.how_to_apply == "Vía intramuscular"
    assert body.warnings == "No usar en gestación"
    assert body.medical is not None
    assert body.medical.active_ingredient == "Enrofloxacina"


def test_create_item_requires_reference_product_and_price_pair() -> None:
    body = CreateInventoryItemRequestBody.model_validate(
        {
            "reference_product_id": str(uuid4()),
            "supplier_sku": "100000003122",
            "unit_price": "12500.50",
            "currency": "cop",
        },
    )
    assert body.currency == "COP"
    assert body.unit_price is not None
    assert body.code is None


def test_create_item_accepts_presentation() -> None:
    body = CreateInventoryItemRequestBody.model_validate(
        {
            "reference_product_id": str(uuid4()),
            "presentation": "  100 ml  ",
        },
    )
    assert body.presentation == "100 ml"


def test_create_item_rejects_price_without_currency() -> None:
    with pytest.raises(ValidationError):
        CreateInventoryItemRequestBody.model_validate(
            {
                "reference_product_id": str(uuid4()),
                "unit_price": "10",
            },
        )


def test_create_po_accepts_supplier_invoice_ref() -> None:
    body = CreatePurchaseOrderRequestBody.model_validate(
        {
            "supplier_id": str(uuid4()),
            "destination_site_id": str(uuid4()),
            "po_number": "PO-1",
            "supplier_invoice_ref": "FERI1889419",
            "lines": [
                {
                    "item_id": str(uuid4()),
                    "line_number": 1,
                    "qty_ordered": "10",
                    "qty_uom": "ml",
                    "unit_cost": "1.5",
                    "currency": "COP",
                }
            ],
        },
    )
    assert body.supplier_invoice_ref == "FERI1889419"


def test_consumption_response_shape() -> None:
    resp = ConsumptionResponse.model_validate(
        {
            "item_id": str(uuid4()),
            "bin_id": str(uuid4()),
            "days": 90,
            "quantity": "45",
            "quantity_uom": "ml",
            "average_daily_demand": "0.5",
            "duration_ms": 1.2,
        },
    )
    assert resp.days == 90
    assert str(resp.average_daily_demand) == "0.5"


def test_create_item_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        CreateInventoryItemRequestBody.model_validate(
            {
                "reference_product_id": str(uuid4()),
                "unknown": True,
            },
        )
