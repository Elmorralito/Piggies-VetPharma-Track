"""FastAPI dependencies that wire ports to use cases."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session, sessionmaker

from piggies_vetpharma_track.application.use_cases.issue_access_token import IssueAccessTokenHandler
from piggies_vetpharma_track.application.use_cases.resolve_auth_context import ResolveAuthContextHandler
from piggies_vetpharma_track.domain.identity.auth_context import AuthContext
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import JwtAccessTokenService
from piggies_vetpharma_track.infrastructure.config.settings import Settings, get_settings
from piggies_vetpharma_track.infrastructure.persistence.repositories.user_auth_repository import (
    SqlAlchemyUserAuthRepository,
)

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings() -> Settings:
    """Resolve process settings (overridable in tests via app.dependency_overrides)."""
    return get_settings()


def get_session_factory(request: Request) -> sessionmaker[Session]:
    """Return the session factory stored on the FastAPI application."""
    factory = request.app.state.session_factory
    if factory is None:
        msg = "session_factory is not configured on the application"
        raise RuntimeError(msg)
    return factory  # type: ignore[no-any-return]


def get_db_session(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> Iterator[Session]:
    """Yield a request-scoped database session."""
    session = factory()
    try:
        yield session
    finally:
        session.close()


def get_token_service(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> JwtAccessTokenService:
    """Build the owned JWT token service from settings."""
    return JwtAccessTokenService(settings)


def get_password_hasher() -> Argon2PasswordHasher:
    """Build the Argon2 password hasher."""
    return Argon2PasswordHasher()


def get_issue_access_token_handler(
    session: Annotated[Session, Depends(get_db_session)],
    tokens: Annotated[JwtAccessTokenService, Depends(get_token_service)],
    passwords: Annotated[Argon2PasswordHasher, Depends(get_password_hasher)],
) -> IssueAccessTokenHandler:
    """Compose the login use case with SQLAlchemy and JWT adapters."""
    return IssueAccessTokenHandler(
        users=SqlAlchemyUserAuthRepository(session),
        passwords=passwords,
        tokens=tokens,
    )


def get_resolve_auth_context_handler(
    tokens: Annotated[JwtAccessTokenService, Depends(get_token_service)],
) -> ResolveAuthContextHandler:
    """Compose the bearer-token resolution use case."""
    return ResolveAuthContextHandler(tokens=tokens)


def get_auth_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    handler: Annotated[ResolveAuthContextHandler, Depends(get_resolve_auth_context_handler)],
) -> AuthContext:
    """Validate Authorization: Bearer and inject tenant/user/role context."""
    token = credentials.credentials if credentials is not None else None
    return handler.handle(token)
