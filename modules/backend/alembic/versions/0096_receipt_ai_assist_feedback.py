"""Store-and-review thumbs feedback for receipt AI assist lines.

Revision ID: 0096_receipt_ai_assist_feedback
Revises: 0095_receipt_ai_assist
Create Date: 2026-11-17 23:40:00.000000

Votes are advisory labels for tuning the Kev input generator. They never
finalize imports or mutate catalog/stock (DEC-RI-6).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0096_receipt_ai_assist_feedback"
down_revision: str | None = "0095_receipt_ai_assist"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "receipt_ai_assist_feedback"


def _enable_rls(table: str) -> None:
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


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("receipt_import_id", sa.Uuid(), nullable=False),
        sa.Column("line_index", sa.Integer(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("kind_shown", sa.String(length=64), nullable=False),
        sa.Column("vote", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.String(length=64), nullable=True),
        sa.Column("assist_source", sa.String(length=64), nullable=False),
        sa.Column("parser_miss", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "receipt_import_id"],
            ["receipt_import.tenant_id", "receipt_import.id"],
            name="fk_receipt_ai_assist_feedback_import",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_receipt_ai_assist_feedback_user",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_receipt_ai_assist_feedback"),
        sa.UniqueConstraint(
            "tenant_id",
            "receipt_import_id",
            "line_index",
            "created_by_user_id",
            name="uq_receipt_ai_assist_feedback_user_line",
        ),
        sa.CheckConstraint("vote IN ('up', 'down')", name="ck_receipt_ai_assist_feedback_vote"),
        sa.CheckConstraint(
            "reason IS NULL OR reason IN ('should_be_noise', 'should_be_merchandise', 'wrong_catalog', 'other')",
            name="ck_receipt_ai_assist_feedback_reason",
        ),
        sa.CheckConstraint("line_index >= 0", name="ck_receipt_ai_assist_feedback_line_index"),
        sa.CheckConstraint("page_number >= 1", name="ck_receipt_ai_assist_feedback_page"),
        sa.CheckConstraint("char_length(trim(raw_text)) > 0", name="ck_receipt_ai_assist_feedback_raw"),
    )
    op.create_index(
        "ix_receipt_ai_assist_feedback_tenant_import",
        _TABLE,
        ["tenant_id", "receipt_import_id"],
    )
    op.create_index(
        "ix_receipt_ai_assist_feedback_tenant_vote",
        _TABLE,
        ["tenant_id", "vote", "updated_at"],
    )
    _enable_rls(_TABLE)


def downgrade() -> None:
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.drop_table(_TABLE)
