"""Reporting-currency policy and append-only FX rates.

Revision ID: 0090_insights_phase7
Revises: 0089_dashboard_tab_flags
Create Date: 2026-11-12 20:40:00.000000

Reference data only. Rates are dated and append-only so a later quote cannot
rewrite the unit cost stored on a receipt.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0090_insights_phase7"
down_revision: str | None = "0089_dashboard_tab_flags"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("fx_rate", "insights_fx_policy")


def upgrade() -> None:
    op.create_table(
        "insights_fx_policy",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("reporting_currency", sa.String(length=3), nullable=True),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "reporting_currency IS NULL OR "
            "(char_length(reporting_currency) = 3 AND reporting_currency = upper(reporting_currency))",
            name="ck_insights_fx_policy_currency",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "updated_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_insights_fx_policy_updated_by",
        ),
        sa.PrimaryKeyConstraint("tenant_id"),
    )
    op.create_table(
        "fx_rate",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("from_currency", sa.String(length=3), nullable=False),
        sa.Column("to_currency", sa.String(length=3), nullable=False),
        sa.Column("rate", sa.Numeric(18, 8), nullable=False),
        sa.Column("effective_on", sa.Date(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "char_length(from_currency) = 3 AND from_currency = upper(from_currency)",
            name="ck_fx_rate_from",
        ),
        sa.CheckConstraint(
            "char_length(to_currency) = 3 AND to_currency = upper(to_currency)",
            name="ck_fx_rate_to",
        ),
        sa.CheckConstraint("from_currency <> to_currency", name="ck_fx_rate_pair"),
        sa.CheckConstraint("rate > 0", name="ck_fx_rate_positive"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_fx_rate_created_by",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_fx_rate_lookup",
        "fx_rate",
        ["tenant_id", "from_currency", "to_currency", "effective_on"],
    )
    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_fx_rate_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              RAISE EXCEPTION 'fx_rate is append-only'
                USING ERRCODE = 'check_violation';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_fx_rate_append_only
            BEFORE UPDATE OR DELETE ON fx_rate
            FOR EACH ROW
            EXECUTE FUNCTION prevent_fx_rate_mutation()
            """
        )
    )
    for table in _TABLES:
        op.execute(sa.text(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY'))
        op.execute(sa.text(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY'))
        op.execute(
            sa.text(
                f"""
                CREATE POLICY tenant_isolation ON "{table}"
                FOR ALL
                TO piggies_app
                USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
                """
            )
        )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_fx_rate_append_only ON fx_rate"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_fx_rate_mutation()"))
    for table in _TABLES:
        op.execute(sa.text(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"'))
    op.drop_index("ix_fx_rate_lookup", table_name="fx_rate")
    op.drop_table("fx_rate")
    op.drop_table("insights_fx_policy")
