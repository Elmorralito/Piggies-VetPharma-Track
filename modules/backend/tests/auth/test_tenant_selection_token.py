"""OAuth empty selection tickets vs password membership tickets."""

from __future__ import annotations

from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.ports.tenant_selection_token import TenantChoice
from piggies_vetpharma_track.domain.identity.errors import InvalidTokenError
from piggies_vetpharma_track.infrastructure.auth.tenant_selection_token import (
    PROOF_OAUTH,
    PROOF_PASSWORD,
    JwtTenantSelectionTokenService,
)
from piggies_vetpharma_track.infrastructure.config.settings import Settings


def _service() -> JwtTenantSelectionTokenService:
    return JwtTenantSelectionTokenService(
        Settings.model_validate(
            {
                "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
                "jwt_expire_minutes": 60,
                "jwt_issuer": "piggies-vetpharma-track-test",
            }
        )
    )


def test_selection_ticket_oauth_empty_vs_password() -> None:
    service = _service()

    empty = service.issue(
        proof=PROOF_OAUTH,
        email="new.user@example.com",
        tenants=(),
        provider="cognito",
        issuer="https://cognito-idp.us-east-1.amazonaws.com/us-east-1_example",
        subject="cognito-sub-1",
        profile_name="New User",
    )
    selection = service.read(empty)
    assert selection.proof == PROOF_OAUTH and selection.tenants == ()

    with pytest.raises(InvalidTokenError):
        service.issue(
            proof=PROOF_OAUTH,
            email="new.user@example.com",
            tenants=(),
            provider="cognito",
            issuer="",
            subject="cognito-sub-1",
        )
    with pytest.raises(InvalidTokenError):
        service.issue(proof=PROOF_PASSWORD, email="member@example.com", tenants=())

    choice = TenantChoice(slug="agro", name="Agro", user_id=uuid4())
    password = service.issue(proof=PROOF_PASSWORD, email="member@example.com", tenants=(choice,))
    assert service.read(password).tenants == (choice,)
