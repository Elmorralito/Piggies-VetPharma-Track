"""Month-by-month purchases collapse to one row per product."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from piggies_vetpharma_track.application.ports.insights import CatalogItemRow, MonthlyPurchaseRow
from piggies_vetpharma_track.application.use_cases.insights_reads import _monthly_products

ITEM = UUID("47091194-5fc0-404c-95f7-d1b732f18b51")
OTHER = UUID("a962e206-c682-4372-860b-21ed5dbf0eb3")
MONTHS = (date(2026, 8, 1), date(2026, 11, 1))


def _row(*, item_id: UUID, code: str, name: str, uom: str, month: date, amount: str) -> MonthlyPurchaseRow:
    return MonthlyPurchaseRow(
        item_id=item_id,
        item_code=code,
        item_name=name,
        item_class="medication",
        quantity_uom=uom,
        month_start=month,
        currency="COP",
        lines=1,
        quantity=Decimal(1),
        amount=Decimal(amount),
    )


def test_same_product_bought_in_two_units_is_one_row() -> None:
    products = _monthly_products(
        (
            _row(item_id=ITEM, code="e58be30f", name="NUFLOR INY X 100ML", uom="ea", month=MONTHS[0], amount="329105"),
            _row(item_id=ITEM, code="e58be30f", name="NUFLOR INY X 100ML", uom="ml", month=MONTHS[1], amount="0"),
            _row(item_id=OTHER, code="fd47282a", name="VIRKON LSP X 20L", uom="ea", month=MONTHS[0], amount="348826"),
            _row(item_id=OTHER, code="fd47282a", name="VIRKON LSP X 20L", uom="L", month=MONTHS[1], amount="0"),
        ),
        (
            CatalogItemRow(
                item_id=ITEM,
                item_code="e58be30f",
                item_name="NUFLOR INY X 100ML",
                item_class="medication",
                base_uom="ml",
            ),
            CatalogItemRow(
                item_id=OTHER,
                item_code="fd47282a",
                item_name="VIRKON LSP X 20L",
                item_class="supply",
                base_uom="L",
            ),
            CatalogItemRow(
                item_id=UUID("11111111-1111-1111-1111-111111111111"),
                item_code="idle",
                item_name="Idle",
                item_class="supply",
                base_uom="ea",
            ),
        ),
        MONTHS,
    )
    by_code = {product.item_code: product for product in products}
    assert set(by_code) == {"e58be30f", "fd47282a", "idle"}

    nuflor = by_code["e58be30f"]
    assert nuflor.quantity_uom == "ml"
    assert [cell.lines for cell in nuflor.cells] == [1, 1]
    assert [(part.uom, part.quantity) for part in nuflor.cells[0].quantities] == [("ea", Decimal(1))]
    assert [(part.uom, part.quantity) for part in nuflor.cells[1].quantities] == [("ml", Decimal(1))]
    assert nuflor.cells[0].money[0].amount == Decimal(329105)
    assert nuflor.cells[1].quantity == Decimal(1)

    virkon = by_code["fd47282a"]
    assert virkon.quantity_uom == "L"
    assert [(part.uom, part.quantity) for part in virkon.cells[0].quantities] == [("ea", Decimal(1))]
    assert [(part.uom, part.quantity) for part in virkon.cells[1].quantities] == [("L", Decimal(1))]

    assert by_code["idle"].cells[0].lines == 0
    assert by_code["idle"].cells[0].quantities == ()
