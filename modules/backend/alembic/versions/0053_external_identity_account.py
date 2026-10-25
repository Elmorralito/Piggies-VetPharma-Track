"""One Google or GitHub account belongs to one tenant.

Revision ID: 0053_external_identity_account
Revises: 0052_external_identity
Create Date: 2026-10-21 19:50:00.000000

The provider subject is the account. Later sign-ins recover the tenant from
that row instead of trusting a slug typed on the form.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0053_external_identity_account"
down_revision: str | None = "0052_external_identity"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_external_identity_account",
        "external_identity",
        ["provider", "issuer", "subject"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_external_identity_account", "external_identity", type_="unique")
