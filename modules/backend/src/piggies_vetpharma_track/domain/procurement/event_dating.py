"""Default event time for purchase-order confirm/receive actions.

When the caller gives no explicit time and the order has an invoice (purchase) date,
confirmation and receipt are dated to that day (noon UTC, never in the future) so
Balance and purchasing charts follow when the purchase was made rather than when the
order was uploaded or approved. Orders without an invoice date use ``now``.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time

# Receipt-backed purchase orders use the source PDF's SHA-256 as ``po_number``.
_RECEIPT_PO_NUMBER = re.compile(r"[a-f0-9]{64}")
_INVOICE_DAY_NOON = time(12, 0)


def is_receipt_backed_po_number(po_number: str) -> bool:
    """True when ``po_number`` is a receipt PDF digest (an order drafted from a receipt)."""
    return _RECEIPT_PO_NUMBER.fullmatch(po_number) is not None


def default_order_event_time(
    *,
    po_number: str,
    invoice_date: date | None,
    now: datetime | None = None,
) -> datetime:
    """Return invoice date (noon UTC) when set; else ``now`` (UTC).

    ``po_number`` is kept for call-site context; dating uses ``invoice_date`` whenever set.

    Never later than ``now``: an invoice dated today still resolves to the present moment.
    """
    _ = po_number
    clock = now or datetime.now(tz=UTC)
    if invoice_date is None:
        return clock
    return min(datetime.combine(invoice_date, _INVOICE_DAY_NOON, tzinfo=UTC), clock)
