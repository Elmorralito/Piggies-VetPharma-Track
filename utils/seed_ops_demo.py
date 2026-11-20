#!/usr/bin/env python3
# pylint: disable=too-many-lines
"""Seed demo ops data across multiple calendar dates.

Covers catalog, procurements, purchases, consumes, transfers, book
corrections, and audited metadata corrections (PO / PO line / transfer) for
the local ``demo`` tenant — enough rows for Ledger corrections → Audit history.
Safe to re-run; pass ``--force`` to wipe the ``OPSQA`` marker pack and reseed.

Timeline (America/Bogota midday ≈ 17:00 UTC):

* Aug 2026 — first need requests + opening PO/receipt + weekly consumes
* Sep 2026 — transfer lot, completed transfer, mistaken consume + correction,
  transfer metadata audit
* Oct 2026 — top-up receipt, more consumes, open PO + PO/line metadata audits,
  cancelled transfer

Usage (from repo root)::

    DATABASE_URL=postgresql+psycopg://piggies:piggies@localhost:5432/piggies_local \\
      modules/backend/.venv/bin/python utils/seed_ops_demo.py --force
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

TENANT_SLUG = "demo"
MARKER_PRODUCT = "OPSQA"
MARKER_ITEM = "OPSQA-SKU"
DEST_BIN_CODE = "OPS-BIN2"
SUPPLIER_CODE = "OPS-SUP"
PO_PREFIX = "PO-OPS-"


def _uid() -> uuid.UUID:
    return uuid.uuid4()


def _at(year: int, month: int, day: int, hour: int = 17) -> datetime:
    return datetime(year, month, day, hour, 0, tzinfo=UTC)


def _load_context(conn: Connection) -> dict[str, Any]:
    tenant = conn.execute(
        text("SELECT id FROM tenant WHERE slug = :slug"),
        {"slug": TENANT_SLUG},
    ).one_or_none()
    if tenant is None:
        raise SystemExit(f"tenant '{TENANT_SLUG}' not found — run utils/bootstrap_tenant.py first")

    tenant_id = tenant.id
    site = conn.execute(
        text("SELECT id FROM site WHERE tenant_id = :t AND code = 'HQ'"),
        {"t": tenant_id},
    ).one_or_none()
    if site is None:
        raise SystemExit("site HQ not found on demo tenant")

    bin_row = conn.execute(
        text(
            """
            SELECT b.id, b.pen_id
            FROM bin b
            JOIN pen p ON p.tenant_id = b.tenant_id AND p.id = b.pen_id
            JOIN barn br ON br.tenant_id = p.tenant_id AND br.id = p.barn_id
            WHERE b.tenant_id = :t AND br.site_id = :site
            ORDER BY CASE WHEN b.code = '_DEFAULT' THEN 0 ELSE 1 END, b.code
            LIMIT 1
            """
        ),
        {"t": tenant_id, "site": site.id},
    ).one_or_none()
    if bin_row is None:
        bin_row = _ensure_hq_default_bin(conn, tenant_id=tenant_id, site_id=site.id)

    user = conn.execute(
        text("SELECT id FROM app_user WHERE tenant_id = :t ORDER BY email LIMIT 1"),
        {"t": tenant_id},
    ).one_or_none()
    if user is None:
        raise SystemExit("no app_user on demo tenant")

    return {
        "tenant_id": tenant_id,
        "hq_id": site.id,
        "bin_id": bin_row.id,
        "pen_id": bin_row.pen_id,
        "user_id": user.id,
    }


def _ensure_hq_default_bin(
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
) -> Any:
    """Create barn / pen / ``_DEFAULT`` bin under HQ when the site is empty."""
    barn_id, pen_id, bin_id = _uid(), _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO barn (tenant_id, id, site_id, code, name)
            VALUES (:t, :id, :site, 'OPS-BARN', 'Ops smoke barn')
            """
        ),
        {"t": tenant_id, "id": barn_id, "site": site_id},
    )
    conn.execute(
        text(
            """
            INSERT INTO pen (tenant_id, id, barn_id, code, name)
            VALUES (:t, :id, :barn, 'OPS-PEN', 'Ops smoke pen')
            """
        ),
        {"t": tenant_id, "id": pen_id, "barn": barn_id},
    )
    conn.execute(
        text(
            """
            INSERT INTO bin (tenant_id, id, pen_id, code, name)
            VALUES (:t, :id, :pen, '_DEFAULT', 'Default bin')
            """
        ),
        {"t": tenant_id, "id": bin_id, "pen": pen_id},
    )
    return conn.execute(
        text("SELECT id, pen_id FROM bin WHERE tenant_id = :t AND id = :id"),
        {"t": tenant_id, "id": bin_id},
    ).one()


