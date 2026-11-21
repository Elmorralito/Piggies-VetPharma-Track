"""Seed module read/write permissions from legacy role_permission rows.

Revision ID: 0102_module_read_write_permissions
Revises: 0101_correction_audit_field_tones
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0102_module_read_write_permissions"
down_revision: str | None = "0101_correction_audit_field_tones"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# legacy_write → (read, write)
_LEGACY_TO_RW: tuple[tuple[str, str, str], ...] = (
    ("locations.manage", "locations.read", "locations.write"),
    ("catalog.manage", "catalog.read", "catalog.write"),
    ("suppliers.manage", "suppliers.read", "suppliers.write"),
    ("stock.consume", "stock.read", "stock.write"),
    ("procurement.requests", "procurement.requests.read", "procurement.requests.write"),
    ("procurement.orders", "procurement.orders.read", "procurement.orders.write"),
    ("procurement.receive", "procurement.receive.read", "procurement.receive.write"),
    ("transfers.manage", "transfers.read", "transfers.write"),
    ("ledger.correct", "ledger.read", "ledger.write"),
    ("counts.manage", "counts.read", "counts.write"),
    ("replenishment.manage", "replenishment.read", "replenishment.write"),
    ("compliance.manage", "compliance.read", "compliance.write"),
    ("feed_mill.manage", "feed_mill.read", "feed_mill.write"),
    ("receipts.intake", "receipts.read", "receipts.write"),
    ("grants.assign", "grants.read", "grants.write"),
    ("api_tokens.manage", "api_tokens.read", "api_tokens.write"),
)


def upgrade() -> None:
    bind = op.get_bind()
    for legacy, read, write in _LEGACY_TO_RW:
        for permission in (read, write):
            bind.execute(
                sa.text(
                    """
                    INSERT INTO role_permission (tenant_id, role_id, permission_code)
                    SELECT tenant_id, role_id, :permission
                    FROM role_permission
                    WHERE permission_code = :legacy
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"legacy": legacy, "permission": permission},
            )
        # Built-in roles may already have been re-seeded only via app code; also
        # map inventory_manager / specialized roles that store the new codes only
        # when creating tenants after this change (domain catalog). Existing
        # tenants get the mapping above from legacy rows.


def downgrade() -> None:
    bind = op.get_bind()
    codes = [read for _legacy, read, _write in _LEGACY_TO_RW] + [write for _legacy, _read, write in _LEGACY_TO_RW]
    for code in codes:
        bind.execute(
            sa.text("DELETE FROM role_permission WHERE permission_code = :code"),
            {"code": code},
        )
