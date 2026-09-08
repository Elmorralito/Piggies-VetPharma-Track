"""Pydantic request/response schemas for authentication endpoints."""

from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Owned credential login — tenant slug scopes the email uniqueness domain."""

    tenant_slug: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class TokenResponse(BaseModel):
    """Issued bearer token plus expiry metadata."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class AuthContextResponse(BaseModel):
    """Caller identity exposed by protected routes after JWT validation."""

    tenant_id: UUID
    user_id: UUID
    email: str
    role_codes: list[str]
