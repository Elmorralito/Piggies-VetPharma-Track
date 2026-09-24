"""HTTP schemas for animal groups and VFD issue/revoke (FR-8.x / DEC-7)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from piggies_vetpharma_track.presentation.api.schemas.optional_code import OptionalCode64


class CreateAnimalGroupRequestBody(BaseModel):
    """POST /api/v1/compliance/animal-groups body."""

    model_config = ConfigDict(extra="forbid")

    site_id: UUID
    code: OptionalCode64 = ""
    name: str = Field(min_length=1, max_length=255)


class AnimalGroupResponse(BaseModel):
    """Animal group at a site, the subject of VFD authorizations."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    site_id: UUID
    code: str
    name: str
    is_active: bool


class AnimalGroupListResponse(BaseModel):
    """Animal groups for a site."""

    model_config = ConfigDict(extra="forbid")

    items: list[AnimalGroupResponse]


class IssueVfdRequestBody(BaseModel):
    """POST /api/v1/compliance/vfds body — authorize an item for an animal group."""

    model_config = ConfigDict(extra="forbid")

    authorization_code: str = Field(min_length=1, max_length=64)
    item_id: UUID
    animal_group_id: UUID
    dose_limit: Decimal = Field(ge=0)
    dose_uom: str = Field(min_length=1, max_length=32)
    valid_from: datetime | None = None
    valid_to: datetime


class RevokeVfdRequestBody(BaseModel):
    """POST /api/v1/compliance/vfds/{id}/revoke body."""

    model_config = ConfigDict(extra="forbid")

    revoked_at: datetime | None = None


class UpdateAnimalGroupRequestBody(BaseModel):
    """PATCH /api/v1/compliance/animal-groups/{id} body."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    code: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None


class VfdResponse(BaseModel):
    """Veterinary feed directive with dose limit, validity window, and status."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    authorization_code: str
    version: int
    item_id: UUID
    animal_group_id: UUID
    dose_limit: Decimal
    dose_uom: str
    valid_from: datetime
    valid_to: datetime
    revoked_at: datetime | None
    issued_by_user_id: UUID | None


class VfdListResponse(BaseModel):
    """VFDs matching the animal group / site filter."""

    model_config = ConfigDict(extra="forbid")

    items: list[VfdResponse]
