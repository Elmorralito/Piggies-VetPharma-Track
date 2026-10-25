"""NFR-4.3 / NFR-4.2 — ledger write site leakage and cross-tenant evidence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.roles import ROLE_DISPATCH
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
from support.password_session import access_token


@pytest.fixture
def auth_settings() -> Settings:
    return Settings.model_validate(
        {
            "jwt_secret_key": "test-jwt-secret-key-minimum-32-characters",
            "jwt_issuer": "piggies-vetpharma-track-test",
            "jwt_expire_minutes": 30,
        },
    )


@pytest.fixture
def api_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _login(client: TestClient, *, tenant_slug: str, email: str, password: str) -> str:
    return access_token(client, tenant_slug=tenant_slug, email=email, password=password)


def _seed_two_site_world(engine: Engine) -> dict[str, object]:
    hasher = Argon2PasswordHasher()
    password = "correct-horse-battery"
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    role_id = uuid.uuid4()
    site_a = uuid.uuid4()
    site_b = uuid.uuid4()
    barn_a = uuid.uuid4()
    barn_b = uuid.uuid4()
    pen_a = uuid.uuid4()
    pen_b = uuid.uuid4()
    bin_a = uuid.uuid4()
    bin_b = uuid.uuid4()
    item_id = uuid.uuid4()
    lot_id = uuid.uuid4()
    slug = f"t-{tenant_id.hex[:8]}"
    email = f"u-{user_id.hex[:8]}@example.com"
    received_at = datetime(2026, 1, 1, tzinfo=UTC)

    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'User', 'User', false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
            {"tenant_id": tenant_id, "id": role_id, "code": ROLE_DISPATCH, "name": ROLE_DISPATCH},
        )
        for site_id, code in ((site_a, "SITE-A"), (site_b, "SITE-B")):
            conn.execute(
                text(
                    "INSERT INTO site (tenant_id, id, code, name, timezone)"
                    " VALUES (:tenant_id, :id, :code, :code, 'UTC')"
                ),
                {"tenant_id": tenant_id, "id": site_id, "code": code},
            )
        # Grant only at site A
        conn.execute(
            text(
                "INSERT INTO user_role (tenant_id, user_id, role_id, site_id)"
                " VALUES (:tenant_id, :user_id, :role_id, :site_id)"
            ),
            {
                "tenant_id": tenant_id,
                "user_id": user_id,
                "role_id": role_id,
                "site_id": site_a,
            },
        )
        for barn_id, site_id, code in ((barn_a, site_a, "BA"), (barn_b, site_b, "BB")):
            conn.execute(
                text(
                    "INSERT INTO barn (tenant_id, id, site_id, code, name)"
                    " VALUES (:tenant_id, :id, :site_id, :code, :code)"
                ),
                {"tenant_id": tenant_id, "id": barn_id, "site_id": site_id, "code": code},
            )
        for pen_id, barn_id, code in ((pen_a, barn_a, "PA"), (pen_b, barn_b, "PB")):
            conn.execute(
                text(
                    "INSERT INTO pen (tenant_id, id, barn_id, code, name)"
                    " VALUES (:tenant_id, :id, :barn_id, :code, :code)"
                ),
                {"tenant_id": tenant_id, "id": pen_id, "barn_id": barn_id, "code": code},
            )
        for bin_id, pen_id, code in ((bin_a, pen_a, "BINA"), (bin_b, pen_b, "BINB")):
            conn.execute(
                text(
                    "INSERT INTO bin (tenant_id, id, pen_id, code, name)"
                    " VALUES (:tenant_id, :id, :pen_id, :code, :code)"
                ),
                {"tenant_id": tenant_id, "id": bin_id, "pen_id": pen_id, "code": code},
            )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
                VALUES (:tenant_id, :id, 'SUP-1', 'Supply', :item_class, 'ea')
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": item_id,
                "item_class": ITEM_CLASS_SUPPLY,
            },
        )
        for bin_id, lot in ((bin_a, lot_id), (bin_b, uuid.uuid4())):
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_lot (
                        tenant_id, id, item_id, bin_id, lot_code, received_at
                    ) VALUES (
                        :tenant_id, :id, :item_id, :bin_id, :lot_code, :received_at
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": lot,
                    "item_id": item_id,
                    "bin_id": bin_id,
                    "lot_code": f"L-{lot.hex[:6]}",
                    "received_at": received_at,
                },
            )
            conn.execute(
                text(
                    """
                    INSERT INTO input_transaction (
                        tenant_id, id, item_id, bin_id, lot_id, movement_type,
                        quantity, quantity_uom, occurred_at
                    ) VALUES (
                        :tenant_id, :id, :item_id, :bin_id, :lot_id, 'transfer_in',
                        100, 'ea', :occurred_at
                    )
                    """
                ),
                {
                    "tenant_id": tenant_id,
                    "id": uuid.uuid4(),
                    "item_id": item_id,
                    "bin_id": bin_id,
                    "lot_id": lot,
                    "occurred_at": received_at,
                },
            )

    return {
        "tenant_id": tenant_id,
        "tenant_slug": slug,
        "email": email,
        "password": password,
        "bin_a": bin_a,
        "bin_b": bin_b,
        "item_id": item_id,
    }


def test_consume_rejects_cross_site_with_403(api_client: TestClient, db_engine: Engine) -> None:
    world = _seed_two_site_world(db_engine)
    token = _login(
        api_client,
        tenant_slug=str(world["tenant_slug"]),
        email=str(world["email"]),
        password=str(world["password"]),
    )
    denied = api_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "item_id": str(world["item_id"]),
            "bin_id": str(world["bin_b"]),
            "quantity": "1",
            "quantity_uom": "ea",
            "occurred_at": "2026-06-01T12:00:00Z",
        },
    )
    assert denied.status_code == 403, denied.text
    assert denied.json()["error"]["error_code"] == "FORBIDDEN"

    allowed = api_client.post(
        "/api/v1/stock/consume",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "item_id": str(world["item_id"]),
            "bin_id": str(world["bin_a"]),
            "quantity": "1",
            "quantity_uom": "ea",
            "occurred_at": "2026-06-01T12:00:00Z",
        },
    )
    assert allowed.status_code == 200, allowed.text


def test_evidence_endpoint_hides_foreign_tenant_vfd(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    hasher = Argon2PasswordHasher()
    password = "correct-horse-battery"
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()
    user_a = uuid.uuid4()
    role_a = uuid.uuid4()
    site_a = uuid.uuid4()
    site_b = uuid.uuid4()
    item_b = uuid.uuid4()
    group_b = uuid.uuid4()
    vfd_b = uuid.uuid4()
    slug_a = f"a-{tenant_a.hex[:8]}"
    email_a = f"a-{user_a.hex[:8]}@example.com"

    with db_engine.begin() as conn:
        for tid, slug in ((tenant_a, slug_a), (tenant_b, f"b-{tenant_b.hex[:8]}")):
            conn.execute(
                text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
                {"id": tid, "name": slug, "slug": slug},
            )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, 'User', 'User', false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_a,
                "id": user_a,
                "email": email_a,
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :code)"),
            {"t": tenant_a, "id": role_a, "code": ROLE_DISPATCH},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S', 'S')"),
            {"t": tenant_a, "id": site_a},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t,:u,:r,:s)"),
            {"t": tenant_a, "u": user_a, "r": role_a, "s": site_a},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'S', 'S')"),
            {"t": tenant_b, "id": site_b},
        )
        conn.execute(
            text(
                """
                INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
                VALUES (:t, :id, 'M1', 'Med', 'medical_product', 'mg')
                """
            ),
            {"t": tenant_b, "id": item_b},
        )
        conn.execute(
            text(
                """
                INSERT INTO medical_product (
                    tenant_id, id, item_class, requires_vfd, withdrawal_days, storage_condition
                ) VALUES (:t, :id, 'medical_product', true, 0, 'ambient')
                """
            ),
            {"t": tenant_b, "id": item_b},
        )
        conn.execute(
            text(
                "INSERT INTO animal_group (tenant_id, id, site_id, code, name) VALUES (:t, :id, :site, 'G1', 'Group')"
            ),
            {"t": tenant_b, "id": group_b, "site": site_b},
        )
        conn.execute(
            text(
                """
                INSERT INTO vfd (
                    tenant_id, id, authorization_code, version, item_id, animal_group_id,
                    dose_limit, dose_uom, valid_from, valid_to
                ) VALUES (
                    :t, :id, 'AUTH-1', 1, :item, :group,
                    100, 'mg', '2026-01-01T00:00:00+00', '2026-12-31T00:00:00+00'
                )
                """
            ),
            {"t": tenant_b, "id": vfd_b, "item": item_b, "group": group_b},
        )

    token = _login(api_client, tenant_slug=slug_a, email=email_a, password=password)
    response = api_client.get(
        f"/api/v1/compliance/vfds/{vfd_b}/evidence",
        headers=bearer_headers(token),
    )
    assert response.status_code == 404, response.text