def _marker_ids(conn: Connection, *, tenant_id: uuid.UUID) -> tuple[uuid.UUID, uuid.UUID] | None:
    product = conn.execute(
        text("SELECT id FROM reference_product WHERE tenant_id = :t AND code = :code"),
        {"t": tenant_id, "code": MARKER_PRODUCT},
    ).one_or_none()
    if product is None:
        return None
    item = conn.execute(
        text("SELECT id FROM inventory_item WHERE tenant_id = :t AND code = :code"),
        {"t": tenant_id, "code": MARKER_ITEM},
    ).one_or_none()
    if item is None:
        raise SystemExit(f"marker product {MARKER_PRODUCT} exists without item {MARKER_ITEM}")
    return product.id, item.id


def _wipe_marker_pack(conn: Connection, *, tenant_id: uuid.UUID) -> None:
    ids = _marker_ids(conn, tenant_id=tenant_id)
    if ids is None:
        return
    product_id, item_id = ids

    # Audited corrections reference POs / lines / transfers — drop them first.
    conn.execute(
        text(
            """
            DELETE FROM purchase_order_metadata_correction
            WHERE tenant_id = :t
              AND purchase_order_id IN (
                SELECT id FROM purchase_order
                WHERE tenant_id = :t AND po_number LIKE :prefix
              )
            """
        ),
        {"t": tenant_id, "prefix": f"{PO_PREFIX}%"},
    )
    conn.execute(
        text(
            """
            DELETE FROM purchase_order_line_metadata_correction
            WHERE tenant_id = :t
              AND purchase_order_line_id IN (
                SELECT pol.id
                FROM purchase_order_line pol
                JOIN purchase_order po
                  ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
                WHERE pol.tenant_id = :t AND po.po_number LIKE :prefix
              )
            """
        ),
        {"t": tenant_id, "prefix": f"{PO_PREFIX}%"},
    )
    conn.execute(
        text(
            """
            DELETE FROM stock_transfer_metadata_correction
            WHERE tenant_id = :t
              AND stock_transfer_id IN (
                SELECT id FROM stock_transfer
                WHERE tenant_id = :t AND item_id = :item
              )
            """
        ),
        {"t": tenant_id, "item": item_id},
    )
    conn.execute(
        text("DELETE FROM stock_transfer WHERE tenant_id = :t AND item_id = :item"),
        {"t": tenant_id, "item": item_id},
    )
    # Local demo only: ledger is append-only in production; disable for wipe.
    conn.execute(text("ALTER TABLE input_transaction DISABLE TRIGGER trg_input_transaction_no_delete"))
    try:
        conn.execute(
            text("DELETE FROM input_transaction WHERE tenant_id = :t AND item_id = :item"),
            {"t": tenant_id, "item": item_id},
        )
    finally:
        conn.execute(text("ALTER TABLE input_transaction ENABLE TRIGGER trg_input_transaction_no_delete"))
    conn.execute(
        text(
            """
            DELETE FROM purchase_order_line_receipt
            WHERE tenant_id = :t
              AND inventory_lot_id IN (
                SELECT id FROM inventory_lot WHERE tenant_id = :t AND item_id = :item
              )
            """
        ),
        {"t": tenant_id, "item": item_id},
    )
    conn.execute(
        text("DELETE FROM inventory_lot WHERE tenant_id = :t AND item_id = :item"),
        {"t": tenant_id, "item": item_id},
    )
    conn.execute(
        text(
            """
            DELETE FROM purchase_order_line
            WHERE tenant_id = :t AND item_id = :item
            """
        ),
        {"t": tenant_id, "item": item_id},
    )
    conn.execute(
        text(
            """
            DELETE FROM purchase_order
            WHERE tenant_id = :t AND po_number LIKE :prefix
            """
        ),
        {"t": tenant_id, "prefix": f"{PO_PREFIX}%"},
    )
    conn.execute(
        text(
            """
            DELETE FROM purchase_request_line
            WHERE tenant_id = :t AND reference_product_id = :product
            """
        ),
        {"t": tenant_id, "product": product_id},
    )
    conn.execute(
        text(
            """
            DELETE FROM purchase_request
            WHERE tenant_id = :t AND note LIKE 'Ops QA%'
            """
        ),
        {"t": tenant_id},
    )
    # 0091 removed trg_inventory_item_no_hard_delete; unused rows may DELETE.
    conn.execute(
        text("DELETE FROM inventory_item WHERE tenant_id = :t AND id = :item"),
        {"t": tenant_id, "item": item_id},
    )
    conn.execute(
        text("DELETE FROM reference_product WHERE tenant_id = :t AND id = :product"),
        {"t": tenant_id, "product": product_id},
    )


def _ensure_supplier(conn: Connection, *, tenant_id: uuid.UUID) -> uuid.UUID:
    row = conn.execute(
        text("SELECT id FROM supplier WHERE tenant_id = :t AND code = :code"),
        {"t": tenant_id, "code": SUPPLIER_CODE},
    ).one_or_none()
    if row is not None:
        return row.id
    supplier_id = _uid()
    conn.execute(
        text(
            """
            INSERT INTO supplier (tenant_id, id, code, name, is_active)
            VALUES (:t, :id, :code, :name, true)
            """
        ),
        {
            "t": tenant_id,
            "id": supplier_id,
            "code": SUPPLIER_CODE,
            "name": "Ops Demo Supplier",
        },
    )
    return supplier_id


