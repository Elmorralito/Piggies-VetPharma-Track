"""Every tenant-owned table has forced RLS for piggies_app (PVT-002 step 6a).

Tables listed in ``_RLS_EXEMPT`` have ``tenant_id`` and no ENABLE/FORCE/policy.
Step 6a does not change schema, so they stay exempt until a later migration
adds ``enable_tenant_rls`` for them. A new unlisted gap fails this test.
"""

from __future__ import annotations

from papita.testing.rls import assert_rls_coverage
from sqlalchemy.engine import Engine

# Confirmed against a migrated Postgres 16: tenant_id present, RLS not installed.
_RLS_EXEMPT = (
    "purchase_request",
    "purchase_request_line",
    "receipt_pending_product",
    "reference_product",
    "uom_type",
    "uom_unit",
)


def test_tenant_tables_have_rls_coverage(db_engine: Engine) -> None:
    """Framework default role is papita_app; this database uses piggies_app."""
    with db_engine.connect() as connection:
        assert_rls_coverage(
            connection,
            schema="public",
            tenant_column="tenant_id",
            app_role="piggies_app",
            exempt=_RLS_EXEMPT,
        )
