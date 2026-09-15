"""FR-9.1 / FR-9.2 — Idempotency-Key store and transactional outbox.

Revision ID: 0020_fr91_fr92_reliability
Revises: 0019_fr81_fr84_vfd_compliance
Create Date: 2026-09-15 15:00:00.000000

Adds outbox_event (same-txn domain event + publish state) and
idempotency_record (tenant-scoped Idempotency-Key → stored HTTP response).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020_fr91_fr92_reliability"
down_revision: str | None = "0019_fr81_fr84_vfd_compliance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "outbox_event",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("aggregate_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("correlation_id", sa.Uuid(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "publish_status",
            sa.String(length=16),
            server_default=sa.text("'pending'"),
            nullable=False,
        ),
        sa.Column("attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.CheckConstraint(
            "publish_status IN ('pending', 'published')",
            name="outbox_event_publish_status_known",
        ),
        sa.CheckConstraint(
            "char_length(trim(event_type)) > 0",
            name="outbox_event_type_nonempty",
        ),
        sa.CheckConstraint(
            "char_length(trim(aggregate_type)) > 0",
            name="outbox_event_aggregate_type_nonempty",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="outbox_event_attempt_count_nonneg"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_outbox_event_tenant_id"),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_outbox_event_tenant_id_publish_status",
        "outbox_event",
        ["tenant_id", "publish_status"],
    )
    op.create_index(
        "ix_outbox_event_tenant_id_aggregate",
        "outbox_event",
        ["tenant_id", "aggregate_type", "aggregate_id"],
    )

    op.create_table(
        "idempotency_record",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("request_method", sa.String(length=16), nullable=False),
        sa.Column("request_path", sa.String(length=512), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.CheckConstraint(
            "char_length(trim(idempotency_key)) > 0",
            name="idempotency_record_key_nonempty",
        ),
        sa.CheckConstraint(
            "char_length(trim(request_path)) > 0",
            name="idempotency_record_path_nonempty",
        ),
        sa.CheckConstraint(
            "char_length(payload_hash) = 64",
            name="idempotency_record_payload_hash_sha256",
        ),
        sa.CheckConstraint(
            "response_status BETWEEN 100 AND 599",
            name="idempotency_record_status_http",
        ),
        sa.UniqueConstraint(
            "tenant_id",
            "idempotency_key",
            name="uq_idempotency_record_tenant_key",
        ),
        sa.PrimaryKeyConstraint("tenant_id", "id"),
    )
    op.create_index(
        "ix_idempotency_record_tenant_id_key",
        "idempotency_record",
        ["tenant_id", "idempotency_key"],
    )


def downgrade() -> None:
    op.drop_index("ix_idempotency_record_tenant_id_key", table_name="idempotency_record")
    op.drop_table("idempotency_record")
    op.drop_index("ix_outbox_event_tenant_id_aggregate", table_name="outbox_event")
    op.drop_index("ix_outbox_event_tenant_id_publish_status", table_name="outbox_event")
    op.drop_table("outbox_event")
