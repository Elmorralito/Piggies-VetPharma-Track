"""FR-2.5 model feed rations and versioned ingredient lines.

Revision ID: 0009_fr25_feed_rations
Revises: 0008_fr24_soft_deactivate_items
Create Date: 2026-09-10 22:00:00.000000

Adds tenant-owned ``ration`` (immutable recipe versions) and ``ration_line``
(inclusion percentages referencing ``feed_ingredient``). Version and line
mutation is blocked by BEFORE UPDATE triggers. A deferred constraint trigger
requires each version's inclusion percentages to sum to 100 at commit.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_fr25_feed_rations"
down_revision: str | None = "0008_fr24_soft_deactivate_items"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ration",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("target_stage", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="name_nonempty"),
        sa.CheckConstraint(
            "char_length(trim(target_stage)) > 0",
            name="target_stage_nonempty",
        ),
        sa.CheckConstraint("version >= 1", name="version_positive"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_ration_tenant_tenant_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_ration"),
        sa.UniqueConstraint(
            "tenant_id",
            "name",
            "version",
            name="uq_ration_tenant_id_name_version",
        ),
    )

    op.create_table(
        "ration_line",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("ration_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("pct_inclusion", sa.Numeric(precision=9, scale=4), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("pct_inclusion > 0", name="pct_inclusion_positive"),
        sa.CheckConstraint(
            "pct_inclusion <= 100",
            name="pct_inclusion_at_most_approved_total",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ration_id"],
            ["ration.tenant_id", "ration.id"],
            name="fk_ration_line_ration_tenant_id_ration_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["feed_ingredient.tenant_id", "feed_ingredient.id"],
            name="fk_ration_line_feed_ingredient_tenant_id_item_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_ration_line"),
        sa.UniqueConstraint(
            "tenant_id",
            "ration_id",
            "item_id",
            name="uq_ration_line_tenant_id_ration_id_item_id",
        ),
    )
    op.create_index(
        "ix_ration_line_tenant_id_ration_id",
        "ration_line",
        ["tenant_id", "ration_id"],
        unique=False,
    )
    op.create_index(
        "ix_ration_line_tenant_id_item_id",
        "ration_line",
        ["tenant_id", "item_id"],
        unique=False,
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_ration_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              RAISE EXCEPTION
                'ration versions are immutable; create a new version instead'
                USING ERRCODE = 'check_violation';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_ration_immutable
            BEFORE UPDATE ON ration
            FOR EACH ROW
            EXECUTE FUNCTION prevent_ration_mutation()
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_ration_line_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              RAISE EXCEPTION
                'ration_line inclusion percentages are immutable; create a new version instead'
                USING ERRCODE = 'check_violation';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_ration_line_immutable
            BEFORE UPDATE ON ration_line
            FOR EACH ROW
            EXECUTE FUNCTION prevent_ration_line_mutation()
            """
        )
    )

    # Inclusion total is validated at commit so ration + lines can be inserted
    # together in one transaction (same pattern as feed/medical subtype presence).
    op.execute(
        sa.text(
            """
            CREATE FUNCTION enforce_ration_inclusion_total()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            DECLARE
              v_tenant_id uuid;
              v_ration_id uuid;
              v_total numeric;
            BEGIN
              IF TG_TABLE_NAME = 'ration' THEN
                v_tenant_id := NEW.tenant_id;
                v_ration_id := NEW.id;
              ELSE
                v_tenant_id := COALESCE(NEW.tenant_id, OLD.tenant_id);
                v_ration_id := COALESCE(NEW.ration_id, OLD.ration_id);
              END IF;

              IF NOT EXISTS (
                SELECT 1 FROM ration r
                WHERE r.tenant_id = v_tenant_id AND r.id = v_ration_id
              ) THEN
                RETURN NULL;
              END IF;

              SELECT COALESCE(SUM(rl.pct_inclusion), 0) INTO v_total
              FROM ration_line rl
              WHERE rl.tenant_id = v_tenant_id AND rl.ration_id = v_ration_id;

              IF v_total <> 100 THEN
                RAISE EXCEPTION
                  'ration % inclusion total must equal 100, got %',
                  v_ration_id, v_total
                  USING ERRCODE = 'check_violation';
              END IF;

              RETURN NULL;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE CONSTRAINT TRIGGER trg_ration_inclusion_total
            AFTER INSERT ON ration
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW
            EXECUTE FUNCTION enforce_ration_inclusion_total()
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE CONSTRAINT TRIGGER trg_ration_line_inclusion_total
            AFTER INSERT OR DELETE ON ration_line
            DEFERRABLE INITIALLY DEFERRED
            FOR EACH ROW
            EXECUTE FUNCTION enforce_ration_inclusion_total()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_ration_line_inclusion_total ON ration_line"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_ration_inclusion_total ON ration"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS enforce_ration_inclusion_total()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_ration_line_immutable ON ration_line"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_ration_line_mutation()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_ration_immutable ON ration"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_ration_mutation()"))
    op.drop_index("ix_ration_line_tenant_id_item_id", table_name="ration_line")
    op.drop_index("ix_ration_line_tenant_id_ration_id", table_name="ration_line")
    op.drop_table("ration_line")
    op.drop_table("ration")
