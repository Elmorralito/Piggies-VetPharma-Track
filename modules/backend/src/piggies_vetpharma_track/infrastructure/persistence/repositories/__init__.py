"""Persistence repository adapters."""

from piggies_vetpharma_track.infrastructure.persistence.repositories.user_auth_repository import (
    SqlAlchemyUserAuthRepository,
)

__all__ = ["SqlAlchemyUserAuthRepository"]
