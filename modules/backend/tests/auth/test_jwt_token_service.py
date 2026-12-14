"""Unit tests for owned JWT issue/validate (FR-1.2 / FR-1.4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt as pyjwt
import pytest

from piggies_vetpharma_track.domain.identity.auth_context import AuthContext, SiteRoleGrant
from piggies_vetpharma_track.domain.identity.errors import InvalidTokenError, TokenExpiredError
from piggies_vetpharma_track.infrastructure.auth.jwt_token_service import JwtAccessTokenService
from piggies_vetpharma_track.infrastructure.config.settings import Settings


def _settings(**overrides: object) -> Settings:
    payload: dict[str, object] = {
        "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
        "jwt_expire_minutes": 60,
        "jwt_issuer": "piggies-vetpharma-track-test",
    }
    payload.update(overrides)
    return Settings.model_validate(payload)


def _context() -> AuthContext:
    site_a = uuid4()
    site_b = uuid4()
    return AuthContext(
        tenant_id=uuid4(),
        user_id=uuid4(),
        email="barn@example.com",
        role_codes=("approver", "inventory_manager"),
        site_role_grants=(
            SiteRoleGrant(role_code="inventory_manager", site_id=site_a),
            SiteRoleGrant(role_code="approver", site_id=site_b),
        ),
    )


def test_issue_and_validate_round_trip_injects_tenant_user_and_roles() -> None:
    service = JwtAccessTokenService(_settings())
    context = _context()

    issued = service.issue(context)
    resolved = service.validate(issued.access_token)

    assert issued.token_type == "bearer"
    assert issued.expires_in_seconds > 0
    assert resolved == context


def test_validate_accepts_legacy_token_without_site_roles_as_empty_grants() -> None:
    settings = _settings()
    service = JwtAccessTokenService(settings)
    context = _context()
    now = datetime.now(UTC)
    payload = {
        "sub": str(context.user_id),
        "tid": str(context.tenant_id),
        "email": context.email,
        "roles": list(context.role_codes),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": settings.jwt_issuer,
    }
    legacy = pyjwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm)

    resolved = service.validate(legacy)
    assert resolved.site_role_grants == ()
    assert resolved.role_codes == context.role_codes


def test_validate_rejects_tampered_token() -> None:
    service = JwtAccessTokenService(_settings())
    issued = service.issue(_context())
    tampered = f"{issued.access_token[:-4]}dead"

    with pytest.raises(InvalidTokenError):
        service.validate(tampered)


def test_validate_rejects_token_signed_with_different_secret() -> None:
    issuer = JwtAccessTokenService(_settings())
    validator = JwtAccessTokenService(
        _settings(jwt_secret_key="other-jwt-secret-key-minimum-32-chars!!"),
    )
    issued = issuer.issue(_context())

    with pytest.raises(InvalidTokenError):
        validator.validate(issued.access_token)


def test_validate_rejects_expired_token() -> None:
    settings = _settings()
    service = JwtAccessTokenService(settings)
    context = _context()
    now = datetime.now(UTC)
    payload = {
        "sub": str(context.user_id),
        "tid": str(context.tenant_id),
        "email": context.email,
        "roles": list(context.role_codes),
        "site_roles": [{"role": grant.role_code, "site_id": str(grant.site_id)} for grant in context.site_role_grants],
        "iat": now - timedelta(minutes=5),
        "exp": now - timedelta(minutes=1),
        "iss": settings.jwt_issuer,
    }
    expired = pyjwt.encode(payload, settings.jwt_secret_key.get_secret_value(), algorithm=settings.jwt_algorithm)

    with pytest.raises(TokenExpiredError):
        service.validate(expired)


def test_settings_reject_short_jwt_secret() -> None:
    with pytest.raises(ValueError):
        Settings.model_validate({"jwt_secret_key": "too-short"})
