"""Searchable entity kinds and the free-text aliases that select them."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from piggies_vetpharma_track.domain.search.tokens import parse_uuid_token, split_search_tokens

KIND_TRANSACTION = "transaction"
KIND_ITEM = "item"
KIND_PURCHASE_ORDER = "purchase_order"
KIND_PURCHASE_REQUEST = "purchase_request"
KIND_REPLENISHMENT_REQUEST = "replenishment_request"

SEARCH_KINDS: frozenset[str] = frozenset(
    {
        KIND_TRANSACTION,
        KIND_ITEM,
        KIND_PURCHASE_ORDER,
        KIND_PURCHASE_REQUEST,
        KIND_REPLENISHMENT_REQUEST,
    }
)

# Tokens that *only* select a kind and carry no other search meaning. They are
# removed from the residual query handed to each per-kind searcher.
_PURE_KIND_ALIASES: dict[str, frozenset[str]] = {
    "txn": frozenset({KIND_TRANSACTION}),
    "txns": frozenset({KIND_TRANSACTION}),
    "transaction": frozenset({KIND_TRANSACTION}),
    "transactions": frozenset({KIND_TRANSACTION}),
    "ledger": frozenset({KIND_TRANSACTION}),
    "movement": frozenset({KIND_TRANSACTION}),
    "item": frozenset({KIND_ITEM}),
    "items": frozenset({KIND_ITEM}),
    "product": frozenset({KIND_ITEM}),
    "products": frozenset({KIND_ITEM}),
    "sku": frozenset({KIND_ITEM}),
    "catalog": frozenset({KIND_ITEM}),
    "stock": frozenset({KIND_ITEM}),
    "order": frozenset({KIND_PURCHASE_ORDER}),
    "orders": frozenset({KIND_PURCHASE_ORDER}),
    "purchase_order": frozenset({KIND_PURCHASE_ORDER}),
    "purchase": frozenset({KIND_PURCHASE_ORDER, KIND_PURCHASE_REQUEST}),
    "supplier": frozenset({KIND_PURCHASE_ORDER, KIND_ITEM}),
    "request": frozenset({KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST}),
    "requests": frozenset({KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST}),
    "pr": frozenset({KIND_PURCHASE_REQUEST}),
    "purchase_request": frozenset({KIND_PURCHASE_REQUEST}),
    "need": frozenset({KIND_PURCHASE_REQUEST}),
    "replenishment": frozenset({KIND_REPLENISHMENT_REQUEST}),
    "replenish": frozenset({KIND_REPLENISHMENT_REQUEST}),
    "reorder": frozenset({KIND_REPLENISHMENT_REQUEST}),
}

# Tokens that imply a kind but are *kept* in the residual query because the
# per-kind parser gives them further meaning (movement types, item classes).
_HINT_KIND_ALIASES: dict[str, frozenset[str]] = {
    # Ledger movement aliases (see domain.ledger.search).
    "receive": frozenset({KIND_TRANSACTION}),
    "received": frozenset({KIND_TRANSACTION}),
    "receipt": frozenset({KIND_TRANSACTION}),
    "consume": frozenset({KIND_TRANSACTION}),
    "consumed": frozenset({KIND_TRANSACTION}),
    "consumption": frozenset({KIND_TRANSACTION}),
    "fefo": frozenset({KIND_TRANSACTION}),
    "waste": frozenset({KIND_TRANSACTION}),
    "wasted": frozenset({KIND_TRANSACTION}),
    "transfer": frozenset({KIND_TRANSACTION}),
    "xfer": frozenset({KIND_TRANSACTION}),
    "transfer_in": frozenset({KIND_TRANSACTION}),
    "transfer_out": frozenset({KIND_TRANSACTION}),
    "adjustment": frozenset({KIND_TRANSACTION}),
    "adjust": frozenset({KIND_TRANSACTION}),
    "correction": frozenset({KIND_TRANSACTION}),
    # "po" doubles as a receipt alias in ledger search and a PO selector here.
    "po": frozenset({KIND_PURCHASE_ORDER, KIND_TRANSACTION}),
    # Catalog class words ("feed", "medical", "supply") are deliberately *not*
    # kind hints: they are common product words, so they stay plain text and
    # may match items, txns, and PO lines alike. domain.catalog.search still
    # interprets them as class filters within the item searcher.
    # Request lifecycle words.
    "draft": frozenset({KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST}),
    "approved": frozenset({KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST}),
    "rejected": frozenset({KIND_PURCHASE_REQUEST, KIND_REPLENISHMENT_REQUEST}),
    "dispatched": frozenset({KIND_REPLENISHMENT_REQUEST}),
    "pending": frozenset({KIND_PURCHASE_REQUEST}),
    "converted": frozenset({KIND_PURCHASE_REQUEST}),
    "cancelled": frozenset({KIND_PURCHASE_REQUEST, KIND_PURCHASE_ORDER}),
}


@dataclass(frozen=True, slots=True)
class GlobalSearchParts:
    """Result of splitting a free-text query into kind hints and residual text."""

    kinds: tuple[str, ...]
    residual_q: str
    text_tokens: tuple[str, ...]
    exact_id: UUID | None


def parse_global_search_query(raw: str) -> GlobalSearchParts:
    """Extract kind selectors from ``raw`` and keep the rest for per-kind parsers.

    Pure kind words (``txn``, ``item``, ``po``…) are consumed. Hint words
    (``consume``, ``medical``, ``approved``…) narrow kinds *and* stay in the
    residual so the specialised parser can act on them. An exact UUID is kept
    in the residual and also surfaced for id lookups.
    """
    tokens = split_search_tokens(raw)
    if not tokens:
        return GlobalSearchParts(kinds=(), residual_q="", text_tokens=(), exact_id=None)

    kinds: set[str] = set()
    residual: list[str] = []
    text_tokens: list[str] = []
    exact_id: UUID | None = None

    for token in tokens:
        lower = token.lower()
        parsed_id = parse_uuid_token(token)
        if parsed_id is not None:
            exact_id = parsed_id
            residual.append(token)
            continue
        pure = _PURE_KIND_ALIASES.get(lower)
        if pure is not None:
            kinds.update(pure)
            continue
        hint = _HINT_KIND_ALIASES.get(lower)
        if hint is not None:
            kinds.update(hint)
            residual.append(token)
            continue
        residual.append(token)
        text_tokens.append(token)

    return GlobalSearchParts(
        kinds=tuple(sorted(kinds)),
        residual_q=" ".join(residual),
        text_tokens=tuple(text_tokens),
        exact_id=exact_id,
    )
