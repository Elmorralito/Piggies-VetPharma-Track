"""Allow one Google or GitHub account to belong to several tenants.

Revision ID: 0054_ext_identity_tenants
Revises: 0053_external_identity_account
Create Date: 2026-10-21 20:20:00.000000

A person is still one app_user per tenant. The provider subject may be linked
once in each of those tenants. The per-tenant unique key stays.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0054_ext_identity_tenants"
down_revision: str | None = "0053_external_identity_account"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("uq_external_identity_account", "external_identity", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint(
        "uq_external_identity_account",
        "external_identity",
        ["provider", "issuer", "subject"],
    )
