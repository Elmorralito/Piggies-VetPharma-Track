"""Tenant-owned identity tables with composite ownership keys (FR-1.1 / FR-1.4)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    column,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.compliance import Vfd
    from piggies_vetpharma_track.infrastructure.persistence.models.counts import InventoryCount
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
    from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
        ReplenishmentRequest,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant
    from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer


class AppUser(TimestampMixin, Base):
    """Tenant-scoped application user. Primary key is (tenant_id, id)."""

    __tablename__ = "app_user"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        # Case-insensitive uniqueness within a tenant (plain UNIQUE would be case-sensitive).
        Index(
            "uq_app_user_tenant_id_lower_email",
            "tenant_id",
            func.lower(column("email")),
            unique=True,
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    # Admin-only directory label (invite recognition). Not what the invitee sees.
    admin_label: Mapped[str] = mapped_column(String(255), nullable=False)
    # User-facing name in the workbench; provisional until adopted from IdP/profile.
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name_provisional: Mapped[bool] = mapped_column(nullable=False, default=True)
    # Argon2 hash for owned credential login (FR-1.2); never store plaintext.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # Soft-deactivate: retires membership; row kept for audit/actor FKs.
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="users")
    role_assignments: Mapped[list[UserRole]] = relationship(
        back_populates="user",
        overlaps="role,user_assignments,site",
    )
    input_transactions: Mapped[list[InputTransaction]] = relationship(
        back_populates="actor",
        foreign_keys="InputTransaction.actor_user_id",
    )
    approved_input_transactions: Mapped[list[InputTransaction]] = relationship(
        back_populates="approved_by",
        foreign_keys="InputTransaction.approved_by_user_id",
    )
    stock_transfers: Mapped[list[StockTransfer]] = relationship(back_populates="actor")
    opened_inventory_counts: Mapped[list[InventoryCount]] = relationship(
        back_populates="actor",
        foreign_keys="InventoryCount.actor_user_id",
    )
    closed_inventory_counts: Mapped[list[InventoryCount]] = relationship(
        back_populates="closed_by",
        foreign_keys="InventoryCount.closed_by_user_id",
    )
    decided_replenishment_requests: Mapped[list[ReplenishmentRequest]] = relationship(
        back_populates="decided_by",
        foreign_keys="ReplenishmentRequest.decided_by_user_id",
    )
    dispatched_replenishment_requests: Mapped[list[ReplenishmentRequest]] = relationship(
        back_populates="dispatched_by",
        foreign_keys="ReplenishmentRequest.dispatched_by_user_id",
    )
    issued_vfds: Mapped[list[Vfd]] = relationship(back_populates="issued_by")


class TenantAccessRequest(TimestampMixin, Base):
    """Pending join request for a tenant, bound to a proved identity (not a session)."""

    __tablename__ = "tenant_access_request"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'expired', 'cancelled')",
            name="ck_tenant_access_request_status",
        ),
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"], name="fk_tenant_access_request_tenant"),
        ForeignKeyConstraint(
            ["tenant_id", "decided_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_tenant_access_request_decided_by",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    requester_email: Mapped[str] = mapped_column(String(320), nullable=False)
    requester_sub: Mapped[str] = mapped_column(String(255), nullable=False)
    requester_iss: Mapped[str] = mapped_column(String(255), nullable=False)
    requester_provider: Mapped[str] = mapped_column(String(32), nullable=False)
    message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ExternalIdentity(TimestampMixin, Base):
    """Provider subject bound to one existing user inside one tenant.

    The same provider account may be linked in several tenants, one row each.
    Login lists those rows and lets the person choose. The row does not grant
    roles and does not replace ``password_hash``.
    """

    __tablename__ = "external_identity"
    __table_args__ = (
        CheckConstraint(
            "provider IN ('google', 'github', 'cognito')",
            name="ck_external_identity_provider_known",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_external_identity_app_user_tenant_id_user_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "provider",
            "issuer",
            "subject",
            name="uq_external_identity_provider_subject",
        ),
        UniqueConstraint(
            "tenant_id",
            "user_id",
            "provider",
            name="uq_external_identity_user_provider",
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    provider: Mapped[str] = mapped_column(String(16), nullable=False)
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email_at_link: Mapped[str] = mapped_column(String(320), nullable=False)


class Role(TimestampMixin, Base):
    """Tenant-scoped role code. Assignments carry site scope (FR-1.4)."""

    __tablename__ = "role"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        UniqueConstraint("tenant_id", "code"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    tenant: Mapped[Tenant] = relationship(back_populates="roles")
    permissions: Mapped[list[RolePermission]] = relationship(
        back_populates="role",
        foreign_keys="RolePermission.role_id",
    )
    user_assignments: Mapped[list[UserRole]] = relationship(
        back_populates="role",
        overlaps="role_assignments,user,site",
    )


class RolePermission(Base):
    """One catalog permission bundled into a tenant role."""

    __tablename__ = "role_permission"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["role.tenant_id", "role.id"],
        ),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    permission_code: Mapped[str] = mapped_column(String(64), primary_key=True)

    role: Mapped[Role] = relationship(back_populates="permissions")


class UserRole(Base):
    """Assignment of a role to a user at a specific site within the same tenant.

    Farm/site authorization (FR-1.4) treats the physical ``site`` node as the
    farm/site scope boundary. Composite FKs embed tenant_id so a user in tenant A
    cannot be linked to a role or site that exists only under tenant B.
    """

    __tablename__ = "user_role"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["app_user.tenant_id", "app_user.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "role_id"],
            ["role.tenant_id", "role.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "site_id"],
            ["site.tenant_id", "site.id"],
        ),
        Index("ix_user_role_tenant_id_site_id", "tenant_id", "site_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    role_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped[AppUser] = relationship(
        back_populates="role_assignments",
        overlaps="role,user_assignments,site",
    )
    role: Mapped[Role] = relationship(
        back_populates="user_assignments",
        overlaps="role_assignments,user,site",
    )
    site: Mapped[Site] = relationship(overlaps="role_assignments,user,role,user_assignments")


class ApiAccessToken(Base):
    """Personal API token. Only the hash of the secret is stored."""

    __tablename__ = "api_access_token"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "user_id"],
            ["app_user.tenant_id", "app_user.id"],
        ),
        ForeignKeyConstraint(
            ["tenant_id", "revoked_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
        ),
        UniqueConstraint("token_hash", name="uq_api_access_token_hash"),
        Index("ix_api_access_token_tenant_user", "tenant_id", "user_id"),
        CheckConstraint("char_length(btrim(name)) > 0", name="api_access_token_name_nonempty"),
        CheckConstraint("expires_at > created_at", name="api_access_token_expires_after_create"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
