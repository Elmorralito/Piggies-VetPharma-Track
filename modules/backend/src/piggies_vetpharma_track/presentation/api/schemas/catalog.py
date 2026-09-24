"""Catalog list and write schemas (FR-2.1–2.4 / FR-9.3)."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class MedicalProductAttributesBody(BaseModel):
    """Medical subtype fields for reference product create."""

    model_config = ConfigDict(extra="forbid")

    requires_vfd: bool
    withdrawal_days: int = Field(ge=0)
    storage_condition: str = Field(min_length=1, max_length=64)
    controlled_schedule: str | None = Field(default=None, max_length=64)
    active_ingredient: str | None = Field(default=None, max_length=255)


class CreateReferenceProductRequestBody(BaseModel):
    """POST /api/v1/products body — canonical product identity."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    item_class: str = Field(min_length=1, max_length=64)
    base_uom: str = Field(min_length=1, max_length=32)
    presentation: str | None = Field(default=None, max_length=64)
    stage_applicability: str | None = Field(default=None, max_length=16)
    medical: MedicalProductAttributesBody | None = None


class CreateInventoryItemRequestBody(BaseModel):
    """POST /api/v1/items body — supplier offer / stockable SKU."""

    model_config = ConfigDict(extra="forbid")

    reference_product_id: UUID
    code: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=255)
    supplier_sku: str | None = Field(default=None, max_length=64)
    supplier_id: UUID | None = None
    unit_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)

    @model_validator(mode="after")
    def normalize_and_validate(self) -> CreateInventoryItemRequestBody:
        """Trim code/name, uppercase currency, and require unit_price and currency together."""
        code = (self.code or "").strip() or None
        name = (self.name or "").strip() or None
        price_set = self.unit_price is not None
        currency = (self.currency or "").strip().upper() or None
        if price_set != (currency is not None):
            raise ValueError("unit_price and currency must both be set or both omitted")
        if currency is not None and (len(currency) != 3 or not currency.isalpha()):
            raise ValueError("currency must be a 3-letter ISO-4217 code")
        return self.model_copy(update={"code": code, "name": name, "currency": currency})


class MedicalProductAttributesResponse(BaseModel):
    """Medical attributes (VFD, withdrawal, storage, active ingredient) of a product."""

    requires_vfd: bool
    withdrawal_days: int
    storage_condition: str
    controlled_schedule: str | None = None
    active_ingredient: str | None = None


class ReferenceProductResponse(BaseModel):
    """Canonical reference product in the tenant catalog."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool
    presentation: str | None = None
    stage_applicability: str | None = None
    medical: MedicalProductAttributesResponse | None = None


class ReferenceProductListResponse(BaseModel):
    """Cursor-paginated page of reference products."""

    items: list[ReferenceProductResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)


class InventoryItemResponse(BaseModel):
    """Inventory item (supplier SKU) linked to a reference product."""

    id: UUID
    code: str
    name: str
    item_class: str
    base_uom: str
    is_active: bool
    presentation: str | None = None
    stage_applicability: str | None = None
    supplier_sku: str | None = None
    supplier_id: UUID | None = None
    unit_price: Decimal | None = None
    currency: str | None = None
    reference_product_id: UUID | None = None


class InventoryItemDetailResponse(InventoryItemResponse):
    """Inventory item with medical and feed-ingredient attributes."""

    medical: MedicalProductAttributesResponse | None = None
    is_feed_ingredient: bool = False


class InventoryItemListResponse(BaseModel):
    """Cursor-paginated page of inventory items."""

    items: list[InventoryItemResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
