"""Unit tests for free-text catalog/stock search parsing."""

from __future__ import annotations

from uuid import uuid4

from piggies_vetpharma_track.domain.catalog import (
    ITEM_CLASS_FEED_INGREDIENT,
    ITEM_CLASS_MEDICAL_PRODUCT,
    ITEM_CLASS_SUPPLY,
    item_classes_for_token,
    parse_catalog_search_query,
)


def test_parse_extracts_class_aliases_and_keeps_tokens() -> None:
    classes, tokens, exact = parse_catalog_search_query("medical Amox Jordan")
    assert ITEM_CLASS_MEDICAL_PRODUCT in classes
    # Class words stay in the text tokens so adapters can OR class/text.
    assert tokens == ("medical", "Amox", "Jordan")
    assert exact is None


def test_parse_feed_and_supply_aliases() -> None:
    classes, tokens, _ = parse_catalog_search_query("feed supply grower")
    assert ITEM_CLASS_FEED_INGREDIENT in classes
    assert ITEM_CLASS_SUPPLY in classes
    assert tokens == ("feed", "supply", "grower")


def test_item_classes_for_token() -> None:
    assert item_classes_for_token("Feed") == frozenset({ITEM_CLASS_FEED_INGREDIENT})
    assert item_classes_for_token("supervised") == frozenset({"supervised_supply"})
    assert item_classes_for_token("grower") is None


def test_parse_exact_uuid() -> None:
    item_id = uuid4()
    classes, tokens, exact = parse_catalog_search_query(str(item_id))
    assert classes == ()
    assert tokens == ()
    assert exact == item_id
