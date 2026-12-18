"""Receipt-backed purchase orders default their event time to the invoice date."""

from __future__ import annotations

from datetime import UTC, date, datetime

from piggies_vetpharma_track.domain.procurement.event_dating import (
    default_order_event_time,
    is_receipt_backed_po_number,
)

_SHA256 = "a" * 64
_NOW = datetime(2026, 12, 2, 9, 30, tzinfo=UTC)


def test_receipt_digest_is_receipt_backed() -> None:
    assert is_receipt_backed_po_number(_SHA256)


def test_manual_po_number_is_not_receipt_backed() -> None:
    assert not is_receipt_backed_po_number("PO-0001")
    assert not is_receipt_backed_po_number("A" * 64)
    assert not is_receipt_backed_po_number("a" * 63)


def test_receipt_backed_order_uses_invoice_date() -> None:
    result = default_order_event_time(po_number=_SHA256, invoice_date=date(2026, 6, 13), now=_NOW)
    assert result == datetime(2026, 6, 13, 12, 0, tzinfo=UTC)


def test_invoice_date_today_never_lands_in_the_future() -> None:
    result = default_order_event_time(po_number=_SHA256, invoice_date=_NOW.date(), now=_NOW)
    assert result == _NOW


def test_receipt_backed_order_without_invoice_date_uses_now() -> None:
    assert default_order_event_time(po_number=_SHA256, invoice_date=None, now=_NOW) == _NOW


def test_manual_order_uses_invoice_date_when_set() -> None:
    result = default_order_event_time(po_number="PO-0001", invoice_date=date(2026, 6, 13), now=_NOW)
    assert result == datetime(2026, 6, 13, 12, 0, tzinfo=UTC)


def test_order_without_invoice_date_uses_now() -> None:
    assert default_order_event_time(po_number="PO-0001", invoice_date=None, now=_NOW) == _NOW
