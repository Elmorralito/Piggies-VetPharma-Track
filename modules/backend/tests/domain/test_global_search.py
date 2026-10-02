"""Unit tests for unified search kind parsing."""

from __future__ import annotations

from uuid import uuid4

from piggies_vetpharma_track.domain.search import (
    KIND_ITEM,
    KIND_PURCHASE_ORDER,
    KIND_PURCHASE_REQUEST,
    KIND_REPLENISHMENT_REQUEST,
    KIND_TRANSACTION,
    parse_global_search_query,
)


def test_free_text_has_no_kind_hint() -> None:
    parts = parse_global_search_query("amox jordan")
    assert parts.kinds == ()
    assert parts.residual_q == "amox jordan"
    assert parts.text_tokens == ("amox", "jordan")
    assert parts.exact_id is None


def test_pure_kind_words_are_consumed() -> None:
    parts = parse_global_search_query("txn amox")
    assert parts.kinds == (KIND_TRANSACTION,)
    assert parts.residual_q == "amox"


def test_hint_words_narrow_kind_but_stay_in_residual() -> None:
    parts = parse_global_search_query("consume amox")
    assert parts.kinds == (KIND_TRANSACTION,)
    assert parts.residual_q == "consume amox"
    assert parts.text_tokens == ("amox",)

    # Product-class words are ordinary text at the global level.
    parts = parse_global_search_query("medical vitamin")
    assert parts.kinds == ()
    assert parts.residual_q == "medical vitamin"

    parts = parse_global_search_query("item medical vitamin")
    assert parts.kinds == (KIND_ITEM,)
    assert parts.residual_q == "medical vitamin"


def test_po_selects_orders_and_receipts() -> None:
    parts = parse_global_search_query("po acme")
    assert set(parts.kinds) == {KIND_PURCHASE_ORDER, KIND_TRANSACTION}
    assert parts.residual_q == "po acme"


def test_request_words_cover_both_request_kinds() -> None:
    parts = parse_global_search_query("request jordan@farm.test")
    assert set(parts.kinds) == {KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST}
    assert parts.residual_q == "jordan@farm.test"


def test_exact_uuid_is_kept_and_surfaced() -> None:
    some_id = uuid4()
    parts = parse_global_search_query(str(some_id))
    assert parts.exact_id == some_id
    assert parts.residual_q == str(some_id)
    assert parts.text_tokens == ()


def test_empty_query() -> None:
    parts = parse_global_search_query("   ")
    assert parts.kinds == ()
    assert parts.residual_q == ""
    assert parts.author_q is None
    assert parts.author_is_me is False


def test_author_prefix_is_consumed() -> None:
    parts = parse_global_search_query("author:jordan txn amox")
    assert parts.kinds == (KIND_TRANSACTION,)
    assert parts.residual_q == "amox"
    assert parts.author_q == "jordan"
    assert parts.author_is_me is False


def test_by_and_owner_aliases() -> None:
    parts = parse_global_search_query("by:jane@farm.test item")
    assert parts.kinds == (KIND_ITEM,)
    assert parts.author_q == "jane@farm.test"
    assert parts.residual_q == ""

    parts = parse_global_search_query("owner:me request")
    assert set(parts.kinds) == {KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST}
    assert parts.author_is_me is True
    assert parts.author_q is None


def test_author_me_alone_is_valid() -> None:
    parts = parse_global_search_query("author:me")
    assert parts.kinds == ()
    assert parts.residual_q == ""
    assert parts.author_is_me is True


def test_created_gte_filter() -> None:
    parts = parse_global_search_query("created:>=2024-01-01 item")
    assert parts.kinds == (KIND_ITEM,)
    assert parts.residual_q == ""
    assert len(parts.created_bounds) == 1
    assert parts.created_bounds[0].op == ">="
    assert parts.created_bounds[0].instant.year == 2024
    assert parts.created_bounds[0].instant.month == 1
    assert parts.created_bounds[0].instant.day == 1


def test_created_at_without_colon_and_deleted_true() -> None:
    parts = parse_global_search_query("created_at<=2024-06-30 deleted:true")
    assert len(parts.created_bounds) == 1
    assert parts.created_bounds[0].op == "<="
    assert parts.created_bounds[0].instant.hour == 23
    assert parts.deleted_presence is True
    assert parts.residual_q == ""


def test_deleted_bounds_and_range() -> None:
    parts = parse_global_search_query("created:>=2024-01-01 created:<2025-01-01 deleted:>=2024-06-01")
    assert len(parts.created_bounds) == 2
    assert parts.created_bounds[0].op == ">="
    assert parts.created_bounds[1].op == "<"
    assert len(parts.deleted_bounds) == 1
    assert parts.deleted_bounds[0].op == ">="
