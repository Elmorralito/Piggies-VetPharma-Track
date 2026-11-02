"""Tenant UoM type compatibility rules and label helpers."""

from __future__ import annotations

from uuid import UUID

from piggies_vetpharma_track.domain.catalog.errors import InvalidUomLabelError, UomTypeMismatchError

_NAME_MAX = 128


def prepare_uom_name(value: str) -> str:
    """Blank or oversized default names are rejected."""
    name = value.strip()
    if not name or len(name) > _NAME_MAX:
        raise InvalidUomLabelError("UoM name is not valid")
    return name


def prepare_uom_name_es(value: str | None) -> str | None:
    """Optional Spanish display label. Blank clears to NULL."""
    if value is None:
        return None
    name = value.strip()
    if not name:
        return None
    if len(name) > _NAME_MAX:
        raise InvalidUomLabelError("UoM Spanish name is not valid")
    return name


def assert_same_uom_type(
    *,
    base_uom: str,
    quantity_uom: str,
    base_type_id: UUID,
    quantity_type_id: UUID,
) -> None:
    """Require quantity UoM to share the item base UdM's unit type."""
    if base_type_id != quantity_type_id:
        raise UomTypeMismatchError(
            details={
                "base_uom": base_uom,
                "quantity_uom": quantity_uom,
                "base_type_id": str(base_type_id),
                "quantity_type_id": str(quantity_type_id),
            },
        )
