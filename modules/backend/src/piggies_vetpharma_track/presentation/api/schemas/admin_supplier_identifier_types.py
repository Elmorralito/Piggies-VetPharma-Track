"""HTTP schemas for tenant supplier identification types."""

from __future__ import annotations

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

IdentifierDataType = Literal["alphanumeric", "numeric", "numeric_check_digit"]


class SupplierIdentifierTypeResponse(BaseModel):
    """One configurable kind of supplier identification number."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    code: str
    name: str
    name_es: str | None = None
    data_type: IdentifierDataType
    is_active: bool


class SupplierIdentifierTypeListResponse(BaseModel):
    """Identification types configured for the tenant."""

    model_config = ConfigDict(extra="forbid")

    items: list[SupplierIdentifierTypeResponse]


class CreateSupplierIdentifierTypeRequestBody(BaseModel):
    """POST /api/v1/admin/supplier-identifier-types body."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)
    data_type: IdentifierDataType = "alphanumeric"


class PatchSupplierIdentifierTypeRequestBody(BaseModel):
    """PATCH identification type: active flag and/or bilingual labels."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=128)
    name_es: str | None = Field(default=None, max_length=128)
