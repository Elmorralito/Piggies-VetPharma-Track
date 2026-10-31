"""Production-stage admin and read models."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProductionStageResponse(BaseModel):
    """One production stage."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    name_es: str | None = None
    applies_to_all: bool
    sort_order: int
    is_active: bool


class ProductionStageListResponse(BaseModel):
    """GET production stages."""

    model_config = ConfigDict(extra="forbid")

    items: list[ProductionStageResponse]


class CreateProductionStageRequestBody(BaseModel):
    """POST /api/v1/admin/production-stages body."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)
    applies_to_all: bool = False


class PatchProductionStageRequestBody(BaseModel):
    """PATCH /api/v1/admin/production-stages/{stage_id} body."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)
    is_active: bool | None = None
    applies_to_all: bool | None = None
