"""Request and response bodies for the Insights settings and scope admin routes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue

from piggies_vetpharma_track.application.ports.insights_admin import AuditEntry, StoredOverride, StoredScope
from piggies_vetpharma_track.application.use_cases.insights_admin import SettingEntry


def wire(value: object) -> JsonValue:
    """A setting value as JSON: decimals travel as exact strings, lists as lists."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (list, tuple)):
        return [wire(entry) for entry in value]
    if isinstance(value, dict):
        return {str(key): wire(entry) for key, entry in value.items()}
    return value  # type: ignore[return-value]


class OverrideResponse(BaseModel):
    """One stored value. ``version`` goes back as ``expected_version`` on the next change."""

    id: UUID
    key: str
    level: str
    subject: str
    value: JsonValue
    version: int
    created_at: datetime | None = None

    @classmethod
    def of(cls, row: StoredOverride) -> OverrideResponse:
        """Build from a stored override."""
        return cls(
            id=row.id,
            key=row.key,
            level=row.level,
            subject=row.subject,
            value=wire(row.value),
            version=row.version,
            created_at=row.created_at,
        )


class SettingResponse(BaseModel):
    """A catalog setting: what it is, its limits, where it may be set, and what is stored."""

    key: str
    group: str
    kind: str
    description: str
    default: JsonValue
    minimum: str | None = None
    maximum: str | None = None
    override_levels: list[str]
    choices: list[str] | None = Field(default=None, description="Allowed values for choice and choice_set kinds.")
    tenant_managed: bool = Field(
        default=False, description="The tenant-wide value is edited with PATCH /v1/tenant/settings, not here."
    )
    tenant: OverrideResponse | None = None
    overrides: list[OverrideResponse]

    @classmethod
    def of(cls, entry: SettingEntry) -> SettingResponse:
        """Build from a catalog entry with its stored values."""
        spec = entry.spec
        return cls(
            key=spec.key,
            group=spec.group,
            kind=spec.kind,
            description=spec.description,
            default=wire(spec.default),
            minimum=None if spec.minimum is None else str(spec.minimum),
            maximum=None if spec.maximum is None else str(spec.maximum),
            override_levels=sorted(spec.override_levels),
            choices=list(spec.choices) if spec.choices else None,
            tenant_managed=spec.tenant_managed,
            tenant=None if entry.tenant is None else OverrideResponse.of(entry.tenant),
            overrides=[OverrideResponse.of(row) for row in entry.overrides],
        )


class SettingsResponse(BaseModel):
    """``GET /v1/insights/settings``."""

    settings: list[SettingResponse]


class SaveOverrideRequest(BaseModel):
    """Set a value at the tenant level (``level=tenant``) or for one site, item class, or item."""

    model_config = ConfigDict(extra="forbid")

    key: str = Field(max_length=64)
    level: str = Field(max_length=16)
    subject: str = Field(default="", max_length=64, description="Site or item id, item-class code; empty for tenant.")
    value: JsonValue
    expected_version: int | None = Field(
        default=None, ge=1, description="Omit to create; pass the current version to replace."
    )


class RuleBody(BaseModel):
    """One narrowing rule."""

    model_config = ConfigDict(extra="forbid")

    dimension: str = Field(max_length=24)
    value: str = Field(max_length=64)


class ReplaceScopeRequest(BaseModel):
    """Set a user's mode and the complete list of their rules."""

    model_config = ConfigDict(extra="forbid")

    mode: str = Field(max_length=16)
    rules: list[RuleBody] = Field(default_factory=list, max_length=200)
    expected_version: int = Field(ge=0, description="0 when nothing is stored yet.")


class ScopeRuleResponse(BaseModel):
    """One active rule."""

    id: UUID
    dimension: str
    value: str


class ScopeResponse(BaseModel):
    """A user's stored horizon."""

    user_id: UUID
    mode: str
    version: int
    rules: list[ScopeRuleResponse]

    @classmethod
    def of(cls, scope: StoredScope) -> ScopeResponse:
        """Build from a stored scope."""
        return cls(
            user_id=scope.user_id,
            mode=scope.mode,
            version=scope.version,
            rules=[
                ScopeRuleResponse(id=row.id, dimension=row.rule.dimension, value=row.rule.value) for row in scope.rules
            ],
        )


class AuditEventResponse(BaseModel):
    """One configuration.changed event for the admin audit view."""

    id: UUID
    created_at: datetime
    aggregate_type: str
    aggregate_id: UUID
    actor_user_id: str | None = None
    action: str | None = None
    setting_key: str | None = None
    before: JsonValue = None
    after: JsonValue = None

    @classmethod
    def of(cls, entry: AuditEntry) -> AuditEventResponse:
        """Build from a stored audit row."""
        return cls(
            id=entry.id,
            created_at=entry.created_at,
            aggregate_type=entry.aggregate_type,
            aggregate_id=entry.aggregate_id,
            actor_user_id=entry.actor_user_id,
            action=entry.action,
            setting_key=entry.setting_key,
            before=wire(entry.before),
            after=wire(entry.after),
        )


class AuditListResponse(BaseModel):
    """``GET /v1/insights/settings/audit``."""

    items: list[AuditEventResponse]


class DisplayConfigResponse(BaseModel):
    """``GET /v1/insights/display-config`` — landing and KPI strips for every signed-in user."""

    landing_route_by_role: dict[str, str]
    insights_kpi_cards: list[str]
    panel_kpi_cards: list[str]
