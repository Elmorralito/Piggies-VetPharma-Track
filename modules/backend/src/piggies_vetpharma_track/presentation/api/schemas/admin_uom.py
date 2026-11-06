"""HTTP schemas for tenant UoM catalog."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UomTypeResponse(BaseModel):
    """Unit-of-measure type (e.g. mass, volume)."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    name_es: str | None = None
    is_active: bool


class UomUnitResponse(BaseModel):
    """Unit of measure within a UoM type."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    type_id: UUID
    type_code: str
    code: str
    name: str
    name_es: str | None = None
    is_active: bool


class UomCatalogResponse(BaseModel):
    """Tenant UoM catalog: types and units."""

    types: list[UomTypeResponse]
    units: list[UomUnitResponse]


class CreateUomTypeRequestBody(BaseModel):
    """POST /api/v1/admin/uom/types body."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)


class CreateUomUnitRequestBody(BaseModel):
    """POST /api/v1/admin/uom/units body."""

    model_config = ConfigDict(extra="forbid")

    type_id: UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)


class PatchUomTypeRequestBody(BaseModel):
    """PATCH UoM type: active flag and/or bilingual labels."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)


class PatchUomUnitRequestBody(BaseModel):
    """PATCH UoM unit: active flag and/or bilingual labels."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)


# Backward-compatible alias for older imports.
SetUomActiveRequestBody = PatchUomTypeRequestBody


class UomUnitListResponse(BaseModel):
    """Active units of measure."""

    items: list[UomUnitResponse]
