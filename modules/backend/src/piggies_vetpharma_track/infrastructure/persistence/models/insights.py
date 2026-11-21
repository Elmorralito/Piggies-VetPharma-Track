"""Insights configuration inputs: per-user scope, scope rules, overrides, saved views.

Nothing here is a balance, a cost, or a KPI. Those stay derived from the ledger.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from piggies_vetpharma_track.domain.insights import SCOPE_DIMENSIONS, SCOPE_MODES
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

OVERRIDE_SCOPE_KINDS = ("tenant", "site", "item_class", "item")


def _in_list(column: str, values: tuple[str, ...] | frozenset[str]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in sorted(values))})"


def _user_fk(column: str, name: str) -> ForeignKeyConstraint:
    return ForeignKeyConstraint(["tenant_id", column], ["app_user.tenant_id", "app_user.id"], name=name)


class InsightsUserScope(Base):
    """How one user's Insights horizon starts: grants, the whole tenant, or rules only."""

    __tablename__ = "insights_user_scope"
    __table_args__ = (
        CheckConstraint(_in_list("mode", SCOPE_MODES), name="ck_insights_user_scope_mode"),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("user_id", "fk_insights_user_scope_user"),
        _user_fk("updated_by_user_id", "fk_insights_user_scope_updated_by"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, server_default="inherit_grants")
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class InsightsScopeRule(TimestampMixin, Base):
    """One narrowing rule for one user. Revoked, never edited, so history survives."""

    __tablename__ = "insights_scope_rule"
    __table_args__ = (
        CheckConstraint(_in_list("dimension", SCOPE_DIMENSIONS), name="ck_insights_scope_rule_dimension"),
        CheckConstraint("char_length(trim(value)) > 0", name="ck_insights_scope_rule_value"),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("user_id", "fk_insights_scope_rule_user"),
        _user_fk("created_by_user_id", "fk_insights_scope_rule_created_by"),
        _user_fk("revoked_by_user_id", "fk_insights_scope_rule_revoked_by"),
        Index("ix_insights_scope_rule_tenant_user", "tenant_id", "user_id"),
        Index(
            "uq_insights_scope_rule_active",
            "tenant_id",
            "user_id",
            "dimension",
            "value",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    dimension: Mapped[str] = mapped_column(String(24), nullable=False)
    value: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class ConfigurationOverride(TimestampMixin, Base):
    """A setting value for one site, item class, or item. Revoked, never edited in place."""

    __tablename__ = "configuration_override"
    __table_args__ = (
        CheckConstraint(_in_list("scope_kind", OVERRIDE_SCOPE_KINDS), name="ck_configuration_override_scope_kind"),
        CheckConstraint("char_length(trim(scope_value)) > 0", name="ck_configuration_override_scope_value"),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("created_by_user_id", "fk_configuration_override_created_by"),
        _user_fk("revoked_by_user_id", "fk_configuration_override_revoked_by"),
        Index(
            "uq_configuration_override_active",
            "tenant_id",
            "setting_key",
            "scope_kind",
            "scope_value",
            unique=True,
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    setting_key: Mapped[str] = mapped_column(String(64), nullable=False)
    scope_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    scope_value: Mapped[str] = mapped_column(String(64), nullable=False)
    value: Mapped[Any] = mapped_column(JSONB, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


class InsightsSavedView(TimestampMixin, Base):
    """A named filter set on an Insights route. Only its owner (or the tenant, when shared) can open it."""

    __tablename__ = "insights_saved_view"
    __table_args__ = (
        CheckConstraint("char_length(trim(name)) > 0", name="ck_insights_saved_view_name"),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("owner_user_id", "fk_insights_saved_view_owner"),
        Index("uq_insights_saved_view_owner_name", "tenant_id", "owner_user_id", "name", unique=True),
        Index(
            "uq_insights_saved_view_owner_default",
            "tenant_id",
            "owner_user_id",
            "route",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    owner_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    route: Mapped[str] = mapped_column(String(120), nullable=False)
    params: Mapped[Any] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    shared_with_tenant: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, onupdate=func.now())


INSIGHTS_ASYNC_JOB_KINDS = (
    "export_overview",
    "export_stock",
    "export_waste",
    "export_purchasing",
    "export_purchasing_monthly",
    "export_expiry",
    "export_settings",
    "import_settings",
)
INSIGHTS_ASYNC_JOB_STATUSES = ("queued", "running", "succeeded", "failed")


class InsightsAsyncJob(TimestampMixin, Base):
    """Queued Insights CSV/settings I/O for orchestrator-heavy (#175)."""

    __tablename__ = "insights_async_job"
    __table_args__ = (
        CheckConstraint(_in_list("kind", INSIGHTS_ASYNC_JOB_KINDS), name="ck_insights_async_job_kind"),
        CheckConstraint(_in_list("status", INSIGHTS_ASYNC_JOB_STATUSES), name="ck_insights_async_job_status"),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("requested_by_user_id", "fk_insights_async_job_requester"),
        Index("ix_insights_async_job_tenant_id_status", "tenant_id", "status"),
        Index("ix_insights_async_job_tenant_id_created_at", "tenant_id", "created_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    kind: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_by_user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    params: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        nullable=False,
        server_default=text("'{}'::jsonb"),
    )
    filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    content_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    artifact_text: Mapped[str | None] = mapped_column(Text(), nullable=True)
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text(), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InsightsFxPolicy(Base):
    """The tenant's optional reporting currency. Empty means money stays in the currency it was paid in."""

    __tablename__ = "insights_fx_policy"
    __table_args__ = (
        CheckConstraint(
            "reporting_currency IS NULL OR ("
            "char_length(reporting_currency) = 3 AND reporting_currency = upper(reporting_currency)"
            ")",
            name="ck_insights_fx_policy_currency",
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("updated_by_user_id", "fk_insights_fx_policy_updated_by"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    reporting_currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    updated_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class FxRate(TimestampMixin, Base):
    """One dated, append-only exchange rate. A later row replaces an earlier one; rows are never edited."""

    __tablename__ = "fx_rate"
    __table_args__ = (
        CheckConstraint(
            "char_length(from_currency) = 3 AND from_currency = upper(from_currency)", name="ck_fx_rate_from"
        ),
        CheckConstraint("char_length(to_currency) = 3 AND to_currency = upper(to_currency)", name="ck_fx_rate_to"),
        CheckConstraint("from_currency <> to_currency", name="ck_fx_rate_pair"),
        CheckConstraint("rate > 0", name="ck_fx_rate_positive"),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("created_by_user_id", "fk_fx_rate_created_by"),
        Index("ix_fx_rate_lookup", "tenant_id", "from_currency", "to_currency", "effective_on"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )
    from_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    to_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    rate: Mapped[Decimal] = mapped_column(Numeric(18, 8), nullable=False)
    effective_on: Mapped[date] = mapped_column(Date, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)


INSIGHTS_AI_ASSESSMENT_KINDS = ("triage", "financial_analysis")


class InsightsAiAssessmentSnapshot(Base):
    """Persisted Kev-0.8B and FinSentQwen-14B assessments for SQL BI views (v_bi_ai_assessments)."""

    __tablename__ = "insights_ai_assessment_snapshot"
    __table_args__ = (
        CheckConstraint(
            _in_list("kind", INSIGHTS_AI_ASSESSMENT_KINDS),
            name="ck_insights_ai_assessment_snapshot_kind",
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        Index("ix_insights_ai_snapshot_tenant_kind_eval", "tenant_id", "kind", "evaluated_at"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    scope_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    degraded: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    overall_health: Mapped[str | None] = mapped_column(String(32), nullable=True)
    consensus_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ensemble_risk_score: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    primary_bottleneck: Mapped[str] = mapped_column(String(64), nullable=False)
    recommended_disposition: Mapped[str] = mapped_column(String(64), nullable=False)
    escalate_noul: Mapped[Decimal] = mapped_column(Numeric(10, 4), nullable=False)
    payload_jsonb: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
