"""Canonical inventory item classes (FR-2.1).

``item_class`` is immutable after create. Reclassification is deactivate the
existing item and create a new one with the correct class and subtype row.

``supervised_supply`` is a supply that may carry an active ingredient and
optional VFD flag without the full ``medical_product`` subtype / withdrawal
block.
"""

from __future__ import annotations

ITEM_CLASS_FEED_INGREDIENT = "feed_ingredient"
ITEM_CLASS_MEDICAL_PRODUCT = "medical_product"
ITEM_CLASS_SUPPLY = "supply"
ITEM_CLASS_SUPERVISED_SUPPLY = "supervised_supply"

ITEM_CLASSES: frozenset[str] = frozenset(
    {
        ITEM_CLASS_FEED_INGREDIENT,
        ITEM_CLASS_MEDICAL_PRODUCT,
        ITEM_CLASS_SUPPLY,
        ITEM_CLASS_SUPERVISED_SUPPLY,
    }
)
