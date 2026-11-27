"""HTTP integration tests for Batch 2 RBAC hardening and site-scope isolation."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_APPROVER,
    ROLE_DIRECTOR,
    ROLE_DISPATCH,
    ROLE_PROCUREMENT_ORDERS,
    ROLE_PROCUREMENT_REQUESTS,
    ROLE_TENANT_ADMIN,
    ROLE_VETERINARIAN,
)
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
from support.password_session import access_token

PASSWORD = "correct-horse-battery"


@pytest.fixture
def auth_settings() -> Settings:
    return isolated_auth_settings()


@pytest.fixture
def api_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed_rbac_world(engine: Engine) -> dict[str, object]:
    hasher = Argon2PasswordHasher()
    pw_hash = hasher.hash(PASSWORD)
    tenant_id = uuid.uuid4()
    slug = f"rbac-{tenant_id.hex[:8]}"

    site_a = uuid.uuid4()
    site_b = uuid.uuid4()
    barn_a = uuid.uuid4()
    barn_b = uuid.uuid4()
    pen_a = uuid.uuid4()
    pen_b = uuid.uuid4()
    bin_a = uuid.uuid4()
    dst_a = uuid.uuid4()
    bin_b = uuid.uuid4()
    dst_b = uuid.uuid4()

    item_id = uuid.uuid4()
    lot_a = uuid.uuid4()
    lot_b = uuid.uuid4()
    supplier_id = uuid.uuid4()

    role_ids = {
        code: uuid.uuid4()
        for code in (
            ROLE_TENANT_ADMIN,
            ROLE_DISPATCH,
            ROLE_DIRECTOR,
            ROLE_APPROVER,
            ROLE_VETERINARIAN,
            ROLE_PROCUREMENT_REQUESTS,
            ROLE_PROCUREMENT_ORDERS,
        )
    }

    users = {
        "admin": uuid.uuid4(),
        "mgr_a": uuid.uuid4(),
        "vet_a": uuid.uuid4(),
        "orders_a": uuid.uuid4(),
        "director": uuid.uuid4(),
        "staff": uuid.uuid4(),
    }

    xfer_a = uuid.uuid4()
    xfer_b = uuid.uuid4()
    count_a = uuid.uuid4()
    count_b = uuid.uuid4()
    policy_a = uuid.uuid4()
    policy_b = uuid.uuid4()
    rep_a = uuid.uuid4()
    rep_b = uuid.uuid4()
    po_a = uuid.uuid4()
    po_b = uuid.uuid4()
    group_b = uuid.uuid4()

    now = datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
    stale_closed = datetime.now(UTC) - timedelta(days=45)

    with engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:id, :name, :slug, true)"),
            {"id": tenant_id, "name": slug, "slug": slug},
        )
        for name, uid in users.items():
            conn.execute(
                text(
                    """
                    INSERT INTO app_user (
                        tenant_id, id, email, admin_label, display_name,
                        display_name_provisional, password_hash
                    )
                    VALUES (:t, :id, :email, :label, :label, false, :pw)
                    """
                ),
                {"t": tenant_id, "id": uid, "email": f"{name}-{uid.hex[:6]}@example.com", "label": name, "pw": pw_hash},
            )
        for code, rid in role_ids.items():
            conn.execute(
                text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :id, :code, :code)"),
                {"t": tenant_id, "id": rid, "code": code},
            )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'SA', 'Site A')"),
            {"t": tenant_id, "id": site_a},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :id, 'SB', 'Site B')"),
            {"t": tenant_id, "id": site_b},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :s, 'BA', 'Barn A')"),
            {"t": tenant_id, "id": barn_a, "s": site_a},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :id, :s, 'BB', 'Barn B')"),
            {"t": tenant_id, "id": barn_b, "s": site_b},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :b, 'PA', 'Pen A')"),
            {"t": tenant_id, "id": pen_a, "b": barn_a},
        )
        conn.execute(
            text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :id, :b, 'PB', 'Pen B')"),
            {"t": tenant_id, "id": pen_b, "b": barn_b},
        )
        for bid, pid, code in (
            (bin_a, pen_a, "BIN-A"),
            (dst_a, pen_a, "DST-A"),
            (bin_b, pen_b, "BIN-B"),
            (dst_b, pen_b, "DST-B"),
        ):
            conn.execute(
                text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :id, :p, :c, :c)"),
                {"t": tenant_id, "id": bid, "p": pid, "c": code},
            )

        for uname, role_code, sid in (
            ("admin", ROLE_TENANT_ADMIN, site_a),
            ("mgr_a", ROLE_DISPATCH, site_a),
            ("vet_a", ROLE_VETERINARIAN, site_a),
            ("orders_a", ROLE_PROCUREMENT_ORDERS, site_a),
            ("director", ROLE_DIRECTOR, site_a),
        ):
            conn.execute(
                text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
                {"t": tenant_id, "u": users[uname], "r": role_ids[role_code], "s": sid},
            )

        conn.execute(
            text(
                """
                INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom)
                VALUES (:t, :id, 'SUP-1', 'Supply One', :ic, 'ea')
                """
            ),
            {"t": tenant_id, "id": item_id, "ic": ITEM_CLASS_SUPPLY},
        )
        for lid, bid, code in ((lot_a, bin_a, "LOT-A"), (lot_b, bin_b, "LOT-B")):
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, lot_code, expiry_date, received_at)
                    VALUES (:t, :id, :item, :bin, :code, :exp, :rec)
                    """
                ),
                {
                    "t": tenant_id,
                    "id": lid,
                    "item": item_id,
                    "bin": bid,
                    "code": code,
                    "exp": date(2027, 1, 1),
                    "rec": now,
                },
            )
            conn.execute(
                text(
                    """
                    INSERT INTO input_transaction (
                        tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, quantity_uom, occurred_at
                    )
                    VALUES (:t, :id, :item, :bin, :lot, 'transfer_in', 10, 'ea', :occ)
                    """
                ),
                {"t": tenant_id, "id": uuid.uuid4(), "item": item_id, "bin": bid, "lot": lid, "occ": now},
            )

        for xid, lid, sbin, dbin in ((xfer_a, lot_a, bin_a, dst_a), (xfer_b, lot_b, bin_b, dst_b)):
            conn.execute(
                text(
                    """
                    INSERT INTO stock_transfer (
                        tenant_id, id, status, item_id, lot_id, source_bin_id,
                        destination_bin_id, quantity, quantity_uom, initiated_at
                    )
                    VALUES (:t, :id, 'initiated', :item, :lot, :sbin, :dbin, 2, 'ea', :init)
                    """
                ),
                {"t": tenant_id, "id": xid, "item": item_id, "lot": lid, "sbin": sbin, "dbin": dbin, "init": now},
            )

        for cid, bid in ((count_a, bin_a), (count_b, bin_b)):
            conn.execute(
                text(
                    """
                    INSERT INTO inventory_count (tenant_id, id, bin_id, status, opened_at, closed_at)
                    VALUES (:t, :id, :bin, 'closed', :opened, :closed)
                    """
                ),
                {
                    "t": tenant_id,
                    "id": cid,
                    "bin": bid,
                    "opened": stale_closed - timedelta(hours=1),
                    "closed": stale_closed,
                },
            )

        for pid, rid, bid in ((policy_a, rep_a, bin_a), (policy_b, rep_b, bin_b)):
            conn.execute(
                text(
                    """
                    INSERT INTO stock_policy (
                        tenant_id, id, item_id, bin_id, average_daily_demand, lead_time_days, safety_stock, quantity_uom
                    )
                    VALUES (:t, :id, :item, :bin, 1, 2, 1, 'ea')
                    """
                ),
                {"t": tenant_id, "id": pid, "item": item_id, "bin": bid},
            )
            conn.execute(
                text(
                    """
                    INSERT INTO replenishment_request (
                        tenant_id, id, stock_policy_id, status, suggested_qty, quantity_uom
                    )
                    VALUES (:t, :id, :pid, 'draft', 5, 'ea')
                    """
                ),
                {"t": tenant_id, "id": rid, "pid": pid},
            )

        conn.execute(
            text("INSERT INTO supplier (tenant_id, id, code, name) VALUES (:t, :id, 'SUP-CO', 'Supplier Co')"),
            {"t": tenant_id, "id": supplier_id},
        )
        for poid, sid, num in ((po_a, site_a, "PO-A-1"), (po_b, site_b, "PO-B-1")):
            conn.execute(
                text(
                    """
                    INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number)
                    VALUES (:t, :id, :sup, :site, :num)
                    """
                ),
                {"t": tenant_id, "id": poid, "sup": supplier_id, "site": sid, "num": num},
            )

        conn.execute(
            text(
                "INSERT INTO animal_group (tenant_id, id, site_id, code, name) VALUES (:t, :id, :s, 'GRP-B', 'Group B')"
            ),
            {"t": tenant_id, "id": group_b, "s": site_b},
        )

        # Fetch exact generated emails for login convenience
        emails = {}
        for uname, uid in users.items():
            row = conn.execute(text("SELECT email FROM app_user WHERE id = :id"), {"id": uid}).one()
            emails[uname] = str(row[0])

    return {
        "tenant_id": tenant_id,
        "slug": slug,
        "emails": emails,
        "users": users,
        "site_a": site_a,
        "site_b": site_b,
        "bin_a": bin_a,
        "bin_b": bin_b,
        "item_id": item_id,
        "xfer_a": xfer_a,
        "xfer_b": xfer_b,
        "count_a": count_a,
        "count_b": count_b,
        "policy_a": policy_a,
        "policy_b": policy_b,
        "rep_a": rep_a,
        "rep_b": rep_b,
        "po_a": po_a,
        "po_b": po_b,
        "supplier_id": supplier_id,
        "lot_b": lot_b,
        "dst_b": dst_b,
        "now": now,
    }


