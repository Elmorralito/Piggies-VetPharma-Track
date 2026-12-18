"""Backfill PO confirm/receive ledger times from ``purchase_order.invoice_date``.

Aligns ``confirmed_at``, line receipts, receipt ledger rows, and lot ``received_at``
with invoice date at noon UTC (capped at ``now()``), matching ``default_order_event_time``.
"""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.engine import Connection

# Invoice calendar day at 12:00 UTC as timestamptz, never after now().
_INVOICE_EVENT_AT = """
LEAST(
    (po.invoice_date::timestamp + TIME '12:00:00') AT TIME ZONE 'UTC',
    now()
)
"""

# Use CAST(... AS uuid): bare `:tenant_id::uuid` is a SyntaxError under SQLAlchemy binds.
_TENANT_FILTER_PO = "AND (CAST(:tenant_id AS uuid) IS NULL OR po.tenant_id = CAST(:tenant_id AS uuid))"
_TENANT_FILTER_POL = "AND (CAST(:tenant_id AS uuid) IS NULL OR pol.tenant_id = CAST(:tenant_id AS uuid))"
_TENANT_FILTER_R = "AND (CAST(:tenant_id AS uuid) IS NULL OR r.tenant_id = CAST(:tenant_id AS uuid))"
_TENANT_FILTER_T = "AND (CAST(:tenant_id AS uuid) IS NULL OR t.tenant_id = CAST(:tenant_id AS uuid))"
_TENANT_FILTER_L = "AND (CAST(:tenant_id AS uuid) IS NULL OR l.tenant_id = CAST(:tenant_id AS uuid))"


def _params(tenant_id: UUID | None) -> dict[str, object]:
    return {"tenant_id": tenant_id}


def count_candidates(connection: Connection, *, tenant_id: UUID | None = None) -> dict[str, int]:
    """Rows that would change (for dry-run reporting)."""
    counts: dict[str, int] = {}
    params = _params(tenant_id)

    counts["purchase_order"] = connection.execute(
        text(
            f"""
            SELECT count(*)::int
            FROM purchase_order po
            WHERE po.invoice_date IS NOT NULL
              AND po.confirmed_at IS NOT NULL
              {_TENANT_FILTER_PO}
              AND po.confirmed_at IS DISTINCT FROM {_INVOICE_EVENT_AT}
            """
        ),
        params,
    ).scalar_one()

    event_from_po = _INVOICE_EVENT_AT  # po alias in subquery below
    counts["purchase_order_line_receipt"] = connection.execute(
        text(
            f"""
            SELECT count(*)::int
            FROM purchase_order_line_receipt r
            JOIN purchase_order_line pol
              ON pol.tenant_id = r.tenant_id AND pol.id = r.purchase_order_line_id
            JOIN purchase_order po
              ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
            WHERE po.invoice_date IS NOT NULL
              {_TENANT_FILTER_POL}
              AND r.received_at IS DISTINCT FROM {event_from_po}
            """
        ),
        params,
    ).scalar_one()

    counts["input_transaction"] = connection.execute(
        text(
            f"""
            SELECT count(*)::int
            FROM input_transaction t
            JOIN purchase_order_line_receipt r
              ON r.tenant_id = t.tenant_id AND r.id = t.purchase_order_line_receipt_id
            JOIN purchase_order_line pol
              ON pol.tenant_id = r.tenant_id AND pol.id = r.purchase_order_line_id
            JOIN purchase_order po
              ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
            WHERE t.movement_type = 'receipt'
              AND po.invoice_date IS NOT NULL
              {_TENANT_FILTER_T}
              AND t.occurred_at IS DISTINCT FROM {event_from_po}
            """
        ),
        params,
    ).scalar_one()

    counts["inventory_lot"] = connection.execute(
        text(
            f"""
            SELECT count(*)::int
            FROM inventory_lot l
            JOIN purchase_order_line_receipt r
              ON r.tenant_id = l.tenant_id AND r.inventory_lot_id = l.id
            JOIN purchase_order_line pol
              ON pol.tenant_id = r.tenant_id AND pol.id = r.purchase_order_line_id
            JOIN purchase_order po
              ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
            WHERE po.invoice_date IS NOT NULL
              AND r.inventory_lot_id IS NOT NULL
              {_TENANT_FILTER_L}
              AND l.received_at IS DISTINCT FROM {event_from_po}
            """
        ),
        params,
    ).scalar_one()

    return counts


def apply_backfill(connection: Connection, *, tenant_id: UUID | None = None) -> dict[str, int]:
    """Apply backfill; returns updated row counts per table."""
    params = _params(tenant_id)
    updated: dict[str, int] = {}

    event = _INVOICE_EVENT_AT

    updated["purchase_order"] = connection.execute(
        text(
            f"""
            UPDATE purchase_order po
            SET confirmed_at = {event}
            WHERE po.invoice_date IS NOT NULL
              AND po.confirmed_at IS NOT NULL
              {_TENANT_FILTER_PO}
              AND po.confirmed_at IS DISTINCT FROM {event}
            """
        ),
        params,
    ).rowcount

    updated["purchase_order_line_receipt"] = connection.execute(
        text(
            f"""
            UPDATE purchase_order_line_receipt r
            SET received_at = {event}
            FROM purchase_order_line pol
            JOIN purchase_order po
              ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
            WHERE pol.tenant_id = r.tenant_id
              AND pol.id = r.purchase_order_line_id
              AND po.invoice_date IS NOT NULL
              {_TENANT_FILTER_POL}
              AND r.received_at IS DISTINCT FROM {event}
            """
        ),
        params,
    ).rowcount

    # Ledger rows are append-only (trg_input_transaction_no_update). This one-shot
    # historical backfill must disable that trigger for the UPDATE only.
    connection.execute(text("ALTER TABLE input_transaction DISABLE TRIGGER trg_input_transaction_no_update"))
    try:
        updated["input_transaction"] = connection.execute(
            text(
                f"""
                UPDATE input_transaction t
                SET occurred_at = {event}
                FROM purchase_order_line_receipt r
                JOIN purchase_order_line pol
                  ON pol.tenant_id = r.tenant_id AND pol.id = r.purchase_order_line_id
                JOIN purchase_order po
                  ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
                WHERE t.tenant_id = r.tenant_id
                  AND t.purchase_order_line_receipt_id = r.id
                  AND t.movement_type = 'receipt'
                  AND po.invoice_date IS NOT NULL
                  {_TENANT_FILTER_T}
                  AND t.occurred_at IS DISTINCT FROM {event}
                """
            ),
            params,
        ).rowcount
    finally:
        connection.execute(text("ALTER TABLE input_transaction ENABLE TRIGGER trg_input_transaction_no_update"))

    updated["inventory_lot"] = connection.execute(
        text(
            f"""
            UPDATE inventory_lot l
            SET received_at = {event}
            FROM purchase_order_line_receipt r
            JOIN purchase_order_line pol
              ON pol.tenant_id = r.tenant_id AND pol.id = r.purchase_order_line_id
            JOIN purchase_order po
              ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
            WHERE l.tenant_id = r.tenant_id
              AND l.id = r.inventory_lot_id
              AND r.inventory_lot_id IS NOT NULL
              AND po.invoice_date IS NOT NULL
              {_TENANT_FILTER_L}
              AND l.received_at IS DISTINCT FROM {event}
            """
        ),
        params,
    ).rowcount

    return updated
