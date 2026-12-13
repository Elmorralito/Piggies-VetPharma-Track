"""Tenant-owned suppliers, purchase orders, priced lines, and line receipts.

FR-3.1: a purchase order belongs to a supplier and destination site with priced
item lines. Header status is **not** a writable column — it is derived from
``confirmed_at`` and receipt facts (FR-3.3). Line cancellation is an explicit
``cancelled_at`` fact.

FR-3.3: ``purchase_order_line_receipt`` stores each partial/repeated receipt
against a line. ``qty_received`` is the sum of receipt quantities (never a
mutable counter). Over-receipt is allowed as an explicit ``OVER_RECEIVED``
exception (DEC-4); never silent clamp. Off-PO ledger receipts are disallowed
(DEC-5). FR-3.2 receive also creates lot + ledger and links
``inventory_lot_id`` on the receipt fact.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, deferred, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
    from piggies_vetpharma_track.infrastructure.persistence.models.lots import InventoryLot
    from piggies_vetpharma_track.infrastructure.persistence.models.purchase_request import (
        PurchaseRequest,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant


class Supplier(TimestampMixin, Base):
    """External supply party within a tenant."""

    __tablename__ = "supplier"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_supplier_created_by",
        ),
        UniqueConstraint("tenant_id", "code"),
        CheckConstraint("char_length(trim(code)) > 0", name="code_nonempty"),
        CheckConstraint("char_length(trim(name)) > 0", name="name_nonempty"),
        CheckConstraint(
            "identification_number IS NULL OR char_length(trim(identification_number)) > 0",
            name="identification_number_nonempty",
        ),
        CheckConstraint(
            "industry IS NULL OR char_length(trim(industry)) > 0",
            name="industry_nonempty",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "identifier_type_id"],
            ["supplier_identifier_type.tenant_id", "supplier_identifier_type.id"],
            name="fk_supplier_identifier_type",
        ),
        Index(
            "ix_supplier_tenant_id_created_by_user_id",
            "tenant_id",
            "created_by_user_id",
        ),
        Index(
            "ix_supplier_tenant_id_active",
            "tenant_id",
            postgresql_where=text("is_active"),
        ),
        CheckConstraint("receipt_discount_sign IN (-1, 0, 1)", name="receipt_discount_sign_valid"),
        CheckConstraint("receipt_retention_sign IN (-1, 0, 1)", name="receipt_retention_sign_valid"),
        CheckConstraint("receipt_iva_sign IN (-1, 0, 1)", name="receipt_iva_sign_valid"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    identification_number: Mapped[str | None] = mapped_column(String(64), nullable=True)
    identifier_type_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    receipt_discount_sign: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("-1"))
    receipt_retention_sign: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("-1"))
    receipt_iva_sign: Mapped[int] = mapped_column(SmallInteger, nullable=False, server_default=text("1"))

    tenant: Mapped[Tenant] = relationship(back_populates="suppliers")
    purchase_orders: Mapped[list[PurchaseOrder]] = relationship(back_populates="supplier")
    inventory_items: Mapped[list[InventoryItem]] = relationship(back_populates="supplier")
    contacts: Mapped[list[SupplierContact]] = relationship(
        back_populates="supplier",
        cascade="all, delete-orphan",
        order_by="SupplierContact.sort_order",
    )
    identifier_type: Mapped[SupplierIdentifierType | None] = relationship(
        back_populates="suppliers",
        foreign_keys=[identifier_type_id],
        overlaps="tenant",
    )


class SupplierIdentifierType(TimestampMixin, Base):
    """Tenant-configured kind of supplier identification number."""

    __tablename__ = "supplier_identifier_type"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_supplier_identifier_type_tenant"),
        UniqueConstraint("tenant_id", "code", name="uq_supplier_identifier_type_tenant_code"),
        CheckConstraint("char_length(trim(code)) > 0", name="code_nonempty"),
        CheckConstraint("char_length(trim(name)) > 0", name="name_nonempty"),
        CheckConstraint(
            "name_es IS NULL OR char_length(trim(name_es)) > 0",
            name="ck_supplier_identifier_type_name_es_nonempty",
        ),
        CheckConstraint(
            "data_type IN ('alphanumeric', 'numeric', 'numeric_check_digit')",
            name="ck_supplier_identifier_type_data_type",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    name_es: Mapped[str | None] = mapped_column(String(128), nullable=True)
    data_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        server_default=text("'alphanumeric'"),
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    suppliers: Mapped[list[Supplier]] = relationship(
        back_populates="identifier_type",
        overlaps="tenant",
    )


class SupplierContact(TimestampMixin, Base):
    """Optional person or desk for a supplier. Channels are phone, email, and webpage."""

    __tablename__ = "supplier_contact"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_supplier_contact_tenant"),
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
            name="fk_supplier_contact_supplier",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "name IS NULL OR char_length(trim(name)) > 0",
            name="name_nonempty",
        ),
        CheckConstraint(
            "phone IS NULL OR char_length(trim(phone)) > 0",
            name="phone_nonempty",
        ),
        CheckConstraint(
            "email IS NULL OR char_length(trim(email)) > 0",
            name="email_nonempty",
        ),
        CheckConstraint(
            "webpage IS NULL OR char_length(trim(webpage)) > 0",
            name="webpage_nonempty",
        ),
        CheckConstraint(
            "name IS NOT NULL OR phone IS NOT NULL OR email IS NOT NULL OR webpage IS NOT NULL",
            name="contact_has_channel",
        ),
        CheckConstraint(
            "webpage IS NULL OR webpage LIKE 'http://%' OR webpage LIKE 'https://%'",
            name="webpage_scheme",
        ),
        CheckConstraint("sort_order >= 0", name="sort_order_nonneg"),
        Index(
            "ix_supplier_contact_tenant_id_supplier_id",
            "tenant_id",
            "supplier_id",
        ),
        Index(
            "uq_supplier_contact_one_primary",
            "tenant_id",
            "supplier_id",
            unique=True,
            postgresql_where=text("is_primary"),
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    webpage: Mapped[str | None] = mapped_column(String(512), nullable=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False)

    supplier: Mapped[Supplier] = relationship(back_populates="contacts")


class PurchaseOrder(TimestampMixin, Base):
    """Supplier purchase order destined for a site (no stored header status)."""

    __tablename__ = "purchase_order"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "destination_site_id"],
            ["site.tenant_id", "site.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_request_id"],
            ["purchase_request.tenant_id", "purchase_request.id"],
            name="fk_purchase_order_purchase_request",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_purchase_order_created_by",
        ),
        UniqueConstraint("tenant_id", "po_number"),
        CheckConstraint("char_length(trim(po_number)) > 0", name="po_number_nonempty"),
        CheckConstraint(
            "supplier_invoice_ref IS NULL OR char_length(trim(supplier_invoice_ref)) > 0",
            name="supplier_invoice_ref_nonempty",
        ),
        Index("ix_purchase_order_tenant_id_supplier_id", "tenant_id", "supplier_id"),
        Index(
            "ix_purchase_order_tenant_id_destination_site_id",
            "tenant_id",
            "destination_site_id",
        ),
        Index(
            "ix_purchase_order_purchase_request_id",
            "tenant_id",
            "purchase_request_id",
        ),
        Index(
            "ix_purchase_order_tenant_id_created_by_user_id",
            "tenant_id",
            "created_by_user_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    supplier_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    destination_site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    po_number: Mapped[str] = mapped_column(String(64), nullable=False)
    supplier_invoice_ref: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Invoice issue date. Distinct from created_at (when the row was saved) and confirmed_at.
    invoice_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Lifecycle fact only — receiving statuses are derived from receipt rows (FR-3.3).
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    purchase_request_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="purchase_orders")
    supplier: Mapped[Supplier] = relationship(back_populates="purchase_orders")
    destination_site: Mapped[Site] = relationship(back_populates="purchase_orders")
    purchase_request: Mapped[PurchaseRequest | None] = relationship(
        back_populates="purchase_orders",
    )
    lines: Mapped[list[PurchaseOrderLine]] = relationship(
        back_populates="purchase_order",
        cascade="all, delete-orphan",
    )


class PurchaseOrderLine(TimestampMixin, Base):
    """Priced item line on a purchase order; supports explicit cancellation."""

    __tablename__ = "purchase_order_line"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_order.tenant_id", "purchase_order.id"],
            name="fk_po_line_po_tenant_id_po_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_po_line_item_tenant_id_item_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "purchase_order_id",
            "line_number",
            name="uq_po_line_tenant_po_line_number",
        ),
        CheckConstraint("line_number >= 1", name="line_number_positive"),
        CheckConstraint("qty_ordered > 0", name="qty_ordered_positive"),
        CheckConstraint("char_length(trim(qty_uom)) > 0", name="qty_uom_nonempty"),
        CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),
        CheckConstraint(
            "char_length(currency) = 3 AND currency = upper(currency)",
            name="currency_iso4217",
        ),
        Index(
            "ix_po_line_tenant_id_purchase_order_id",
            "tenant_id",
            "purchase_order_id",
        ),
        Index("ix_po_line_tenant_id_item_id", "tenant_id", "item_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    line_number: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    qty_ordered: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    qty_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="lines")
    inventory_item: Mapped[InventoryItem] = relationship(back_populates="purchase_order_lines")
    receipts: Mapped[list[PurchaseOrderLineReceipt]] = relationship(
        back_populates="purchase_order_line",
        cascade="all, delete-orphan",
    )
    inventory_lots: Mapped[list[InventoryLot]] = relationship(
        back_populates="purchase_order_line",
    )


class PurchaseOrderLineReceipt(TimestampMixin, Base):
    """One partial or repeated receipt fact against a purchase-order line (FR-3.3).

    Actual ``unit_cost`` / ``currency`` are captured per receipt (not inherited
    silently from the line). No CHECK caps total received at ``qty_ordered``.
    When FR-3.2 receive runs, ``inventory_lot_id`` links the fact to its lot.
    """

    __tablename__ = "purchase_order_line_receipt"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_line.tenant_id", "purchase_order_line.id"],
            name="fk_po_line_receipt_line_tenant_id_line_id",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "inventory_lot_id"],
            ["inventory_lot.tenant_id", "inventory_lot.id"],
            name="fk_po_line_receipt_lot_tenant_id_lot_id",
        ),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("char_length(trim(qty_uom)) > 0", name="qty_uom_nonempty"),
        CheckConstraint("unit_cost >= 0", name="unit_cost_non_negative"),
        CheckConstraint(
            "char_length(currency) = 3 AND currency = upper(currency)",
            name="currency_iso4217",
        ),
        Index(
            "ix_po_line_receipt_tenant_id_line_id",
            "tenant_id",
            "purchase_order_line_id",
        ),
        Index(
            "ix_po_line_receipt_tenant_id_received_at",
            "tenant_id",
            "received_at",
        ),
        Index(
            "ix_po_line_receipt_tenant_id_inventory_lot_id",
            "tenant_id",
            "inventory_lot_id",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    purchase_order_line_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    inventory_lot_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    qty_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    purchase_order_line: Mapped[PurchaseOrderLine] = relationship(back_populates="receipts")
    inventory_lot: Mapped[InventoryLot | None] = relationship()
    input_transaction: Mapped[InputTransaction | None] = relationship(
        back_populates="purchase_order_line_receipt",
        uselist=False,
    )


class PurchaseOrderLineMetadataCorrection(Base):
    """Append-only audit of line-level fixes on purchase order lines."""

    __tablename__ = "purchase_order_line_metadata_correction"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_line_id"],
            ["purchase_order_line.tenant_id", "purchase_order_line.id"],
            name="fk_po_line_metadata_correction_line",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_po_line_metadata_correction_actor",
        ),
        CheckConstraint("char_length(trim(reason)) >= 3", name="po_line_metadata_correction_reason_len"),
        Index(
            "ix_po_line_metadata_correction_tenant_line",
            "tenant_id",
            "purchase_order_line_id",
            "created_at",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    purchase_order_line_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    fields_changed: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    before_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    after_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )


class PurchaseOrderMetadataCorrection(Base):
    """Append-only audit of header-field fixes on confirmed or draft purchase orders."""

    __tablename__ = "purchase_order_metadata_correction"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_order.tenant_id", "purchase_order.id"],
            name="fk_po_metadata_correction_po",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "created_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_po_metadata_correction_actor",
        ),
        CheckConstraint("char_length(trim(reason)) >= 3", name="po_metadata_correction_reason_len"),
        Index(
            "ix_po_metadata_correction_tenant_po_created",
            "tenant_id",
            "purchase_order_id",
            "created_at",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    fields_changed: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    before_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    after_values: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=text("now()"),
        nullable=False,
    )


class PurchaseOrderAttachment(TimestampMixin, Base):
    """Supplier receipt / invoice file (PDF or image) attached to a purchase order."""

    __tablename__ = "purchase_order_attachment"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "purchase_order_id"],
            ["purchase_order.tenant_id", "purchase_order.id"],
            name="fk_po_attachment_purchase_order",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "uploaded_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_po_attachment_uploaded_by",
        ),
        CheckConstraint("char_length(trim(filename)) > 0", name="po_attachment_filename_nonempty"),
        CheckConstraint(
            "content_type IN ('application/pdf', 'image/jpeg', 'image/png', 'image/webp')",
            name="po_attachment_content_type_known",
        ),
        CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 10485760",
            name="po_attachment_size_range",
        ),
        Index("ix_po_attachment_tenant_id_purchase_order_id", "tenant_id", "purchase_order_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    purchase_order_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    # NULL when DOCUMENT_STORE_BACKEND=s3 (bytes in object storage under po/{tenant}/{id}).
    content: Mapped[bytes | None] = deferred(mapped_column(LargeBinary, nullable=True))
    uploaded_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
