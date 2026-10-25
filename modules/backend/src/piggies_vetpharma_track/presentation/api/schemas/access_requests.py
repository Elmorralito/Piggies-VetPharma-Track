"""Schemas for tenant access requests."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class TenantAccessRequestCreateBody(BaseModel):
    """Create from select-tenant; identity is bound from selection_token."""

    selection_token: str = Field(min_length=20, max_length=8192)
    tenant_slug: str = Field(min_length=1, max_length=100)
    message: str | None = Field(default=None, max_length=500)


class TenantAccessRequestAcceptedResponse(BaseModel):
    """Uniform response — never confirms tenant existence."""

    accepted: bool = True


class TenantAccessRequestResponse(BaseModel):
    """Admin inbox row."""

    id: UUID
    requester_email: str
    requester_sub: str
    requester_provider: str
    message: str | None
    status: str
    created_at: datetime
    expires_at: datetime
    decided_at: datetime | None
    decision_note: str | None


class TenantAccessRequestListResponse(BaseModel):
    """Admin inbox listing."""

    items: list[TenantAccessRequestResponse]


class AccessRequestGrantBody(BaseModel):
    """Site role assigned on approve."""

    role_code: str = Field(min_length=1, max_length=64)
    site_id: UUID


class DecideTenantAccessRequestBody(BaseModel):
    """Approve or reject."""

    decision: str = Field(pattern=r"^(approve|reject)$")
    grants: list[AccessRequestGrantBody] = Field(default_factory=list)
    note: str | None = Field(default=None, max_length=500)
    admin_label: str | None = Field(default=None, min_length=1, max_length=255)
