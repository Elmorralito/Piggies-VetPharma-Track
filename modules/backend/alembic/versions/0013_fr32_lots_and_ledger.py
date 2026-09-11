"""FR-3.2 receive PO lines into lots; FR-4.1/4.3 ledger foundation.

Revision ID: 0013_fr32_lots_and_ledger
Revises: 0012_fr33_po_line_receipts
Create Date: 2026-09-11 04:00:00.000000

Adds ``inventory_lot`` (no balance columns) and append-only
``input_transaction`` with signed quantities and movement types. Links
``purchase_order_line_receipt.inventory_lot_id`` for FR-3.2 receive.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_fr32_lots_and_ledger"
down_revision: str | None = "0012_fr33_po_line_receipts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inventory_lot",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("bin_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_order_line_id", sa.Uuid(), nullable=True),
        sa.Column("lot_code", sa.String(length=64), nullable=False),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("char_length(trim(lot_code)) > 0", name="lot_code_nonempty"),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_inventory_lot_tenant_tenant_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_inventory_lot_item_tenant_id_item_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_inventory_lot_bin_tenant_id_bin_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_line.tenant_id", "purchase_order_line.id"],
            name="fk_inventory_lot_po_line_tenant_id_line_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_inventory_lot"),
        sa.UniqueConstraint(
            "tenant_id",
            "item_id",
            "lot_code",
            name="uq_inventory_lot_tenant_item_lot_code",
        ),
    )
    op.create_index(
        "ix_inventory_lot_tenant_id_item_id",
        "inventory_lot",
        ["tenant_id", "item_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_lot_tenant_id_bin_id",
        "inventory_lot",
        ["tenant_id", "bin_id"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_lot_tenant_id_expiry_date",
        "inventory_lot",
        ["tenant_id", "expiry_date"],
        unique=False,
    )
    op.create_index(
        "ix_inventory_lot_tenant_id_purchase_order_line_id",
        "inventory_lot",
        ["tenant_id", "purchase_order_line_id"],
        unique=False,
    )

    op.add_column(
        "purchase_order_line_receipt",
        sa.Column("inventory_lot_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_po_line_receipt_lot_tenant_id_lot_id",
        "purchase_order_line_receipt",
        "inventory_lot",
        ["tenant_id", "inventory_lot_id"],
        ["tenant_id", "id"],
    )
    op.create_index(
        "ix_po_line_receipt_tenant_id_inventory_lot_id",
        "purchase_order_line_receipt",
        ["tenant_id", "inventory_lot_id"],
        unique=False,
    )

    op.create_table(
        "input_transaction",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("bin_id", sa.Uuid(), nullable=False),
        sa.Column("lot_id", sa.Uuid(), nullable=True),
        sa.Column("movement_type", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("quantity_uom", sa.String(length=32), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=18, scale=6), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("purchase_order_line_receipt_id", sa.Uuid(), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("corrects_transaction_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "movement_type IN ('adjustment', 'consumption', 'receipt', 'transfer_in', 'transfer_out', 'waste')",
            name="movement_type_known",
        ),
        sa.CheckConstraint(
            "("
            "  (movement_type IN ('receipt', 'transfer_in') AND quantity > 0)"
            "  OR (movement_type IN ('consumption', 'waste', 'transfer_out')"
            "      AND quantity < 0)"
            "  OR (movement_type = 'adjustment' AND quantity <> 0)"
            ")",
            name="signed_quantity_by_type",
        ),
        sa.CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="quantity_uom_nonempty",
        ),
        sa.CheckConstraint(
            "("
            "  movement_type <> 'receipt'"
            "  OR ("
            "    lot_id IS NOT NULL"
            "    AND unit_cost IS NOT NULL AND unit_cost >= 0"
            "    AND currency IS NOT NULL"
            "    AND char_length(currency) = 3 AND currency = upper(currency)"
            "    AND purchase_order_line_receipt_id IS NOT NULL"
            "  )"
            ")",
            name="receipt_requires_lot_cost_receipt",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenant.id"],
            name="fk_input_txn_tenant_tenant_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_input_txn_item_tenant_id_item_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_input_txn_bin_tenant_id_bin_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_input_txn_lot_tenant_id_lot_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_receipt_id"],
            [
                "purchase_order_line_receipt.tenant_id",
                "purchase_order_line_receipt.id",
            ],
            name="fk_input_txn_po_receipt_tenant_id_receipt_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_input_txn_actor_tenant_id_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "corrects_transaction_id"],
            ["input_transaction.tenant_id", "input_transaction.id"],
            name="fk_input_txn_corrects_tenant_id_txn_id",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_input_transaction"),
    )
    op.create_index(
        "ix_input_txn_tenant_id_item_id_bin_id",
        "input_transaction",
        ["tenant_id", "item_id", "bin_id"],
        unique=False,
    )
    op.create_index(
        "ix_input_txn_tenant_id_lot_id",
        "input_transaction",
        ["tenant_id", "lot_id"],
        unique=False,
    )
    op.create_index(
        "ix_input_txn_tenant_id_occurred_at",
        "input_transaction",
        ["tenant_id", "occurred_at"],
        unique=False,
    )
    op.create_index(
        "ix_input_txn_tenant_id_po_line_receipt_id",
        "input_transaction",
        ["tenant_id", "purchase_order_line_receipt_id"],
        unique=False,
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_input_transaction_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              RAISE EXCEPTION
                'input_transaction is append-only'
                USING ERRCODE = 'check_violation';
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_input_transaction_no_update
            BEFORE UPDATE ON input_transaction
            FOR EACH ROW
            EXECUTE FUNCTION prevent_input_transaction_mutation()
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_input_transaction_no_delete
            BEFORE DELETE ON input_transaction
            FOR EACH ROW
            EXECUTE FUNCTION prevent_input_transaction_mutation()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_input_transaction_no_delete ON input_transaction"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_input_transaction_no_update ON input_transaction"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_input_transaction_mutation()"))

    op.drop_index(
        "ix_input_txn_tenant_id_po_line_receipt_id",
        table_name="input_transaction",
    )
    op.drop_index("ix_input_txn_tenant_id_occurred_at", table_name="input_transaction")
    op.drop_index("ix_input_txn_tenant_id_lot_id", table_name="input_transaction")
    op.drop_index("ix_input_txn_tenant_id_item_id_bin_id", table_name="input_transaction")
    op.drop_table("input_transaction")

    op.drop_index(
        "ix_po_line_receipt_tenant_id_inventory_lot_id",
        table_name="purchase_order_line_receipt",
    )
    op.drop_constraint(
        "fk_po_line_receipt_lot_tenant_id_lot_id",
        "purchase_order_line_receipt",
        type_="foreignkey",
    )
    op.drop_column("purchase_order_line_receipt", "inventory_lot_id")

    op.drop_index(
        "ix_inventory_lot_tenant_id_purchase_order_line_id",
        table_name="inventory_lot",
    )
    op.drop_index("ix_inventory_lot_tenant_id_expiry_date", table_name="inventory_lot")
    op.drop_index("ix_inventory_lot_tenant_id_bin_id", table_name="inventory_lot")
    op.drop_index("ix_inventory_lot_tenant_id_item_id", table_name="inventory_lot")
    op.drop_table("inventory_lot")
