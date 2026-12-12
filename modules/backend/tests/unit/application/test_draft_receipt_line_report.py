"""Draft line reasons stay catalog-accurate even when PO open is blocked."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    LineCorrection,
    _apply_line_corrections,
    _catalog_sack_kg,
    _check_fields,
    _report,
    _resolve_order_qty_uom,
    _run_checks,
    is_feed_receipt,
)
from piggies_vetpharma_track.domain.receipt_intelligence.merchandise import (
    MerchandiseLine,
    SupplierItemCandidate,
)
from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import (
    MANUAL_TOTALS_APPLIED,
    ManualTotalsOverride,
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


def test_report_carries_the_feed_stage_so_the_screen_can_route_to_a_barn() -> None:
    row = replace(_priced_line(feed=True), production_stage="prebaiting")
    item = SupplierItemCandidate(item_id=uuid4(), name="PRODUCTO", base_uom="kg", item_class="feed_ingredient")

    matched_row = _report((row,), {0: item})[0]
    unmatched_row = _report((row,), {})[0]
    no_stage_row = _report((_priced_line(feed=True),), {})[0]

    assert matched_row.production_stage == "prebaiting"
    assert unmatched_row.production_stage == "prebaiting"
    assert no_stage_row.production_stage is None


def _priced_line(*, feed: bool = False, uom: str | None = None, sack_weight: str | None = None) -> MerchandiseLine:
    return MerchandiseLine(
        page_number=1,
        line_index=0,
        raw_text="",
        description="PRODUCTO",
        quantity=Decimal("2"),
        unit_cost=Decimal("500.00"),
        uom=uom,
        sack_weight=None if sack_weight is None else Decimal(sack_weight),
        sack_weight_uom=None if sack_weight is None else "kg",
        feed_signal=feed,
    )


def _extraction(*footer: str) -> SimpleNamespace:
    return SimpleNamespace(lines=tuple(SimpleNamespace(raw_text=text) for text in footer))


def test_a_feed_receipt_is_stopped_when_the_footer_does_not_match_the_lines() -> None:
    parsed = (_priced_line(),)

    matching = _run_checks(_extraction("TOTAL BRUTO 1.000,00"), parsed, {}, intake_context="feed_mill", iva_rate=None)
    contradicting = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"), parsed, {}, intake_context="feed_mill", iva_rate=None
    )

    assert matching.blocking == ()
    assert contradicting.blocking == ("TOTALS_NOT_RECONCILED",)
    assert _check_fields(contradicting)["blocking_codes"] == ("TOTALS_NOT_RECONCILED",)


def test_rows_that_read_as_feed_are_stopped_even_in_the_general_intake() -> None:
    contradicting = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"), (_priced_line(feed=True),), {}, intake_context="general", iva_rate=None
    )

    assert contradicting.blocking == ("TOTALS_NOT_RECONCILED",)


def test_a_veterinary_receipt_is_never_stopped_but_the_user_is_told_to_review() -> None:
    contradicting = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"), (_priced_line(),), {}, intake_context="general", iva_rate=None
    )

    assert contradicting.blocking == ()
    assert contradicting.review == ("TOTALS_NOT_RECONCILED",)


def test_a_receipt_without_readable_totals_is_allowed_and_flagged_for_review() -> None:
    for context in ("feed_mill", "general"):
        unread = _run_checks(
            _extraction("NIT 900.123.456"), (_priced_line(),), {}, intake_context=context, iva_rate=None
        )

        assert unread.blocking == ()
        assert unread.review == ("TOTALS_NOT_PRINTED",)


def test_no_extraction_and_no_rows_are_nothing_to_check() -> None:
    assert _run_checks(None, (), {}, intake_context="feed_mill", iva_rate=None).blocking == ()
    assert _run_checks(None, (_priced_line(),), {}, intake_context="feed_mill", iva_rate=None).blocking == ()


def test_the_report_carries_the_row_weight_and_how_its_price_was_settled() -> None:
    sacks = _priced_line(feed=True, uom="sack", sack_weight="40")
    unpriced = MerchandiseLine(
        1, 1, "", "BULTO", Decimal("1"), None, uom="sack", sack_weight=Decimal("40"), sack_weight_uom="kg"
    )
    checked = _run_checks(
        _extraction("TOTAL BRUTO 1.100,00"), (sacks, unpriced), {}, intake_context="feed_mill", iva_rate=None
    )

    rows = _report(checked.lines, {}, checked.check)

    assert [row.total_weight_kg for row in rows] == [Decimal("80"), Decimal("40")]
    assert [row.price_note for row in rows] == [None, "from_totals"]
    assert rows[1].unit_cost == Decimal("100.000000")
    assert _check_fields(checked)["total_weight_kg"] == Decimal("120")


def test_the_catalog_sack_weight_is_read_in_the_item_base_unit() -> None:
    item = SupplierItemCandidate(item_id=uuid4(), name="CONCENTRADO", base_uom="lb", sack_weight=Decimal("100"))
    without = SupplierItemCandidate(item_id=uuid4(), name="MAIZ", base_uom="kg")

    assert _catalog_sack_kg({0: item, 1: without}) == {0: Decimal("45.359237")}


def test_a_row_counted_in_sacks_is_ordered_in_sacks_when_any_sack_weight_is_known() -> None:
    row_weight = _priced_line(feed=True, uom="sack", sack_weight="40")
    no_weight = _priced_line(feed=True, uom="sack")
    plain = SupplierItemCandidate(item_id=uuid4(), name="CONCENTRADO", base_uom="kg", item_class="feed_ingredient")
    heavy = SupplierItemCandidate(
        item_id=uuid4(), name="CONCENTRADO", base_uom="kg", item_class="feed_ingredient", sack_weight=Decimal("40")
    )

    assert _resolve_order_qty_uom(row_weight, plain) == "sack"
    assert _resolve_order_qty_uom(no_weight, heavy) == "sack"
    assert _resolve_order_qty_uom(no_weight, plain) == "kg"


def test_the_entered_weight_suggests_sacks_for_feed_and_a_confirmation_applies_them() -> None:
    row = MerchandiseLine(1, 0, "", "CONCENTRADO", Decimal("10"), Decimal("100.00"), feed_signal=True)

    suggested = _run_checks(
        _extraction("NIT 1"), (row,), {}, intake_context="feed_mill", iva_rate=None, total_weight_kg=Decimal("400")
    )
    confirmed = _run_checks(
        _extraction("NIT 1"),
        (row,),
        {},
        intake_context="feed_mill",
        iva_rate=None,
        total_weight_kg=Decimal("400"),
        confirmed_sack_kg=Decimal("40"),
    )

    assert suggested.check.sack_suggestion is not None
    assert suggested.lines[0].uom is None
    assert _check_fields(suggested)["sack_suggestion"].sack_weight_kg == Decimal("40")
    assert confirmed.check.sack_suggestion is None
    assert (confirmed.lines[0].uom, confirmed.lines[0].sack_weight) == ("sack", Decimal("40"))
    assert _check_fields(confirmed)["total_weight_kg"] == Decimal("400")


def test_the_entered_weight_is_ignored_for_a_veterinary_receipt() -> None:
    row = _priced_line()

    checked = _run_checks(
        _extraction("NIT 1"),
        (row,),
        {},
        intake_context="general",
        iva_rate=None,
        total_weight_kg=Decimal("80"),
        confirmed_sack_kg=Decimal("40"),
    )

    assert checked.check.sack_suggestion is None
    assert checked.lines[0].uom is None


def test_a_catalog_sack_weight_in_a_non_mass_base_unit_is_not_read_as_kilograms() -> None:
    counted = SupplierItemCandidate(item_id=uuid4(), name="CONCENTRADO", base_uom="sack", sack_weight=Decimal("40"))

    assert _catalog_sack_kg({0: counted}) == {}


def test_only_feed_receipts_are_checked_for_sacks_and_blocking() -> None:
    plain = _priced_line()
    feed_row = _priced_line(feed=True)

    assert is_feed_receipt("feed_mill", (plain,)) is True
    assert is_feed_receipt("general", (feed_row,)) is True
    assert is_feed_receipt("general", (plain,)) is False


def test_manual_totals_override_unblocks_feed_receipt_and_flags_review() -> None:
    parsed = (_priced_line(feed=True),)  # 2 x 500 = 1,000
    blocked = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"),
        parsed,
        {},
        intake_context="general",
        iva_rate=None,
    )
    assert blocked.blocking == ("TOTALS_NOT_RECONCILED",)
    assert blocked.check.reconciliation is not None
    assert blocked.check.reconciliation.money_delta == Decimal("-200.00")

    corrected = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"),
        parsed,
        {},
        intake_context="general",
        iva_rate=None,
        manual_totals=ManualTotalsOverride(merchandise_base=Decimal("1000"), iva=Decimal("0"), payable=Decimal("1000")),
    )
    assert corrected.blocking == ()
    assert MANUAL_TOTALS_APPLIED in corrected.review
    assert corrected.check.reconciliation is not None
    assert corrected.check.reconciliation.used_manual_totals is True
    assert corrected.check.reconciliation.money_delta == Decimal("0.00")


def test_line_corrections_update_quantity_and_unit_cost_before_reconciliation() -> None:
    parsed = (_priced_line(feed=True),)  # 2 x 500 = 1,000
    corrected_lines = _apply_line_corrections(
        parsed,
        (LineCorrection(line_index=0, quantity=Decimal("2"), unit_cost=Decimal("600")),),
    )
    checked = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"),
        corrected_lines,
        {},
        intake_context="feed_mill",
        iva_rate=None,
    )

    assert checked.blocking == ()
    assert checked.check.reconciliation is not None
    assert checked.check.reconciliation.lines_sum == Decimal("1200")
    assert checked.check.reconciliation.money_delta == Decimal("0.00")


def test_higher_priority_base_label_beats_earlier_subtotal() -> None:
    from piggies_vetpharma_track.domain.receipt_intelligence.reconciliation import read_printed_totals

    printed = read_printed_totals(("SUBTOTAL 250,000.00", "TOTAL BRUTO 1,000,000.00"))
    assert printed.merchandise_base == Decimal("1000000.00")


def test_draft_order_schema_and_response_serialize_reconciliation_and_corrections() -> None:
    from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
        DraftReceiptPurchaseOrderResult,
    )
    from piggies_vetpharma_track.presentation.api.routers.receipt_imports import (
        _draft_order_response,
        _line_corrections,
        _manual_totals_override,
    )
    from piggies_vetpharma_track.presentation.api.schemas.receipt_imports import (
        DraftReceiptPurchaseOrderRequestBody,
    )

    body = DraftReceiptPurchaseOrderRequestBody.model_validate(
        {
            "manual_totals": {"merchandise_base": "1000", "iva": "0", "payable": "1000"},
            "line_corrections": [{"line_index": 0, "quantity": "2", "unit_cost": "500"}],
        }
    )
    override = _manual_totals_override(body)
    corrections = _line_corrections(body)
    assert override == ManualTotalsOverride(
        merchandise_base=Decimal("1000"),
        iva=Decimal("0"),
        payable=Decimal("1000"),
    )
    assert corrections == (LineCorrection(line_index=0, quantity=Decimal("2"), unit_cost=Decimal("500")),)

    checked = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"),
        (_priced_line(feed=True),),
        {},
        intake_context="feed_mill",
        iva_rate=None,
        manual_totals=override,
    )
    response = _draft_order_response(
        DraftReceiptPurchaseOrderResult(
            purchase_order_id=None,
            po_number="abc",
            created=False,
            lines=(),
            **_check_fields(checked),
        )
    )
    assert response.reconciliation is not None
    assert response.reconciliation.lines_sum == Decimal("1000.00")
    assert response.reconciliation.used_manual_totals is True
    assert response.reconciliation.money_delta == Decimal("0.00")


def test_manual_totals_subtractive_discount_and_partial_override_unblock_receipt() -> None:
    parsed = (
        MerchandiseLine(
            page_number=1,
            line_index=0,
            raw_text="Producto veterinario 1 1.262.400,00 1.262.400,00",
            description="Producto veterinario",
            quantity=Decimal("1"),
            unit_cost=Decimal("1262400"),
            feed_signal=True,
        ),
    )
    extraction = _extraction("SUBTOTAL 1.262.400,00", "IVA 42.067,00", "VALOR TOTAL 1.211.365,00")

    blocked = _run_checks(
        extraction,
        parsed,
        {},
        intake_context="general",
        iva_rate=None,
    )
    assert blocked.blocking == ("TOTALS_NOT_RECONCILED",)

    # Partial override: only discounts/retentions (63,120 + 29,982 = 93,102) entered;
    # printed subtotal, IVA, and payable are preserved.
    unblocked = _run_checks(
        extraction,
        parsed,
        {},
        intake_context="general",
        iva_rate=None,
        manual_totals=ManualTotalsOverride(subtractive=Decimal("93102")),
    )
    assert unblocked.blocking == ()
    assert MANUAL_TOTALS_APPLIED in unblocked.review
    assert unblocked.check.reconciliation is not None
    assert unblocked.check.reconciliation.used_manual_totals is True
    assert unblocked.check.reconciliation.printed_base == Decimal("1262400.00")
    assert unblocked.check.reconciliation.printed_iva == Decimal("42067.00")
    assert unblocked.check.reconciliation.printed_subtractive == Decimal("93102")
    assert unblocked.check.reconciliation.printed_payable == Decimal("1211365.00")
    assert unblocked.check.reconciliation.money_delta == Decimal("0.00")


def test_manual_totals_schema_accepts_subtractive() -> None:
    from piggies_vetpharma_track.presentation.api.routers.receipt_imports import _manual_totals_override
    from piggies_vetpharma_track.presentation.api.schemas.receipt_imports import (
        DraftReceiptPurchaseOrderRequestBody,
    )

    body = DraftReceiptPurchaseOrderRequestBody.model_validate({"manual_totals": {"subtractive": "93102"}})
    assert _manual_totals_override(body) == ManualTotalsOverride(subtractive=Decimal("93102"))


def test_operator_corrections_move_remaining_mismatch_to_review_to_allow_po_load() -> None:
    parsed = (_priced_line(feed=True),)  # 2 x 500 = 1,000
    checked_manual = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"),
        parsed,
        {},
        intake_context="feed_mill",
        iva_rate=None,
        manual_totals=ManualTotalsOverride(merchandise_base=Decimal("1100"), payable=Decimal("1100")),
    )
    assert checked_manual.blocking == ()
    assert "TOTALS_NOT_RECONCILED" in checked_manual.review
    assert MANUAL_TOTALS_APPLIED in checked_manual.review

    checked_line = _run_checks(
        _extraction("TOTAL BRUTO 1.200,00"),
        parsed,
        {},
        intake_context="feed_mill",
        iva_rate=None,
        has_line_corrections=True,
    )
    assert checked_line.blocking == ()
    assert "TOTALS_NOT_RECONCILED" in checked_line.review


def test_run_checks_reads_extracted_totals_when_footer_lines_were_moved() -> None:
    """Extracted totals from assembly reconcile even when line_fragments contain no footer text."""
    extraction = SimpleNamespace(
        lines=(SimpleNamespace(page_number=1, line_index=0, raw_text="1 PRODUCTO 2 500"),),
        totals=(
            SimpleNamespace(label="subtotal", amount_text="1,000.00"),
            SimpleNamespace(label="retenciones", amount_text="25.00"),
            SimpleNamespace(label="total", amount_text="975.00"),
        ),
    )
    checked = _run_checks(
        extraction,
        (_priced_line(feed=False),),
        {},
        intake_context="pharmacy",
        iva_rate=None,
    )
    assert checked.check.mismatches == ()
    assert checked.check.review == ()
    assert checked.check.reconciliation is not None
    assert checked.check.reconciliation.printed_base == Decimal("1000.00")
    assert checked.check.reconciliation.printed_subtractive == Decimal("25.00")
    assert checked.check.reconciliation.printed_payable == Decimal("975.00")
