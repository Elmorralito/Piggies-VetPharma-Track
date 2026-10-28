"""Unique case-insensitive reference_product name per tenant.

Revision ID: 0061_ref_product_uq_name
Revises: 0060_ref_product_fields
Create Date: 2026-10-28 19:40:00.000000

Mirrors code uniqueness: name stays unique for the product lifetime (including
inactive rows) so soft-deactivate cannot free a name for a second identity.
Match key is lower(btrim(name)) within tenant_id.

Existing collisions are renamed by appending `` [{code}]`` to every duplicate
except the oldest row (created_at, id), so the unique index can be created.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0061_ref_product_uq_name"
down_revision: str | None = "0060_ref_product_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX = "uq_reference_product_tenant_id_lower_name"


def upgrade() -> None:
    # Disambiguate existing exact-normalized name collisions before the index.
    op.execute(
        sa.text(
            """
            WITH ranked AS (
                SELECT
                    tenant_id,
                    id,
                    code,
                    name,
                    ROW_NUMBER() OVER (
                        PARTITION BY tenant_id, lower(btrim(name))
                        ORDER BY created_at ASC, id ASC
                    ) AS rn
                FROM reference_product
            )
            UPDATE reference_product AS rp
            SET name = left(btrim(ranked.name) || ' [' || ranked.code || ']', 255)
            FROM ranked
            WHERE rp.tenant_id = ranked.tenant_id
              AND rp.id = ranked.id
              AND ranked.rn > 1
            """
        )
    )
    op.create_index(
        _INDEX,
        "reference_product",
        ["tenant_id", sa.text("lower(btrim(name))")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(_INDEX, table_name="reference_product")
