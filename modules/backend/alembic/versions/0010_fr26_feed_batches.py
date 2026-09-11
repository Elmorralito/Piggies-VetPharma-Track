"""FR-2.6 trace mill batches into barn inventory.

Revision ID: 0010_fr26_feed_batches
Revises: 0009_fr25_feed_rations
Create Date: 2026-09-10 23:00:00.000000

Adds tenant-owned ``feed_batch``: an immutable mill production fact that retains
ration version, mill lot code, produced quantity, and produced_at. Batches do
not reference barn locations or store balances — barn stock appears only after
a later ledger receipt/transfer (FR-4.x / invariant 13).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_fr26_feed_batches"
down_revision: str | None = "0009_fr25_feed_rations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "feed_batch",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("ration_id", sa.Uuid(), nullable=False),
        sa.Column("lot_code", sa.String(length=64), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("quantity_uom", sa.String(length=32), nullable=False),
        sa.Column("produced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(trim(lot_code)) > 0", name="lot_code_nonempty"),
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        sa.CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="quantity_uom_nonempty",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_feed_batch_tenant_tenant_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "ration_id"],
            ["ration.tenant_id", "ration.id"],
            name="fk_feed_batch_ration_tenant_id_ration_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_feed_batch"),
        sa.UniqueConstraint(
            "tenant_id",
            "lot_code",
            name="uq_feed_batch_tenant_id_lot_code",
        ),
    )
    op.create_index(
        "ix_feed_batch_tenant_id_ration_id",
        "feed_batch",
        ["tenant_id", "ration_id"],
        unique=False,
    )
    op.create_index(
        "ix_feed_batch_tenant_id_produced_at",
        "feed_batch",
        ["tenant_id", "produced_at"],
        unique=False,
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_feed_batch_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              RAISE EXCEPTION
                'feed_batch production facts are immutable'
                USING ERRCODE = 'check_violation';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_feed_batch_immutable
            BEFORE UPDATE ON feed_batch
            FOR EACH ROW
            EXECUTE FUNCTION prevent_feed_batch_mutation()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_feed_batch_immutable ON feed_batch"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_feed_batch_mutation()"))
    op.drop_index("ix_feed_batch_tenant_id_produced_at", table_name="feed_batch")
    op.drop_index("ix_feed_batch_tenant_id_ration_id", table_name="feed_batch")
    op.drop_table("feed_batch")
