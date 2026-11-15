"""One query for the display name and email of row authors."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from piggies_vetpharma_track.domain.identity.display_name import (
    display_name_from_email,
    is_usable_display_name,
)
from piggies_vetpharma_track.infrastructure.persistence.models.identity import AppUser

AuthorLabel = tuple[str, str]


def _public_label(email: str, display_name: str) -> str:
    if is_usable_display_name(display_name):
        return display_name.strip()
    return display_name_from_email(email)


def load_authors(
    session: Session,
    *,
    tenant_id: UUID,
    user_ids: list[UUID | None],
) -> dict[UUID, AuthorLabel]:
    """Map user id to (email, display name). Missing users are omitted."""
    ids = list({user_id for user_id in user_ids if user_id is not None})
    if not ids:
        return {}
    rows = session.execute(
        select(AppUser.id, AppUser.email, AppUser.display_name).where(
            AppUser.tenant_id == tenant_id,
            AppUser.id.in_(ids),
        )
    ).all()
    return {row[0]: (row[1], _public_label(row[1], row[2])) for row in rows}


def author_of(authors: dict[UUID, AuthorLabel], user_id: UUID | None) -> AuthorLabel | None:
    """Label for one user, or None when the row has no author."""
    if user_id is None:
        return None
    return authors.get(user_id)
