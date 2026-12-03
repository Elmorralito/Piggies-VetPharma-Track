"""Draft line reasons stay catalog-accurate even when PO open is blocked."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    _report,
    _totals_unreconciled,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    MerchandiseLine,
    SupplierItemCandidate,
)


def test_report_marks_unmatched_without_blocked_override() -> None:
    parsed = (
        MerchandiseLine(
            page_number=1,
            line_index=2,
            raw_text="ALCOHOL BLLA X 3.6 LT- UNIDAD 1 37500 37500",
            description="ALCOHOL BLLA X 3.6 LT- UNIDAD",
            quantity=Decimal("1"),
            unit_cost=Decimal("37500.00"),
        ),
    )
    rows = _report(parsed, {})
    assert len(rows) == 1
    assert rows[0].reason == "unmatched"
    assert rows[0].included is False
    assert rows[0].matched_item_id is None


def test_report_marks_included_when_catalog_matches() -> None:
    item_id = uuid4()
    parsed = (
        MerchandiseLine(
            page_number=1,
            line_index=0,
            raw_text="Amoxicillin 1 10.00 10.00",
            description="AMOXICILLIN",
            quantity=Decimal("1"),
            unit_cost=Decimal("10.00"),
        ),
    )
    matched = {0: SupplierItemCandidate(item_id=item_id, name="Amoxicillin", base_uom="kg")}
    rows = _report(parsed, matched)
    assert rows[0].reason == "included"
    assert rows[0].included is True
    assert rows[0].matched_item_id == item_id


def test_totals_gate_blocks_po_open_when_footer_does_not_match_parsed_lines() -> None:
    parsed = (
        MerchandiseLine(
            page_number=1,
            line_index=0,
            raw_text="",
            description="PRODUCTO",
            quantity=Decimal("2"),
            unit_cost=Decimal("500.00"),
        ),
    )
    matching = SimpleNamespace(lines=(SimpleNamespace(raw_text="TOTAL BRUTO 1.000,00"),))
    contradicting = SimpleNamespace(lines=(SimpleNamespace(raw_text="TOTAL BRUTO 1.200,00"),))

    assert _totals_unreconciled(matching, parsed) is False
    assert _totals_unreconciled(contradicting, parsed) is True
    assert _totals_unreconciled(None, parsed) is False
