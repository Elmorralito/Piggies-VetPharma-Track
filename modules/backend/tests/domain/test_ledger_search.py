"""Unit tests for free-text ledger search parsing."""

from __future__ import annotations

from uuid import uuid4

from piggies_vetpharma_track.domain.ledger import parse_ledger_search_query
from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
    MOVEMENT_TYPE_TRANSFER_IN,
    MOVEMENT_TYPE_TRANSFER_OUT,
)


def test_parse_extracts_movement_aliases_and_tokens() -> None:
    movements, tokens, exact = parse_ledger_search_query("consume Amox Jordan")
    assert MOVEMENT_TYPE_CONSUMPTION in movements
    assert tokens == ("Amox", "Jordan")
    assert exact is None


def test_parse_receipt_and_transfer_aliases() -> None:
    movements, tokens, _ = parse_ledger_search_query("receive transfer feed")
    assert MOVEMENT_TYPE_RECEIPT in movements
    assert MOVEMENT_TYPE_TRANSFER_IN in movements
    assert MOVEMENT_TYPE_TRANSFER_OUT in movements
    assert tokens == ("feed",)


def test_parse_exact_uuid() -> None:
    txn_id = uuid4()
    movements, tokens, exact = parse_ledger_search_query(str(txn_id))
    assert movements == ()
    assert tokens == ()
    assert exact == txn_id
