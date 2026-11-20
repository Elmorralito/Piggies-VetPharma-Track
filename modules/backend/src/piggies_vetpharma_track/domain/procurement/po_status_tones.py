"""Tenant-configurable tones for purchase-order header statuses."""

from __future__ import annotations

from collections.abc import Mapping

from piggies_vetpharma_track.domain.procurement.receipt_status_tones import RECEIPT_STATUS_TONES

PO_HEADER_STATUSES: tuple[str, ...] = (
    "DRAFT",
    "CONFIRMED",
    "PARTIALLY_RECEIVED",
    "FULLY_RECEIVED",
    "CANCELLED",
)

DEFAULT_PO_STATUS_TONES: dict[str, str] = {
    "DRAFT": "warn",
    "CONFIRMED": "info",
    "PARTIALLY_RECEIVED": "teal",
    "FULLY_RECEIVED": "ok",
    "CANCELLED": "neutral",
}


def normalize_po_status_tones(value: object) -> dict[str, str]:
    """Return a full status→tone map. Unknown keys/tones raise ``ValueError``."""
    if value is None:
        return dict(DEFAULT_PO_STATUS_TONES)
    if not isinstance(value, Mapping):
        raise ValueError("po_status_tones must be an object of status to tone")
    cleaned: dict[str, str] = dict(DEFAULT_PO_STATUS_TONES)
    for raw_status, raw_tone in value.items():
        if not isinstance(raw_status, str) or not isinstance(raw_tone, str):
            raise ValueError("po_status_tones keys and values must be strings")
        status = raw_status.strip()
        tone = raw_tone.strip()
        if status not in PO_HEADER_STATUSES:
            raise ValueError(f"unknown purchase order status: {status or '(empty)'}")
        if tone not in RECEIPT_STATUS_TONES:
            raise ValueError(f"tone for {status} must be one of {', '.join(RECEIPT_STATUS_TONES)}")
        cleaned[status] = tone
    return cleaned