def test_site_role_grant_blocks_self_grant_and_privilege_escalation(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    world = _seed_rbac_world(db_engine)
    slug = str(world["slug"])
    emails = world["emails"]  # type: ignore[assignment]
    users = world["users"]  # type: ignore[assignment]
    site_a = str(world["site_a"])

    mgr_token = access_token(api_client, tenant_slug=slug, email=emails["mgr_a"], password=PASSWORD)
    admin_token = access_token(api_client, tenant_slug=slug, email=emails["admin"], password=PASSWORD)

    self_grant = api_client.post(
        "/api/v1/authorization/site-role-grants",
        headers=bearer_headers(mgr_token),
        json={"user_id": str(users["mgr_a"]), "role_code": ROLE_APPROVER, "site_id": site_a},
    )
    assert self_grant.status_code == 403

    escalate = api_client.post(
        "/api/v1/authorization/site-role-grants",
        headers=bearer_headers(mgr_token),
        json={"user_id": str(users["staff"]), "role_code": ROLE_DIRECTOR, "site_id": site_a},
    )
    assert escalate.status_code == 403

    peer_approver = api_client.post(
        "/api/v1/authorization/site-role-grants",
        headers=bearer_headers(mgr_token),
        json={"user_id": str(users["staff"]), "role_code": ROLE_APPROVER, "site_id": site_a},
    )
    assert peer_approver.status_code == 201

    admin_director = api_client.post(
        "/api/v1/authorization/site-role-grants",
        headers=bearer_headers(admin_token),
        json={"user_id": str(users["staff"]), "role_code": ROLE_DIRECTOR, "site_id": site_a},
    )
    assert admin_director.status_code == 201


def test_create_site_requires_permission_after_initial_site(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    world = _seed_rbac_world(db_engine)
    slug = str(world["slug"])
    emails = world["emails"]  # type: ignore[assignment]

    vet_token = access_token(api_client, tenant_slug=slug, email=emails["vet_a"], password=PASSWORD)
    mgr_token = access_token(api_client, tenant_slug=slug, email=emails["mgr_a"], password=PASSWORD)

    denied = api_client.post(
        "/api/v1/locations/sites",
        headers=with_fresh_idempotency(bearer_headers(vet_token)),
        json={"code": "S-BLK", "name": "Blocked Site"},
    )
    assert denied.status_code == 403

    allowed = api_client.post(
        "/api/v1/locations/sites",
        headers=with_fresh_idempotency(bearer_headers(mgr_token)),
        json={"code": "S-NEW", "name": "Allowed Site"},
    )
    assert allowed.status_code == 201


def test_collection_reads_stock_compliance_feed_mill_and_po_site_isolation(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    world = _seed_rbac_world(db_engine)
    slug = str(world["slug"])
    emails = world["emails"]  # type: ignore[assignment]

    vet_headers = bearer_headers(access_token(api_client, tenant_slug=slug, email=emails["vet_a"], password=PASSWORD))
    mgr_headers = bearer_headers(access_token(api_client, tenant_slug=slug, email=emails["mgr_a"], password=PASSWORD))
    orders_headers = bearer_headers(
        access_token(api_client, tenant_slug=slug, email=emails["orders_a"], password=PASSWORD)
    )

    site_a = str(world["site_a"])
    site_b = str(world["site_b"])
    bin_a = str(world["bin_a"])
    bin_b = str(world["bin_b"])
    item_id = str(world["item_id"])

    # Vet lacks transfers/counts/replenishment/stock/feed-mill read permissions -> 403
    for path in (
        "/api/v1/transfers",
        f"/api/v1/transfers/{world['xfer_a']}",
        "/api/v1/counts",
        f"/api/v1/counts/{world['count_a']}",
        "/api/v1/counts/exceptions",
        "/api/v1/counts/due",
        "/api/v1/replenishment/policies",
        "/api/v1/replenishment/requests",
        f"/api/v1/replenishment/requests/{world['rep_a']}",
        f"/api/v1/stock/on-hand?item_id={item_id}&bin_id={bin_a}",
        f"/api/v1/stock/bins/{bin_a}/contents",
        f"/api/v1/stock/bins/{bin_a}/lots?item_id={item_id}",
        f"/api/v1/stock/consumption?item_id={item_id}&bin_id={bin_a}",
        "/api/v1/feed-mill/rations",
        "/api/v1/feed-mill/batches",
        f"/api/v1/compliance/animal-groups?site_id={site_b}",  # vet_a is only on site_a
    ):
        resp = api_client.get(path, headers=vet_headers)
        assert resp.status_code == 403, f"expected 403 on {path}, got {resp.status_code}: {resp.text}"

    # Orders-only role lacks compliance.read and stock.read -> 403
    assert (
        api_client.get(
            f"/api/v1/compliance/animal-groups?site_id={site_a}",
            headers=orders_headers,
        ).status_code
        == 403
    )

    # Inventory manager lacks site_b grant -> 403 cross-site
    for path in (
        f"/api/v1/compliance/animal-groups?site_id={site_b}",
        f"/api/v1/stock/on-hand?item_id={item_id}&bin_id={bin_b}",
        f"/api/v1/stock/bins/{bin_b}/contents",
        f"/api/v1/stock/bins/{bin_b}/lots?item_id={item_id}",
        f"/api/v1/stock/consumption?item_id={item_id}&bin_id={bin_b}",
        f"/api/v1/transfers/{world['xfer_b']}",
        f"/api/v1/counts/{world['count_b']}",
        f"/api/v1/replenishment/requests/{world['rep_b']}",
    ):
        resp = api_client.get(path, headers=mgr_headers)
        assert resp.status_code == 403, f"expected 403 on {path}, got {resp.status_code}: {resp.text}"

    # Same-site reads succeed and site-scoped collections exclude site_b rows
    assert (
        api_client.get(
            f"/api/v1/compliance/animal-groups?site_id={site_a}",
            headers=mgr_headers,
        ).status_code
        == 200
    )
    assert (
        api_client.get(
            f"/api/v1/stock/on-hand?item_id={item_id}&bin_id={bin_a}",
            headers=mgr_headers,
        ).status_code
        == 200
    )
    assert api_client.get("/api/v1/feed-mill/rations", headers=mgr_headers).status_code == 200
    assert api_client.get("/api/v1/feed-mill/batches", headers=mgr_headers).status_code == 200

    xfers = api_client.get("/api/v1/transfers", headers=mgr_headers)
    assert xfers.status_code == 200
    assert [row["transfer_id"] for row in xfers.json()["items"]] == [str(world["xfer_a"])]

    counts = api_client.get("/api/v1/counts", headers=mgr_headers)
    assert counts.status_code == 200
    assert [row["count_id"] for row in counts.json()["items"]] == [str(world["count_a"])]

    due = api_client.get("/api/v1/counts/due", headers=mgr_headers)
    assert due.status_code == 200
    assert [row["bin_id"] for row in due.json()["items"]] == [bin_a]

    policies = api_client.get("/api/v1/replenishment/policies", headers=mgr_headers)
    assert policies.status_code == 200
    assert [row["policy_id"] for row in policies.json()["items"]] == [str(world["policy_a"])]

    reqs = api_client.get("/api/v1/replenishment/requests", headers=mgr_headers)
    assert reqs.status_code == 200
    assert [row["request_id"] for row in reqs.json()["items"]] == [str(world["rep_a"])]

    pos = api_client.get("/api/v1/procurement/purchase-orders", headers=orders_headers)
    assert pos.status_code == 200
    assert [row["id"] for row in pos.json()["items"]] == [str(world["po_a"])]


def test_stock_search_authorization_and_sql_site_pagination(
    api_client: TestClient,
    db_engine: Engine,
) -> None:
    world = _seed_rbac_world(db_engine)
    slug = str(world["slug"])
    emails = dict(world["emails"])  # type: ignore[arg-type]

    mgr_headers = bearer_headers(access_token(api_client, tenant_slug=slug, email=emails["mgr_a"], password=PASSWORD))
    vet_headers = bearer_headers(access_token(api_client, tenant_slug=slug, email=emails["vet_a"], password=PASSWORD))
    orders_headers = bearer_headers(
        access_token(api_client, tenant_slug=slug, email=emails["orders_a"], password=PASSWORD)
    )
    director_headers = bearer_headers(
        access_token(api_client, tenant_slug=slug, email=emails["director"], password=PASSWORD)
    )

    bin_a = str(world["bin_a"])
    bin_b = str(world["bin_b"])

    # bin_id requires site-scoped bin stock read permission; cross-site bin_b is rejected
    assert api_client.get(f"/api/v1/stock/search?q=SUP&bin_id={bin_b}", headers=mgr_headers).status_code == 403
    assert api_client.get(f"/api/v1/stock/search?q=SUP&bin_id={bin_a}", headers=vet_headers).status_code == 403
    assert api_client.get("/api/v1/stock/search?q=SUP", headers=director_headers).status_code == 403

    vet_catalog = api_client.get("/api/v1/stock/search?q=SUP", headers=vet_headers)
    assert vet_catalog.status_code == 200
    assert [row["item_code"] for row in vet_catalog.json()["items"]] == ["SUP-1"]

    mgr_bin = api_client.get(f"/api/v1/stock/search?q=SUP&bin_id={bin_a}", headers=mgr_headers)
    assert mgr_bin.status_code == 200
    assert [row["item_code"] for row in mgr_bin.json()["items"]] == ["SUP-1"]

    # Insert site_b rows that sort strictly BEFORE site_a rows in SQL cursor order
    with db_engine.begin() as conn:
        conn.execute(
            text(
                """
                INSERT INTO purchase_order (tenant_id, id, supplier_id, destination_site_id, po_number)
                VALUES (:t, :id, :sup, :site, 'PO-0-EARLY')
                """
            ),
            {
                "t": world["tenant_id"],
                "id": uuid.uuid4(),
                "sup": world["supplier_id"],
                "site": world["site_b"],
            },
        )
        conn.execute(
            text(
                """
                INSERT INTO stock_transfer (
                    tenant_id, id, status, item_id, lot_id, source_bin_id,
                    destination_bin_id, quantity, quantity_uom, initiated_at, cancelled_at
                )
                VALUES (:t, :id, 'cancelled', :item, :lot, :sbin, :dbin, 2, 'ea', :init, :init)
                """
            ),
            {
                "t": world["tenant_id"],
                "id": uuid.uuid4(),
                "item": world["item_id"],
                "lot": world["lot_b"],
                "sbin": world["bin_b"],
                "dbin": world["dst_b"],
                "init": world["now"] - timedelta(days=5),  # type: ignore[operator]
            },
        )

    po_page1 = api_client.get("/api/v1/procurement/purchase-orders?limit=1", headers=orders_headers)
    assert po_page1.status_code == 200
    assert [row["id"] for row in po_page1.json()["items"]] == [str(world["po_a"])]
    assert po_page1.json()["next_cursor"] is None

    xfer_page1 = api_client.get("/api/v1/transfers?limit=1", headers=mgr_headers)
    assert xfer_page1.status_code == 200
    assert [row["transfer_id"] for row in xfer_page1.json()["items"]] == [str(world["xfer_a"])]
    assert xfer_page1.json()["next_cursor"] is None
