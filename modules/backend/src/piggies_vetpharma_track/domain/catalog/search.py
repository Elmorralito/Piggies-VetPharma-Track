"""Parse free-text catalog/stock search into item-class hints and tokens."""

from __future__ import annotations

from uuid import UUID

from piggies_vetpharma_track.domain.catalog.item_class import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPERVISED_SUPPLY,
    ITEM_CLASS_SUPPLY,
)
from piggies_vetpharma_track.domain.search import parse_uuid_token, split_search_tokens

_ITEM_CLASS_ALIASES: dict[str, frozenset[str]] = {
    "medical": frozenset({ITEM_CLASS_MEDICAL_PRODUCT}),
    "med": frozenset({ITEM_CLASS_MEDICAL_PRODUCT}),
    "medicine": frozenset({ITEM_CLASS_MEDICAL_PRODUCT}),
    "vfd": frozenset({ITEM_CLASS_MEDICAL_PRODUCT, ITEM_CLASS_SUPERVISED_SUPPLY}),
    "drug": frozenset({ITEM_CLASS_MEDICAL_PRODUCT}),
    "feed": frozenset({ITEM_CLASS_FEED_INGREDIENT}),
    "ingredient": frozenset({ITEM_CLASS_FEED_INGREDIENT}),
    "feed_ingredient": frozenset({ITEM_CLASS_FEED_INGREDIENT}),
    "supply": frozenset({ITEM_CLASS_SUPPLY}),
    "supplies": frozenset({ITEM_CLASS_SUPPLY}),
    "supervised": frozenset({ITEM_CLASS_SUPERVISED_SUPPLY}),
    "supervised_supply": frozenset({ITEM_CLASS_SUPERVISED_SUPPLY}),
}


def item_classes_for_token(token: str) -> frozenset[str] | None:
    """Return the item classes a token hints at, or ``None`` for plain text.

    Hint words such as ``feed`` are also legitimate product words ("Grower
    feed"), so callers should match them as *either* a class or free text.
    """
    return _ITEM_CLASS_ALIASES.get(token.lower())


def parse_catalog_search_query(raw: str) -> tuple[tuple[str, ...], tuple[str, ...], UUID | None]:
    """Split ``raw`` into (item_classes, text_tokens, exact_item_id).

    Class-hint tokens are reported in ``item_classes`` *and* kept in
    ``text_tokens`` so adapters can OR the two interpretations.
    """
    tokens = split_search_tokens(raw)
    if not tokens:
        return (), (), None

    item_classes: set[str] = set()
    text_tokens: list[str] = []
    exact_id: UUID | None = None

    for token in tokens:
        parsed_id = parse_uuid_token(token)
        if parsed_id is not None:
            exact_id = parsed_id
            continue
        aliases = item_classes_for_token(token)
        if aliases is not None:
            item_classes.update(aliases)
        text_tokens.append(token)

    return tuple(sorted(item_classes)), tuple(text_tokens), exact_id
