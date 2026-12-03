"""Draft line reasons stay catalog-accurate even when PO open is blocked."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from piggies_vetpharma_track.application.use_cases.draft_receipt_purchase_order import (
    _catalog_sack_kg,
    _check_fields,
    _report,
    _resolve_order_qty_uom,
    _run_checks,
    _total_texts,
    is_feed_receipt,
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


def _extraction_with_totals(
    *totals: tuple[str, str, str], footer: tuple[str, ...] = ("TOTAL BRUTO 1.000,00",)
) -> SimpleNamespace:
    """Lines plus the totals the assembly lifted out of them: ``(label, scope, amount_text)``."""
    return SimpleNamespace(
        lines=tuple(SimpleNamespace(raw_text=text) for text in footer),
        totals=tuple(SimpleNamespace(label=label, scope=scope, amount_text=amount) for label, scope, amount in totals),
    )


def test_a_payable_total_lifted_out_of_the_lines_is_still_read_as_the_footer() -> None:
    parsed = (_priced_line(),)
    extraction = _extraction_with_totals(("total", "final_payable", "1,000.00"), footer=("IVA 0% 0.00",))

    assert _total_texts(extraction) == ("total 1,000.00",)
    assert _run_checks(extraction, parsed, {}, intake_context="general", iva_rate=None).review == ()


def test_a_lifted_total_with_no_amount_or_another_scope_is_not_read() -> None:
    extraction = _extraction_with_totals(
        ("total", "final_payable", ""),
        ("subtotal", "merchandise_subtotal", "900.00"),
        ("iva", "adjustment", "10.00"),
    )

    assert _total_texts(extraction) == ()
    assert _total_texts(None) == ()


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
