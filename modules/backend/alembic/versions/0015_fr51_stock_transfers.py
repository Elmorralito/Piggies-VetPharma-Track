"""FR-5.1 stock_transfer aggregate with paired-leg status consistency.

Revision ID: 0015_fr51_stock_transfers
Revises: 0014_fr43_fr45_ledger_expiry
Create Date: 2026-09-11 06:00:00.000000

Adds ``stock_transfer`` with status machine initiated → completed|cancelled,
FKs to the two ledger legs when completed, and a trigger that rejects
completed transfers whose legs are unpaired.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015_fr51_stock_transfers"
down_revision: str | None = "0014_fr43_fr45_ledger_expiry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "stock_transfer",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("lot_id", sa.Uuid(), nullable=False),
        sa.Column("source_bin_id", sa.Uuid(), nullable=False),
        sa.Column("destination_bin_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("quantity_uom", sa.String(length=32), nullable=False),
        sa.Column("outbound_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("inbound_transaction_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("initiated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_stock_transfer_item_tenant_id_item_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_stock_transfer_lot_tenant_id_lot_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "source_bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_stock_transfer_source_bin_tenant_id_bin_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "destination_bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_stock_transfer_dest_bin_tenant_id_bin_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "outbound_transaction_id"],
            ["input_transaction.tenant_id", "input_transaction.id"],
            name="fk_stock_transfer_outbound_tenant_id_txn_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "inbound_transaction_id"],
            ["input_transaction.tenant_id", "input_transaction.id"],
            name="fk_stock_transfer_inbound_tenant_id_txn_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_stock_transfer_actor_tenant_id_user_id",
        ),
        sa.CheckConstraint(
            "status IN ('cancelled', 'completed', 'initiated')",
            name="stock_transfer_status_known",
        ),
        sa.CheckConstraint("quantity > 0", name="stock_transfer_quantity_positive"),
        sa.CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="stock_transfer_quantity_uom_nonempty",
        ),
        sa.CheckConstraint(
            "source_bin_id <> destination_bin_id",
            name="stock_transfer_bins_distinct",
        ),
        sa.CheckConstraint(
            "("
            "  (status = 'initiated'"
            "   AND outbound_transaction_id IS NULL"
            "   AND inbound_transaction_id IS NULL"
            "   AND completed_at IS NULL"
            "   AND cancelled_at IS NULL)"
            "  OR (status = 'cancelled'"
            "   AND outbound_transaction_id IS NULL"
            "   AND inbound_transaction_id IS NULL"
            "   AND cancelled_at IS NOT NULL"
            "   AND completed_at IS NULL)"
            "  OR (status = 'completed'"
            "   AND outbound_transaction_id IS NOT NULL"
            "   AND inbound_transaction_id IS NOT NULL"
            "   AND outbound_transaction_id <> inbound_transaction_id"
            "   AND completed_at IS NOT NULL"
            "   AND cancelled_at IS NULL)"
            ")",
            name="stock_transfer_status_leg_consistency",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_stock_transfer_tenant_id_status",
        "stock_transfer",
        ["tenant_id", "status"],
    )
    op.create_index(
        "ix_stock_transfer_tenant_id_lot_id",
        "stock_transfer",
        ["tenant_id", "lot_id"],
    )
    op.create_index(
        "ix_stock_transfer_tenant_id_source_bin_id",
        "stock_transfer",
        ["tenant_id", "source_bin_id"],
    )
    op.create_index(
        "ix_stock_transfer_tenant_id_destination_bin_id",
        "stock_transfer",
        ["tenant_id", "destination_bin_id"],
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION enforce_completed_transfer_legs()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
          out_row input_transaction%ROWTYPE;
          in_row input_transaction%ROWTYPE;
        BEGIN
          IF NEW.status <> 'completed' THEN
            RETURN NEW;
          END IF;

          SELECT * INTO STRICT out_row
          FROM input_transaction
          WHERE tenant_id = NEW.tenant_id AND id = NEW.outbound_transaction_id;

          SELECT * INTO STRICT in_row
          FROM input_transaction
          WHERE tenant_id = NEW.tenant_id AND id = NEW.inbound_transaction_id;

          IF out_row.movement_type <> 'transfer_out'
             OR in_row.movement_type <> 'transfer_in' THEN
            RAISE EXCEPTION
              'completed transfer legs must be transfer_out/transfer_in';
          END IF;
          IF out_row.item_id <> NEW.item_id OR in_row.item_id <> NEW.item_id THEN
            RAISE EXCEPTION 'transfer legs must match transfer item';
          END IF;
          IF out_row.bin_id <> NEW.source_bin_id
             OR in_row.bin_id <> NEW.destination_bin_id THEN
            RAISE EXCEPTION 'transfer legs must match source/destination bins';
          END IF;
          IF out_row.lot_id IS DISTINCT FROM NEW.lot_id
             OR in_row.lot_id IS DISTINCT FROM NEW.lot_id THEN
            RAISE EXCEPTION 'transfer legs must use the transfer lot';
          END IF;
          IF out_row.quantity <> -NEW.quantity OR in_row.quantity <> NEW.quantity THEN
            RAISE EXCEPTION
              'transfer legs must equal transfer quantity with opposite signs';
          END IF;
          RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_stock_transfer_completed_legs
        AFTER INSERT OR UPDATE ON stock_transfer
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW
        EXECUTE FUNCTION enforce_completed_transfer_legs();
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_stock_transfer_completed_legs ON stock_transfer")
    op.execute("DROP FUNCTION IF EXISTS enforce_completed_transfer_legs()")
    op.drop_index("ix_stock_transfer_tenant_id_destination_bin_id", table_name="stock_transfer")
    op.drop_index("ix_stock_transfer_tenant_id_source_bin_id", table_name="stock_transfer")
    op.drop_index("ix_stock_transfer_tenant_id_lot_id", table_name="stock_transfer")
    op.drop_index("ix_stock_transfer_tenant_id_status", table_name="stock_transfer")
    op.drop_table("stock_transfer")
