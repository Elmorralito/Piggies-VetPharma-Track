"""Drop Apache Superset / BI analytical views and the piggies_bi_ro role.

Revision ID: 0112_drop_bi_superset_views
Revises: 0111_receipt_ai_feedback_catalog_choice
Create Date: 2026-11-25 22:00:00.000000

Keeps ``insights_ai_assessment_snapshot`` (product AI history). Removes only
the ``v_bi_*`` SQL views and the least-privilege BI reader role introduced in
``0104_bi_superset_views_and_ai_snapshots``.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0112_drop_bi_superset_views"
down_revision: str | None = "0111_receipt_ai_feedback_catalog_choice"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BI_VIEWS = (
    "v_bi_ai_assessments",
    "v_bi_waste_summary",
    "v_bi_purchasing_monthly",
    "v_bi_lot_expiry",
    "v_bi_rebalance_candidates",
    "v_bi_stock_cover",
    "v_bi_ledger_priced_movements",
    "v_bi_effective_place_settings",
)


def upgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return
    for view_name in _BI_VIEWS:
        op.execute(f"DROP VIEW IF EXISTS {view_name} CASCADE")
    # Drop grants/owned objects in *this* database, then the role when nothing else
    # in the cluster still depends on it (e.g. a leftover local DB name).
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'piggies_bi_ro') THEN
                REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM piggies_bi_ro;
                REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM piggies_bi_ro;
                REVOKE ALL PRIVILEGES ON ALL FUNCTIONS IN SCHEMA public FROM piggies_bi_ro;
                REVOKE USAGE ON SCHEMA public FROM piggies_bi_ro;
                DROP OWNED BY piggies_bi_ro;
                BEGIN
                    DROP ROLE piggies_bi_ro;
                EXCEPTION
                    WHEN dependent_objects_still_exist THEN
                        RAISE NOTICE
                            'piggies_bi_ro kept: dependents remain outside this database';
                END;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    # Intentional no-op: BI/Superset views were removed from the product. Re-applying
    # 0104 DDL is out of scope; alembic round-trip tests (and head 0113+) must be
    # able to pass through this revision without raising.
    return
