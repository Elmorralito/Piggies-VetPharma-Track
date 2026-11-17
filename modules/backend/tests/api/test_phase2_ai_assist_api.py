"""API, RBAC, scope, idempotency, and outage fallback tests for Phase 2 AI endpoints."""

from __future__ import annotations

import uuid
from collections.abc import Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from piggies_vetpharma_track.application.ports.decision_model import (
    ChoiceAnswer,
    NoulAnswer,
    ScoreAnswer,
    SystemOneQuestion,
    SystemOneResponse,
)
from piggies_vetpharma_track.domain.catalog import ITEM_CLASS_SUPPLY
from piggies_vetpharma_track.domain.identity.permissions import (
    RECEIPTS_INTAKE,
    REPLENISHMENT_MANAGE,
)
from piggies_vetpharma_track.infrastructure.ai.kev_systemone_client import NullDecisionClient
from piggies_vetpharma_track.infrastructure.auth.argon2_password_hasher import Argon2PasswordHasher
from piggies_vetpharma_track.presentation.api.app import create_app
from piggies_vetpharma_track.presentation.api.deps import get_app_settings, get_decision_model_port
from support.auth_settings import isolated_auth_settings
from support.http_headers import bearer_headers
from support.password_session import access_token

PASSWORD = "CorrectHorseBatteryStaple1!"


class _FakePhase2KevClient:
    def __init__(self) -> None:
        self.calls = 0

    def evaluate(
        self,
        *,
        state: str,
        questions: Mapping[str, SystemOneQuestion],
    ) -> SystemOneResponse | None:
        del state
        self.calls += 1
        answers: dict[str, Any] = {}
        for key in questions:
            if key.endswith("_kind"):
                answers[key] = ChoiceAnswer(choice="merchandise_item", confidence=Decimal("0.92"))
            elif key.endswith("_catalog_match"):
                answers[key] = ChoiceAnswer(choice="unmatched", confidence=Decimal("0.60"))
            elif key.endswith("_requires_medical_compliance_review"):
                answers[key] = NoulAnswer(noul=Decimal("0.88"))
            elif key.endswith("_urgency"):
                answers[key] = ScoreAnswer(score=Decimal("0.91"))
            elif key.endswith("_disposition"):
                answers[key] = ChoiceAnswer(choice="approve_standard_po", confidence=Decimal("0.84"))
        return SystemOneResponse(model="kev-0.8b", answers=answers)


def _client(db_engine: Engine, *, kev: Any) -> TestClient:
    settings = isolated_auth_settings()
    factory = sessionmaker(bind=db_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    app = create_app(settings=settings, engine=db_engine, session_factory=factory)
    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_decision_model_port] = lambda: kev
    return TestClient(app)


