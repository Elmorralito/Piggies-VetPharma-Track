"""Tenant UoM type compatibility rules."""

from __future__ import annotations

from uuid import UUID

from piggies_vetpharma_track.domain.catalog.errors import UomTypeMismatchError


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
