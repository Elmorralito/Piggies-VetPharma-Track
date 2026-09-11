"""FR-3.3 support partial and repeated PO-line receipts.

Revision ID: 0012_fr33_po_line_receipts
Revises: 0011_fr31_purchase_orders
Create Date: 2026-09-11 03:00:00.000000

Adds tenant-owned ``purchase_order_line_receipt`` facts. Ordered vs received
quantities are compared by summing receipt ``quantity`` rows; header/line
status remains derived in the domain (no writable status columns). Schema does
not clamp totals to ``qty_ordered`` (DEC-4). Lot + ledger atomic receive is
FR-3.2 (M2).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_fr33_po_line_receipts"
down_revision: str | None = "0011_fr31_purchase_orders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "purchase_order_line_receipt",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("purchase_order_line_id", sa.Uuid(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("qty_uom", sa.String(length=32), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=18, scale=6), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        sa.CheckConstraint("char_length(trim(qty_uom)) > 0", name="qty_uom_nonempty"),
        sa.CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),
        sa.CheckConstraint(
            "char_length(currency) = 3 AND currency = upper(currency)",
            name="currency_iso4217",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_line.tenant_id", "purchase_order_line.id"],
            name="fk_po_line_receipt_line_tenant_id_line_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_purchase_order_line_receipt"),
    )
    op.create_index(
        "ix_po_line_receipt_tenant_id_line_id",
        "purchase_order_line_receipt",
        ["tenant_id", "purchase_order_line_id"],
        unique=False,
    )
    op.create_index(
        "ix_po_line_receipt_tenant_id_received_at",
        "purchase_order_line_receipt",
        ["tenant_id", "received_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_po_line_receipt_tenant_id_received_at",
        table_name="purchase_order_line_receipt",
    )
    op.drop_index(
        "ix_po_line_receipt_tenant_id_line_id",
        table_name="purchase_order_line_receipt",
    )
    op.drop_table("purchase_order_line_receipt")