def test_receipt_ai_assist_permissions_state_and_fallback(db_engine: Engine) -> None:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    intake_user_id = uuid.uuid4()
    viewer_user_id = uuid.uuid4()
    custom_role_id = uuid.uuid4()
    viewer_role_id = uuid.uuid4()
    site_id = uuid.uuid4()
    barn_id = uuid.uuid4()
    supplier_id = uuid.uuid4()
    import_review_id = uuid.uuid4()
    import_uploaded_id = uuid.uuid4()
    run_id = uuid.uuid4()
    slug = f"ri-ai-{tenant_id.hex[:8]}"

    with db_engine.begin() as conn:
        conn.execute(
            text("INSERT INTO tenant (id, name, slug, is_active) VALUES (:t, :s, :s, true)"),
            {"t": tenant_id, "s": slug},
        )
        for uid, email in ((intake_user_id, "intake@ex.test"), (viewer_user_id, "viewer@ex.test")):
            conn.execute(
                text(
                    """
                    INSERT INTO app_user (
                        tenant_id, id, email, admin_label, display_name,
                        display_name_provisional, password_hash
                    )
                    VALUES (:t, :u, :e, :e, :e, false, :p)
                    """
                ),
                {"t": tenant_id, "u": uid, "e": email, "p": hasher.hash(PASSWORD)},
            )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :r, 'custom_intake', 'Custom Intake')"),
            {"t": tenant_id, "r": custom_role_id},
        )
        conn.execute(
            text("INSERT INTO role_permission (tenant_id, role_id, permission_code) VALUES (:t, :r, :p)"),
            {"t": tenant_id, "r": custom_role_id, "p": RECEIPTS_INTAKE},
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :r, 'viewer_only', 'Viewer')"),
            {"t": tenant_id, "r": viewer_role_id},
        )
        conn.execute(
            text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :s, 'S1', 'Site 1')"),
            {"t": tenant_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :b, :s, 'B1', 'Barn 1')"),
            {"t": tenant_id, "b": barn_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO supplier (tenant_id, id, code, name) VALUES (:t, :sup, 'SUP1', 'Supplier 1')"),
            {"t": tenant_id, "sup": supplier_id},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": intake_user_id, "r": custom_role_id, "s": site_id},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": viewer_user_id, "r": viewer_role_id, "s": site_id},
        )
        for imp_id, state in ((import_review_id, "needs_review"), (import_uploaded_id, "uploaded")):
            conn.execute(
                text(
                    """
                    INSERT INTO receipt_import (
                        id, tenant_id, supplier_id, destination_site_id,
                        destination_barn_id, state, created_by_user_id
                    )
                    VALUES (:id, :t, :sup, :s, :b, :st, :u)
                    """
                ),
                {
                    "id": imp_id,
                    "t": tenant_id,
                    "sup": supplier_id,
                    "s": site_id,
                    "b": barn_id,
                    "st": state,
                    "u": intake_user_id,
                },
            )
        conn.execute(
            text(
                """
                INSERT INTO receipt_extraction_run (
                    id, tenant_id, receipt_import_id, status, engine_version, input_method
                )
                VALUES (:id, :t, :imp, 'succeeded', 'v1', 'embedded_text')
                """
            ),
            {"id": run_id, "t": tenant_id, "imp": import_review_id},
        )
        conn.execute(
            text(
                """
                INSERT INTO receipt_import_line_fragment (
                    id, tenant_id, extraction_run_id, page_number,
                    line_index, raw_text, continuation
                )
                VALUES (:id, :t, :run, 1, 0, 'Amoxicillin 500mg VFD medicated premix', false)
                """
            ),
            {"id": uuid.uuid4(), "t": tenant_id, "run": run_id},
        )

    # Outage fallback test with NullDecisionClient.
    with _client(db_engine, kev=NullDecisionClient()) as client:
        intake_tok = access_token(client, tenant_slug=slug, email="intake@ex.test", password=PASSWORD)
        viewer_tok = access_token(client, tenant_slug=slug, email="viewer@ex.test", password=PASSWORD)
        # Missing Idempotency-Key fails closed.
        assert (
            client.post(
                f"/api/v1/procurement/receipt-imports/{import_review_id}/ai-assist",
                headers={"Authorization": f"Bearer {intake_tok}"},
            ).status_code
            == 422
        )
        # Missing receipts.intake permission returns 403.
        assert (
            client.post(
                f"/api/v1/procurement/receipt-imports/{import_review_id}/ai-assist",
                headers=bearer_headers(viewer_tok),
            ).status_code
            == 403
        )
        # Wrong state (uploaded) returns 409 conflict.
        assert (
            client.post(
                f"/api/v1/procurement/receipt-imports/{import_uploaded_id}/ai-assist",
                headers=bearer_headers(intake_tok),
            ).status_code
            == 409
        )
        # Custom role with receipts.intake gets 200 OK deterministic fallback + DEC-RI-5 flag.
        ok = client.post(
            f"/api/v1/procurement/receipt-imports/{import_review_id}/ai-assist",
            headers=bearer_headers(intake_tok),
        )
        assert ok.status_code == 200, ok.text
        body = ok.json()
        assert body["degraded"] is True
        assert body["source"] == "deterministic_fallback"
        assert body["lines"][0]["requires_medical_compliance_review"] is True


