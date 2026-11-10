"""Request and response schemas for personal API access tokens."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class CreateApiAccessTokenRequest(BaseModel):
    """Name and lifetime. Days default to 90 and cannot pass 365."""

    name: str = Field(min_length=1, max_length=80)
    expires_in_days: int = Field(default=90, ge=1, le=365)


class ApiAccessTokenResponse(BaseModel):
    """Token metadata. The secret is absent."""

    id: UUID
    name: str
    token_prefix: str
    created_at: datetime
    expires_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None
    status: Literal["active", "expired", "revoked"]
    owner_user_id: UUID
    owner_email: str
    owner_display_name: str


class CreatedApiAccessTokenResponse(ApiAccessTokenResponse):
    """Create response. ``secret`` is null when this body is a replay of an earlier create."""

    secret: str | None = None


class ApiAccessTokenListResponse(BaseModel):
    """Token list."""

    items: list[ApiAccessTokenResponse]
