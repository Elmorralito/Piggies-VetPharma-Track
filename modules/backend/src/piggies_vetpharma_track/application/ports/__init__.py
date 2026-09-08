"""Typed application ports (Protocols) for dependency injection."""

from piggies_vetpharma_track.application.ports.password_hasher import PasswordHasher
from piggies_vetpharma_track.application.ports.token_service import AccessTokenService
from piggies_vetpharma_track.application.ports.user_auth_repository import (
    AuthenticatedUserRecord,
    UserAuthRepository,
)

__all__ = [
    "AccessTokenService",
    "AuthenticatedUserRecord",
    "PasswordHasher",
    "UserAuthRepository",
]
