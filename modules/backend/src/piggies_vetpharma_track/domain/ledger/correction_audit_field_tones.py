"""Tenant-configurable tones for correction-audit field chips."""

from __future__ import annotations

from collections.abc import Mapping

from piggies_vetpharma_track.domain.procurement.receipt_status_tones import RECEIPT_STATUS_TONES

CORRECTION_AUDIT_FIELDS: tuple[str, ...] = (
    "cancelled_at",
    "lines_cancelled",
    "lines_restored",
    "unit_cost",
    "currency",
    "qty_uom",
    "qty_ordered",
    "item_id",
    "cancel_line",
    "destination_site_id",
    "supplier_id",
    "invoice_date",
    "supplier_invoice_ref",
    "receipt_import_synced",
    "quantity",
    "destination_bin_id",
    "initiated_at",
    "completed_at",
)

DEFAULT_CORRECTION_AUDIT_FIELD_TONES: dict[str, str] = {
    "cancelled_at": "danger",
    "lines_cancelled": "warn",
    "lines_restored": "ok",
    "unit_cost": "info",
    "currency": "info",
    "qty_uom": "teal",
    "qty_ordered": "teal",
    "item_id": "teal",
    "cancel_line": "danger",
    "destination_site_id": "info",
    "supplier_id": "info",
    "invoice_date": "neutral",
    "supplier_invoice_ref": "neutral",
    "receipt_import_synced": "teal",
    "quantity": "teal",
    "destination_bin_id": "info",
    "initiated_at": "neutral",
    "completed_at": "ok",
}


def normalize_correction_audit_field_tones(value: object) -> dict[str, str]:
    """Return a full field→tone map. Unknown keys/tones raise ``ValueError``."""
    if value is None:
        return dict(DEFAULT_CORRECTION_AUDIT_FIELD_TONES)
    if not isinstance(value, Mapping):
        raise ValueError("correction_audit_field_tones must be an object of field to tone")
    cleaned: dict[str, str] = dict(DEFAULT_CORRECTION_AUDIT_FIELD_TONES)
    for raw_field, raw_tone in value.items():
        if not isinstance(raw_field, str) or not isinstance(raw_tone, str):
            raise ValueError("correction_audit_field_tones keys and values must be strings")
        field = raw_field.strip()
        tone = raw_tone.strip()
        if field not in CORRECTION_AUDIT_FIELDS:
            raise ValueError(f"unknown correction audit field: {field or '(empty)'}")
        if tone not in RECEIPT_STATUS_TONES:
            raise ValueError(f"tone for {field} must be one of {', '.join(RECEIPT_STATUS_TONES)}")
        cleaned[field] = tone
    return cleaned
