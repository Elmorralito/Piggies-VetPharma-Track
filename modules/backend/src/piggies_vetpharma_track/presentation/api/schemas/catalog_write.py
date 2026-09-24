"""Extended catalog schemas for get/create/deactivate."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class MedicalProductBody(BaseModel):
    """class MedicalProductBody."""

    model_config = ConfigDict(extra="forbid")

    requires_vfd: bool
    withdrawal_days: int = Field(ge=0)
    storage_condition: str
    controlled_schedule: str | None = None


class CreateInventoryItemRequestBody(BaseModel):
    """class CreateInventoryItemRequestBody."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    item_class: str = Field(min_length=1, max_length=32)
    base_uom: str = Field(min_length=1, max_length=32)
    medical: MedicalProductBody | None = None


class MedicalProductResponse(BaseModel):
    """class MedicalProductResponse."""

    requires_vfd: bool
    withdrawal_days: int
    storage_condition: str
    controlled_schedule: str | None = None


class InventoryItemDetailResponse(BaseModel):
    """class InventoryItemDetailResponse."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool
    medical: MedicalProductResponse | None = None
    is_feed_ingredient: bool = False
    requires_vfd: bool | None = None
