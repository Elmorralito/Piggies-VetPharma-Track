"""Insights configuration tables: scope per user, scope rules, overrides, saved views.

Revision ID: 0082_insights_config_tables
Revises: 0081_entity_custom_code
Create Date: 2026-11-05 21:00:00.000000

Schema only. These tables are inputs a tenant admin or a user writes; no balance,
cost, or KPI value is ever stored here (those stay derived from the ledger).
Every table is tenant-owned with composite foreign keys and forced row-level
security, like the rest of the schema.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0082_insights_config_tables"
down_revision: str | None = "0081_entity_custom_code"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = (
    "insights_saved_view",
    "configuration_override",
    "insights_scope_rule",
    "insights_user_scope",
)
_USER_FK = (["tenant_id", "user_id"], ["app_user.tenant_id", "app_user.id"])


def _user_fk(column: str, name: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["tenant_id", column], ["app_user.tenant_id", "app_user.id"], name=name)


def _id_column() -> sa.Column[object]:
    return sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False)


def _created_at() -> sa.Column[object]:
    return sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)


def upgrade() -> None:
    op.create_table(
        "insights_user_scope",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("mode", sa.String(length=16), server_default="inherit_grants", nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("mode IN ('inherit_grants', 'tenant', 'restricted')", name="ck_insights_user_scope_mode"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(*_USER_FK, name="fk_insights_user_scope_user"),
        _user_fk("updated_by_user_id", "fk_insights_user_scope_updated_by"),
        sa.PrimaryKeyConstraint("tenant_id", "user_id"),
    )

    op.create_table(
        "insights_scope_rule",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        _id_column(),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("dimension", sa.String(length=24), nullable=False),
        sa.Column("value", sa.String(length=64), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        _created_at(),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "dimension IN ('site', 'barn', 'item', 'item_class', 'reference_product', 'supplier', 'production_stage')",
            name="ck_insights_scope_rule_dimension",
        ),
        sa.CheckConstraint("char_length(trim(value)) > 0", name="ck_insights_scope_rule_value"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(*_USER_FK, name="fk_insights_scope_rule_user"),
        _user_fk("created_by_user_id", "fk_insights_scope_rule_created_by"),
        _user_fk("revoked_by_user_id", "fk_insights_scope_rule_revoked_by"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index("ix_insights_scope_rule_tenant_user", "insights_scope_rule", ["tenant_id", "user_id"])
    op.create_index(
        "uq_insights_scope_rule_active",
        "insights_scope_rule",
        ["tenant_id", "user_id", "dimension", "value"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "configuration_override",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        _id_column(),
        sa.Column("setting_key", sa.String(length=64), nullable=False),
        sa.Column("scope_kind", sa.String(length=16), nullable=False),
        sa.Column("scope_value", sa.String(length=64), nullable=False),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        _created_at(),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("scope_kind IN ('site', 'item_class', 'item')", name="ck_configuration_override_scope_kind"),
        sa.CheckConstraint("char_length(trim(scope_value)) > 0", name="ck_configuration_override_scope_value"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("created_by_user_id", "fk_configuration_override_created_by"),
        _user_fk("revoked_by_user_id", "fk_configuration_override_revoked_by"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "uq_configuration_override_active",
        "configuration_override",
        ["tenant_id", "setting_key", "scope_kind", "scope_value"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    op.create_table(
        "insights_saved_view",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        _id_column(),
        sa.Column("owner_user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("route", sa.String(length=120), nullable=False),
        sa.Column("params", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("shared_with_tenant", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        _created_at(),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="ck_insights_saved_view_name"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        _user_fk("owner_user_id", "fk_insights_saved_view_owner"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "uq_insights_saved_view_owner_name",
        "insights_saved_view",
        ["tenant_id", "owner_user_id", "name"],
        unique=True,
    )
    op.create_index(
        "uq_insights_saved_view_owner_default",
        "insights_saved_view",
        ["tenant_id", "owner_user_id", "route"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )

    for table in _TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON "{table}"
            FOR ALL
            TO piggies_app
            USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
            """
        )


def downgrade() -> None:
    for table in _TABLES:
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"')
    op.drop_table("insights_saved_view")
    op.drop_table("configuration_override")
    op.drop_table("insights_scope_rule")
    op.drop_table("insights_user_scope")
