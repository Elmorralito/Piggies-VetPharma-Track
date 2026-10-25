"""Turn an email and password into a session token via the tenant chooser."""

from __future__ import annotations

from fastapi.testclient import TestClient


def access_token(client: TestClient, *, tenant_slug: str, email: str, password: str) -> str:
    """Prove the password, then pick the tenant. The proof itself is not a session."""
    proved = client.post("/api/v1/auth/token", json={"email": email, "password": password})
    assert proved.status_code == 200, proved.text
    body = proved.json()
    assert body["selection_required"] is True
    assert "access_token" not in body
    chosen = client.post(
        "/api/v1/auth/oauth/select-tenant",
        json={"selection_token": body["selection_token"], "tenant_slug": tenant_slug},
    )
    assert chosen.status_code == 200, chosen.text
    token = chosen.json()["access_token"]
    assert isinstance(token, str) and token
    return token