def _ensure_dest_bin(
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    pen_id: uuid.UUID,
) -> uuid.UUID:
    row = conn.execute(
        text("SELECT id FROM bin WHERE tenant_id = :t AND code = :code"),
        {"t": tenant_id, "code": DEST_BIN_CODE},
    ).one_or_none()
    if row is not None:
        return row.id
    bin_id = _uid()
    conn.execute(
        text(
            """
            INSERT INTO bin (tenant_id, id, pen_id, code, name)
            VALUES (:t, :id, :pen, :code, :name)
            """
        ),
        {
            "t": tenant_id,
            "id": bin_id,
            "pen": pen_id,
            "code": DEST_BIN_CODE,
            "name": "Ops transfer bin",
        },
    )
    return bin_id


def _insert_catalog(
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    supplier_id: uuid.UUID,
    user_id: uuid.UUID,
) -> tuple[uuid.UUID, uuid.UUID]:
    product_id, item_id = _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO reference_product
              (tenant_id, id, code, name, item_class, base_uom, is_active,
               presentation, characteristics)
            VALUES
              (:t, :id, :code, :name, 'supply', 'ea', true,
               'bottle', 'Ops sync QA antiseptic supply')
            """
        ),
        {
            "t": tenant_id,
            "id": product_id,
            "code": MARKER_PRODUCT,
            "name": "Ops QA Antiseptic",
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO inventory_item
              (tenant_id, id, code, name, item_class, base_uom, is_active,
               reference_product_id, supplier_id, supplier_sku,
               unit_price, currency, created_by_user_id)
            VALUES
              (:t, :id, :code, :name, 'supply', 'ea', true,
               :product, :supplier, 'OPS-SKU-1',
               :price, 'USD', :actor)
            """
        ),
        {
            "t": tenant_id,
            "id": item_id,
            "code": MARKER_ITEM,
            "name": "Ops QA Antiseptic · 1ea",
            "product": product_id,
            "supplier": supplier_id,
            "price": Decimal("4.75"),
            "actor": user_id,
        },
    )
    return product_id, item_id


def _confirm_po(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    supplier_id: uuid.UUID,
    site_id: uuid.UUID,
    item_id: uuid.UUID,
    po_number: str,
    qty: Decimal,
    confirmed_at: datetime,
    unit_cost: Decimal,
    actor_user_id: uuid.UUID,
    purchase_request_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    po_id, line_id = _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO purchase_order (
                tenant_id, id, supplier_id, destination_site_id, po_number,
                confirmed_at, created_by_user_id, purchase_request_id
            )
            VALUES (
                :t, :id, :supplier, :site, :po,
                :when, :actor, :pr
            )
            """
        ),
        {
            "t": tenant_id,
            "id": po_id,
            "supplier": supplier_id,
            "site": site_id,
            "po": po_number,
            "when": confirmed_at,
            "actor": actor_user_id,
            "pr": purchase_request_id,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO purchase_order_line (
                tenant_id, id, purchase_order_id, line_number, item_id,
                qty_ordered, qty_uom, unit_cost, currency
            )
            VALUES (
                :t, :id, :po, 1, :item,
                :qty, 'ea', :cost, 'USD'
            )
            """
        ),
        {
            "t": tenant_id,
            "id": line_id,
            "po": po_id,
            "item": item_id,
            "qty": qty,
            "cost": unit_cost,
        },
    )
    return po_id, line_id


def _receive_line(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    line_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    actor_user_id: uuid.UUID,
    quantity: Decimal,
    when: datetime,
    lot_code: str,
    unit_cost: Decimal,
) -> uuid.UUID:
    lot_id, receipt_id, txn_id = _uid(), _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO inventory_lot (
                tenant_id, id, item_id, bin_id, purchase_order_line_id,
                lot_code, expiry_date, received_at
            )
            VALUES (
                :t, :id, :item, :bin, :line,
                :lot, :expiry, :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": lot_id,
            "item": item_id,
            "bin": bin_id,
            "line": line_id,
            "lot": lot_code,
            "expiry": date(2027, 12, 31),
            "when": when,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO purchase_order_line_receipt (
                tenant_id, id, purchase_order_line_id, inventory_lot_id,
                quantity, qty_uom, unit_cost, currency, received_at
            )
            VALUES (
                :t, :id, :line, :lot,
                :qty, 'ea', :cost, 'USD', :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": receipt_id,
            "line": line_id,
            "lot": lot_id,
            "qty": quantity,
            "cost": unit_cost,
            "when": when,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, unit_cost, currency, occurred_at,
                purchase_order_line_receipt_id, actor_user_id
            )
            VALUES (
                :t, :id, :item, :bin, :lot, 'receipt',
                :qty, 'ea', :cost, 'USD', :when,
                :receipt, :actor
            )
            """
        ),
        {
            "t": tenant_id,
            "id": txn_id,
            "item": item_id,
            "bin": bin_id,
            "lot": lot_id,
            "qty": quantity,
            "cost": unit_cost,
            "when": when,
            "receipt": receipt_id,
            "actor": actor_user_id,
        },
    )
    return lot_id


def _consume(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    lot_id: uuid.UUID,
    quantity: Decimal,
    when: datetime,
    actor_user_id: uuid.UUID,
) -> uuid.UUID:
    txn_id = _uid()
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, occurred_at, actor_user_id
            )
            VALUES (
                :t, :id, :item, :bin, :lot, 'consumption',
                :qty, 'ea', :when, :actor
            )
            """
        ),
        {
            "t": tenant_id,
            "id": txn_id,
            "item": item_id,
            "bin": bin_id,
            "lot": lot_id,
            "qty": -abs(quantity),
            "when": when,
            "actor": actor_user_id,
        },
    )
    return txn_id


