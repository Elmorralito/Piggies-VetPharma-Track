"""Allow Cognito as an external_identity provider.

Revision ID: 0055_external_identity_cognito
Revises: 0054_ext_identity_tenants
Create Date: 2026-10-23 18:40:00.000000

Public edge identity proof moves to Cognito (PR #132). Store Cognito ``sub``
with provider=cognito so password and federated Hosted UI logins share one row.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0055_external_identity_cognito"
down_revision: str | None = "0054_ext_identity_tenants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_external_identity_provider_known", "external_identity", type_="check")
    op.create_check_constraint(
        "ck_external_identity_provider_known",
        "external_identity",
        "provider IN ('google', 'github', 'cognito')",
    )


def downgrade() -> None:
    op.drop_constraint("ck_external_identity_provider_known", "external_identity", type_="check")
    op.create_check_constraint(
        "ck_external_identity_provider_known",
        "external_identity",
        "provider IN ('google', 'github')",
    )