def test_replenishment_ai_prioritize_scope_permissions_and_fallback(db_engine: Engine) -> None:
    hasher = Argon2PasswordHasher()
    tenant_id = uuid.uuid4()
    mgr_a_id = uuid.uuid4()
    viewer_id = uuid.uuid4()
    custom_rep_role_id = uuid.uuid4()
    viewer_role_id = uuid.uuid4()
    site_a = uuid.uuid4()
    site_b = uuid.uuid4()
    barn_a = uuid.uuid4()
    barn_b = uuid.uuid4()
    pen_a = uuid.uuid4()
    pen_b = uuid.uuid4()
    bin_a = uuid.uuid4()
    bin_b = uuid.uuid4()
    item_id = uuid.uuid4()
    lot_b = uuid.uuid4()
    pol_a = uuid.uuid4()
    pol_b = uuid.uuid4()
    req_a = uuid.uuid4()
    req_b = uuid.uuid4()
    slug = f"rep-ai-{tenant_id.hex[:8]}"

    with db_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tenant (id, name, slug, is_active, replenishment_module_enabled) "
                "VALUES (:t, :s, :s, true, true)"
            ),
            {"t": tenant_id, "s": slug},
        )
        for uid, email in ((mgr_a_id, "mgra@ex.test"), (viewer_id, "view@ex.test")):
            conn.execute(
                text(
                    """
                    INSERT INTO app_user (
                        tenant_id, id, email, admin_label, display_name,
                        display_name_provisional, password_hash
                    )
                    VALUES (:t, :u, :e, :e, :e, false, :p)
                    """
                ),
                {"t": tenant_id, "u": uid, "e": email, "p": hasher.hash(PASSWORD)},
            )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :r, 'custom_rep', 'Custom Rep')"),
            {"t": tenant_id, "r": custom_rep_role_id},
        )
        conn.execute(
            text("INSERT INTO role_permission (tenant_id, role_id, permission_code) VALUES (:t, :r, :p)"),
            {"t": tenant_id, "r": custom_rep_role_id, "p": REPLENISHMENT_MANAGE},
        )
        conn.execute(
            text("INSERT INTO role (tenant_id, id, code, name) VALUES (:t, :r, 'viewer_only', 'Viewer')"),
            {"t": tenant_id, "r": viewer_role_id},
        )
        for sid, bid, pid, binid, code in (
            (site_a, barn_a, pen_a, bin_a, "A"),
            (site_b, barn_b, pen_b, bin_b, "B"),
        ):
            conn.execute(
                text("INSERT INTO site (tenant_id, id, code, name) VALUES (:t, :s, :c, :c)"),
                {"t": tenant_id, "s": sid, "c": f"S{code}"},
            )
            conn.execute(
                text("INSERT INTO barn (tenant_id, id, site_id, code, name) VALUES (:t, :b, :s, :c, :c)"),
                {"t": tenant_id, "b": bid, "s": sid, "c": f"B{code}"},
            )
            conn.execute(
                text("INSERT INTO pen (tenant_id, id, barn_id, code, name) VALUES (:t, :p, :b, :c, :c)"),
                {"t": tenant_id, "p": pid, "b": bid, "c": f"P{code}"},
            )
            conn.execute(
                text("INSERT INTO bin (tenant_id, id, pen_id, code, name) VALUES (:t, :bn, :p, :c, :c)"),
                {"t": tenant_id, "bn": binid, "p": pid, "c": f"BN{code}"},
            )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": mgr_a_id, "r": custom_rep_role_id, "s": site_a},
        )
        conn.execute(
            text("INSERT INTO user_role (tenant_id, user_id, role_id, site_id) VALUES (:t, :u, :r, :s)"),
            {"t": tenant_id, "u": viewer_id, "r": viewer_role_id, "s": site_a},
        )
        conn.execute(
            text(
                "INSERT INTO inventory_item (tenant_id, id, code, name, item_class, base_uom) "
                "VALUES (:t, :id, 'FEED1', 'Feed 1', :cls, 'kg')"
            ),
            {"t": tenant_id, "id": item_id, "cls": ITEM_CLASS_SUPPLY},
        )
        conn.execute(
            text(
                "INSERT INTO inventory_lot (tenant_id, id, item_id, bin_id, lot_code, expiry_date, received_at) "
                "VALUES (:t, :id, :it, :bn, 'LB', :exp, :rec)"
            ),
            {
                "t": tenant_id,
                "id": lot_b,
                "it": item_id,
                "bn": bin_b,
                "exp": date(2027, 1, 1),
                "rec": datetime(2026, 6, 1, tzinfo=UTC),
            },
        )
        # Site B holds excess stock (500 kg), but mgr_a only holds grants on Site A -> must NOT leak Site B!
        conn.execute(
            text(
                "INSERT INTO input_transaction (tenant_id, id, item_id, bin_id, lot_id, movement_type, "
                "quantity, quantity_uom, occurred_at) VALUES (:t, :id, :it, :bn, :lt, 'transfer_in', 500, 'kg', :occ)"
            ),
            {
                "t": tenant_id,
                "id": uuid.uuid4(),
                "it": item_id,
                "bn": bin_b,
                "lt": lot_b,
                "occ": datetime(2026, 6, 1, tzinfo=UTC),
            },
        )
        for pid, binid in ((pol_a, bin_a), (pol_b, bin_b)):
            conn.execute(
                text(
                    """
                    INSERT INTO stock_policy (
                        id, tenant_id, item_id, bin_id, average_daily_demand,
                        lead_time_days, safety_stock, quantity_uom, is_active
                    )
                    VALUES (:id, :t, :it, :bn, 5, 3, 5, 'kg', true)
                    """
                ),
                {"id": pid, "t": tenant_id, "it": item_id, "bn": binid},
            )
        for rid, pid in ((req_a, pol_a), (req_b, pol_b)):
            conn.execute(
                text(
                    """
                    INSERT INTO replenishment_request (
                        id, tenant_id, stock_policy_id, status, version, suggested_qty, quantity_uom
                    )
                    VALUES (:id, :t, :pid, 'draft', 1, 20, 'kg')
                    """
                ),
                {"id": rid, "t": tenant_id, "pid": pid},
            )

    with _client(db_engine, kev=NullDecisionClient()) as client:
        mgr_tok = access_token(client, tenant_slug=slug, email="mgra@ex.test", password=PASSWORD)
        viewer_tok = access_token(client, tenant_slug=slug, email="view@ex.test", password=PASSWORD)
        assert (
            client.post(
                "/api/v1/replenishment/requests/ai-prioritize",
                headers=bearer_headers(viewer_tok),
                json={"limit": 20},
            ).status_code
            == 403
        )
        resp = client.post(
            "/api/v1/replenishment/requests/ai-prioritize",
            headers=bearer_headers(mgr_tok),
            json={"limit": 20},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["degraded"] is True
        assert body["source"] == "deterministic_fallback"
        assert body["drafts_evaluated"] == 1
        assert body["items"][0]["request_id"] == str(req_a)
        # Site B draft and Site B excess are never leaked to Site-A-only manager.
        assert body["items"][0]["peer_excess_available"] is False

        # Draft remains strictly unapproved (FR-7.3).
        with db_engine.connect() as conn:
            st = conn.execute(
                text("SELECT status FROM replenishment_request WHERE id = :id"),
                {"id": req_a},
            ).scalar_one()
            assert st == "draft"
