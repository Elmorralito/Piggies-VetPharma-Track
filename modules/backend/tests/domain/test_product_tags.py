"""Reference-product tag normalization."""

from __future__ import annotations

import pytest

from piggies_vetpharma_track.domain.catalog.tags import (
    MAX_PRODUCT_TAGS,
    normalize_product_tags,
    normalize_tag,
)


def test_normalize_tag_collapses_whitespace_and_case() -> None:
    assert normalize_tag("  AntiBiotic  ") == "antibiotic"
    assert normalize_tag("  farrowing   sow ") == "farrowing sow"
    assert normalize_tag("   ") is None


def test_normalize_tag_rejects_overlong() -> None:
    with pytest.raises(ValueError, match="64"):
        normalize_tag("x" * 65)


def test_normalize_product_tags_dedupes_and_skips_blank() -> None:
    assert normalize_product_tags(["A", " a ", "", "B", "a"]) == ["a", "b"]
    assert normalize_product_tags([]) == []
    assert normalize_product_tags(None) is None


def test_normalize_product_tags_rejects_too_many() -> None:
    with pytest.raises(ValueError, match=str(MAX_PRODUCT_TAGS)):
        normalize_product_tags([f"t{i}" for i in range(MAX_PRODUCT_TAGS + 1)])
