"""Catalog list schemas (FR-2.4 / FR-9.3)."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class InventoryItemResponse(BaseModel):
    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool


class InventoryItemListResponse(BaseModel):
    items: list[InventoryItemResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
