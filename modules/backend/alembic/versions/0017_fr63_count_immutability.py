"""FR-6.3 structural immutability for closed inventory counts.

Revision ID: 0017_fr63_count_immutability
Revises: 0016_fr61_fr64_inventory_counts
Create Date: 2026-09-11 21:00:00.000000

Rejects UPDATE/DELETE on closed ``inventory_count`` rows, and INSERT/UPDATE/
DELETE on lines whose parent count is closed. Also rejects rewriting
``expected_qty`` once it has been snapshotted (NULL → value is allowed).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017_fr63_count_immutability"
down_revision: str | None = "0016_fr61_fr64_inventory_counts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_closed_inventory_count_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
              IF TG_OP = 'DELETE' THEN
                IF OLD.status = 'closed' THEN
                  RAISE EXCEPTION
                    'closed inventory_count is immutable'
                    USING ERRCODE = 'check_violation';
                END IF;
                RETURN OLD;
              END IF;

              IF OLD.status = 'closed' THEN
                RAISE EXCEPTION
                  'closed inventory_count is immutable'
                  USING ERRCODE = 'check_violation';
              END IF;
              RETURN NEW;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_inventory_count_closed_immutable
            BEFORE UPDATE OR DELETE ON inventory_count
            FOR EACH ROW
            EXECUTE FUNCTION prevent_closed_inventory_count_mutation()
            """
        )
    )

    op.execute(
        sa.text(
            """
            CREATE FUNCTION prevent_closed_inventory_count_line_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            DECLARE
              parent_status text;
              row_tenant uuid;
              row_count uuid;
            BEGIN
              IF TG_OP = 'DELETE' THEN
                row_tenant := OLD.tenant_id;
                row_count := OLD.count_id;
              ELSE
                row_tenant := NEW.tenant_id;
                row_count := NEW.count_id;
              END IF;

              SELECT status INTO parent_status
              FROM inventory_count
              WHERE tenant_id = row_tenant AND id = row_count;

              IF parent_status = 'closed' THEN
                RAISE EXCEPTION
                  'closed inventory_count_line is immutable'
                  USING ERRCODE = 'check_violation';
              END IF;

              IF TG_OP = 'UPDATE'
                 AND OLD.expected_qty IS NOT NULL
                 AND NEW.expected_qty IS DISTINCT FROM OLD.expected_qty THEN
                RAISE EXCEPTION
                  'inventory_count_line.expected_qty is immutable after snapshot'
                  USING ERRCODE = 'check_violation';
              END IF;

              IF TG_OP = 'DELETE' THEN
                RETURN OLD;
              END IF;
              RETURN NEW;
            END;
            $$
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_inventory_count_line_closed_immutable
            BEFORE INSERT OR UPDATE OR DELETE ON inventory_count_line
            FOR EACH ROW
            EXECUTE FUNCTION prevent_closed_inventory_count_line_mutation()
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_inventory_count_line_closed_immutable ON inventory_count_line"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_closed_inventory_count_line_mutation()"))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_inventory_count_closed_immutable ON inventory_count"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_closed_inventory_count_mutation()"))
