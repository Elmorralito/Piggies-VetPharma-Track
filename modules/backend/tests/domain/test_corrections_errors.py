"""Domain error codes for audited procurement / transfer corrections."""

from __future__ import annotations

from piggies_vetpharma_track.domain.procurement.errors import (
    PurchaseOrderLineItemLockedError,
    PurchaseOrderLinePricingLockedError,
    PurchaseOrderSupplierChangeBlockedError,
)


def test_line_item_locked_error_code() -> None:
    err = PurchaseOrderLineItemLockedError()
    assert err.error_code == "PO_LINE_ITEM_LOCKED"
    assert "received" in err.message.lower()


def test_existing_correction_error_codes_stable() -> None:
    assert PurchaseOrderLinePricingLockedError().error_code == "PO_LINE_PRICING_LOCKED"
    assert PurchaseOrderSupplierChangeBlockedError().error_code == "PO_SUPPLIER_CHANGE_BLOCKED"
