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
    is_active: bool


class UomUnitResponse(BaseModel):
    """Unit of measure within a UoM type."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    type_id: UUID
    type_code: str
    code: str
    name: str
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


class CreateUomUnitRequestBody(BaseModel):
    """POST /api/v1/admin/uom/units body."""

    model_config = ConfigDict(extra="forbid")

    type_id: UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)


class SetUomActiveRequestBody(BaseModel):
    """Activate or deactivate a UoM type or unit."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool


class UomUnitListResponse(BaseModel):
    """Active units of measure."""

    items: list[UomUnitResponse]
