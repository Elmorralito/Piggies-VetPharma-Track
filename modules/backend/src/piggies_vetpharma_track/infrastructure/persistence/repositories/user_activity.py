"""Read-time composition of per-user activity from existing OLTP tables."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.user_activity import (
    UserActivityEvent,
    UserActivityPage,
    UserActivityQuery,
)
from piggies_vetpharma_track.infrastructure.persistence.models.compliance import Vfd
from piggies_vetpharma_track.infrastructure.persistence.models.counts import InventoryCount
from piggies_vetpharma_track.infrastructure.persistence.models.identity import (
    AppUser,
    ExternalIdentity,
    Role,
    TenantAccessRequest,
    UserRole,
)
from piggies_vetpharma_track.infrastructure.persistence.models.ledger import InputTransaction
from piggies_vetpharma_track.infrastructure.persistence.models.location import Site
from piggies_vetpharma_track.infrastructure.persistence.models.replenishment import (
    ReplenishmentRequest,
)
from piggies_vetpharma_track.infrastructure.persistence.models.transfers import StockTransfer

# Cap each source so a hot actor cannot explode the merge.
_SOURCE_CAP = 40

_MEMBERSHIP = frozenset({"membership_created", "membership_deactivated"})
_ROLE = frozenset({"role_granted"})
_IDENTITY = frozenset({"identity_linked"})
_LEDGER = frozenset({"ledger_movement"})
_TRANSFER = frozenset({"transfer_recorded"})
_COUNT = frozenset({"count_opened", "count_closed"})
_REPLENISHMENT = frozenset({"replenishment_decided", "replenishment_dispatched"})
_VFD = frozenset({"vfd_issued"})
_ACCESS = frozenset({"access_request_decided"})


def _detail(**parts: str | None) -> dict[str, str]:
    return {key: value for key, value in parts.items() if value is not None and value != ""}


def _wants(kinds: frozenset[str] | None, group: frozenset[str]) -> bool:
    return kinds is None or bool(kinds & group)


def _in_window(
    occurred_at: datetime,
    *,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
) -> bool:
    too_early = occurred_from is not None and occurred_at < occurred_from
    too_late = occurred_to is not None and occurred_at > occurred_to
    return not too_early and not too_late


def _time_filters(
    column: Any,
    *,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
) -> list[Any]:
    clauses: list[Any] = []
    if occurred_from is not None:
        clauses.append(column >= occurred_from)
    if occurred_to is not None:
        clauses.append(column <= occurred_to)
    return clauses


class SqlAlchemyUserActivityRepository:
    """Project membership + grants + actor-linked operational rows into a timeline."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_user(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        query: UserActivityQuery,
    ) -> UserActivityPage:
        user = self._session.get(AppUser, {"tenant_id": tenant_id, "id": user_id})
        if user is None:
            return UserActivityPage(user_found=False, events=())

        kinds = query.kinds
        occurred_from = query.occurred_from
        occurred_to = query.occurred_to
        events: list[UserActivityEvent] = []

        if _wants(kinds, _MEMBERSHIP):
            events.extend(
                self._membership(
                    user,
                    kinds=kinds,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _ROLE):
            events.extend(
                self._role_grants(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _IDENTITY):
            events.extend(
                self._identities(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _LEDGER):
            events.extend(
                self._ledger(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _TRANSFER):
            events.extend(
                self._transfers(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _COUNT):
            events.extend(
                self._counts(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    kinds=kinds,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _REPLENISHMENT):
            events.extend(
                self._replenishment(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    kinds=kinds,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _VFD):
            events.extend(
                self._vfds(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
        if _wants(kinds, _ACCESS):
            events.extend(
                self._access_decisions(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )

        if kinds is not None:
            events = [item for item in events if item.kind in kinds]

        events.sort(key=lambda item: item.occurred_at, reverse=True)
        limit = max(1, min(query.limit, 200))
        return UserActivityPage(user_found=True, events=tuple(events[:limit]))

    def _membership(
        self,
        user: AppUser,
        *,
        kinds: frozenset[str] | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        items: list[UserActivityEvent] = []
        if (kinds is None or "membership_created" in kinds) and _in_window(
            user.created_at,
            occurred_from=occurred_from,
            occurred_to=occurred_to,
        ):
            items.append(
                UserActivityEvent(
                    occurred_at=user.created_at,
                    kind="membership_created",
                    ref_type="app_user",
                    ref_id=user.id,
                    details=_detail(email=user.email),
                ),
            )
        if (
            user.deleted_at is not None
            and (kinds is None or "membership_deactivated" in kinds)
            and _in_window(user.deleted_at, occurred_from=occurred_from, occurred_to=occurred_to)
        ):
            items.append(
                UserActivityEvent(
                    occurred_at=user.deleted_at,
                    kind="membership_deactivated",
                    ref_type="app_user",
                    ref_id=user.id,
                    details=_detail(email=user.email),
                ),
            )
        return items

    def _role_grants(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        stmt = (
            select(UserRole, Role.code, Site.name, Site.code)
            .join(Role, (Role.tenant_id == UserRole.tenant_id) & (Role.id == UserRole.role_id))
            .join(Site, (Site.tenant_id == UserRole.tenant_id) & (Site.id == UserRole.site_id))
            .where(UserRole.tenant_id == tenant_id, UserRole.user_id == user_id)
            .where(*_time_filters(UserRole.assigned_at, occurred_from=occurred_from, occurred_to=occurred_to))
            .order_by(UserRole.assigned_at.desc())
            .limit(_SOURCE_CAP)
        )
        out: list[UserActivityEvent] = []
        for grant, role_code, site_name, site_code in self._session.execute(stmt):
            out.append(
                UserActivityEvent(
                    occurred_at=grant.assigned_at,
                    kind="role_granted",
                    ref_type="user_role",
                    ref_id=grant.role_id,
                    details=_detail(
                        role_code=str(role_code),
                        site_id=str(grant.site_id),
                        site_name=str(site_name),
                        site_code=str(site_code),
                    ),
                ),
            )
        return out

    def _identities(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        rows = self._session.scalars(
            select(ExternalIdentity)
            .where(
                ExternalIdentity.tenant_id == tenant_id,
                ExternalIdentity.user_id == user_id,
                *_time_filters(
                    ExternalIdentity.created_at,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
            .order_by(ExternalIdentity.created_at.desc())
            .limit(_SOURCE_CAP),
        ).all()
        return [
            UserActivityEvent(
                occurred_at=row.created_at,
                kind="identity_linked",
                ref_type="external_identity",
                ref_id=row.id,
                details=_detail(provider=row.provider, email=row.email_at_link),
            )
            for row in rows
        ]

    def _ledger(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        rows = self._session.scalars(
            select(InputTransaction)
            .where(
                InputTransaction.tenant_id == tenant_id,
                InputTransaction.actor_user_id == user_id,
                *_time_filters(
                    InputTransaction.occurred_at,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
            .order_by(InputTransaction.occurred_at.desc())
            .limit(_SOURCE_CAP),
        ).all()
        return [
            UserActivityEvent(
                occurred_at=row.occurred_at,
                kind="ledger_movement",
                ref_type="input_transaction",
                ref_id=row.id,
                details=_detail(
                    movement_type=row.movement_type,
                    quantity=format(row.quantity, "f"),
                    quantity_uom=row.quantity_uom,
                ),
            )
            for row in rows
        ]

    def _transfers(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        # Prefer completed_at when present; filter on coalesced timeline in Python after fetch.
        rows = self._session.scalars(
            select(StockTransfer)
            .where(
                StockTransfer.tenant_id == tenant_id,
                StockTransfer.actor_user_id == user_id,
            )
            .order_by(StockTransfer.initiated_at.desc())
            .limit(_SOURCE_CAP * 2),
        ).all()
        out: list[UserActivityEvent] = []
        for row in rows:
            occurred_at = row.completed_at or row.initiated_at
            if not _in_window(occurred_at, occurred_from=occurred_from, occurred_to=occurred_to):
                continue
            out.append(
                UserActivityEvent(
                    occurred_at=occurred_at,
                    kind="transfer_recorded",
                    ref_type="stock_transfer",
                    ref_id=row.id,
                    details=_detail(
                        status=row.status,
                        quantity=format(row.quantity, "f"),
                        quantity_uom=row.quantity_uom,
                    ),
                ),
            )
            if len(out) >= _SOURCE_CAP:
                break
        return out

    def _counts(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        kinds: frozenset[str] | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        events: list[UserActivityEvent] = []
        if kinds is None or "count_opened" in kinds:
            opened = self._session.scalars(
                select(InventoryCount)
                .where(
                    InventoryCount.tenant_id == tenant_id,
                    InventoryCount.actor_user_id == user_id,
                    *_time_filters(
                        InventoryCount.opened_at,
                        occurred_from=occurred_from,
                        occurred_to=occurred_to,
                    ),
                )
                .order_by(InventoryCount.opened_at.desc())
                .limit(_SOURCE_CAP),
            ).all()
            events.extend(
                UserActivityEvent(
                    occurred_at=row.opened_at,
                    kind="count_opened",
                    ref_type="inventory_count",
                    ref_id=row.id,
                    details=_detail(status=row.status, bin_id=str(row.bin_id)),
                )
                for row in opened
            )
        if kinds is None or "count_closed" in kinds:
            closed = self._session.scalars(
                select(InventoryCount)
                .where(
                    InventoryCount.tenant_id == tenant_id,
                    InventoryCount.closed_by_user_id == user_id,
                    InventoryCount.closed_at.is_not(None),
                    *_time_filters(
                        InventoryCount.closed_at,
                        occurred_from=occurred_from,
                        occurred_to=occurred_to,
                    ),
                )
                .order_by(InventoryCount.closed_at.desc())
                .limit(_SOURCE_CAP),
            ).all()
            events.extend(
                UserActivityEvent(
                    occurred_at=row.closed_at or row.opened_at,
                    kind="count_closed",
                    ref_type="inventory_count",
                    ref_id=row.id,
                    details=_detail(status=row.status, bin_id=str(row.bin_id)),
                )
                for row in closed
            )
        return events

    def _replenishment(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        kinds: frozenset[str] | None,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        events: list[UserActivityEvent] = []
        if kinds is None or "replenishment_decided" in kinds:
            decided = self._session.scalars(
                select(ReplenishmentRequest)
                .where(
                    ReplenishmentRequest.tenant_id == tenant_id,
                    ReplenishmentRequest.decided_by_user_id == user_id,
                    ReplenishmentRequest.decided_at.is_not(None),
                    *_time_filters(
                        ReplenishmentRequest.decided_at,
                        occurred_from=occurred_from,
                        occurred_to=occurred_to,
                    ),
                )
                .order_by(ReplenishmentRequest.decided_at.desc())
                .limit(_SOURCE_CAP),
            ).all()
            events.extend(
                UserActivityEvent(
                    occurred_at=row.decided_at,
                    kind="replenishment_decided",
                    ref_type="replenishment_request",
                    ref_id=row.id,
                    details=_detail(status=row.status),
                )
                for row in decided
                if row.decided_at is not None
            )
        if kinds is None or "replenishment_dispatched" in kinds:
            dispatched = self._session.scalars(
                select(ReplenishmentRequest)
                .where(
                    ReplenishmentRequest.tenant_id == tenant_id,
                    ReplenishmentRequest.dispatched_by_user_id == user_id,
                    ReplenishmentRequest.dispatched_at.is_not(None),
                    *_time_filters(
                        ReplenishmentRequest.dispatched_at,
                        occurred_from=occurred_from,
                        occurred_to=occurred_to,
                    ),
                )
                .order_by(ReplenishmentRequest.dispatched_at.desc())
                .limit(_SOURCE_CAP),
            ).all()
            events.extend(
                UserActivityEvent(
                    occurred_at=row.dispatched_at,
                    kind="replenishment_dispatched",
                    ref_type="replenishment_request",
                    ref_id=row.id,
                    details=_detail(status=row.status),
                )
                for row in dispatched
                if row.dispatched_at is not None
            )
        return events

    def _vfds(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        rows = self._session.scalars(
            select(Vfd)
            .where(
                Vfd.tenant_id == tenant_id,
                Vfd.issued_by_user_id == user_id,
                *_time_filters(Vfd.created_at, occurred_from=occurred_from, occurred_to=occurred_to),
            )
            .order_by(Vfd.created_at.desc())
            .limit(_SOURCE_CAP),
        ).all()
        return [
            UserActivityEvent(
                occurred_at=row.created_at,
                kind="vfd_issued",
                ref_type="vfd",
                ref_id=row.id,
                details=_detail(
                    authorization_code=row.authorization_code,
                    version=str(row.version),
                ),
            )
            for row in rows
        ]

    def _access_decisions(
        self,
        *,
        tenant_id: UUID,
        user_id: UUID,
        occurred_from: datetime | None,
        occurred_to: datetime | None,
    ) -> list[UserActivityEvent]:
        rows = self._session.scalars(
            select(TenantAccessRequest)
            .where(
                TenantAccessRequest.tenant_id == tenant_id,
                TenantAccessRequest.decided_by_user_id == user_id,
                TenantAccessRequest.decided_at.is_not(None),
                *_time_filters(
                    TenantAccessRequest.decided_at,
                    occurred_from=occurred_from,
                    occurred_to=occurred_to,
                ),
            )
            .order_by(TenantAccessRequest.decided_at.desc())
            .limit(_SOURCE_CAP),
        ).all()
        return [
            UserActivityEvent(
                occurred_at=row.decided_at,
                kind="access_request_decided",
                ref_type="tenant_access_request",
                ref_id=row.id,
                details=_detail(
                    status=row.status,
                    requester_email=row.requester_email,
                ),
            )
            for row in rows
            if row.decided_at is not None
        ]
