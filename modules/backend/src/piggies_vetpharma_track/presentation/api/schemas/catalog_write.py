"""Extended catalog schemas for get/create/deactivate."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class MedicalProductBody(BaseModel):
    """Medical attributes (VFD, withdrawal, storage) for a new inventory item."""

    model_config = ConfigDict(extra="forbid")

    requires_vfd: bool
    withdrawal_days: int = Field(ge=0)
    storage_condition: str
    controlled_schedule: str | None = None


class CreateInventoryItemRequestBody(BaseModel):
    """Inventory item create body with optional medical attributes."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    item_class: str = Field(min_length=1, max_length=32)
    base_uom: str = Field(min_length=1, max_length=32)
    medical: MedicalProductBody | None = None


class MedicalProductResponse(BaseModel):
    """Medical attributes of an inventory item."""

    requires_vfd: bool
    withdrawal_days: int
    storage_condition: str
    controlled_schedule: str | None = None


class InventoryItemDetailResponse(BaseModel):
    """Inventory item with medical and feed-ingredient attributes."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool
    medical: MedicalProductResponse | None = None
    is_feed_ingredient: bool = False
    requires_vfd: bool | None = None
