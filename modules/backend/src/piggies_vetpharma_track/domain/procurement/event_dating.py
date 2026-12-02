"""Default event time for purchase-order confirm/receive actions.

A purchase order drafted from a supplier receipt records a purchase that already
happened. When the caller gives no explicit time, its confirmation and receipt are
dated by the invoice date, so stock history follows when the purchase was made rather
than when the receipt was uploaded or approved.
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
    """Return the invoice date (noon UTC) for receipt-backed orders, else ``now`` (UTC).

    Never later than ``now``: an invoice dated today still resolves to the present moment.
    """
    clock = now or datetime.now(tz=UTC)
    if invoice_date is None or not is_receipt_backed_po_number(po_number):
        return clock
    return min(datetime.combine(invoice_date, _INVOICE_DAY_NOON, tzinfo=UTC), clock)
