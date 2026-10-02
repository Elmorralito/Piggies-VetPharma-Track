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
