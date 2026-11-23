"""Feed Mill Phase 3: relax completed transfer trigger for feed lot splits & snapshot transfer entry UoM.

Revision ID: 0110_feed_mill_phase3_lot_split
Revises: 0109_feed_mill_phase2_receipts
Create Date: 2026-11-23 11:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0110_feed_mill_phase3_lot_split"
down_revision: str | None = "0109_feed_mill_phase2_receipts"
branch_labels: tuple[str, ...] | None = None
depends_on: tuple[str, ...] | None = None


def upgrade() -> None:
    op.add_column("stock_transfer", sa.Column("destination_lot_id", sa.Uuid(), nullable=True))
    op.add_column("stock_transfer", sa.Column("entered_quantity", sa.Numeric(18, 6), nullable=True))
    op.add_column("stock_transfer", sa.Column("entered_uom", sa.String(length=32), nullable=True))
    op.add_column("stock_transfer", sa.Column("conversion_factor", sa.Numeric(18, 6), nullable=True))
    op.create_foreign_key(
        "fk_stock_transfer_dest_lot_tenant_id_lot_id",
        "stock_transfer",
        "inventory_lot",
        ["tenant_id", "destination_lot_id"],
        ["tenant_id", "id"],
    )
    op.create_check_constraint(
        "stock_transfer_conversion_triplet",
        "stock_transfer",
        "("
        "  (entered_quantity IS NULL AND entered_uom IS NULL AND conversion_factor IS NULL)"
        "  OR ("
        "    entered_quantity IS NOT NULL AND entered_quantity > 0"
        "    AND entered_uom IS NOT NULL AND char_length(trim(entered_uom)) > 0"
        "    AND conversion_factor IS NOT NULL AND conversion_factor > 0"
        "  )"
        ")",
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
          is_valid_child boolean;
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
          IF out_row.lot_id IS DISTINCT FROM NEW.lot_id THEN
            RAISE EXCEPTION 'transfer legs must use the transfer lot';
          END IF;
          IF in_row.lot_id IS DISTINCT FROM NEW.lot_id THEN
            SELECT EXISTS (
              SELECT 1 FROM inventory_lot c
              WHERE c.tenant_id = NEW.tenant_id
                AND c.id = in_row.lot_id
                AND c.parent_lot_id = NEW.lot_id
                AND c.bin_id = NEW.destination_bin_id
            ) INTO is_valid_child;
            IF NOT is_valid_child THEN
              RAISE EXCEPTION 'transfer legs must use the transfer lot';
            END IF;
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


def downgrade() -> None:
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
    op.drop_constraint("stock_transfer_conversion_triplet", "stock_transfer", type_="check")
    op.drop_constraint("fk_stock_transfer_dest_lot_tenant_id_lot_id", "stock_transfer", type_="foreignkey")
    op.drop_column("stock_transfer", "conversion_factor")
    op.drop_column("stock_transfer", "entered_uom")
    op.drop_column("stock_transfer", "entered_quantity")
    op.drop_column("stock_transfer", "destination_lot_id")
