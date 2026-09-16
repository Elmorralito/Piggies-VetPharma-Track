"""NFR-4.1: PostgreSQL RLS tenant isolation + VFD actor evidence CHECK.

Revision ID: 0023_nfr41_rls_tenant_isolation
Revises: 0022_drop_redundant_indexes
Create Date: 2026-09-15 23:45:00.000000

ENABLE + FORCE ROW LEVEL SECURITY on tenant-owned tables. Policies compare
``tenant_id`` to ``current_setting('app.tenant_id', true)``. Sessions must
``SET LOCAL app.tenant_id`` and ``SET LOCAL row_security = on`` (superusers
bypass RLS unless row_security is on). The root ``tenant`` table is excluded
so login can resolve slug before the GUC is known.

Also adds fail-closed CHECK: VFD-linked ledger legs require ``actor_user_id``
(NFR-4.2 defense in depth).
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0023_nfr41_rls_tenant_isolation"
down_revision: str | None = "0022_drop_redundant_indexes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Tenant-owned tables with a ``tenant_id`` column (root ``tenant`` excluded).
_TENANT_TABLES: tuple[str, ...] = (
    "app_user",
    "role",
    "user_role",
    "site",
    "barn",
    "pen",
    "bin",
    "inventory_item",
    "feed_ingredient",
    "medical_product",
    "uom_conversion",
    "ration",
    "ration_line",
    "feed_batch",
    "supplier",
    "purchase_order",
    "purchase_order_line",
    "purchase_order_line_receipt",
    "inventory_lot",
    "input_transaction",
    "stock_transfer",
    "inventory_count",
    "inventory_count_line",
    "stock_policy",
    "replenishment_request",
    "animal_group",
    "vfd",
    "lot_expiry_alert",
    "vfd_expiry_alert",
    "dose_limit_alert",
    "scheduled_job_run",
    "outbox_event",
    "idempotency_record",
    "projector_checkpoint",
    "read_model_stock_on_hand",
)


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'piggies_app') THEN
                CREATE ROLE piggies_app NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE INHERIT;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO piggies_app")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO piggies_app")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO piggies_app")
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
        GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO piggies_app
        """
    )
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
        GRANT USAGE, SELECT ON SEQUENCES TO piggies_app
        """
    )

    for table in _TENANT_TABLES:
        op.execute(f'ALTER TABLE "{table}" ENABLE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" FORCE ROW LEVEL SECURITY')
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON "{table}"
            FOR ALL
            TO piggies_app
            USING (
                tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            )
            WITH CHECK (
                tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
            )
            """
        )

    op.execute(
        """
        ALTER TABLE input_transaction
        ADD CONSTRAINT input_txn_vfd_requires_actor
        CHECK (vfd_id IS NULL OR actor_user_id IS NOT NULL)
        NOT VALID
        """
    )
    op.execute("ALTER TABLE input_transaction VALIDATE CONSTRAINT input_txn_vfd_requires_actor")


def downgrade() -> None:
    op.execute("ALTER TABLE input_transaction DROP CONSTRAINT IF EXISTS input_txn_vfd_requires_actor")
    for table in reversed(_TENANT_TABLES):
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{table}"')
        op.execute(f'ALTER TABLE "{table}" NO FORCE ROW LEVEL SECURITY')
        op.execute(f'ALTER TABLE "{table}" DISABLE ROW LEVEL SECURITY')
    # Undo upgrade grants (incl. default ACLs + schema USAGE) before DROP ROLE.
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
        REVOKE SELECT, INSERT, UPDATE, DELETE ON TABLES FROM piggies_app
        """
    )
    op.execute(
        """
        ALTER DEFAULT PRIVILEGES IN SCHEMA public
        REVOKE USAGE, SELECT ON SEQUENCES FROM piggies_app
        """
    )
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA public FROM piggies_app")
    op.execute("REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM piggies_app")
    op.execute("REVOKE ALL ON SCHEMA public FROM piggies_app")
    op.execute("DROP ROLE IF EXISTS piggies_app")
