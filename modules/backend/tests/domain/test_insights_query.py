"""Read parameters: date ranges, and how requested filters meet the caller's scope."""

from __future__ import annotations

import uuid
from datetime import date

import pytest

from piggies_vetpharma_track.domain.insights import (
    DateRange,
    FactFilter,
    InsightsFilters,
    InsightsScopeForbiddenError,
    ResolvedScope,
    check_bucket,
    check_group_by,
    effective_filter,
    resolve_range,
)

A, B, C = (uuid.uuid4() for _ in range(3))
TODAY = date(2026, 6, 30)


def test_ranges_default_to_the_recent_past_and_refuse_nonsense() -> None:
    default = resolve_range(start=None, end=None, today=TODAY, default_days=90, max_days=731)
    assert (default.start, default.end, default.days) == (date(2026, 4, 2), TODAY, 90)
    explicit = resolve_range(start=date(2026, 6, 1), end=date(2026, 6, 30), today=TODAY, default_days=90, max_days=731)
    assert explicit.days == 30  # inclusive at both ends

    for start, end, message in (
        (date(2026, 6, 1), None, "both"),
        (None, date(2026, 6, 1), "both"),
        (date(2026, 6, 30), date(2026, 6, 1), "before"),
        (date(2020, 1, 1), date(2026, 6, 1), "limit"),
    ):
        with pytest.raises(ValueError, match=message):
            resolve_range(start=start, end=end, today=TODAY, default_days=90, max_days=731)

    before = DateRange(start=date(2026, 6, 1), end=date(2026, 6, 30)).previous()
    assert (before.start, before.end) == (date(2026, 5, 2), date(2026, 5, 31))  # the equal-length range just before
    assert before.days == 30


def test_group_by_and_bucket_are_checked() -> None:
    assert check_group_by("site") == "site"
    assert check_bucket(None) is None
    assert check_bucket("week") == "week"
    with pytest.raises(ValueError, match="group_by"):
        check_group_by("planet")
    with pytest.raises(ValueError, match="group_by"):
        check_group_by("barn", allowed=("none", "site"))
    with pytest.raises(ValueError, match="bucket"):
        check_bucket("fortnight")


def test_a_filter_narrows_the_scope_and_never_widens_it() -> None:
    assert effective_filter(ResolvedScope(site_ids=None), InsightsFilters()) == FactFilter()
    assert effective_filter(ResolvedScope(site_ids=(A, B)), InsightsFilters()) == FactFilter(
        site_ids=tuple(sorted((A, B), key=str))
    )

    narrowed = effective_filter(ResolvedScope(site_ids=(A, B)), InsightsFilters(site_ids=frozenset({A})))
    assert narrowed is not None
    assert narrowed.site_ids == (A,)

    wide = effective_filter(ResolvedScope(site_ids=None), InsightsFilters(item_classes=frozenset({"supply"})))
    assert wide is not None
    assert (wide.site_ids, wide.item_classes) == (None, ("supply",))

    with pytest.raises(InsightsScopeForbiddenError) as raised:  # refused, not silently dropped
        effective_filter(ResolvedScope(site_ids=(A,)), InsightsFilters(site_ids=frozenset({A, C})))
    assert raised.value.details == {"site_id": str(C)}
    assert raised.value.error_code == "INSIGHTS_SCOPE_FORBIDDEN"

    scope = ResolvedScope(site_ids=None, item_classes=frozenset({"medical_product"}))
    both = effective_filter(scope, InsightsFilters(item_classes=frozenset({"medical_product", "supply"})))
    assert both is not None
    assert both.item_classes == ("medical_product",)
    assert effective_filter(scope, InsightsFilters(item_classes=frozenset({"supply"}))) is None


def test_an_empty_scope_reads_nothing_and_every_scope_dimension_reaches_the_filter() -> None:
    assert effective_filter(ResolvedScope(site_ids=()), InsightsFilters()) is None
    assert effective_filter(ResolvedScope(site_ids=None, supplier_ids=frozenset()), InsightsFilters()) is None

    barn, item, ref, supplier, stage = (uuid.uuid4() for _ in range(5))
    scope = ResolvedScope(
        site_ids=(A,),
        barn_ids=frozenset({barn}),
        item_ids=frozenset({item}),
        item_classes=frozenset({"supply"}),
        reference_product_ids=frozenset({ref}),
        supplier_ids=frozenset({supplier}),
        production_stage_ids=frozenset({stage}),
    )
    assert effective_filter(scope, InsightsFilters()) == FactFilter(
        site_ids=(A,),
        barn_ids=(barn,),
        item_ids=(item,),
        item_classes=("supply",),
        reference_product_ids=(ref,),
        supplier_ids=(supplier,),
        stage_ids=(stage,),
    )


def test_currency_is_a_request_filter_not_a_scope_dimension() -> None:
    narrowed = effective_filter(ResolvedScope(site_ids=None), InsightsFilters(currency=" usd "))
    assert narrowed is not None
    assert narrowed.currency == "USD"
    assert effective_filter(ResolvedScope(site_ids=None), InsightsFilters(currency="  ")).currency is None
    assert effective_filter(ResolvedScope(site_ids=None), InsightsFilters()).currency is None
