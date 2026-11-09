"""Approver cancellation keeps the receipt, and uploader cancels leave no row.

Revision ID: 0087_receipt_approver_cancel
Revises: 0086_api_access_token
Create Date: 2026-11-08 18:55:00.000000

``cancelled_by_approver`` is a terminal import state: the PDF stays as evidence.
Rows already ``cancelled`` by the person who stored the receipt are removed,
unless a purchase order still points at that PDF. Those linked rows become
``cancelled_by_approver`` instead of being deleted. Purchase orders are not touched.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0087_receipt_approver_cancel"
down_revision: str | None = "0086_api_access_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_STATES = (
    "approved_for_apply",
    "cancelled",
    "cancelled_by_approver",
    "extracting",
    "failed",
    "finalized",
    "needs_review",
    "pending_approval",
    "uploaded",
)
_PREVIOUS_STATES = tuple(state for state in _STATES if state != "cancelled_by_approver")


def upgrade() -> None:
    """Allow the new state, then drop uploader-cancelled imports that have no order."""
    _replace_states(_STATES)
    op.execute(sa.text(_PROMOTE_LINKED))
    for statement in _DELETE_UNLINKED:
        op.execute(sa.text(statement))


def downgrade() -> None:
    """Fold approver cancellations back to ``cancelled``. Deleted rows are not restored."""
    op.execute(sa.text("UPDATE receipt_import SET state = 'cancelled' WHERE state = 'cancelled_by_approver'"))
    _replace_states(_PREVIOUS_STATES)


def _replace_states(states: tuple[str, ...]) -> None:
    op.drop_constraint("state_known", "receipt_import", type_="check")
    listed = ", ".join(f"'{state}'" for state in states)
    op.create_check_constraint("state_known", "receipt_import", f"state IN ({listed})")


_PROMOTE_LINKED = """
UPDATE receipt_import AS ri
SET state = 'cancelled_by_approver'
FROM receipt_document_bundle AS bundle
WHERE bundle.tenant_id = ri.tenant_id
  AND bundle.id = ri.source_bundle_id
  AND ri.state = 'cancelled'
  AND EXISTS (
      SELECT 1 FROM purchase_order AS po
      WHERE po.tenant_id = ri.tenant_id
        AND po.po_number = bundle.sha256
  )
"""

_CANCELLED_RUN = """
    SELECT run.tenant_id, run.id
    FROM receipt_extraction_run AS run
    JOIN receipt_import AS ri
      ON ri.tenant_id = run.tenant_id AND ri.id = run.receipt_import_id
    WHERE ri.state = 'cancelled' OR ri.source_bundle_id IS NULL
"""

_DELETE_UNLINKED = (
    f"""
    DELETE FROM receipt_import_line_fragment AS row
    USING ({_CANCELLED_RUN}) AS run
    WHERE row.tenant_id = run.tenant_id AND row.extraction_run_id = run.id
    """,
    f"""
    DELETE FROM receipt_invoice_segment AS row
    USING ({_CANCELLED_RUN}) AS run
    WHERE row.tenant_id = run.tenant_id AND row.extraction_run_id = run.id
    """,
    f"""
    DELETE FROM receipt_table_segment AS row
    USING ({_CANCELLED_RUN}) AS run
    WHERE row.tenant_id = run.tenant_id AND row.extraction_run_id = run.id
    """,
    f"""
    DELETE FROM receipt_total_component AS row
    USING ({_CANCELLED_RUN}) AS run
    WHERE row.tenant_id = run.tenant_id AND row.extraction_run_id = run.id
    """,
    f"""
    DELETE FROM receipt_page_artifact AS row
    USING ({_CANCELLED_RUN}) AS run
    WHERE row.tenant_id = run.tenant_id AND row.extraction_run_id = run.id
    """,
    f"""
    DELETE FROM receipt_extraction_run AS run
    USING ({_CANCELLED_RUN}) AS doomed
    WHERE run.tenant_id = doomed.tenant_id AND run.id = doomed.id
    """,
    """
    DELETE FROM receipt_import WHERE state = 'cancelled' OR source_bundle_id IS NULL
    """,
    """
    DELETE FROM receipt_document_bundle AS bundle
    WHERE NOT EXISTS (
        SELECT 1 FROM receipt_import AS other
        WHERE other.tenant_id = bundle.tenant_id
          AND other.source_bundle_id = bundle.id
    )
    """,
)
