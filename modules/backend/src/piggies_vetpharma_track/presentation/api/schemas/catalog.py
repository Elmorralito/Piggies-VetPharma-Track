"""Catalog list and write schemas (FR-2.1–2.4 / FR-9.3)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class MedicalProductAttributesBody(BaseModel):
    """Medical subtype fields for create."""

    model_config = ConfigDict(extra="forbid")

    requires_vfd: bool
    withdrawal_days: int = Field(ge=0)
    storage_condition: str = Field(min_length=1, max_length=64)
    controlled_schedule: str | None = Field(default=None, max_length=64)


class CreateInventoryItemRequestBody(BaseModel):
    """POST /api/v1/items body."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=255)
    item_class: str = Field(min_length=1, max_length=64)
    base_uom: str = Field(min_length=1, max_length=32)
    medical: MedicalProductAttributesBody | None = None


class MedicalProductAttributesResponse(BaseModel):
    requires_vfd: bool
    withdrawal_days: int
    storage_condition: str
    controlled_schedule: str | None = None


class InventoryItemResponse(BaseModel):
    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool


class InventoryItemDetailResponse(InventoryItemResponse):
    medical: MedicalProductAttributesResponse | None = None
    is_feed_ingredient: bool = False


class InventoryItemListResponse(BaseModel):
    items: list[InventoryItemResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
