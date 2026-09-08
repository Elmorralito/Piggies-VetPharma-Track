"""Canonical inventory item classes (FR-2.1).

``item_class`` is immutable after create. Reclassification is deactivate the
existing item and create a new one with the correct class and subtype row.
"""

from __future__ import annotations

ITEM_CLASS_FEED_INGREDIENT = "feed_ingredient"
ITEM_CLASS_MEDICAL_PRODUCT = "medical_product"
ITEM_CLASS_SUPPLY = "supply"

ITEM_CLASSES: frozenset[str] = frozenset(
    {
        ITEM_CLASS_FEED_INGREDIENT,
        ITEM_CLASS_MEDICAL_PRODUCT,
        ITEM_CLASS_SUPPLY,
    }
)
