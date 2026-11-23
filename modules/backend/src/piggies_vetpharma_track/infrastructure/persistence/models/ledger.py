"""Append-only signed inventory ledger (FR-4.1 / FR-4.3 / FR-3.2).

No writable balance columns exist anywhere — stock is the sum of signed
``quantity`` values. Application UPDATE/DELETE is rejected by triggers.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.domain.ledger import MOVEMENT_TYPES
from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.compliance import (
        AnimalGroup,
        Vfd,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.counts import InventoryCountLine
    from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Bin
    from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
    from piggies_vetpharma_track.infrastructure.persistence.models.procurement import (
        PurchaseOrderLineReceipt,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant

_MOVEMENT_TYPE_CSV = ", ".join(f"'{value}'" for value in sorted(MOVEMENT_TYPES))


class InputTransaction(TimestampMixin, Base):
    """One immutable signed stock movement."""

    __tablename__ = "input_transaction"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_input_txn_item_tenant_id_item_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "bin_id"],
            ["bin.tenant_id", "bin.id"],
            name="fk_input_txn_bin_tenant_id_bin_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_input_txn_lot_tenant_id_lot_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_receipt_id"],
            [
                "purchase_order_line_receipt.tenant_id",
                "purchase_order_line_receipt.id",
            ],
            name="fk_input_txn_po_receipt_tenant_id_receipt_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "actor_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_input_txn_actor_tenant_id_user_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "corrects_transaction_id"],
            ["input_transaction.tenant_id", "input_transaction.id"],
            name="fk_input_txn_corrects_tenant_id_txn_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "approved_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_input_txn_approved_by_tenant_id_user_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "source_count_line_id"],
            ["inventory_count_line.tenant_id", "inventory_count_line.id"],
            name="fk_input_txn_source_count_line_tenant_id_line_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "vfd_id"],
            ["vfd.tenant_id", "vfd.id"],
            name="fk_input_txn_vfd_tenant_id_vfd_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "animal_group_id"],
            ["animal_group.tenant_id", "animal_group.id"],
            name="fk_input_txn_animal_group_tenant_id_group_id",
        ),
        CheckConstraint(
            f"movement_type IN ({_MOVEMENT_TYPE_CSV})",
            name="movement_type_known",
        ),
        CheckConstraint(
            "("
            "  (vfd_id IS NULL AND vfd_version IS NULL AND animal_group_id IS NULL)"
            "  OR ("
            "    vfd_id IS NOT NULL AND vfd_version IS NOT NULL AND vfd_version >= 1"
            "    AND animal_group_id IS NOT NULL"
            "  )"
            ")",
            name="vfd_evidence_pair",
        ),
        CheckConstraint(
            "("
            "  (movement_type IN ('receipt', 'transfer_in') AND quantity > 0)"
            "  OR (movement_type IN ('consumption', 'waste', 'transfer_out')"
            "      AND quantity < 0)"
            "  OR (movement_type = 'adjustment' AND quantity <> 0)"
            ")",
            name="signed_quantity_by_type",
        ),
        CheckConstraint(
            "char_length(trim(quantity_uom)) > 0",
            name="quantity_uom_nonempty",
        ),
        CheckConstraint(
            "("
            "  (entered_quantity IS NULL AND entered_uom IS NULL AND conversion_factor IS NULL)"
            "  OR ("
            "    entered_quantity IS NOT NULL"
            "    AND entered_uom IS NOT NULL AND char_length(trim(entered_uom)) > 0"
            "    AND conversion_factor IS NOT NULL AND conversion_factor > 0"
            "  )"
            ")",
            name="conversion_snapshot_triplet",
        ),
        CheckConstraint(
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
        ),  # DEC-5: no off-PO / unsolicited receipt path
        CheckConstraint(
            "(  movement_type NOT IN ('consumption', 'waste', 'transfer_out')  OR lot_id IS NOT NULL)",
            name="stock_out_requires_lot",
        ),
        CheckConstraint(
            "(  movement_type <> 'transfer_in'  OR lot_id IS NOT NULL)",
            name="transfer_in_requires_lot",
        ),
        CheckConstraint(
            "(  corrects_transaction_id IS NULL  OR movement_type = 'adjustment')",
            name="correction_requires_adjustment",
        ),
        CheckConstraint(
            "("
            "  source_count_line_id IS NULL"
            "  OR ("
            "    movement_type = 'adjustment'"
            "    AND reason_code IS NOT NULL"
            "    AND char_length(trim(reason_code)) > 0"
            "    AND approved_by_user_id IS NOT NULL"
            "    AND actor_user_id IS NOT NULL"
            "  )"
            ")",
            name="count_adjustment_audit_required",
        ),
        Index(
            "ix_input_txn_tenant_item_bin_occurred_at",
            "tenant_id",
            "item_id",
            "bin_id",
            "occurred_at",
        ),
        Index("ix_input_txn_tenant_id_lot_id", "tenant_id", "lot_id"),
        # Lot cost (Insights): an index-only scan over receipt legs instead of the whole ledger.
        Index(
            "ix_input_txn_receipt_lot_cost",
            "tenant_id",
            "lot_id",
            postgresql_include=["quantity", "unit_cost", "currency"],
            postgresql_where=text("movement_type = 'receipt'"),
        ),
        Index("ix_input_txn_tenant_id_occurred_at", "tenant_id", "occurred_at"),
        Index(
            "ix_input_txn_tenant_id_po_line_receipt_id",
            "tenant_id",
            "purchase_order_line_receipt_id",
        ),
        Index(
            "ix_input_txn_tenant_id_source_count_line_id",
            "tenant_id",
            "source_count_line_id",
        ),
        Index(
            "uq_input_txn_tenant_source_count_line_lot_id",
            "tenant_id",
            "source_count_line_id",
            "lot_id",
            unique=True,
            postgresql_where=text("source_count_line_id IS NOT NULL"),
            sqlite_where=text("source_count_line_id IS NOT NULL"),
        ),
        Index(
            "uq_input_txn_tenant_id_corrects_transaction_id",
            "tenant_id",
            "corrects_transaction_id",
            unique=True,
            postgresql_where=text("corrects_transaction_id IS NOT NULL AND source_count_line_id IS NULL"),
            sqlite_where=text("corrects_transaction_id IS NOT NULL AND source_count_line_id IS NULL"),
        ),
        Index(
            "ix_input_txn_tenant_id_vfd_id",
            "tenant_id",
            "vfd_id",
            postgresql_where=text("vfd_id IS NOT NULL"),
        ),
        Index(
            "ix_input_txn_tenant_id_animal_group_id",
            "tenant_id",
            "animal_group_id",
            postgresql_where=text("animal_group_id IS NOT NULL"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    bin_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    lot_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    movement_type: Mapped[str] = mapped_column(String(32), nullable=False)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    quantity_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    entered_quantity: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    entered_uom: Mapped[str | None] = mapped_column(String(32), nullable=True)
    conversion_factor: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(18, 6), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    purchase_order_line_receipt_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    corrects_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    source_count_line_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        nullable=True,
    )
    vfd_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    vfd_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    animal_group_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="input_transactions")
    inventory_item: Mapped[InventoryItem] = relationship(back_populates="input_transactions")
    bin: Mapped[Bin] = relationship(back_populates="input_transactions")
    inventory_lot: Mapped[InventoryLot | None] = relationship(back_populates="transactions")
    purchase_order_line_receipt: Mapped[PurchaseOrderLineReceipt | None] = relationship(
        back_populates="input_transaction",
    )
    actor: Mapped[AppUser | None] = relationship(
        back_populates="input_transactions",
        foreign_keys=[actor_user_id],
    )
    approved_by: Mapped[AppUser | None] = relationship(
        back_populates="approved_input_transactions",
        foreign_keys=[approved_by_user_id],
    )
    source_count_line: Mapped[InventoryCountLine | None] = relationship(
        back_populates="adjustment_transactions",
    )
    vfd: Mapped[Vfd | None] = relationship(back_populates="input_transactions")
    animal_group: Mapped[AnimalGroup | None] = relationship(back_populates="input_transactions")
