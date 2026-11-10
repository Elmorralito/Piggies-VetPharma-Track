"""SQLAlchemy storage for personal API access tokens."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, select, update
from sqlalchemy.orm import Session

from piggies_vetpharma_track.application.ports.api_access_token_repository import (
    ApiAccessTokenRecord,
    NewApiAccessToken,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import ApiAccessToken, AppUser
from piggies_vetpharma_track.infrastructure.persistence.repositories.outbox import emit_outbox


def _record(row: ApiAccessToken, email: str, display_name: str) -> ApiAccessTokenRecord:
    return ApiAccessTokenRecord(
        id=row.id,
        tenant_id=row.tenant_id,
        user_id=row.user_id,
        name=row.name,
        token_prefix=row.token_prefix,
        token_hash=row.token_hash,
        created_at=row.created_at,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
        revoked_by_user_id=row.revoked_by_user_id,
        owner_email=email,
        owner_display_name=display_name,
    )


class SqlAlchemyApiAccessTokenRepository:
    """Token rows. ``find_by_hash`` is the one query that runs before row-level security."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def list_for_user(self, *, tenant_id: UUID, user_id: UUID) -> tuple[ApiAccessTokenRecord, ...]:
        statement = self._joined().where(
            ApiAccessToken.tenant_id == tenant_id,
            ApiAccessToken.user_id == user_id,
        )
        return self._all(statement)

    def list_for_tenant(self, *, tenant_id: UUID) -> tuple[ApiAccessTokenRecord, ...]:
        statement = self._joined().where(ApiAccessToken.tenant_id == tenant_id)
        return self._all(statement)

    def get(self, *, tenant_id: UUID, token_id: UUID) -> ApiAccessTokenRecord | None:
        statement = self._joined().where(
            ApiAccessToken.tenant_id == tenant_id,
            ApiAccessToken.id == token_id,
        )
        row = self._session.execute(statement).one_or_none()
        if row is None:
            return None
        token, email, display_name = row
        return _record(token, email, display_name)

    def find_by_hash(self, token_hash: str) -> ApiAccessTokenRecord | None:
        statement = self._joined().where(ApiAccessToken.token_hash == token_hash)
        row = self._session.execute(statement).one_or_none()
        if row is None:
            return None
        token, email, display_name = row
        return _record(token, email, display_name)

    def count_active(self, *, tenant_id: UUID, user_id: UUID, now: datetime) -> int:
        statement = select(ApiAccessToken.id).where(
            ApiAccessToken.tenant_id == tenant_id,
            ApiAccessToken.user_id == user_id,
            ApiAccessToken.revoked_at.is_(None),
            ApiAccessToken.expires_at > now,
        )
        return len(self._session.execute(statement).all())

    def add(self, token: NewApiAccessToken, *, owner_email: str, owner_display_name: str) -> ApiAccessTokenRecord:
        row = ApiAccessToken(
            tenant_id=token.tenant_id,
            id=token.id,
            user_id=token.user_id,
            name=token.name,
            token_prefix=token.token_prefix,
            token_hash=token.token_hash,
            created_at=token.created_at,
            expires_at=token.expires_at,
        )
        self._session.add(row)
        self._session.flush()
        emit_outbox(
            self._session,
            tenant_id=token.tenant_id,
            event_type="identity.api_access_token_created",
            aggregate_type="api_access_token",
            aggregate_id=token.id,
            payload={
                "token_id": str(token.id),
                "user_id": str(token.user_id),
                "name": token.name,
                "token_prefix": token.token_prefix,
                "expires_at": token.expires_at.isoformat(),
            },
        )
        return _record(row, owner_email, owner_display_name)

    def revoke(
        self,
        *,
        tenant_id: UUID,
        token_id: UUID,
        revoked_at: datetime,
        revoked_by_user_id: UUID,
    ) -> ApiAccessTokenRecord | None:
        current = self.get(tenant_id=tenant_id, token_id=token_id)
        if current is None:
            return None
        if current.revoked_at is None:
            self._session.execute(
                update(ApiAccessToken)
                .where(ApiAccessToken.tenant_id == tenant_id, ApiAccessToken.id == token_id)
                .values(revoked_at=revoked_at, revoked_by_user_id=revoked_by_user_id)
            )
            self._session.flush()
            emit_outbox(
                self._session,
                tenant_id=tenant_id,
                event_type="identity.api_access_token_revoked",
                aggregate_type="api_access_token",
                aggregate_id=token_id,
                payload={
                    "token_id": str(token_id),
                    "user_id": str(current.user_id),
                    "revoked_by_user_id": str(revoked_by_user_id),
                },
            )
        return self.get(tenant_id=tenant_id, token_id=token_id)

    def touch_last_used(self, *, tenant_id: UUID, token_id: UUID, used_at: datetime) -> None:
        self._session.execute(
            update(ApiAccessToken)
            .where(ApiAccessToken.tenant_id == tenant_id, ApiAccessToken.id == token_id)
            .values(last_used_at=used_at)
        )

    def _joined(self) -> Select[ApiAccessToken, str, str]:
        return (
            select(ApiAccessToken, AppUser.email, AppUser.display_name)
            .join(
                AppUser,
                (AppUser.tenant_id == ApiAccessToken.tenant_id) & (AppUser.id == ApiAccessToken.user_id),
            )
            .order_by(ApiAccessToken.created_at.desc())
        )

    def _all(self, statement: Select[ApiAccessToken, str, str]) -> tuple[ApiAccessTokenRecord, ...]:
        rows = self._session.execute(statement).all()
        return tuple(_record(token, email, display_name) for token, email, display_name in rows)
