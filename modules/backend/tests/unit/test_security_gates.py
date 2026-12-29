"""Compact gates for Cognito email verification and receipt cancel ownership."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from uuid import uuid4

import pytest

from piggies_vetpharma_track.application.use_cases.manage_receipt_imports import CancelReceiptImportHandler
from piggies_vetpharma_track.domain.identity.errors import ExternalLoginRejectedError
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH, ROLE_TENANT_ADMIN
from piggies_vetpharma_track.domain.receipt_intelligence.errors import ReceiptImportCancelForbiddenError
from piggies_vetpharma_track.domain.receipt_intelligence.import_state import STATE_NEEDS_REVIEW
from piggies_vetpharma_track.infrastructure.auth.cognito_jwt import (
    CognitoIdTokenVerifier,
    _claim_email_verified,
)


def test_cognito_requires_verified_email(monkeypatch: pytest.MonkeyPatch) -> None:
    assert _claim_email_verified(True) and _claim_email_verified("true")
    assert not _claim_email_verified(False) and not _claim_email_verified(None)

    verifier = CognitoIdTokenVerifier(
        issuer="https://cognito-idp.us-east-2.amazonaws.com/us-east-2_example",
        client_id="client",
    )

    class _Key:
        key = "unused"

    monkeypatch.setattr(verifier._jwks, "get_signing_key_from_jwt", lambda _token: _Key())

    def _claims(verified: object) -> dict[str, object]:
        return {
            "token_use": "id",
            "iss": "https://cognito-idp.us-east-2.amazonaws.com/us-east-2_example",
            "sub": "abc-123",
            "email": "user@example.com",
            "email_verified": verified,
            "exp": 9999999999,
            "name": "Ada Lovelace",
        }

    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.auth.cognito_jwt.jwt.decode",
        lambda *_a, **_k: _claims(False),
    )
    with pytest.raises(ExternalLoginRejectedError) as raised:
        verifier.verify("header.payload.sig")
    assert raised.value.reason == "unverified_email"

    monkeypatch.setattr(
        "piggies_vetpharma_track.infrastructure.auth.cognito_jwt.jwt.decode",
        lambda *_a, **_k: _claims("true"),
    )
    assert verifier.verify("header.payload.sig").email == "user@example.com"


@dataclass(frozen=True, slots=True)
class _Grant:
    site_id: object
    role_code: str
    role_id: object | None = None


@dataclass(frozen=True, slots=True)
class _Snapshot:
    id: object
    state: str
    destination_site_id: object
    created_by_user_id: object
    document: object = None
    extraction: object = None


def test_receipt_cancel_uploader_or_admin_only() -> None:
    site_id = uuid4()
    uploader = uuid4()
    peer = uuid4()
    admin = uuid4()
    snap = _Snapshot(
        id=uuid4(),
        state=STATE_NEEDS_REVIEW,
        destination_site_id=site_id,
        created_by_user_id=uploader,
    )

    class _Repo:
        def __init__(self) -> None:
            self.cancelled = False

        def get_for_update(self, **_kwargs):  # noqa: ANN003
            return snap

        def cancel(self, **_kwargs) -> None:  # noqa: ANN003
            self.cancelled = True

    class _Authorizer:
        def assert_ledger_write(self, context, command, permission=None):  # noqa: ANN001, ARG002
            return command.location.site_id

        def is_tenant_admin(self, context) -> bool:  # noqa: ANN001
            return any(g.role_code == ROLE_TENANT_ADMIN for g in context.site_role_grants)

    class _Uow:
        def commit(self) -> None:
            return None

        def rollback(self) -> None:
            return None

    class _Docs:
        def delete_pdf(self, **_kwargs) -> None:  # noqa: ANN003
            return None

    def _ctx(user_id, role: str):
        return SimpleNamespace(
            tenant_id=uuid4(),
            user_id=user_id,
            site_role_grants=(_Grant(site_id=site_id, role_code=role),),
        )

    repo = _Repo()
    handler = CancelReceiptImportHandler(repo=repo, documents=_Docs(), authorizer=_Authorizer(), uow=_Uow())
    with pytest.raises(ReceiptImportCancelForbiddenError):
        handler.handle(context=_ctx(peer, ROLE_DISPATCH), receipt_import_id=snap.id)
    assert repo.cancelled is False

    handler.handle(context=_ctx(uploader, ROLE_DISPATCH), receipt_import_id=snap.id)
    assert repo.cancelled is True

    repo.cancelled = False
    handler.handle(context=_ctx(admin, ROLE_TENANT_ADMIN), receipt_import_id=snap.id)
    assert repo.cancelled is True
