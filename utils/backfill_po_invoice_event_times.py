#!/usr/bin/env python3
"""Backfill purchase-order and receipt ledger times from invoice_date.

Same logic as Alembic revision ``0117_po_invoice_event_time_backfill``. Use for
dry-run counts before deploy or to repair a single tenant.

Usage::

    DATABASE_URL=postgresql+psycopg://... \\
      python3 utils/backfill_po_invoice_event_times.py --dry-run

    DATABASE_URL=... python3 utils/backfill_po_invoice_event_times.py \\
      --tenant-id 062e01f4-a50b-49a2-a3cf-e64ec594ad39
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path

from sqlalchemy import create_engine

_BACKEND_SRC = Path(__file__).resolve().parents[1] / "modules" / "backend" / "src"
if str(_BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(_BACKEND_SRC))

# pylint: disable=wrong-import-position
from piggies_vetpharma_track.infrastructure.persistence.po_invoice_event_time_backfill import (  # noqa: E402
    apply_backfill,
    count_candidates,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print how many rows would change; do not update.",
    )
    parser.add_argument(
        "--tenant-id",
        type=uuid.UUID,
        default=None,
        help="Limit to one tenant (optional).",
    )
    args = parser.parse_args()

    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        print("DATABASE_URL is required", file=sys.stderr)
        return 1

    engine = create_engine(database_url)
    with engine.begin() as connection:
        if args.dry_run:
            counts = count_candidates(connection, tenant_id=args.tenant_id)
            for table, n in counts.items():
                print(f"{table}: {n} row(s) would update")
            return 0

        updated = apply_backfill(connection, tenant_id=args.tenant_id)
        for table, n in updated.items():
            print(f"{table}: {n} row(s) updated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
