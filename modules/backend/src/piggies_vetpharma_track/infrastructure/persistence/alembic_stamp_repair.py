"""Repair helpers for alembic_version stamps that cannot locate a revision.

The draft 0099 revision id was longer than ``alembic_version.version_num``
varchar(32). Postgres rejected the stamp (or, on some tooling paths, a
truncated 32-char value may remain). Remap those onto the shipped short id
before ``upgrade head`` walks the graph.
"""

from __future__ import annotations

import logging

from sqlalchemy import inspect, text
from sqlalchemy.engine import Connection

logger = logging.getLogger(__name__)

LEGACY_0099_FULL = "0099_purchase_order_metadata_correction"
LEGACY_0099_TRUNC = LEGACY_0099_FULL[:32]  # 0099_purchase_order_metadata_cor
SHIPPED_0099 = "0099_po_meta_correction"
PREV_0098 = "0098_procurement_status_visual"


def repair_legacy_0099_stamp(connection: Connection) -> str | None:
    """Rewrite a legacy/truncated 0099 stamp. Returns the new stamp, or None.

    Always leaves ``connection`` with no open transaction so Alembic can
    ``begin_transaction()`` afterward (including autocommit blocks).
    """
    try:
        inspector = inspect(connection)
        if "alembic_version" not in inspector.get_table_names():
            return None
        current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
        if current not in {LEGACY_0099_FULL, LEGACY_0099_TRUNC}:
            return None
        has_table = "purchase_order_metadata_correction" in inspector.get_table_names()
        target = SHIPPED_0099 if has_table else PREV_0098
        connection.execute(text("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(64)"))
        connection.execute(
            text("UPDATE alembic_version SET version_num = :target WHERE version_num = :current"),
            {"target": target, "current": current},
        )
        connection.commit()
        logger.warning(
            "Repaired alembic stamp %r → %r (purchase_order_metadata_correction %s)",
            current,
            target,
            "present" if has_table else "absent",
        )
        return target
    finally:
        if connection.in_transaction():
            connection.rollback()