def _correct(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    original_txn_id: uuid.UUID,
    item_id: uuid.UUID,
    bin_id: uuid.UUID,
    lot_id: uuid.UUID,
    original_quantity: Decimal,
    when: datetime,
    actor_user_id: uuid.UUID,
) -> uuid.UUID:
    txn_id = _uid()
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, occurred_at, actor_user_id,
                corrects_transaction_id
            )
            VALUES (
                :t, :id, :item, :bin, :lot, 'adjustment',
                :qty, 'ea', :when, :actor,
                :original
            )
            """
        ),
        {
            "t": tenant_id,
            "id": txn_id,
            "item": item_id,
            "bin": bin_id,
            "lot": lot_id,
            "qty": -original_quantity,
            "when": when,
            "actor": actor_user_id,
            "original": original_txn_id,
        },
    )
    return txn_id


def _insert_purchase_request(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    site_id: uuid.UUID,
    product_id: uuid.UUID,
    item_id: uuid.UUID | None,
    status: str,
    note: str,
    qty: Decimal,
    requested_by: uuid.UUID,
    decided_by: uuid.UUID | None = None,
    decided_at: datetime | None = None,
    converted_by: uuid.UUID | None = None,
    converted_at: datetime | None = None,
) -> uuid.UUID:
    request_id = _uid()
    conn.execute(
        text(
            """
            INSERT INTO purchase_request (
                tenant_id, id, destination_site_id, status, version, note,
                requested_by_user_id, decided_at, decided_by_user_id,
                converted_at, converted_by_user_id
            )
            VALUES (
                :t, :id, :site, :status, 1, :note,
                :requested_by, :decided_at, :decided_by,
                :converted_at, :converted_by
            )
            """
        ),
        {
            "t": tenant_id,
            "id": request_id,
            "site": site_id,
            "status": status,
            "note": note,
            "requested_by": requested_by,
            "decided_at": decided_at,
            "decided_by": decided_by,
            "converted_at": converted_at,
            "converted_by": converted_by,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO purchase_request_line (
                tenant_id, id, purchase_request_id, line_number,
                reference_product_id, item_id, qty_requested, qty_uom
            )
            VALUES (
                :t, :id, :request, 1,
                :product, :item, :qty, 'ea'
            )
            """
        ),
        {
            "t": tenant_id,
            "id": _uid(),
            "request": request_id,
            "product": product_id,
            "item": item_id,
            "qty": qty,
        },
    )
    return request_id


