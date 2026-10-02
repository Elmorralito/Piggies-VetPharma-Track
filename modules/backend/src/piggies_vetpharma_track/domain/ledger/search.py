"""Parse free-text ledger search into movement filters and remaining tokens."""

from __future__ import annotations

from uuid import UUID

from piggies_vetpharma_track.domain.ledger.movement import (
    MOVEMENT_TYPE_ADJUSTMENT,
    MOVEMENT_TYPE_CONSUMPTION,
    MOVEMENT_TYPE_RECEIPT,
    MOVEMENT_TYPE_TRANSFER_IN,
    MOVEMENT_TYPE_TRANSFER_OUT,
    MOVEMENT_TYPE_WASTE,
)
from piggies_vetpharma_track.domain.search import parse_uuid_token, split_search_tokens

_MOVEMENT_ALIASES: dict[str, frozenset[str]] = {
    "receive": frozenset({MOVEMENT_TYPE_RECEIPT}),
    "received": frozenset({MOVEMENT_TYPE_RECEIPT}),
    "receipt": frozenset({MOVEMENT_TYPE_RECEIPT}),
    "po": frozenset({MOVEMENT_TYPE_RECEIPT}),
    "consume": frozenset({MOVEMENT_TYPE_CONSUMPTION}),
    "consumed": frozenset({MOVEMENT_TYPE_CONSUMPTION}),
    "consumption": frozenset({MOVEMENT_TYPE_CONSUMPTION}),
    "fefo": frozenset({MOVEMENT_TYPE_CONSUMPTION}),
    "waste": frozenset({MOVEMENT_TYPE_WASTE}),
    "wasted": frozenset({MOVEMENT_TYPE_WASTE}),
    "transfer": frozenset({MOVEMENT_TYPE_TRANSFER_IN, MOVEMENT_TYPE_TRANSFER_OUT}),
    "xfer": frozenset({MOVEMENT_TYPE_TRANSFER_IN, MOVEMENT_TYPE_TRANSFER_OUT}),
    "transfer_in": frozenset({MOVEMENT_TYPE_TRANSFER_IN}),
    "transfer_out": frozenset({MOVEMENT_TYPE_TRANSFER_OUT}),
    "adjustment": frozenset({MOVEMENT_TYPE_ADJUSTMENT}),
    "adjust": frozenset({MOVEMENT_TYPE_ADJUSTMENT}),
    "correction": frozenset({MOVEMENT_TYPE_ADJUSTMENT}),
}


def parse_ledger_search_query(raw: str) -> tuple[tuple[str, ...], tuple[str, ...], UUID | None]:
    """Split ``raw`` into (movement_types, text_tokens, exact_txn_id)."""
    tokens = split_search_tokens(raw)
    if not tokens:
        return (), (), None

    movement_types: set[str] = set()
    text_tokens: list[str] = []
    exact_id: UUID | None = None

    for token in tokens:
        lower = token.lower()
        parsed_id = parse_uuid_token(token)
        if parsed_id is not None:
            exact_id = parsed_id
            continue
        aliases = _MOVEMENT_ALIASES.get(lower)
        if aliases is not None:
            movement_types.update(aliases)
            continue
        text_tokens.append(token)

    return tuple(sorted(movement_types)), tuple(text_tokens), exact_id
