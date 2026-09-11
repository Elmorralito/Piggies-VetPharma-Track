"""Inventory lot vocabulary and medical expiry rules (FR-3.2)."""

from __future__ import annotations

from datetime import date

from piggies_vetpharma_track.domain.catalog.item_class import ITEM_CLASS_MEDICAL_PRODUCT
from piggies_vetpharma_track.domain.lots.errors import MedicalLotExpiryRequiredError


def require_medical_lot_expiry(*, item_class: str, expiry_date: date | None) -> None:
    """Medical-product lots must carry ``expiry_date`` at receipt (FR-3.2)."""
    if item_class != ITEM_CLASS_MEDICAL_PRODUCT:
        return
    if expiry_date is None:
        raise MedicalLotExpiryRequiredError()