def _complete_transfer(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    item_id: uuid.UUID,
    lot_id: uuid.UUID,
    source_bin_id: uuid.UUID,
    destination_bin_id: uuid.UUID,
    quantity: Decimal,
    initiated_at: datetime,
    completed_at: datetime,
    actor_user_id: uuid.UUID,
) -> uuid.UUID:
    outbound_id, inbound_id, transfer_id = _uid(), _uid(), _uid()
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, occurred_at, actor_user_id
            )
            VALUES (
                :t, :id, :item, :bin, :lot, 'transfer_out',
                :qty, 'ea', :when, :actor
            )
            """
        ),
        {
            "t": tenant_id,
            "id": outbound_id,
            "item": item_id,
            "bin": source_bin_id,
            "lot": lot_id,
            "qty": -abs(quantity),
            "when": completed_at,
            "actor": actor_user_id,
        },
    )
    conn.execute(
        text(
            """
            INSERT INTO input_transaction (
                tenant_id, id, item_id, bin_id, lot_id, movement_type,
                quantity, quantity_uom, occurred_at, actor_user_id
            )
            VALUES (
                :t, :id, :item, :bin, :lot, 'transfer_in',
                :qty, 'ea', :when, :actor
            )
            """
        ),
        {
            "t": tenant_id,
            "id": inbound_id,
            "item": item_id,
            "bin": destination_bin_id,
            "lot": lot_id,
            "qty": abs(quantity),
            "when": completed_at,
            "actor": actor_user_id,
        },
    )
    conn.execute(
        text(
            """
            UPDATE inventory_lot
            SET bin_id = :dest
            WHERE tenant_id = :t AND id = :lot
            """
        ),
        {"t": tenant_id, "lot": lot_id, "dest": destination_bin_id},
    )
    conn.execute(
        text(
            """
            INSERT INTO stock_transfer (
                tenant_id, id, status, item_id, lot_id,
                source_bin_id, destination_bin_id, quantity, quantity_uom,
                outbound_transaction_id, inbound_transaction_id,
                actor_user_id, initiated_at, completed_at
            )
            VALUES (
                :t, :id, 'completed', :item, :lot,
                :src, :dest, :qty, 'ea',
                :out, :inn,
                :actor, :init, :done
            )
            """
        ),
        {
            "t": tenant_id,
            "id": transfer_id,
            "item": item_id,
            "lot": lot_id,
            "src": source_bin_id,
            "dest": destination_bin_id,
            "qty": abs(quantity),
            "out": outbound_id,
            "inn": inbound_id,
            "actor": actor_user_id,
            "init": initiated_at,
            "done": completed_at,
        },
    )
    return transfer_id


def _insert_po_metadata_correction(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    purchase_order_id: uuid.UUID,
    reason: str,
    fields_changed: list[str],
    before_values: dict[str, Any],
    after_values: dict[str, Any],
    actor_user_id: uuid.UUID,
    created_at: datetime,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO purchase_order_metadata_correction (
                tenant_id, id, purchase_order_id, reason,
                fields_changed, before_values, after_values,
                created_by_user_id, created_at
            )
            VALUES (
                :t, :id, :po, :reason,
                CAST(:fields AS jsonb), CAST(:before AS jsonb), CAST(:after AS jsonb),
                :actor, :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": _uid(),
            "po": purchase_order_id,
            "reason": reason,
            "fields": json.dumps(fields_changed),
            "before": json.dumps(before_values),
            "after": json.dumps(after_values),
            "actor": actor_user_id,
            "when": created_at,
        },
    )


def _insert_po_line_metadata_correction(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    purchase_order_line_id: uuid.UUID,
    reason: str,
    fields_changed: list[str],
    before_values: dict[str, Any],
    after_values: dict[str, Any],
    actor_user_id: uuid.UUID,
    created_at: datetime,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO purchase_order_line_metadata_correction (
                tenant_id, id, purchase_order_line_id, reason,
                fields_changed, before_values, after_values,
                created_by_user_id, created_at
            )
            VALUES (
                :t, :id, :line, :reason,
                CAST(:fields AS jsonb), CAST(:before AS jsonb), CAST(:after AS jsonb),
                :actor, :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": _uid(),
            "line": purchase_order_line_id,
            "reason": reason,
            "fields": json.dumps(fields_changed),
            "before": json.dumps(before_values),
            "after": json.dumps(after_values),
            "actor": actor_user_id,
            "when": created_at,
        },
    )


def _insert_transfer_metadata_correction(  # pylint: disable=too-many-arguments
    conn: Connection,
    *,
    tenant_id: uuid.UUID,
    stock_transfer_id: uuid.UUID,
    reason: str,
    fields_changed: list[str],
    before_values: dict[str, Any],
    after_values: dict[str, Any],
    actor_user_id: uuid.UUID,
    created_at: datetime,
) -> None:
    conn.execute(
        text(
            """
            INSERT INTO stock_transfer_metadata_correction (
                tenant_id, id, stock_transfer_id, reason,
                fields_changed, before_values, after_values,
                created_by_user_id, created_at
            )
            VALUES (
                :t, :id, :xfer, :reason,
                CAST(:fields AS jsonb), CAST(:before AS jsonb), CAST(:after AS jsonb),
                :actor, :when
            )
            """
        ),
        {
            "t": tenant_id,
            "id": _uid(),
            "xfer": stock_transfer_id,
            "reason": reason,
            "fields": json.dumps(fields_changed),
            "before": json.dumps(before_values),
            "after": json.dumps(after_values),
            "actor": actor_user_id,
            "when": created_at,
        },
    )


def _seed_pack(conn: Connection, ctx: dict[str, Any]) -> bool:  # pylint: disable=too-many-locals
    tenant_id = ctx["tenant_id"]
    if _marker_ids(conn, tenant_id=tenant_id) is not None:
        return False

    supplier_id = _ensure_supplier(conn, tenant_id=tenant_id)
    dest_bin_id = _ensure_dest_bin(conn, tenant_id=tenant_id, pen_id=ctx["pen_id"])
    product_id, item_id = _insert_catalog(
        conn,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        user_id=ctx["user_id"],
    )
    unit_cost = Decimal("4.75")
    actor = ctx["user_id"]
    hq = ctx["hq_id"]
    src_bin = ctx["bin_id"]

    # --- Purchases across early August ---
    _insert_purchase_request(
        conn,
        tenant_id=tenant_id,
        site_id=hq,
        product_id=product_id,
        item_id=item_id,
        status="draft",
        note="Ops QA draft need — waiting approval",
        qty=Decimal("20"),
        requested_by=actor,
    )
    _insert_purchase_request(
        conn,
        tenant_id=tenant_id,
        site_id=hq,
        product_id=product_id,
        item_id=item_id,
        status="approved",
        note="Ops QA approved need — ready to convert",
        qty=Decimal("15"),
        requested_by=actor,
        decided_by=actor,
        decided_at=_at(2026, 8, 5),
    )
    converted_pr = _insert_purchase_request(
        conn,
        tenant_id=tenant_id,
        site_id=hq,
        product_id=product_id,
        item_id=item_id,
        status="converted",
        note="Ops QA converted need → PO-OPS-01",
        qty=Decimal("100"),
        requested_by=actor,
        decided_by=actor,
        decided_at=_at(2026, 8, 8),
        converted_by=actor,
        converted_at=_at(2026, 8, 11),
    )

    # --- Procurements: opening stock Aug 11 ---
    _main_po, main_line = _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        site_id=hq,
        item_id=item_id,
        po_number=f"{PO_PREFIX}01",
        qty=Decimal("100"),
        confirmed_at=_at(2026, 8, 11),
        unit_cost=unit_cost,
        actor_user_id=actor,
        purchase_request_id=converted_pr,
    )
    main_lot = _receive_line(
        conn,
        tenant_id=tenant_id,
        line_id=main_line,
        item_id=item_id,
        bin_id=src_bin,
        actor_user_id=actor,
        quantity=Decimal("100"),
        when=_at(2026, 8, 11, 18),
        lot_code="L-OPS-MAIN",
        unit_cost=unit_cost,
    )

    # Weekly August consumes (Wednesdays)
    for day, qty in (
        (12, Decimal("3")),
        (19, Decimal("4")),
        (26, Decimal("5")),
    ):
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=src_bin,
            lot_id=main_lot,
            quantity=qty,
            when=_at(2026, 8, day),
            actor_user_id=actor,
        )

    # --- September: transfer lot + completed transfer ---
    _xfer_po, xfer_line = _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        site_id=hq,
        item_id=item_id,
        po_number=f"{PO_PREFIX}02",
        qty=Decimal("12"),
        confirmed_at=_at(2026, 9, 1),
        unit_cost=unit_cost,
        actor_user_id=actor,
    )
    xfer_lot = _receive_line(
        conn,
        tenant_id=tenant_id,
        line_id=xfer_line,
        item_id=item_id,
        bin_id=src_bin,
        actor_user_id=actor,
        quantity=Decimal("12"),
        when=_at(2026, 9, 2),
        lot_code="L-OPS-XFER",
        unit_cost=unit_cost,
    )
    sep_xfer_id = _complete_transfer(
        conn,
        tenant_id=tenant_id,
        item_id=item_id,
        lot_id=xfer_lot,
        source_bin_id=src_bin,
        destination_bin_id=dest_bin_id,
        quantity=Decimal("12"),
        initiated_at=_at(2026, 9, 8, 10),
        completed_at=_at(2026, 9, 8, 16),
        actor_user_id=actor,
    )
    # Audited transfer timestamp fix (Audit history → stock_transfer kind)
    conn.execute(
        text(
            """
            UPDATE stock_transfer
            SET initiated_at = :new_init
            WHERE tenant_id = :t AND id = :id
            """
        ),
        {"t": tenant_id, "id": sep_xfer_id, "new_init": _at(2026, 9, 8, 9)},
    )
    _insert_transfer_metadata_correction(
        conn,
        tenant_id=tenant_id,
        stock_transfer_id=sep_xfer_id,
        reason="Ops QA: fix transfer start time recorded an hour late",
        fields_changed=["initiated_at"],
        before_values={
            "destination_bin_id": str(dest_bin_id),
            "initiated_at": _at(2026, 9, 8, 10).isoformat(),
            "completed_at": _at(2026, 9, 8, 16).isoformat(),
            "quantity": "12",
        },
        after_values={
            "destination_bin_id": str(dest_bin_id),
            "initiated_at": _at(2026, 9, 8, 9).isoformat(),
            "completed_at": _at(2026, 9, 8, 16).isoformat(),
            "quantity": "12",
        },
        actor_user_id=actor,
        created_at=_at(2026, 9, 9, 11),
    )

    # September weekly consumes + mistaken consume later corrected
    for day, qty in (
        (3, Decimal("2")),
        (10, Decimal("3")),
        (17, Decimal("4")),
    ):
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=src_bin,
            lot_id=main_lot,
            quantity=qty,
            when=_at(2026, 9, day),
            actor_user_id=actor,
        )

    mistaken = _consume(
        conn,
        tenant_id=tenant_id,
        item_id=item_id,
        bin_id=src_bin,
        lot_id=main_lot,
        quantity=Decimal("6"),
        when=_at(2026, 9, 22),
        actor_user_id=actor,
    )
    _correct(
        conn,
        tenant_id=tenant_id,
        original_txn_id=mistaken,
        item_id=item_id,
        bin_id=src_bin,
        lot_id=main_lot,
        original_quantity=Decimal("-6"),
        when=_at(2026, 9, 24),
        actor_user_id=actor,
    )

    # Cancelled transfer attempt mid-September (no legs)
    conn.execute(
        text(
            """
            INSERT INTO stock_transfer (
                tenant_id, id, status, item_id, lot_id,
                source_bin_id, destination_bin_id, quantity, quantity_uom,
                actor_user_id, initiated_at, cancelled_at
            )
            VALUES (
                :t, :id, 'cancelled', :item, :lot,
                :src, :dest, :qty, 'ea',
                :actor, :init, :cancel
            )
            """
        ),
        {
            "t": tenant_id,
            "id": _uid(),
            "item": item_id,
            "lot": main_lot,
            "src": src_bin,
            "dest": dest_bin_id,
            "qty": Decimal("8"),
            "actor": actor,
            "init": _at(2026, 9, 15, 11),
            "cancel": _at(2026, 9, 15, 15),
        },
    )

    # --- October: top-up receipt + more activity ---
    _topup_po, topup_line = _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        site_id=hq,
        item_id=item_id,
        po_number=f"{PO_PREFIX}03",
        qty=Decimal("40"),
        confirmed_at=_at(2026, 10, 1),
        unit_cost=Decimal("4.90"),
        actor_user_id=actor,
    )
    topup_lot = _receive_line(
        conn,
        tenant_id=tenant_id,
        line_id=topup_line,
        item_id=item_id,
        bin_id=src_bin,
        actor_user_id=actor,
        quantity=Decimal("40"),
        when=_at(2026, 10, 2),
        lot_code="L-OPS-TOPUP",
        unit_cost=Decimal("4.90"),
    )

    for day, qty in (
        (6, Decimal("3")),
        (13, Decimal("4")),
        (20, Decimal("2")),
        (27, Decimal("5")),
    ):
        _consume(
            conn,
            tenant_id=tenant_id,
            item_id=item_id,
            bin_id=src_bin,
            lot_id=topup_lot if day >= 13 else main_lot,
            quantity=qty,
            when=_at(2026, 10, day),
            actor_user_id=actor,
        )

    # Small dedicated lot received then transferred later in October
    _late_po, late_xfer_line = _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        site_id=hq,
        item_id=item_id,
        po_number=f"{PO_PREFIX}04",
        qty=Decimal("5"),
        confirmed_at=_at(2026, 10, 10),
        unit_cost=unit_cost,
        actor_user_id=actor,
    )
    late_xfer_lot = _receive_line(
        conn,
        tenant_id=tenant_id,
        line_id=late_xfer_line,
        item_id=item_id,
        bin_id=src_bin,
        actor_user_id=actor,
        quantity=Decimal("5"),
        when=_at(2026, 10, 10, 18),
        lot_code="L-OPS-XFER2",
        unit_cost=unit_cost,
    )
    _complete_transfer(
        conn,
        tenant_id=tenant_id,
        item_id=item_id,
        lot_id=late_xfer_lot,
        source_bin_id=src_bin,
        destination_bin_id=dest_bin_id,
        quantity=Decimal("5"),
        initiated_at=_at(2026, 10, 14, 9),
        completed_at=_at(2026, 10, 14, 14),
        actor_user_id=actor,
    )

    # Open (unreceived) PO near end of window + metadata audits for Audit history
    open_po_id, open_line_id = _confirm_po(
        conn,
        tenant_id=tenant_id,
        supplier_id=supplier_id,
        site_id=hq,
        item_id=item_id,
        po_number=f"{PO_PREFIX}OPEN",
        qty=Decimal("40"),
        confirmed_at=_at(2026, 10, 22),
        unit_cost=unit_cost,
        actor_user_id=actor,
    )
    conn.execute(
        text(
            """
            UPDATE purchase_order
            SET invoice_date = :inv_date, supplier_invoice_ref = :inv_ref
            WHERE tenant_id = :t AND id = :id
            """
        ),
        {
            "t": tenant_id,
            "id": open_po_id,
            "inv_date": date(2026, 10, 21),
            "inv_ref": "INV-OPS-OPEN-1",
        },
    )
    _insert_po_metadata_correction(
        conn,
        tenant_id=tenant_id,
        purchase_order_id=open_po_id,
        reason="Ops QA: supplier invoice details arrived after PO confirm",
        fields_changed=["invoice_date", "supplier_invoice_ref"],
        before_values={
            "destination_site_id": str(hq),
            "supplier_id": str(supplier_id),
            "invoice_date": None,
            "supplier_invoice_ref": None,
        },
        after_values={
            "destination_site_id": str(hq),
            "supplier_id": str(supplier_id),
            "invoice_date": "2026-10-21",
            "supplier_invoice_ref": "INV-OPS-OPEN-1",
        },
        actor_user_id=actor,
        created_at=_at(2026, 10, 23, 12),
    )
    conn.execute(
        text(
            """
            UPDATE purchase_order_line
            SET unit_cost = :cost
            WHERE tenant_id = :t AND id = :id
            """
        ),
        {"t": tenant_id, "id": open_line_id, "cost": Decimal("4.95")},
    )
    _insert_po_line_metadata_correction(
        conn,
        tenant_id=tenant_id,
        purchase_order_line_id=open_line_id,
        reason="Ops QA: quote revised after confirm — unit cost bump",
        fields_changed=["unit_cost"],
        before_values={"unit_cost": "4.75", "qty_ordered": "40"},
        after_values={"unit_cost": "4.95", "qty_ordered": "40"},
        actor_user_id=actor,
        created_at=_at(2026, 10, 24, 10),
    )
    # Soft-delete then restore the open PO so Audit history shows both lifecycle actions.
    soft_delete_at = _at(2026, 10, 25, 9)
    conn.execute(
        text(
            """
            UPDATE purchase_order
            SET cancelled_at = :when
            WHERE tenant_id = :t AND id = :id
            """
        ),
        {"t": tenant_id, "id": open_po_id, "when": soft_delete_at},
    )
    conn.execute(
        text(
            """
            UPDATE purchase_order_line
            SET cancelled_at = :when
            WHERE tenant_id = :t AND id = :id AND cancelled_at IS NULL
            """
        ),
        {"t": tenant_id, "id": open_line_id, "when": soft_delete_at},
    )
    _insert_po_metadata_correction(
        conn,
        tenant_id=tenant_id,
        purchase_order_id=open_po_id,
        reason="Ops QA: soft-delete unreceived OPEN order entered by mistake",
        fields_changed=["cancelled_at", "lines_cancelled"],
        before_values={"cancelled_at": None, "line_ids_cancelled": []},
        after_values={
            "cancelled_at": soft_delete_at.isoformat(),
            "line_ids_cancelled": [str(open_line_id)],
        },
        actor_user_id=actor,
        created_at=soft_delete_at,
    )
    restore_at = _at(2026, 10, 26, 11)
    conn.execute(
        text(
            """
            UPDATE purchase_order
            SET cancelled_at = NULL
            WHERE tenant_id = :t AND id = :id
            """
        ),
        {"t": tenant_id, "id": open_po_id},
    )
    conn.execute(
        text(
            """
            UPDATE purchase_order_line
            SET cancelled_at = NULL
            WHERE tenant_id = :t AND id = :id AND cancelled_at = :when
            """
        ),
        {"t": tenant_id, "id": open_line_id, "when": soft_delete_at},
    )
    _insert_po_metadata_correction(
        conn,
        tenant_id=tenant_id,
        purchase_order_id=open_po_id,
        reason="Ops QA: restore OPEN order after confirming it was still needed",
        fields_changed=["cancelled_at", "lines_restored"],
        before_values={
            "cancelled_at": soft_delete_at.isoformat(),
            "line_ids_restored": [],
        },
        after_values={"cancelled_at": None, "line_ids_restored": [str(open_line_id)]},
        actor_user_id=actor,
        created_at=restore_at,
    )

    # Late October purchase requests still in flight
    _insert_purchase_request(
        conn,
        tenant_id=tenant_id,
        site_id=hq,
        product_id=product_id,
        item_id=item_id,
        status="draft",
        note="Ops QA late-October draft restock",
        qty=Decimal("25"),
        requested_by=actor,
    )
    _insert_purchase_request(
        conn,
        tenant_id=tenant_id,
        site_id=hq,
        product_id=product_id,
        item_id=item_id,
        status="approved",
        note="Ops QA late-October approved restock",
        qty=Decimal("30"),
        requested_by=actor,
        decided_by=actor,
        decided_at=_at(2026, 10, 28),
    )
    return True


def seed(engine: Engine, *, force: bool) -> None:
    with engine.begin() as conn:
        ctx = _load_context(conn)
        if force:
            _wipe_marker_pack(conn, tenant_id=ctx["tenant_id"])
            print(f"Wiped prior {MARKER_PRODUCT} pack.")
        seeded = _seed_pack(conn, ctx)

    if seeded:
        print(
            "\n".join(
                [
                    "Ops demo seed (multi-date Aug–Oct 2026):",
                    f"  - catalog: product {MARKER_PRODUCT} + item {MARKER_ITEM}",
                    f"  - supplier: {SUPPLIER_CODE}",
                    "  - purchases: draft/approved/converted across Aug + late Oct",
                    "  - procurements: PO-OPS-01..04 + PO-OPS-OPEN on distinct dates",
                    "  - consumes: weekly through Aug/Sep/Oct",
                    "  - book correction: Sep 22 mistake → Sep 24 reverse",
                    "  - audit history: ledger + transfer (Sep) + PO/line metadata + soft-delete/restore (Oct OPEN)",
                    f"  - transfers: completed Sep 8 + Oct 14 → {DEST_BIN_CODE}; cancelled Sep 15",
                ]
            )
        )
    else:
        print(f"Ops demo seed skipped ({MARKER_PRODUCT} already present). Re-run with --force to wipe and reseed.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed multi-date ops demo data.")
    parser.add_argument(
        "--force",
        action="store_true",
        help=f"Wipe existing {MARKER_PRODUCT} pack before seeding.",
    )
    args = parser.parse_args()

    url = os.environ.get("DATABASE_URL")
    if not url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2
    engine = create_engine(url)
    try:
        seed(engine, force=args.force)
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
