"""Catalog list and write schemas (FR-2.1–2.4 / FR-9.3)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from piggies_vetpharma_track.domain.catalog.tags import normalize_product_tags
from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class MedicalProductAttributesBody(BaseModel):
    """Medical / supervised attributes for reference product create/update.

    ``medical_product`` requires ``withdrawal_days`` and ``storage_condition``.
    ``supervised_supply`` only uses ``requires_vfd`` and optional
    ``active_ingredient`` (other fields must be omitted).
    """

    model_config = ConfigDict(extra="forbid")

    requires_vfd: bool = False
    withdrawal_days: int | None = Field(default=None, ge=0)
    storage_condition: str | None = Field(default=None, max_length=64)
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
    characteristics: str | None = Field(default=None, max_length=2000)
    how_to_apply: str | None = Field(default=None, max_length=2000)
    warnings: str | None = Field(default=None, max_length=2000)
    bulk_density: Decimal | None = Field(default=None, gt=0)
    medical: MedicalProductAttributesBody | None = None
    tags: list[str] | None = None

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, value: list[str] | None) -> list[str] | None:
        """Normalize / dedupe tags; reject over-limit values."""
        try:
            return normalize_product_tags(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc


class UpdateReferenceProductRequestBody(BaseModel):
    """PATCH /api/v1/products/{id} — mutable fields only."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    presentation: str | None = Field(default=None, max_length=64)
    clear_presentation: bool = False
    stage_applicability: str | None = Field(default=None, max_length=16)
    clear_stage_applicability: bool = False
    characteristics: str | None = Field(default=None, max_length=2000)
    clear_characteristics: bool = False
    how_to_apply: str | None = Field(default=None, max_length=2000)
    clear_how_to_apply: bool = False
    warnings: str | None = Field(default=None, max_length=2000)
    clear_warnings: bool = False
    bulk_density: Decimal | None = Field(default=None, gt=0)
    clear_bulk_density: bool = False
    medical: MedicalProductAttributesBody | None = None
    is_active: bool | None = None
    tags: list[str] | None = None

    @field_validator("tags")
    @classmethod
    def normalize_tags(cls, value: list[str] | None) -> list[str] | None:
        """Normalize / dedupe tags; reject over-limit values."""
        try:
            return normalize_product_tags(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc

    @model_validator(mode="after")
    def require_at_least_one_change(self) -> UpdateReferenceProductRequestBody:
        """Reject empty patches."""
        touched = any(
            (
                self.name is not None,
                self.presentation is not None,
                self.clear_presentation,
                self.stage_applicability is not None,
                self.clear_stage_applicability,
                self.characteristics is not None,
                self.clear_characteristics,
                self.how_to_apply is not None,
                self.clear_how_to_apply,
                self.warnings is not None,
                self.clear_warnings,
                self.bulk_density is not None,
                self.clear_bulk_density,
                self.medical is not None,
                self.is_active is not None,
                self.tags is not None,
            )
        )
        if not touched:
            raise ValueError("Provide at least one field to update")
        return self


class CreateInventoryItemRequestBody(BaseModel):
    """POST /api/v1/items body — supplier offer / stockable SKU."""

    model_config = ConfigDict(extra="forbid")

    reference_product_id: UUID
    code: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=255)
    presentation: str | None = Field(default=None, max_length=64)
    supplier_sku: str | None = Field(default=None, max_length=64)
    supplier_id: UUID | None = None
    unit_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    sack_weight: Decimal | None = Field(default=None, gt=0)
    iva_percent: Decimal | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def normalize_and_validate(self) -> CreateInventoryItemRequestBody:
        """Trim code/name/presentation, uppercase currency, and require unit_price and currency together."""
        code = (self.code or "").strip() or None
        name = (self.name or "").strip() or None
        presentation = (self.presentation or "").strip() or None
        price_set = self.unit_price is not None
        currency = (self.currency or "").strip().upper() or None
        if price_set != (currency is not None):
            raise ValueError("unit_price and currency must both be set or both omitted")
        if currency is not None and (len(currency) != 3 or not currency.isalpha()):
            raise ValueError("currency must be a 3-letter ISO-4217 code")
        return self.model_copy(
            update={"code": code, "name": name, "presentation": presentation, "currency": currency},
        )


class UpdateInventoryItemRequestBody(BaseModel):
    """PATCH /api/v1/items/{id} — mutable attributes on an inventory item."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    presentation: str | None = Field(default=None, max_length=64)
    clear_presentation: bool = False
    supplier_sku: str | None = Field(default=None, max_length=64)
    clear_supplier_sku: bool = False
    unit_price: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    clear_price: bool = False
    iva_percent: Decimal | None = Field(default=None, ge=0, le=100)
    clear_iva_percent: bool = False
    sack_weight: Decimal | None = Field(default=None, gt=0)
    clear_sack_weight: bool = False
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_fields(self) -> UpdateInventoryItemRequestBody:
        """Trim text, enforce price/currency pairing, and reject empty patches."""
        name = (self.name or "").strip() or None if self.name is not None else None
        if self.name is not None and name is None:
            raise ValueError("name cannot be blank")
        presentation = (self.presentation or "").strip() or None
        supplier_sku = (self.supplier_sku or "").strip() or None
        currency = (self.currency or "").strip().upper() or None
        if not self.clear_price and ((self.unit_price is not None) != (currency is not None)):
            raise ValueError("unit_price and currency must both be set or both omitted")
        if currency is not None and (len(currency) != 3 or not currency.isalpha()):
            raise ValueError("currency must be a 3-letter ISO-4217 code")
        touched = any(
            (
                name is not None,
                presentation is not None,
                self.clear_presentation,
                supplier_sku is not None,
                self.clear_supplier_sku,
                self.unit_price is not None,
                self.clear_price,
                self.iva_percent is not None,
                self.clear_iva_percent,
                self.sack_weight is not None,
                self.clear_sack_weight,
                self.is_active is not None,
            )
        )
        if not touched:
            raise ValueError("Provide at least one field to update")
        return self.model_copy(
            update={
                "name": name,
                "presentation": presentation,
                "supplier_sku": supplier_sku,
                "currency": currency,
            },
        )


class MedicalProductAttributesResponse(BaseModel):
    """Medical / supervised attributes (VFD, withdrawal, storage, active ingredient)."""

    requires_vfd: bool
    withdrawal_days: int | None = None
    storage_condition: str | None = None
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
    characteristics: str | None = None
    how_to_apply: str | None = None
    warnings: str | None = None
    bulk_density: Decimal | None = None
    medical: MedicalProductAttributesResponse | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ReferenceProductListResponse(BaseModel):
    """Cursor-paginated page of reference products."""

    items: list[ReferenceProductResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)


class ReferenceProductTagListResponse(BaseModel):
    """Distinct normalized product tags belonging to the caller tenant."""

    tags: list[str] = Field(default_factory=list)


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
    iva_percent: Decimal | None = None
    reference_product_id: UUID | None = None
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None
    tags: list[str] = Field(default_factory=list)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None


class InventoryItemDetailResponse(InventoryItemResponse):
    """Inventory item with medical and feed-ingredient attributes."""

    medical: MedicalProductAttributesResponse | None = None
    is_feed_ingredient: bool = False
    sack_weight: Decimal | None = None
    bulk_density: Decimal | None = None


class InventoryItemListResponse(BaseModel):
    """Cursor-paginated page of inventory items."""

    items: list[InventoryItemResponse]
    next_cursor: str | None = None
    limit: int = Field(ge=1, le=200)
