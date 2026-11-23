"""API + Postgres integration tests for Feed Mill Phase 3 (lot-split, weight read model, signals)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.roles import (
    ROLE_DISPATCH,
    ROLE_TENANT_ADMIN,
)
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.infrastructure.config.settings import Settings
from piggies_vetpharma_track.infrastructure.persistence.repositories.uom_catalog import (
    SqlAlchemyUomCatalogRepository,
)
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers, with_fresh_idempotency
from support.password_session import access_token


@pytest.fixture
def auth_settings() -> Settings:
    return isolated_auth_settings()


@pytest.fixture
def auth_client(db_engine: Engine, auth_settings: Settings) -> TestClient:
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=auth_settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: auth_settings
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def _seed_tenant_manager(
    engine: Engine,
    *,
    tenant_slug: str,
    email: str,
    password: str,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    site_id = uuid.uuid4()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tenant (id, name, slug, is_active, pen_bin_hierarchy_enabled) "
                "VALUES (:id, :name, :slug, true, true)"
            ),
            {"id": tenant_id, "name": tenant_slug, "slug": tenant_slug},
        )
        conn.execute(
            text(
                """
                INSERT INTO app_user (
                    tenant_id, id, email, admin_label, display_name,
                    display_name_provisional, password_hash
                )
                VALUES (:tenant_id, :id, :email, :display_name, :display_name, false, :password_hash)
                """
            ),
            {
                "tenant_id": tenant_id,
                "id": user_id,
                "email": email,
                "display_name": "Mill Manager",
                "password_hash": hasher.hash(password),
            },
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:tenant_id, :id, 'S1', 'Site One')"),
            {"tenant_id": tenant_id, "id": site_id},
        )
        for code in (ROLE_DISPATCH, ROLE_TENANT_ADMIN):
            role_id = uuid.uuid4()
            conn.execute(
                text("INSERT INTO role (tenant_id, id, code, name) VALUES (:tenant_id, :id, :code, :name)"),
                {"tenant_id": tenant_id, "id": role_id, "code": code, "name": code},
            )
            conn.execute(
                text(
                    "INSERT INTO user_role (tenant_id, user_id, role_id, site_id) "
                    "VALUES (:tenant_id, :user_id, :role_id, :site_id)"
                ),
                {"tenant_id": tenant_id, "user_id": user_id, "role_id": role_id, "site_id": site_id},
            )
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with factory() as session:
        session.execute(text("SELECT set_config('app.current_tenant_id', :tid, true)"), {"tid": str(tenant_id)})
        SqlAlchemyUomCatalogRepository(session).seed_defaults(tenant_id=tenant_id)
        session.commit()
    return tenant_id, user_id, site_id


def test_phase3_partial_lot_split_storage_summary_and_control_signals(
    auth_client: TestClient,
    db_engine: Engine,
) -> None:
    tenant_id, _user_id, site_id = _seed_tenant_manager(
        db_engine,
        tenant_slug="fm-p3",
        email="p3@fm.test",
        password="s3cret-password",
    )
    token = access_token(auth_client, tenant_slug="fm-p3", email="p3@fm.test", password="s3cret-password")

    # Configure both-mode barn (sack_storage + volume hopper + no-density hopper) and sacks-only barn.
    barn_both = auth_client.post(
        "/api/v1/locations/barns",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"site_id": str(site_id), "code": "B-BOTH", "name": "Barn Both"},
    ).json()["id"]
    pen_both = auth_client.post(
        "/api/v1/locations/pens",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"barn_id": barn_both, "code": "P-1", "name": "Pen 1"},
    ).json()["id"]
    sack_bin_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen_both, "code": "BODEGA-1", "name": "Warehouse", "storage_kind": "sack_storage"},
    ).json()["id"]
    vol_hopper_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen_both,
            "code": "TOLVA-VOL",
            "name": "Volume Hopper",
            "storage_kind": "hopper",
            "capacity_quantity": "4000",
            "capacity_uom": "L",
        },
    ).json()["id"]
    nodens_hopper_id = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "pen_id": pen_both,
            "code": "TOLVA-NODENS",
            "name": "Hopper Missing Density",
            "storage_kind": "hopper",
            "capacity_quantity": "2000",
            "capacity_uom": "L",
        },
    ).json()["id"]

    barn_sacks = auth_client.post(
        "/api/v1/locations/barns",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"site_id": str(site_id), "code": "B-SACKS", "name": "Barn Sacks", "feed_storage_mode": "sacks"},
    ).json()["id"]
    pen_sacks = auth_client.post(
        "/api/v1/locations/pens",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"barn_id": barn_sacks, "code": "P-2", "name": "Pen 2"},
    ).json()["id"]
    sacks_bin_a = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen_sacks, "code": "S-A", "name": "Sack A", "storage_kind": "sack_storage"},
    ).json()["id"]
    sacks_bin_b = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen_sacks, "code": "S-B", "name": "Sack B", "storage_kind": "sack_storage"},
    ).json()["id"]
    gen_sup_a = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen_sacks, "code": "GEN-A", "name": "Gen A", "storage_kind": "general"},
    ).json()["id"]
    gen_sup_b = auth_client.post(
        "/api/v1/locations/bins",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"pen_id": pen_sacks, "code": "GEN-B", "name": "Gen B", "storage_kind": "general"},
    ).json()["id"]

    # Create supplier + feed product with bulk_density=0.62 + item with sack_weight=40, plus no-density item & supply.
    sup_id = auth_client.post(
        "/api/v1/procurement/suppliers",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "SUP-P3", "name": "Molinos del Sur"},
    ).json()["id"]
    prod_feed = auth_client.post(
        "/api/v1/products",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "code": "P-LECHON50",
            "name": "Lechon 50",
            "item_class": "feed_ingredient",
            "base_uom": "kg",
            "bulk_density": "0.62",
        },
    ).json()["id"]
    item_feed = auth_client.post(
        "/api/v1/items",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "code": "I-LECHON50",
            "name": "Lechon 50 40KG",
            "reference_product_id": prod_feed,
            "supplier_id": sup_id,
            "sack_weight": "40",
        },
    ).json()["id"]
    prod_nodens = auth_client.post(
        "/api/v1/products",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "P-NODENS", "name": "Grain No Density", "item_class": "feed_ingredient", "base_uom": "kg"},
    ).json()["id"]
    item_nodens = auth_client.post(
        "/api/v1/items",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "I-NODENS", "name": "Grain Raw", "reference_product_id": prod_nodens, "supplier_id": sup_id},
    ).json()["id"]
    prod_sup = auth_client.post(
        "/api/v1/products",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "P-SUP", "name": "Gloves", "item_class": ITEM_CLASS_SUPPLY, "base_uom": "ea"},
    ).json()["id"]
    item_sup = auth_client.post(
        "/api/v1/items",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"code": "I-SUP", "name": "Gloves Box", "reference_product_id": prod_sup, "supplier_id": sup_id},
    ).json()["id"]

    now = datetime.now(tz=UTC)
    po = auth_client.post(
        "/api/v1/procurement/purchase-orders",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "supplier_id": sup_id,
            "destination_site_id": str(site_id),
            "po_number": "PO-P3-1",
            "lines": [
                {
                    "line_number": 1,
                    "item_id": item_feed,
                    "qty_ordered": "45",
                    "qty_uom": "sack",
                    "unit_cost": "80000",
                    "currency": "COP",
                },
                {
                    "line_number": 2,
                    "item_id": item_nodens,
                    "qty_ordered": "100",
                    "qty_uom": "kg",
                    "unit_cost": "1000",
                    "currency": "COP",
                },
                {
                    "line_number": 3,
                    "item_id": item_sup,
                    "qty_ordered": "10",
                    "qty_uom": "ea",
                    "unit_cost": "500",
                    "currency": "COP",
                },
            ],
        },
    ).json()
    po_id = po["id"]
    auth_client.patch(
        "/api/v1/tenant/settings",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"procurement_receive_enabled": True},
    )
    assert (
        auth_client.post(
            f"/api/v1/procurement/purchase-orders/{po_id}/confirm",
            headers=with_fresh_idempotency(bearer_headers(token)),
            json={},
        ).status_code
        == 200
    )
    line_ids = {ln["line_number"]: ln["line_id"] for ln in po["lines"]}

    # Receive 50 sacks (over-receipt of +5 sacks / +200 kg vs ordered 45 sacks) into BODEGA-1,
    # 10 sacks of item_feed into S-A (in sacks-only barn), 100 kg into TOLVA-NODENS, 10 ea into sacks_bin_a.
    rec1 = auth_client.post(
        "/api/v1/procurement/receive-line",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "purchase_order_line_id": line_ids[1],
            "bin_id": sack_bin_id,
            "quantity": "50",
            "qty_uom": "sack",
            "unit_cost": "80000",
            "currency": "COP",
            "lot_code": "FEED-PARENT-1",
            "received_at": (now - timedelta(days=5)).isoformat(),
        },
    )
    assert rec1.status_code == 201
    parent_lot_id = rec1.json()["inventory_lot_id"]

    rec_sacks_only = auth_client.post(
        "/api/v1/procurement/receive-line",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "purchase_order_line_id": line_ids[1],
            "bin_id": sacks_bin_a,
            "quantity": "10",
            "qty_uom": "sack",
            "unit_cost": "80000",
            "currency": "COP",
            "lot_code": "FEED-SAC-ONLY",
            "received_at": (now - timedelta(days=5)).isoformat(),
        },
    )
    assert rec_sacks_only.status_code == 201
    sacks_only_lot = rec_sacks_only.json()["inventory_lot_id"]

    assert (
        auth_client.post(
            "/api/v1/procurement/receive-line",
            headers=with_fresh_idempotency(bearer_headers(token)),
            json={
                "purchase_order_line_id": line_ids[2],
                "bin_id": nodens_hopper_id,
                "quantity": "100",
                "qty_uom": "kg",
                "unit_cost": "1000",
                "currency": "COP",
                "lot_code": "NODENS-1",
                "received_at": (now - timedelta(days=4)).isoformat(),
            },
        ).status_code
        == 201
    )
    rec_sup = auth_client.post(
        "/api/v1/procurement/receive-line",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "purchase_order_line_id": line_ids[3],
            "bin_id": gen_sup_a,
            "quantity": "10",
            "qty_uom": "ea",
            "unit_cost": "500",
            "currency": "COP",
            "lot_code": "SUP-1",
            "received_at": (now - timedelta(days=4)).isoformat(),
        },
    )
    assert rec_sup.status_code == 201
    sup_lot = rec_sup.json()["inventory_lot_id"]

    # Partial transfer MUST reject in sacks-only barn and for non-feed supply item.
    bad_mode = auth_client.post(
        "/api/v1/transfers",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "item_id": item_feed,
            "lot_id": sacks_only_lot,
            "source_bin_id": sacks_bin_a,
            "destination_bin_id": sacks_bin_b,
            "quantity": "5",
            "quantity_uom": "sack",
        },
    )
    assert bad_mode.status_code == 422
    assert bad_mode.json()["error"]["error_code"] == "PARTIAL_TRANSFER_NOT_ALLOWED"

    bad_supply = auth_client.post(
        "/api/v1/transfers",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "item_id": item_sup,
            "lot_id": sup_lot,
            "source_bin_id": gen_sup_a,
            "destination_bin_id": gen_sup_b,
            "quantity": "4",
            "quantity_uom": "ea",
        },
    )
    assert bad_supply.status_code == 422
    assert bad_supply.json()["error"]["error_code"] == "FULL_LOT_TRANSFER_REQUIRED"

    # Partial transfer in 'both' barn: move 40 sacks (1600 kg) from BODEGA-1 to volume hopper TOLVA-VOL.
    init_split = auth_client.post(
        "/api/v1/transfers",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "item_id": item_feed,
            "lot_id": parent_lot_id,
            "source_bin_id": sack_bin_id,
            "destination_bin_id": vol_hopper_id,
            "quantity": "40",
            "quantity_uom": "sack",
            "initiated_at": (now - timedelta(days=3)).isoformat(),
        },
    )
    assert init_split.status_code == 201
    split_id = init_split.json()["transfer_id"]
    assert Decimal(init_split.json()["quantity"]) == Decimal("1600")
    assert init_split.json()["quantity_uom"] == "kg"
    assert Decimal(init_split.json()["entered_quantity"]) == Decimal("40")
    assert init_split.json()["entered_uom"] == "sack"

    done_split = auth_client.post(
        f"/api/v1/transfers/{split_id}/complete",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={"completed_at": (now - timedelta(days=3)).isoformat()},
    )
    assert done_split.status_code == 200
    child_lot_id = done_split.json()["destination_lot_id"]
    assert child_lot_id is not None and child_lot_id != parent_lot_id

    # Verify child lot linkage and that parent lot remained in BODEGA-1.
    with db_engine.connect() as conn:
        lots = (
            conn.execute(
                text("SELECT id, bin_id, parent_lot_id FROM inventory_lot WHERE tenant_id = :tid AND id IN (:p, :c)"),
                {"tid": tenant_id, "p": parent_lot_id, "c": child_lot_id},
            )
            .mappings()
            .all()
        )
        by_id = {str(r["id"]): r for r in lots}
        assert str(by_id[parent_lot_id]["bin_id"]) == sack_bin_id
        assert by_id[parent_lot_id]["parent_lot_id"] is None
        assert str(by_id[child_lot_id]["bin_id"]) == vol_hopper_id
        assert str(by_id[child_lot_id]["parent_lot_id"]) == parent_lot_id

    # Deferred trigger check: completing a transfer with an unrelated inbound lot MUST fail on commit.
    with pytest.raises(ProgrammingError, match="transfer legs must use the transfer lot"), db_engine.begin() as tx_conn:
        bad_out = uuid.uuid4()
        bad_in = uuid.uuid4()
        bad_xfer = uuid.uuid4()
        tx_conn.execute(
            text(
                "INSERT INTO input_transaction ("
                "tenant_id, id, item_id, bin_id, lot_id, movement_type, quantity, quantity_uom, occurred_at"
                ") VALUES "
                "(:tid, :oid, :iid, :sb, :pl, 'transfer_out', -10, 'kg', :ts), "
                "(:tid, :iid_tx, :iid, :db, :ul, 'transfer_in', 10, 'kg', :ts)"
            ),
            {
                "tid": tenant_id,
                "oid": bad_out,
                "iid_tx": bad_in,
                "iid": item_feed,
                "sb": sack_bin_id,
                "db": vol_hopper_id,
                "pl": parent_lot_id,
                "ul": sacks_only_lot,
                "ts": now,
            },
        )
        tx_conn.execute(
            text(
                "INSERT INTO stock_transfer ("
                "tenant_id, id, status, item_id, lot_id, source_bin_id, destination_bin_id, "
                "quantity, quantity_uom, outbound_transaction_id, inbound_transaction_id, "
                "initiated_at, completed_at"
                ") VALUES (:tid, :xid, 'completed', :iid, :pl, :sb, :db, 10, 'kg', :oid, :iid_tx, :ts, :ts)"
            ),
            {
                "tid": tenant_id,
                "xid": bad_xfer,
                "iid": item_feed,
                "pl": parent_lot_id,
                "sb": sack_bin_id,
                "db": vol_hopper_id,
                "oid": bad_out,
                "iid_tx": bad_in,
                "ts": now,
            },
        )

    # Consume from parent in BODEGA-1 (3 sacks + 15 kg = 135 kg -> remaining 265 kg = 6 sacks + 25 kg)
    # and consume 500 L (= 310 kg) from child lot in volume hopper TOLVA-VOL (remaining 1290 kg).
    for qty, uom, bin_id in (
        ("3", "sack", sack_bin_id),
        ("15", "kg", sack_bin_id),
        ("500", "L", vol_hopper_id),
    ):
        assert (
            auth_client.post(
                "/api/v1/stock/consume",
                headers=with_fresh_idempotency(bearer_headers(token)),
                json={
                    "item_id": item_feed,
                    "bin_id": bin_id,
                    "quantity": qty,
                    "quantity_uom": uom,
                    "occurred_at": (now - timedelta(days=1)).isoformat(),
                },
            ).status_code
            == 200
        )

    # Perform physical count on volume hopper TOLVA-VOL: count 2000 L = 1240 kg (variance -50 kg vs 1290 kg).
    cnt_ok = auth_client.post(
        "/api/v1/counts/complete",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "bin_id": vol_hopper_id,
            "lines": [{"item_id": item_feed, "counted_qty": "2000", "quantity_uom": "L"}],
        },
    )
    assert cnt_ok.status_code == 201

    # Read /api/v1/feed-storage/summary
    summary_resp = auth_client.get(
        "/api/v1/feed-storage/summary",
        headers=bearer_headers(token),
        params={"site_id": str(site_id)},
    )
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["weight_uom"] == "kg"
    # BODEGA-1 (265) + S-A (400) + TOLVA-VOL (1240) + TOLVA-NODENS (100) = 2005 kg
    assert Decimal(summary["totals"]["sack_storage_weight"]) == Decimal("665")
    assert Decimal(summary["totals"]["volume_hopper_weight"]) == Decimal("1340")
    assert Decimal(summary["totals"]["total_weight"]) == Decimal("2005")

    barns_by_code = {b["barn_code"]: b for b in summary["sites"][0]["barns"]}
    bins_both = {b["bin_code"]: b for b in barns_by_code["B-BOTH"]["bins"]}
    bodega_items = bins_both["BODEGA-1"]["items"]
    assert bodega_items[0]["sack_count"]["whole_sacks"] == 6
    assert Decimal(bodega_items[0]["sack_count"]["open_remainder"]) == Decimal("25")

    tolva_vol = bins_both["TOLVA-VOL"]["hopper_level"]
    assert tolva_vol["fill_available"] is True
    assert Decimal(tolva_vol["level"]) == Decimal("2000")
    assert Decimal(tolva_vol["fill_pct"]) == Decimal("50")

    tolva_nodens = bins_both["TOLVA-NODENS"]["hopper_level"]
    assert tolva_nodens["fill_available"] is False
    assert tolva_nodens["level"] is None
    assert tolva_nodens["fill_pct"] is None
    assert tolva_nodens["missing_density_item_ids"] == [item_nodens]

    # Read /api/v1/feed-storage/control
    ctl_resp = auth_client.get(
        "/api/v1/feed-storage/control",
        headers=bearer_headers(token),
        params={"site_id": str(site_id), "days": 30},
    )
    assert ctl_resp.status_code == 200
    ctl = ctl_resp.json()
    sig_by_item = {row["item_id"]: row for row in ctl["item_signals"]}
    feed_sig = sig_by_item[item_feed]
    # Site S1 received 2400 kg (50 + 10 sacks) and consumed 445 kg (135 + 310).
    assert Decimal(feed_sig["received_weight"]) == Decimal("2400")
    assert Decimal(feed_sig["consumed_weight"]) == Decimal("445")
    assert Decimal(feed_sig["on_hand_weight"]) == Decimal("1905")
    assert feed_sig["cover_days"] is not None
    assert feed_sig["consumption_purchase_ratio"] is not None

    # Over-receipt in both weight (+2000 vs 1800 = +600 total across 2 receipts 50+10 vs 45 = +15 sacks / +600 kg)
    over = ctl["over_receipts"][0]
    assert Decimal(over["over_receipt_weight"]) == Decimal("600")
    assert Decimal(over["over_receipt_sacks"]) == Decimal("15")

    # Count variance (-50 kg on 1290 kg expected)
    var = ctl["count_variances"][0]
    assert Decimal(var["expected_weight"]) == Decimal("1290")
    assert Decimal(var["counted_weight"]) == Decimal("1240")
    assert Decimal(var["variance_weight"]) == Decimal("-50")

    # Rolling-baseline summary includes 4th metric 'consumption_purchase_ratio'.
    tr_sum = auth_client.get("/api/v1/consumption-tracking/summary", headers=bearer_headers(token))
    assert tr_sum.status_code == 200
    assert [m["metric"] for m in tr_sum.json()["by_metric"]] == [
        "ordered",
        "received",
        "consumed",
        "consumption_purchase_ratio",
    ]

    # Simple-mode fallback: feed received into barn's _DEFAULT bin must still be included in weight totals.
    with db_engine.connect() as conn:
        default_bin_id = conn.execute(
            text(
                "SELECT b.id FROM bin b "
                "JOIN pen p ON p.tenant_id = b.tenant_id AND p.id = b.pen_id "
                "WHERE b.tenant_id = :tid AND p.barn_id = :bid AND b.code = '_DEFAULT'"
            ),
            {"tid": tenant_id, "bid": uuid.UUID(barn_both)},
        ).scalar_one()
    rec_def = auth_client.post(
        "/api/v1/procurement/receive-line",
        headers=with_fresh_idempotency(bearer_headers(token)),
        json={
            "purchase_order_line_id": line_ids[1],
            "bin_id": str(default_bin_id),
            "quantity": "2",
            "qty_uom": "sack",
            "unit_cost": "80000",
            "currency": "COP",
            "lot_code": "FEED-DEF-1",
            "received_at": now.isoformat(),
        },
    )
    assert rec_def.status_code == 201
    summary_with_def = auth_client.get(
        "/api/v1/feed-storage/summary",
        headers=bearer_headers(token),
        params={"site_id": str(site_id)},
    ).json()
    assert Decimal(summary_with_def["totals"]["general_weight"]) == Decimal("80")
    assert Decimal(summary_with_def["totals"]["total_weight"]) == Decimal("2085")
