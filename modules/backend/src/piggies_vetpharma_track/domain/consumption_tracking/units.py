"""Put purchase-order quantities in the item's base unit so they compare with ledger quantities.

A PO line is written in the supplier's unit (a ``sack``), while receipts and consumption are
ledger entries in the item's ``base_uom`` (``kg``). Charting one beside the other without this
conversion understates orders by the sack weight (10x for a 10 kg sack, 25x for a 25 kg sack).
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal

from piggies_vetpharma_track.domain.feed_mill.weight import MASS_TO_KG, SACK_UOM_CODE, VOLUME_TO_L

_ONE = Decimal(1)


def line_to_base_factor(
    *,
    line_uom: str,
    base_uom: str,
    sack_weight: Decimal | None = None,
    conversions: Mapping[tuple[str, str], Decimal] | None = None,
) -> Decimal:
    """Factor turning a quantity in ``line_uom`` into ``base_uom``, same rules as receiving.

    Order of precedence: same unit, the item's sack weight, a catalog conversion, then exact
    mass/volume constants. A unit that cannot be converted keeps factor 1: a chart must still
    render, and the receiving path is where an unconvertible unit is rejected.
    """
    source, target = line_uom.strip(), base_uom.strip()
    if source == target:
        return _ONE
    if source == SACK_UOM_CODE and sack_weight is not None and sack_weight > 0:
        return sack_weight
    if conversions is not None and (source, target) in conversions:
        return conversions[(source, target)]
    if source in MASS_TO_KG and target in MASS_TO_KG:
        return MASS_TO_KG[source] / MASS_TO_KG[target]
    if source in VOLUME_TO_L and target in VOLUME_TO_L:
        return VOLUME_TO_L[source] / VOLUME_TO_L[target]
    return _ONE
