"""Animal groups and Veterinary Feed Directives (FR-8.x / DEC-7).

VFDs are immutable version rows. Amendments create a new ``version`` under the
same ``authorization_code``. Revocation sets ``revoked_at`` without rewriting
``valid_from`` / ``valid_to`` (DEC-7).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from piggies_vetpharma_track.infrastructure.persistence.base import Base, TimestampMixin

if TYPE_CHECKING:
    from piggies_vetpharma_track.infrastructure.persistence.models.catalog import InventoryItem
    from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser
    from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
    from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
    from piggies_vetpharma_track.infrastructure.persistence.models.platform import (
        DoseLimitAlert,
        VfdExpiryAlert,
    )
    from piggies_vetpharma_track.infrastructure.persistence.models.tenant import Tenant


class AnimalGroup(TimestampMixin, Base):
    """Stable treatment group at a site (DEC-2 dose accumulator scope)."""

    __tablename__ = "animal_group"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "site_id"],
            ["site.tenant_id", "site.id"],
            name="fk_animal_group_site_tenant_id_site_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "site_id",
            "code",
            name="uq_animal_group_tenant_site_code",
        ),
        CheckConstraint("char_length(trim(code)) > 0", name="animal_group_code_nonempty"),
        CheckConstraint("char_length(trim(name)) > 0", name="animal_group_name_nonempty"),
        Index("ix_animal_group_tenant_id_site_id", "tenant_id", "site_id"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    site_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))

    tenant: Mapped[Tenant] = relationship(back_populates="animal_groups")
    site: Mapped[Site] = relationship(back_populates="animal_groups")
    vfds: Mapped[list[Vfd]] = relationship(back_populates="animal_group")
    input_transactions: Mapped[list[InputTransaction]] = relationship(
        back_populates="animal_group",
    )


class Vfd(TimestampMixin, Base):
    """One immutable VFD authorization version with optional revocation."""

    __tablename__ = "vfd"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        ForeignKeyConstraint(
            ["tenant_id", "item_id"],
            ["inventory_item.tenant_id", "inventory_item.id"],
            name="fk_vfd_item_tenant_id_item_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "animal_group_id"],
            ["animal_group.tenant_id", "animal_group.id"],
            name="fk_vfd_animal_group_tenant_id_group_id",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "issued_by_user_id"],
            ["app_user.tenant_id", "app_user.id"],
            name="fk_vfd_issued_by_tenant_id_user_id",
        ),
        UniqueConstraint(
            "tenant_id",
            "authorization_code",
            "version",
            name="uq_vfd_tenant_authorization_version",
        ),
        CheckConstraint("version >= 1", name="vfd_version_positive"),
        CheckConstraint("dose_limit >= 0", name="vfd_dose_limit_nonnegative"),
        CheckConstraint("char_length(trim(dose_uom)) > 0", name="vfd_dose_uom_nonempty"),
        CheckConstraint(
            "char_length(trim(authorization_code)) > 0",
            name="vfd_authorization_code_nonempty",
        ),
        CheckConstraint("valid_to >= valid_from", name="vfd_valid_window"),
        Index("ix_vfd_tenant_id_item_id", "tenant_id", "item_id"),
        Index("ix_vfd_tenant_id_animal_group_id", "tenant_id", "animal_group_id"),
        Index("ix_vfd_tenant_id_valid_to", "tenant_id", "valid_to"),
    )

    tenant_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    authorization_code: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    animal_group_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    dose_limit: Mapped[Decimal] = mapped_column(Numeric(18, 6), nullable=False)
    dose_uom: Mapped[str] = mapped_column(String(32), nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issued_by_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)

    tenant: Mapped[Tenant] = relationship(back_populates="vfds")
    inventory_item: Mapped[InventoryItem] = relationship(back_populates="vfds")
    animal_group: Mapped[AnimalGroup] = relationship(back_populates="vfds")
    issued_by: Mapped[AppUser | None] = relationship(back_populates="issued_vfds")
    input_transactions: Mapped[list[InputTransaction]] = relationship(back_populates="vfd")
    expiry_alerts: Mapped[list[VfdExpiryAlert]] = relationship(back_populates="vfd")
    dose_limit_alerts: Mapped[list[DoseLimitAlert]] = relationship(back_populates="vfd")
