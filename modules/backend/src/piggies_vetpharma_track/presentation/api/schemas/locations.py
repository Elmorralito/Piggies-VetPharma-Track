"""HTTP schemas for location hierarchy (FR-1.3)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class CreateSiteRequest(BaseModel):
    """POST /api/v1/locations/sites body."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    production_stage_id: UUID | None = None
    feed_storage_mode: str = Field(default="both", min_length=1, max_length=16)


class CreateBarnRequest(BaseModel):
    """POST /api/v1/locations/barns body."""

    model_config = ConfigDict(extra="forbid")

    site_id: UUID
    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    production_stage_id: UUID | None = None
    feed_storage_mode: str | None = Field(default=None, min_length=1, max_length=16)


class CreatePenRequest(BaseModel):
    """POST /api/v1/locations/pens body."""

    model_config = ConfigDict(extra="forbid")

    barn_id: UUID
    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    production_stage_id: UUID | None = None


class CreateBinRequest(BaseModel):
    """POST /api/v1/locations/bins body."""

    model_config = ConfigDict(extra="forbid")

    pen_id: UUID
    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    capacity_quantity: Decimal | None = None
    capacity_uom: str | None = Field(default=None, max_length=32)
    production_stage_id: UUID | None = None
    storage_kind: str = Field(default="general", min_length=1, max_length=32)


class UpdateSiteRequest(BaseModel):
    """PATCH /api/v1/locations/sites/{site_id} body."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    timezone: str = Field(min_length=1, max_length=64)
    country_code: str | None = Field(default=None, min_length=2, max_length=2)
    production_stage_id: UUID | None = None
    feed_storage_mode: str | None = Field(default=None, min_length=1, max_length=16)


class UpdateBarnRequest(BaseModel):
    """PATCH /api/v1/locations/barns/{barn_id} body."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    production_stage_id: UUID | None = None
    feed_storage_mode: str | None = Field(default=None, min_length=1, max_length=16)


class UpdatePenRequest(BaseModel):
    """PATCH /api/v1/locations/pens/{pen_id} body."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    production_stage_id: UUID | None = None


class UpdateBinRequest(BaseModel):
    """PATCH /api/v1/locations/bins/{bin_id} body."""

    model_config = ConfigDict(extra="forbid")

    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)
    capacity_quantity: Decimal | None = None
    capacity_uom: str | None = Field(default=None, max_length=32)
    production_stage_id: UUID | None = None
    storage_kind: str | None = Field(default=None, min_length=1, max_length=32)


class BinResponse(BaseModel):
    """Bin node in tree / write responses."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    capacity_quantity: Decimal | None
    capacity_uom: str | None
    is_active: bool
    storage_kind: str = "general"
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


class PenResponse(BaseModel):
    """Pen node with optional nested bins."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    is_active: bool
    bins: list[BinResponse] = Field(default_factory=list)
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


class BarnResponse(BaseModel):
    """Barn node with optional nested pens."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    is_active: bool
    pens: list[PenResponse] = Field(default_factory=list)
    feed_storage_mode: str | None = None
    feed_storage_mode_inherited: bool = True
    effective_feed_storage_mode: str = "both"
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


class SiteResponse(BaseModel):
    """Site node with optional nested barns."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    timezone: str
    country_code: str | None = None
    is_active: bool
    barns: list[BarnResponse] = Field(default_factory=list)
    feed_storage_mode: str = "both"
    created_at: datetime | None = None
    author_email: str | None = None
    author_display_name: str | None = None
    production_stage_id: UUID | None = None
    production_stage_inherited: bool = False
    effective_production_stage_id: UUID | None = None
    production_stage_code: str | None = None
    production_stage_name: str | None = None
    production_stage_name_es: str | None = None
    production_stage_applies_to_all: bool = False


class LocationTreeResponse(BaseModel):
    """GET /api/v1/locations/tree response."""

    model_config = ConfigDict(extra="forbid")

    sites: list[SiteResponse]
