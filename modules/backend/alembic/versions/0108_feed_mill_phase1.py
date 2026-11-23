"""Feed mill phase 1: storage modes, bin kinds, weight conversions, snapshot cols.

Revision ID: 0108_feed_mill_phase1
Revises: 0107_receipt_ai_feedback_detach_import
Create Date: 2026-11-21 18:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0108_feed_mill_phase1"
down_revision: str | None = "0107_receipt_ai_feedback_detach_import"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tenant",
        sa.Column(
            "feed_weight_uom",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'kg'"),
        ),
    )
    op.create_check_constraint(
        "ck_tenant_feed_weight_uom_nonempty",
        "tenant",
        "char_length(trim(feed_weight_uom)) > 0",
    )

    op.add_column(
        "site",
        sa.Column(
            "feed_storage_mode",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'both'"),
        ),
    )
    op.create_check_constraint(
        "ck_site_feed_storage_mode_known",
        "site",
        "feed_storage_mode IN ('sacks', 'hoppers', 'both')",
    )

    op.add_column(
        "barn",
        sa.Column("feed_storage_mode", sa.String(length=16), nullable=True),
    )
    op.create_check_constraint(
        "ck_barn_feed_storage_mode_known",
        "barn",
        "feed_storage_mode IS NULL OR feed_storage_mode IN ('sacks', 'hoppers', 'both')",
    )

    op.add_column(
        "bin",
        sa.Column(
            "storage_kind",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'general'"),
        ),
    )
    op.create_check_constraint(
        "ck_bin_storage_kind_known",
        "bin",
        "storage_kind IN ('general', 'sack_storage', 'hopper')",
    )
    op.create_check_constraint(
        "ck_bin_hopper_requires_capacity",
        "bin",
        "storage_kind <> 'hopper' OR (capacity_quantity IS NOT NULL AND capacity_uom IS NOT NULL)",
    )

    op.add_column(
        "reference_product",
        sa.Column("bulk_density", sa.Numeric(18, 6), nullable=True),
    )
    op.create_check_constraint(
        "ck_reference_product_bulk_density_positive",
        "reference_product",
        "bulk_density IS NULL OR bulk_density > 0",
    )
    op.create_check_constraint(
        "ck_reference_product_bulk_density_feed_only",
        "reference_product",
        "bulk_density IS NULL OR item_class = 'feed_ingredient'",
    )

    op.add_column(
        "feed_ingredient",
        sa.Column("sack_weight", sa.Numeric(18, 6), nullable=True),
    )
    op.create_check_constraint(
        "ck_feed_ingredient_sack_weight_positive",
        "feed_ingredient",
        "sack_weight IS NULL OR sack_weight > 0",
    )

    op.add_column(
        "inventory_lot",
        sa.Column("parent_lot_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_inventory_lot_parent_lot",
        "inventory_lot",
        "inventory_lot",
        ["tenant_id", "parent_lot_id"],
        ["tenant_id", "id"],
    )
    op.create_index(
        "ix_inventory_lot_tenant_id_parent_lot_id",
        "inventory_lot",
        ["tenant_id", "parent_lot_id"],
    )

    op.add_column(
        "input_transaction",
        sa.Column("entered_quantity", sa.Numeric(18, 6), nullable=True),
    )
    op.add_column(
        "input_transaction",
        sa.Column("entered_uom", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "input_transaction",
        sa.Column("conversion_factor", sa.Numeric(18, 6), nullable=True),
    )
    op.create_check_constraint(
        "ck_input_transaction_conversion_snapshot_triplet",
        "input_transaction",
        "(entered_quantity IS NULL AND entered_uom IS NULL AND conversion_factor IS NULL) "
        "OR (entered_quantity IS NOT NULL AND entered_uom IS NOT NULL "
        "AND char_length(trim(entered_uom)) > 0 AND conversion_factor IS NOT NULL "
        "AND conversion_factor > 0)",
    )

    op.add_column(
        "inventory_count_line",
        sa.Column("entered_qty", sa.Numeric(18, 6), nullable=True),
    )
    op.add_column(
        "inventory_count_line",
        sa.Column("entered_uom", sa.String(length=32), nullable=True),
    )
    op.create_check_constraint(
        "ck_inventory_count_line_entered_pair",
        "inventory_count_line",
        "(entered_qty IS NULL AND entered_uom IS NULL) "
        "OR (entered_qty IS NOT NULL AND entered_qty >= 0 "
        "AND entered_uom IS NOT NULL AND char_length(trim(entered_uom)) > 0)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_inventory_count_line_entered_pair", "inventory_count_line", type_="check")
    op.drop_column("inventory_count_line", "entered_uom")
    op.drop_column("inventory_count_line", "entered_qty")

    op.drop_constraint("ck_input_transaction_conversion_snapshot_triplet", "input_transaction", type_="check")
    op.drop_column("input_transaction", "conversion_factor")
    op.drop_column("input_transaction", "entered_uom")
    op.drop_column("input_transaction", "entered_quantity")

    op.drop_index("ix_inventory_lot_tenant_id_parent_lot_id", table_name="inventory_lot")
    op.drop_constraint("fk_inventory_lot_parent_lot", "inventory_lot", type_="foreignkey")
    op.drop_column("inventory_lot", "parent_lot_id")

    op.drop_constraint("ck_feed_ingredient_sack_weight_positive", "feed_ingredient", type_="check")
    op.drop_column("feed_ingredient", "sack_weight")

    op.drop_constraint("ck_reference_product_bulk_density_feed_only", "reference_product", type_="check")
    op.drop_constraint("ck_reference_product_bulk_density_positive", "reference_product", type_="check")
    op.drop_column("reference_product", "bulk_density")

    op.drop_constraint("ck_bin_hopper_requires_capacity", "bin", type_="check")
    op.drop_constraint("ck_bin_storage_kind_known", "bin", type_="check")
    op.drop_column("bin", "storage_kind")

    op.drop_constraint("ck_barn_feed_storage_mode_known", "barn", type_="check")
    op.drop_column("barn", "feed_storage_mode")

    op.drop_constraint("ck_site_feed_storage_mode_known", "site", type_="check")
    op.drop_column("site", "feed_storage_mode")

    op.drop_constraint("ck_tenant_feed_weight_uom_nonempty", "tenant", type_="check")
    op.drop_column("tenant", "feed_weight_uom")
