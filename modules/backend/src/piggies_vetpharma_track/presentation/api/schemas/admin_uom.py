"""HTTP schemas for tenant UoM catalog."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UomTypeResponse(BaseModel):
    """class UomTypeResponse."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    is_active: bool


class UomUnitResponse(BaseModel):
    """class UomUnitResponse."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    type_id: UUID
    type_code: str
    code: str
    name: str
    is_active: bool


class UomCatalogResponse(BaseModel):
    """class UomCatalogResponse."""

    types: list[UomTypeResponse]
    units: list[UomUnitResponse]


class CreateUomTypeRequestBody(BaseModel):
    """class CreateUomTypeRequestBody."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)


class CreateUomUnitRequestBody(BaseModel):
    """class CreateUomUnitRequestBody."""

    model_config = ConfigDict(extra="forbid")

    type_id: UUID
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)


class SetUomActiveRequestBody(BaseModel):
    """class SetUomActiveRequestBody."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool


class UomUnitListResponse(BaseModel):
    """class UomUnitListResponse."""

    items: list[UomUnitResponse]
