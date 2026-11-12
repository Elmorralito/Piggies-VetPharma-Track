"""Price trend and best-price keep currency and quantity_uom apart."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

from piggies_vetpharma_track.application.ports.insights import Group, PriceRow
from piggies_vetpharma_track.application.use_cases.insights_reads import _price_views

ITEM = uuid4()
SUP_A = Group(key="a", code="SUP-A", name="Supplier A")
SUP_B = Group(key="b", code="SUP-B", name="Supplier B")
DAY = date(2026, 6, 1)


def _row(*, supplier: Group, uom: str, cost: str, quantity: str = "10") -> PriceRow:
    return PriceRow(
        item_id=ITEM,
        item_code="MED",
        item_name="Medicine",
        quantity_uom=uom,
        supplier=supplier,
        bucket_start=DAY,
        currency="USD",
        average_cost=Decimal(cost),
        quantity=Decimal(quantity),
    )


def test_best_price_does_not_compare_across_quantity_uom() -> None:
    rows = (
        _row(supplier=SUP_A, uom="kg", cost="5"),
        _row(supplier=SUP_B, uom="kg", cost="8"),
        _row(supplier=SUP_A, uom="ea", cost="1"),
        _row(supplier=SUP_B, uom="ea", cost="3"),
    )
    _, bests = _price_views(rows, limit=10)
    by_uom = {best.quantity_uom: best for best in bests}
    assert set(by_uom) == {"kg", "ea"}
    assert by_uom["kg"].best_supplier.code == "SUP-A"
    assert by_uom["kg"].best_cost == Decimal(5)
    assert by_uom["ea"].best_supplier.code == "SUP-A"
    assert by_uom["ea"].best_cost == Decimal(1)
    assert all(best.suppliers == 2 for best in bests)
