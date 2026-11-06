"""Optional supplier identification number and contact channels.

Revision ID: 0065_supplier_contacts
Revises: 0064_access_req_default_off
Create Date: 2026-10-30 14:40:00.000000

Identification number lives on the supplier. Contacts are optional rows;
phone, email, and webpage are channels on each contact, and at most one
contact is the main contact.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0065_supplier_contacts"
down_revision: str | None = "0064_access_req_default_off"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "supplier_contact"


def upgrade() -> None:
    op.add_column("supplier", sa.Column("identification_number", sa.String(length=64), nullable=True))
    op.create_check_constraint(
        "ck_supplier_identification_number_nonempty",
        "supplier",
        "identification_number IS NULL OR char_length(trim(identification_number)) > 0",
    )
    op.create_table(
        _TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("supplier_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=64), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("webpage", sa.String(length=512), nullable=True),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "name IS NULL OR char_length(trim(name)) > 0",
            name="ck_supplier_contact_name_nonempty",
        ),
        sa.CheckConstraint(
            "phone IS NULL OR char_length(trim(phone)) > 0",
            name="ck_supplier_contact_phone_nonempty",
        ),
        sa.CheckConstraint(
            "email IS NULL OR char_length(trim(email)) > 0",
            name="ck_supplier_contact_email_nonempty",
        ),
        sa.CheckConstraint(
            "webpage IS NULL OR char_length(trim(webpage)) > 0",
            name="ck_supplier_contact_webpage_nonempty",
        ),
        sa.CheckConstraint(
            "name IS NOT NULL OR phone IS NOT NULL OR email IS NOT NULL OR webpage IS NOT NULL",
            name="ck_supplier_contact_contact_has_channel",
        ),
        sa.CheckConstraint(
            "webpage IS NULL OR webpage LIKE 'http://%' OR webpage LIKE 'https://%'",
            name="ck_supplier_contact_webpage_scheme",
        ),
        sa.CheckConstraint("sort_order >= 0", name="ck_supplier_contact_sort_order_nonneg"),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_supplier_contact_tenant"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "supplier_id"],
            ["supplier.tenant_id", "supplier.id"],
            name="fk_supplier_contact_supplier",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id", name="pk_supplier_contact"),
    )
    op.create_index(
        "ix_supplier_contact_tenant_id_supplier_id",
        _TABLE,
        ["tenant_id", "supplier_id"],
    )
    op.create_index(
        "uq_supplier_contact_one_primary",
        _TABLE,
        ["tenant_id", "supplier_id"],
        unique=True,
        postgresql_where=sa.text("is_primary"),
    )
    op.execute(f'ALTER TABLE "{_TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{_TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{_TABLE}"
        FOR ALL
        TO piggies_app
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )


def downgrade() -> None:
    op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_TABLE}"')
    op.drop_index("uq_supplier_contact_one_primary", table_name=_TABLE)
    op.drop_index("ix_supplier_contact_tenant_id_supplier_id", table_name=_TABLE)
    op.drop_table(_TABLE)
    op.drop_constraint("ck_supplier_identification_number_nonempty", "supplier", type_="check")
    op.drop_column("supplier", "identification_number")
