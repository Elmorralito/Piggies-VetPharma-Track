"""Backfill minimum tenant setup (known roles + standard UoM catalog).

Revision ID: 0042_tenant_minimum_setup
Revises: 0041_purchase_order_attachments
Create Date: 2026-10-01 19:00:00.000000

Installs an idempotent PL/pgSQL helper and backfills existing tenants.
New tenants should be created via ``utils/bootstrap_tenant.py`` (or the
application bootstrap use case), which calls the same setup.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0042_tenant_minimum_setup"
down_revision: str | None = "0041_purchase_order_attachments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION piggies_ensure_tenant_minimum_setup(p_tenant_id uuid)
        RETURNS void
        LANGUAGE plpgsql
        AS $$
        DECLARE
            v_type_id uuid;
        BEGIN
            INSERT INTO role (tenant_id, id, code, name)
            SELECT p_tenant_id, gen_random_uuid(), v.code, v.name
            FROM (
                VALUES
                    ('tenant_admin', 'Tenant administrator'),
                    ('inventory_manager', 'Inventory manager'),
                    ('approver', 'Approver'),
                    ('veterinarian', 'Veterinarian')
            ) AS v(code, name)
            WHERE NOT EXISTS (
                SELECT 1 FROM role r
                WHERE r.tenant_id = p_tenant_id AND r.code = v.code
            );

            SELECT id INTO v_type_id FROM uom_type
            WHERE tenant_id = p_tenant_id AND code = 'mass';
            IF v_type_id IS NULL THEN
                INSERT INTO uom_type (tenant_id, id, code, name)
                VALUES (p_tenant_id, gen_random_uuid(), 'mass', 'Mass')
                RETURNING id INTO v_type_id;
            END IF;
            INSERT INTO uom_unit (tenant_id, id, type_id, code, name)
            SELECT p_tenant_id, gen_random_uuid(), v_type_id, v.code, v.name
            FROM (VALUES ('kg', 'Kilogram'), ('g', 'Gram'), ('mg', 'Milligram')) AS v(code, name)
            WHERE NOT EXISTS (
                SELECT 1 FROM uom_unit u
                WHERE u.tenant_id = p_tenant_id AND u.code = v.code
            );

            SELECT id INTO v_type_id FROM uom_type
            WHERE tenant_id = p_tenant_id AND code = 'volume';
            IF v_type_id IS NULL THEN
                INSERT INTO uom_type (tenant_id, id, code, name)
                VALUES (p_tenant_id, gen_random_uuid(), 'volume', 'Volume')
                RETURNING id INTO v_type_id;
            END IF;
            INSERT INTO uom_unit (tenant_id, id, type_id, code, name)
            SELECT p_tenant_id, gen_random_uuid(), v_type_id, v.code, v.name
            FROM (VALUES ('L', 'Liter'), ('ml', 'Milliliter')) AS v(code, name)
            WHERE NOT EXISTS (
                SELECT 1 FROM uom_unit u
                WHERE u.tenant_id = p_tenant_id AND u.code = v.code
            );

            SELECT id INTO v_type_id FROM uom_type
            WHERE tenant_id = p_tenant_id AND code = 'count';
            IF v_type_id IS NULL THEN
                INSERT INTO uom_type (tenant_id, id, code, name)
                VALUES (p_tenant_id, gen_random_uuid(), 'count', 'Count')
                RETURNING id INTO v_type_id;
            END IF;
            INSERT INTO uom_unit (tenant_id, id, type_id, code, name)
            SELECT p_tenant_id, gen_random_uuid(), v_type_id, v.code, v.name
            FROM (VALUES ('ea', 'Each')) AS v(code, name)
            WHERE NOT EXISTS (
                SELECT 1 FROM uom_unit u
                WHERE u.tenant_id = p_tenant_id AND u.code = v.code
            );

            SELECT id INTO v_type_id FROM uom_type
            WHERE tenant_id = p_tenant_id AND code = 'dose';
            IF v_type_id IS NULL THEN
                INSERT INTO uom_type (tenant_id, id, code, name)
                VALUES (p_tenant_id, gen_random_uuid(), 'dose', 'Dose')
                RETURNING id INTO v_type_id;
            END IF;
            INSERT INTO uom_unit (tenant_id, id, type_id, code, name)
            SELECT p_tenant_id, gen_random_uuid(), v_type_id, v.code, v.name
            FROM (VALUES ('dose', 'Dose'), ('doses', 'Doses')) AS v(code, name)
            WHERE NOT EXISTS (
                SELECT 1 FROM uom_unit u
                WHERE u.tenant_id = p_tenant_id AND u.code = v.code
            );
        END;
        $$;
        """
    )
    op.execute("SELECT piggies_ensure_tenant_minimum_setup(id) FROM tenant;")


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS piggies_ensure_tenant_minimum_setup(uuid);")
