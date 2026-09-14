"""FR-8.1–FR-8.4 VFD compliance substrate and evidence columns.

Revision ID: 0019_fr81_fr84_vfd_compliance
Revises: 0018_fr71_fr74_replenishment
Create Date: 2026-09-13 16:00:00.000000

Adds animal_group, versioned/revocable vfd, site.timezone for farm-local
withdrawal, ledger evidence columns (vfd_id, animal_group_id, vfd_version),
and deduplicated alert tables for VFD expiry and dose-approaching events.

DEC defaults encoded in schema/comments:
- DEC-7: immutable versions + revoked_at (not overloading valid_to)
- DEC-1: explicit vfd_id required at consume time (application)
- DEC-2: dose scope = vfd.animal_group_id
- DEC-3: exact dose_limit legal (application comparator)
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019_fr81_fr84_vfd_compliance"
down_revision: str | None = "0018_fr71_fr74_replenishment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "site",
        sa.Column(
            "timezone",
            sa.String(length=64),
            server_default=sa.text("'UTC'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "site_timezone_nonempty",
        "site",
        "char_length(trim(timezone)) > 0",
    )

    op.create_table(
        "animal_group",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_animal_group_site_tenant_id_site_id",
        ),
        sa.CheckConstraint("char_length(trim(code)) > 0", name="animal_group_code_nonempty"),
        sa.CheckConstraint("char_length(trim(name)) > 0", name="animal_group_name_nonempty"),
        sa.UniqueConstraint("tenant_id", "site_id", "code", name="uq_animal_group_tenant_site_code"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_animal_group_tenant_id_site_id",
        "animal_group",
        ["tenant_id", "site_id"],
    )

    op.create_table(
        "vfd",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("authorization_code", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("animal_group_id", sa.Uuid(), nullable=False),
        sa.Column("dose_limit", sa.Numeric(18, 6), nullable=False),
        sa.Column("dose_uom", sa.String(length=32), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("issued_by_user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_vfd_item_tenant_id_item_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "animal_group_id"],
            ["animal_group.tenant_id", "animal_group.id"],
            name="fk_vfd_animal_group_tenant_id_group_id",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "issued_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_vfd_issued_by_tenant_id_user_id",
        ),
        sa.CheckConstraint("version >= 1", name="vfd_version_positive"),
        sa.CheckConstraint("dose_limit >= 0", name="vfd_dose_limit_nonnegative"),
        sa.CheckConstraint("char_length(trim(dose_uom)) > 0", name="vfd_dose_uom_nonempty"),
        sa.CheckConstraint(
            "char_length(trim(authorization_code)) > 0",
            name="vfd_authorization_code_nonempty",
        ),
        sa.CheckConstraint("valid_to >= valid_from", name="vfd_valid_window"),
        sa.UniqueConstraint(
            "tenant_id",
            "authorization_code",
            "version",
            name="uq_vfd_tenant_authorization_version",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index("ix_vfd_tenant_id_item_id", "vfd", ["tenant_id", "item_id"])
    op.create_index(
        "ix_vfd_tenant_id_animal_group_id",
        "vfd",
        ["tenant_id", "animal_group_id"],
    )
    op.create_index("ix_vfd_tenant_id_valid_to", "vfd", ["tenant_id", "valid_to"])

    op.add_column("input_transaction", sa.Column("vfd_id", sa.Uuid(), nullable=True))
    op.add_column("input_transaction", sa.Column("vfd_version", sa.Integer(), nullable=True))
    op.add_column("input_transaction", sa.Column("animal_group_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_input_txn_vfd_tenant_id_vfd_id",
        "input_transaction",
        "vfd",
        ["tenant_id", "vfd_id"],
        ["tenant_id", "id"],
    )
    op.create_foreign_key(
        "fk_input_txn_animal_group_tenant_id_group_id",
        "input_transaction",
        "animal_group",
        ["tenant_id", "animal_group_id"],
        ["tenant_id", "id"],
    )
    op.create_check_constraint(
        "vfd_evidence_pair",
        "input_transaction",
        "(vfd_id IS NULL AND vfd_version IS NULL AND animal_group_id IS NULL)"
        " OR (vfd_id IS NOT NULL AND vfd_version IS NOT NULL AND vfd_version >= 1"
        "     AND animal_group_id IS NOT NULL)",
    )
    op.create_index(
        "ix_input_txn_tenant_id_vfd_id",
        "input_transaction",
        ["tenant_id", "vfd_id"],
        postgresql_where=sa.text("vfd_id IS NOT NULL"),
    )
    op.create_index(
        "ix_input_txn_tenant_id_animal_group_id",
        "input_transaction",
        ["tenant_id", "animal_group_id"],
        postgresql_where=sa.text("animal_group_id IS NOT NULL"),
    )

    op.create_table(
        "vfd_expiry_alert",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("vfd_id", sa.Uuid(), nullable=False),
        sa.Column("within_days", sa.Integer(), nullable=False),
        sa.Column("valid_to", sa.DateTime(timezone=True), nullable=False),
        sa.Column("as_of_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("emitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "vfd_id"],
            ["vfd.tenant_id", "vfd.id"],
            name="fk_vfd_expiry_alert_vfd_tenant_id_vfd_id",
        ),
        sa.CheckConstraint("within_days >= 0", name="vfd_expiry_alert_within_days_nonneg"),
        sa.UniqueConstraint(
            "tenant_id",
            "vfd_id",
            "within_days",
            name="uq_vfd_expiry_alert_tenant_vfd_within_days",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_vfd_expiry_alert_tenant_id_emitted_at",
        "vfd_expiry_alert",
        ["tenant_id", "emitted_at"],
    )

    op.create_table(
        "dose_limit_alert",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("vfd_id", sa.Uuid(), nullable=False),
        sa.Column("threshold_ratio_bps", sa.Integer(), nullable=False),
        sa.Column("consumed_dose", sa.Numeric(18, 6), nullable=False),
        sa.Column("dose_limit", sa.Numeric(18, 6), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("emitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "vfd_id"],
            ["vfd.tenant_id", "vfd.id"],
            name="fk_dose_limit_alert_vfd_tenant_id_vfd_id",
        ),
        sa.CheckConstraint(
            "threshold_ratio_bps > 0 AND threshold_ratio_bps <= 10000",
            name="dose_limit_alert_threshold_bps_range",
        ),
        sa.CheckConstraint("consumed_dose >= 0", name="dose_limit_alert_consumed_nonneg"),
        sa.CheckConstraint("dose_limit >= 0", name="dose_limit_alert_limit_nonneg"),
        sa.UniqueConstraint(
            "tenant_id",
            "vfd_id",
            "threshold_ratio_bps",
            name="uq_dose_limit_alert_tenant_vfd_threshold",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_dose_limit_alert_tenant_id_emitted_at",
        "dose_limit_alert",
        ["tenant_id", "emitted_at"],
    )

    # DEC-7: VFD versions are immutable; only revoked_at may transition null → set.
    op.execute(
        sa.text(
            """
            CREATE OR REPLACE FUNCTION prevent_vfd_immutable_mutation()
            RETURNS trigger AS $$
            BEGIN
                IF TG_OP = 'DELETE' THEN
                    RAISE EXCEPTION 'vfd rows are immutable; create a new version or revoke'
                        USING ERRCODE = 'integrity_constraint_violation';
                END IF;
                IF NEW.tenant_id IS DISTINCT FROM OLD.tenant_id
                   OR NEW.id IS DISTINCT FROM OLD.id
                   OR NEW.authorization_code IS DISTINCT FROM OLD.authorization_code
                   OR NEW.version IS DISTINCT FROM OLD.version
                   OR NEW.item_id IS DISTINCT FROM OLD.item_id
                   OR NEW.animal_group_id IS DISTINCT FROM OLD.animal_group_id
                   OR NEW.dose_limit IS DISTINCT FROM OLD.dose_limit
                   OR NEW.dose_uom IS DISTINCT FROM OLD.dose_uom
                   OR NEW.valid_from IS DISTINCT FROM OLD.valid_from
                   OR NEW.valid_to IS DISTINCT FROM OLD.valid_to
                   OR NEW.issued_by_user_id IS DISTINCT FROM OLD.issued_by_user_id
                   OR NEW.created_at IS DISTINCT FROM OLD.created_at THEN
                    RAISE EXCEPTION
                        'vfd identity and validity facts are immutable; create a new version'
                        USING ERRCODE = 'integrity_constraint_violation';
                END IF;
                IF OLD.revoked_at IS NOT NULL
                   AND NEW.revoked_at IS DISTINCT FROM OLD.revoked_at THEN
                    RAISE EXCEPTION 'vfd revoked_at cannot be changed once set'
                        USING ERRCODE = 'integrity_constraint_violation';
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
    )
    op.execute(
        sa.text(
            """
            CREATE TRIGGER trg_vfd_immutable
            BEFORE UPDATE OR DELETE ON vfd
            FOR EACH ROW
            EXECUTE FUNCTION prevent_vfd_immutable_mutation();
            """
        )
    )


def downgrade() -> None:
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_vfd_immutable ON vfd"))
    op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_vfd_immutable_mutation()"))
    op.drop_table("dose_limit_alert")
    op.drop_table("vfd_expiry_alert")
    op.drop_index("ix_input_txn_tenant_id_animal_group_id", table_name="input_transaction")
    op.drop_index("ix_input_txn_tenant_id_vfd_id", table_name="input_transaction")
    op.drop_constraint("vfd_evidence_pair", "input_transaction", type_="check")
    op.drop_constraint(
        "fk_input_txn_animal_group_tenant_id_group_id",
        "input_transaction",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_input_txn_vfd_tenant_id_vfd_id",
        "input_transaction",
        type_="foreignkey",
    )
    op.drop_column("input_transaction", "animal_group_id")
    op.drop_column("input_transaction", "vfd_version")
    op.drop_column("input_transaction", "vfd_id")
    op.drop_table("vfd")
    op.drop_table("animal_group")
    op.drop_constraint("site_timezone_nonempty", "site", type_="check")
    op.drop_column("site", "timezone")
