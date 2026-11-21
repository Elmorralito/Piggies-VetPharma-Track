"""Add insights_ai_assessment_snapshot table (with RLS) and v_bi_* analytical SQL views for Apache Superset.

Revision ID: 0104_bi_superset_views_and_ai_snapshots
Revises: 0103_access_request_identity_unique
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0104_bi_superset_views_and_ai_snapshots"
down_revision: str | None = "0103_access_request_identity_unique"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_SNAPSHOT_TABLE = "insights_ai_assessment_snapshot"
_BI_VIEWS: tuple[str, ...] = (
    "v_bi_effective_place_settings",
    "v_bi_ledger_priced_movements",
    "v_bi_stock_cover",
    "v_bi_rebalance_candidates",
    "v_bi_lot_expiry",
    "v_bi_purchasing_monthly",
    "v_bi_waste_summary",
    "v_bi_ai_assessments",
)


def upgrade() -> None:
    op.create_table(
        _SNAPSHOT_TABLE,
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("scope_hash", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("degraded", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("overall_health", sa.String(length=32), nullable=True),
        sa.Column("consensus_status", sa.String(length=32), nullable=True),
        sa.Column("ensemble_risk_score", sa.Numeric(precision=10, scale=4), nullable=True),
        sa.Column("primary_bottleneck", sa.String(length=64), nullable=False),
        sa.Column("recommended_disposition", sa.String(length=64), nullable=False),
        sa.Column("escalate_noul", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("payload_jsonb", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "evaluated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kind IN ('financial_analysis', 'triage')",
            name="ck_insights_ai_assessment_snapshot_kind",
        ),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenant.id"]),
        sa.PrimaryKeyConstraint("tenant_id", "scope_hash", "kind"),
    )
    op.create_index(
        "ix_insights_ai_snapshot_tenant_kind_eval",
        _SNAPSHOT_TABLE,
        ["tenant_id", "kind", "evaluated_at"],
        unique=False,
    )

    conn = op.get_bind()
    if conn.dialect.name != "postgresql":
        return

    # NFR-4.1: Enforce PostgreSQL RLS on insights_ai_assessment_snapshot for piggies_app
    op.execute(f'ALTER TABLE "{_SNAPSHOT_TABLE}" ENABLE ROW LEVEL SECURITY')
    op.execute(f'ALTER TABLE "{_SNAPSHOT_TABLE}" FORCE ROW LEVEL SECURITY')
    op.execute(
        f"""
        CREATE POLICY tenant_isolation ON "{_SNAPSHOT_TABLE}"
        FOR ALL
        TO piggies_app
        USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
        """
    )

    # 1. 4-Tier Hierarchical Settings Resolution View (item -> item_class -> site -> tenant -> catalog default)
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_effective_place_settings AS
        SELECT
            s.tenant_id,
            s.id AS site_id,
            i.id AS item_id,
            i.item_class,
            COALESCE(
                (oc_min_item.value #>> '{}')::int,
                (oc_min_class.value #>> '{}')::int,
                (oc_min_site.value #>> '{}')::int,
                (oc_min_tenant.value #>> '{}')::int,
                14
            ) AS cover_min_days,
            COALESCE(
                (oc_max_item.value #>> '{}')::int,
                (oc_max_class.value #>> '{}')::int,
                (oc_max_site.value #>> '{}')::int,
                (oc_max_tenant.value #>> '{}')::int,
                90
            ) AS cover_max_days,
            COALESCE(
                (oc_win_item.value #>> '{}')::int,
                (oc_win_class.value #>> '{}')::int,
                (oc_win_site.value #>> '{}')::int,
                (oc_win_tenant.value #>> '{}')::int,
                30
            ) AS cover_trailing_days,
            COALESCE(
                (oc_wst_item.value #>> '{}')::numeric,
                (oc_wst_class.value #>> '{}')::numeric,
                (oc_wst_site.value #>> '{}')::numeric,
                (oc_wst_tenant.value #>> '{}')::numeric,
                3.0
            ) AS waste_rate_target_pct
        FROM site s
        JOIN inventory_item i ON i.tenant_id = s.tenant_id
        LEFT JOIN configuration_override oc_min_item
            ON oc_min_item.tenant_id = s.tenant_id AND oc_min_item.setting_key = 'cover_min_days'
           AND oc_min_item.scope_kind = 'item' AND oc_min_item.scope_value = i.id::text
           AND oc_min_item.revoked_at IS NULL
        LEFT JOIN configuration_override oc_min_class
            ON oc_min_class.tenant_id = s.tenant_id AND oc_min_class.setting_key = 'cover_min_days'
           AND oc_min_class.scope_kind = 'item_class' AND oc_min_class.scope_value = i.item_class
           AND oc_min_class.revoked_at IS NULL
        LEFT JOIN configuration_override oc_min_site
            ON oc_min_site.tenant_id = s.tenant_id AND oc_min_site.setting_key = 'cover_min_days'
           AND oc_min_site.scope_kind = 'site' AND oc_min_site.scope_value = s.id::text
           AND oc_min_site.revoked_at IS NULL
        LEFT JOIN configuration_override oc_min_tenant
            ON oc_min_tenant.tenant_id = s.tenant_id AND oc_min_tenant.setting_key = 'cover_min_days'
           AND oc_min_tenant.scope_kind = 'tenant' AND oc_min_tenant.scope_value = 'tenant'
           AND oc_min_tenant.revoked_at IS NULL
        LEFT JOIN configuration_override oc_max_item
            ON oc_max_item.tenant_id = s.tenant_id AND oc_max_item.setting_key = 'cover_max_days'
           AND oc_max_item.scope_kind = 'item' AND oc_max_item.scope_value = i.id::text
           AND oc_max_item.revoked_at IS NULL
        LEFT JOIN configuration_override oc_max_class
            ON oc_max_class.tenant_id = s.tenant_id AND oc_max_class.setting_key = 'cover_max_days'
           AND oc_max_class.scope_kind = 'item_class' AND oc_max_class.scope_value = i.item_class
           AND oc_max_class.revoked_at IS NULL
        LEFT JOIN configuration_override oc_max_site
            ON oc_max_site.tenant_id = s.tenant_id AND oc_max_site.setting_key = 'cover_max_days'
           AND oc_max_site.scope_kind = 'site' AND oc_max_site.scope_value = s.id::text
           AND oc_max_site.revoked_at IS NULL
        LEFT JOIN configuration_override oc_max_tenant
            ON oc_max_tenant.tenant_id = s.tenant_id AND oc_max_tenant.setting_key = 'cover_max_days'
           AND oc_max_tenant.scope_kind = 'tenant' AND oc_max_tenant.scope_value = 'tenant'
           AND oc_max_tenant.revoked_at IS NULL
        LEFT JOIN configuration_override oc_win_item
            ON oc_win_item.tenant_id = s.tenant_id AND oc_win_item.setting_key = 'cover_trailing_days'
           AND oc_win_item.scope_kind = 'item' AND oc_win_item.scope_value = i.id::text
           AND oc_win_item.revoked_at IS NULL
        LEFT JOIN configuration_override oc_win_class
            ON oc_win_class.tenant_id = s.tenant_id AND oc_win_class.setting_key = 'cover_trailing_days'
           AND oc_win_class.scope_kind = 'item_class' AND oc_win_class.scope_value = i.item_class
           AND oc_win_class.revoked_at IS NULL
        LEFT JOIN configuration_override oc_win_site
            ON oc_win_site.tenant_id = s.tenant_id AND oc_win_site.setting_key = 'cover_trailing_days'
           AND oc_win_site.scope_kind = 'site' AND oc_win_site.scope_value = s.id::text
           AND oc_win_site.revoked_at IS NULL
        LEFT JOIN configuration_override oc_win_tenant
            ON oc_win_tenant.tenant_id = s.tenant_id AND oc_win_tenant.setting_key = 'cover_trailing_days'
           AND oc_win_tenant.scope_kind = 'tenant' AND oc_win_tenant.scope_value = 'tenant'
           AND oc_win_tenant.revoked_at IS NULL
        LEFT JOIN configuration_override oc_wst_item
            ON oc_wst_item.tenant_id = s.tenant_id AND oc_wst_item.setting_key = 'waste_rate_target_pct'
           AND oc_wst_item.scope_kind = 'item' AND oc_wst_item.scope_value = i.id::text
           AND oc_wst_item.revoked_at IS NULL
        LEFT JOIN configuration_override oc_wst_class
            ON oc_wst_class.tenant_id = s.tenant_id AND oc_wst_class.setting_key = 'waste_rate_target_pct'
           AND oc_wst_class.scope_kind = 'item_class' AND oc_wst_class.scope_value = i.item_class
           AND oc_wst_class.revoked_at IS NULL
        LEFT JOIN configuration_override oc_wst_site
            ON oc_wst_site.tenant_id = s.tenant_id AND oc_wst_site.setting_key = 'waste_rate_target_pct'
           AND oc_wst_site.scope_kind = 'site' AND oc_wst_site.scope_value = s.id::text
           AND oc_wst_site.revoked_at IS NULL
        LEFT JOIN configuration_override oc_wst_tenant
            ON oc_wst_tenant.tenant_id = s.tenant_id AND oc_wst_tenant.setting_key = 'waste_rate_target_pct'
           AND oc_wst_tenant.scope_kind = 'tenant' AND oc_wst_tenant.scope_value = 'tenant'
           AND oc_wst_tenant.revoked_at IS NULL;
        """
    )

    # 2. Priced Ledger Movements View (receipts, consumption, waste, transfers, adjustments; nets out reversed legs)
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_ledger_priced_movements AS
        WITH lot_cost AS (
            SELECT
                r.tenant_id,
                r.lot_id,
                SUM(r.quantity * r.unit_cost) / NULLIF(SUM(r.quantity), 0) AS receipt_unit_cost,
                MIN(r.currency) AS receipt_currency,
                MIN((r.occurred_at AT TIME ZONE 'UTC')::date) AS receipt_date
            FROM input_transaction r
            WHERE r.movement_type = 'receipt'
            GROUP BY r.tenant_id, r.lot_id
        ),
        reversed_ids AS (
            SELECT
                c.tenant_id,
                c.corrects_transaction_id AS reversed_id
            FROM input_transaction c
            WHERE c.corrects_transaction_id IS NOT NULL
              AND c.source_count_line_id IS NULL
        )
        SELECT
            t.tenant_id,
            t.id AS transaction_id,
            t.movement_type,
            t.occurred_at,
            (t.occurred_at AT TIME ZONE s.timezone)::date AS local_date,
            date_trunc('week', t.occurred_at AT TIME ZONE s.timezone)::date AS local_week,
            date_trunc('month', t.occurred_at AT TIME ZONE s.timezone)::date AS local_month,
            s.id AS site_id,
            s.code AS site_code,
            s.name AS site_name,
            b.id AS barn_id,
            b.code AS barn_code,
            b.name AS barn_name,
            COALESCE(
                bn.production_stage_id,
                p.production_stage_id,
                b.production_stage_id,
                s.production_stage_id
            ) AS stage_id,
            COALESCE(ps.code, 'none') AS stage_code,
            COALESCE(ps.name, 'No stage') AS stage_name,
            i.id AS item_id,
            i.code AS item_code,
            i.name AS item_name,
            i.item_class,
            i.reference_product_id,
            t.quantity AS signed_quantity,
            ABS(t.quantity) AS abs_quantity,
            t.quantity_uom,
            t.lot_id,
            l.lot_code,
            l.expiry_date,
            po.supplier_id,
            COALESCE(sup.code, 'none') AS supplier_code,
            COALESCE(sup.name, 'No supplier') AS supplier_name,
            COALESCE(t.unit_cost, lc.receipt_unit_cost) AS effective_unit_cost,
            COALESCE(t.currency, lc.receipt_currency) AS currency,
            ABS(t.quantity) * COALESCE(t.unit_cost, lc.receipt_unit_cost) AS movement_value,
            fxp.reporting_currency,
            CASE
                WHEN fxp.reporting_currency IS NULL THEN NULL
                WHEN COALESCE(t.currency, lc.receipt_currency) = fxp.reporting_currency
                    THEN ABS(t.quantity) * COALESCE(t.unit_cost, lc.receipt_unit_cost)
                WHEN fxr.rate IS NOT NULL
                    THEN ABS(t.quantity) * COALESCE(t.unit_cost, lc.receipt_unit_cost) * fxr.rate
                ELSE NULL
            END AS reporting_movement_value,
            COALESCE(NULLIF(TRIM(t.reason_code), ''), 'unspecified') AS reason_code
        FROM input_transaction t
        JOIN bin bn ON bn.tenant_id = t.tenant_id AND bn.id = t.bin_id
        JOIN pen p ON p.tenant_id = bn.tenant_id AND p.id = bn.pen_id
        JOIN barn b ON b.tenant_id = p.tenant_id AND b.id = p.barn_id
        JOIN site s ON s.tenant_id = b.tenant_id AND s.id = b.site_id
        JOIN inventory_item i ON i.tenant_id = t.tenant_id AND i.id = t.item_id
        LEFT JOIN production_stage ps
            ON ps.tenant_id = t.tenant_id
           AND ps.id = COALESCE(
               bn.production_stage_id,
               p.production_stage_id,
               b.production_stage_id,
               s.production_stage_id
           )
        LEFT JOIN inventory_lot l ON l.tenant_id = t.tenant_id AND l.id = t.lot_id
        LEFT JOIN purchase_order_line pol ON pol.tenant_id = l.tenant_id AND pol.id = l.purchase_order_line_id
        LEFT JOIN purchase_order po ON po.tenant_id = pol.tenant_id AND po.id = pol.purchase_order_id
        LEFT JOIN supplier sup ON sup.tenant_id = po.tenant_id AND sup.id = po.supplier_id
        LEFT JOIN lot_cost lc ON lc.tenant_id = t.tenant_id AND lc.lot_id = t.lot_id
        LEFT JOIN insights_fx_policy fxp ON fxp.tenant_id = t.tenant_id
        LEFT JOIN LATERAL (
            SELECT r.rate
            FROM fx_rate r
            WHERE r.tenant_id = t.tenant_id
              AND r.from_currency = COALESCE(t.currency, lc.receipt_currency)
              AND r.to_currency = fxp.reporting_currency
              AND r.effective_on <= (t.occurred_at AT TIME ZONE s.timezone)::date
            ORDER BY r.effective_on DESC, r.created_at DESC
            LIMIT 1
        ) fxr ON fxp.reporting_currency IS NOT NULL
        WHERE NOT (t.corrects_transaction_id IS NOT NULL AND t.source_count_line_id IS NULL)
          AND NOT EXISTS (
              SELECT 1 FROM reversed_ids rev
              WHERE rev.tenant_id = t.tenant_id AND rev.reversed_id = t.id
          );
        """
    )

    # 3. Stock Balance & Days-of-Cover View (using v_bi_effective_place_settings 4-tier thresholds)
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_stock_cover AS
        WITH lot_balances AS (
            SELECT
                t.tenant_id,
                t.item_id,
                t.bin_id,
                t.lot_id,
                SUM(t.quantity) AS on_hand_qty
            FROM input_transaction t
            GROUP BY t.tenant_id, t.item_id, t.bin_id, t.lot_id
        ),
        lot_cost AS (
            SELECT
                r.tenant_id,
                r.lot_id,
                SUM(r.quantity * r.unit_cost) / NULLIF(SUM(r.quantity), 0) AS unit_cost,
                MIN(r.currency) AS currency
            FROM input_transaction r
            WHERE r.movement_type = 'receipt'
            GROUP BY r.tenant_id, r.lot_id
        ),
        place_stock AS (
            SELECT
                lb.tenant_id,
                s.id AS site_id,
                s.code AS site_code,
                s.name AS site_name,
                b.id AS barn_id,
                b.code AS barn_code,
                b.name AS barn_name,
                COALESCE(
                    bn.production_stage_id,
                    p.production_stage_id,
                    b.production_stage_id,
                    s.production_stage_id
                ) AS stage_id,
                i.id AS item_id,
                i.code AS item_code,
                i.name AS item_name,
                i.item_class,
                i.base_uom AS quantity_uom,
                lc.currency,
                SUM(lb.on_hand_qty) AS on_hand_qty,
                SUM(GREATEST(lb.on_hand_qty, 0) * COALESCE(lc.unit_cost, 0)) AS inventory_value
            FROM lot_balances lb
            JOIN bin bn ON bn.tenant_id = lb.tenant_id AND bn.id = lb.bin_id
            JOIN pen p ON p.tenant_id = bn.tenant_id AND p.id = bn.pen_id
            JOIN barn b ON b.tenant_id = p.tenant_id AND b.id = p.barn_id
            JOIN site s ON s.tenant_id = b.tenant_id AND s.id = b.site_id
            JOIN inventory_item i ON i.tenant_id = lb.tenant_id AND i.id = lb.item_id
            LEFT JOIN lot_cost lc ON lc.tenant_id = lb.tenant_id AND lc.lot_id = lb.lot_id
            GROUP BY
                lb.tenant_id, s.id, s.code, s.name, b.id, b.code, b.name,
                COALESCE(
                    bn.production_stage_id,
                    p.production_stage_id,
                    b.production_stage_id,
                    s.production_stage_id
                ),
                i.id, i.code, i.name, i.item_class, i.base_uom, lc.currency
        ),
        trailing_demand AS (
            SELECT
                m.tenant_id,
                m.site_id,
                m.barn_id,
                m.item_id,
                SUM(m.abs_quantity) / 30.0 AS daily_demand_30d
            FROM v_bi_ledger_priced_movements m
            WHERE m.movement_type = 'consumption'
              AND m.local_date >= (CURRENT_DATE - INTERVAL '30 days')
            GROUP BY m.tenant_id, m.site_id, m.barn_id, m.item_id
        )
        SELECT
            ps.tenant_id,
            ps.site_id,
            ps.site_code,
            ps.site_name,
            ps.barn_id,
            ps.barn_code,
            ps.barn_name,
            ps.stage_id,
            ps.item_id,
            ps.item_code,
            ps.item_name,
            ps.item_class,
            ps.quantity_uom,
            ps.currency,
            ps.on_hand_qty,
            ps.inventory_value,
            COALESCE(td.daily_demand_30d, 0) AS daily_demand,
            COALESCE(eps.cover_min_days, 14) AS min_days,
            COALESCE(eps.cover_max_days, 90) AS max_days,
            CASE
                WHEN COALESCE(td.daily_demand_30d, 0) > 0 THEN ROUND(ps.on_hand_qty / td.daily_demand_30d, 1)
                ELSE NULL
            END AS cover_days,
            CASE
                WHEN ps.on_hand_qty <= 0 AND COALESCE(td.daily_demand_30d, 0) > 0 THEN 'stock_out'
                WHEN ps.on_hand_qty > 0 AND COALESCE(td.daily_demand_30d, 0) = 0 THEN 'no_recent_use'
                WHEN (ps.on_hand_qty / NULLIF(td.daily_demand_30d, 0)) < COALESCE(eps.cover_min_days, 14)
                    THEN 'at_risk'
                WHEN (ps.on_hand_qty / NULLIF(td.daily_demand_30d, 0)) > COALESCE(eps.cover_max_days, 90)
                    THEN 'excess'
                ELSE 'ok'
            END AS cover_status,
            CONCAT(
                '/procurement?tab=orders&item_id=', ps.item_id,
                '&site_id=', ps.site_id, '&status=open'
            ) AS action_open_orders_href,
            CONCAT('/transfers?source_site_id=', ps.site_id, '&item_id=', ps.item_id) AS action_transfer_href,
            CONCAT('/replenishment?item_id=', ps.item_id) AS action_replenish_href
        FROM place_stock ps
        LEFT JOIN trailing_demand td
            ON td.tenant_id = ps.tenant_id
           AND td.site_id = ps.site_id
           AND td.barn_id = ps.barn_id
           AND td.item_id = ps.item_id
        LEFT JOIN v_bi_effective_place_settings eps
            ON eps.tenant_id = ps.tenant_id
           AND eps.site_id = ps.site_id
           AND eps.item_id = ps.item_id;
        """
    )

    # 4. Cross-Site Rebalancing Matcher View (pairs excess sites with at_risk / stock_out sites)
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_rebalance_candidates AS
        SELECT
            src.tenant_id,
            src.item_id,
            src.item_code,
            src.item_name,
            src.item_class,
            src.quantity_uom,
            src.site_id AS source_site_id,
            src.site_code AS source_site_code,
            src.on_hand_qty AS source_on_hand_qty,
            src.cover_days AS source_cover_days,
            dst.site_id AS destination_site_id,
            dst.site_code AS destination_site_code,
            dst.on_hand_qty AS destination_on_hand_qty,
            dst.cover_days AS destination_cover_days,
            dst.cover_status AS destination_status,
            CONCAT(
                '/transfers?source_site_id=', src.site_id,
                '&destination_site_id=', dst.site_id,
                '&item_id=', src.item_id
            ) AS action_transfer_href
        FROM v_bi_stock_cover src
        JOIN v_bi_stock_cover dst
            ON dst.tenant_id = src.tenant_id
           AND dst.item_id = src.item_id
           AND dst.site_id <> src.site_id
        WHERE src.cover_status IN ('excess', 'no_recent_use')
          AND dst.cover_status IN ('stock_out', 'at_risk');
        """
    )

    # 5. Lot Expiry & FEFO Burn-Down Projection View
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_lot_expiry AS
        WITH lot_balances AS (
            SELECT
                t.tenant_id,
                t.item_id,
                t.bin_id,
                t.lot_id,
                SUM(t.quantity) AS on_hand_qty
            FROM input_transaction t
            WHERE t.lot_id IS NOT NULL
            GROUP BY t.tenant_id, t.item_id, t.bin_id, t.lot_id
            HAVING SUM(t.quantity) > 0
        ),
        lot_cost AS (
            SELECT
                r.tenant_id,
                r.lot_id,
                SUM(r.quantity * r.unit_cost) / NULLIF(SUM(r.quantity), 0) AS unit_cost,
                MIN(r.currency) AS currency
            FROM input_transaction r
            WHERE r.movement_type = 'receipt'
            GROUP BY r.tenant_id, r.lot_id
        ),
        site_demand AS (
            SELECT
                m.tenant_id,
                m.site_id,
                m.item_id,
                SUM(m.abs_quantity) / 30.0 AS daily_demand
            FROM v_bi_ledger_priced_movements m
            WHERE m.movement_type = 'consumption'
              AND m.local_date >= (CURRENT_DATE - INTERVAL '30 days')
            GROUP BY m.tenant_id, m.site_id, m.item_id
        )
        SELECT
            lb.tenant_id,
            l.id AS lot_id,
            l.lot_code,
            l.expiry_date,
            (l.expiry_date - (NOW() AT TIME ZONE s.timezone)::date) AS days_left,
            CASE
                WHEN l.expiry_date IS NULL THEN 'no_expiry'
                WHEN l.expiry_date < (NOW() AT TIME ZONE s.timezone)::date THEN 'expired'
                ELSE 'expiring'
            END AS lot_status,
            s.id AS site_id,
            s.code AS site_code,
            s.name AS site_name,
            b.id AS barn_id,
            b.code AS barn_code,
            i.id AS item_id,
            i.code AS item_code,
            i.name AS item_name,
            i.item_class,
            i.base_uom AS quantity_uom,
            lb.on_hand_qty,
            lc.currency,
            lb.on_hand_qty * COALESCE(lc.unit_cost, 0) AS lot_value,
            COALESCE(sd.daily_demand, 0) AS site_daily_demand,
            CASE
                WHEN COALESCE(sd.daily_demand, 0) > 0 THEN ROUND(lb.on_hand_qty / sd.daily_demand, 1)
                ELSE NULL
            END AS days_to_consume_lot,
            CASE
                WHEN l.expiry_date IS NOT NULL
                 AND (
                     COALESCE(sd.daily_demand, 0) = 0
                     OR (lb.on_hand_qty / NULLIF(sd.daily_demand, 0))
                        > GREATEST((l.expiry_date - (NOW() AT TIME ZONE s.timezone)::date), 0)
                 )
                THEN true
                ELSE false
            END AS fefo_expiry_at_risk,
            CONCAT('/transfers?item_id=', i.id, '&source_site_id=', s.id) AS action_transfer_href,
            CONCAT('/stock/consume?item_id=', i.id) AS action_consume_href
        FROM lot_balances lb
        JOIN inventory_lot l ON l.tenant_id = lb.tenant_id AND l.id = lb.lot_id
        JOIN bin bn ON bn.tenant_id = lb.tenant_id AND bn.id = lb.bin_id
        JOIN pen p ON p.tenant_id = bn.tenant_id AND p.id = bn.pen_id
        JOIN barn b ON b.tenant_id = p.tenant_id AND b.id = p.barn_id
        JOIN site s ON s.tenant_id = b.tenant_id AND s.id = b.site_id
        JOIN inventory_item i ON i.tenant_id = lb.tenant_id AND i.id = lb.item_id
        LEFT JOIN lot_cost lc ON lc.tenant_id = lb.tenant_id AND lc.lot_id = lb.lot_id
        LEFT JOIN site_demand sd ON sd.tenant_id = lb.tenant_id AND sd.site_id = s.id AND sd.item_id = i.id;
        """
    )

    # 6. Monthly Purchases Cross-Tab View
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_purchasing_monthly AS
        SELECT
            m.tenant_id,
            m.local_month,
            TO_CHAR(m.local_month, 'YYYY-MM') AS year_month,
            m.site_id,
            m.site_code,
            m.site_name,
            m.item_id,
            m.item_code,
            m.item_name,
            m.item_class,
            m.supplier_id,
            m.supplier_code,
            m.supplier_name,
            m.quantity_uom,
            m.currency,
            COUNT(*) AS receipt_lines,
            SUM(m.abs_quantity) AS purchased_quantity,
            SUM(m.movement_value) AS purchased_amount,
            AVG(m.effective_unit_cost) AS avg_unit_cost,
            CONCAT('/catalog/items/', m.item_id) AS action_catalog_href
        FROM v_bi_ledger_priced_movements m
        WHERE m.movement_type = 'receipt'
        GROUP BY
            m.tenant_id, m.local_month, m.site_id, m.site_code, m.site_name,
            m.item_id, m.item_code, m.item_name, m.item_class,
            m.supplier_id, m.supplier_code, m.supplier_name, m.quantity_uom, m.currency;
        """
    )

    # 7. Waste Drivers & Pareto Summary View
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_waste_summary AS
        SELECT
            m.tenant_id,
            m.local_month,
            m.site_id,
            m.site_code,
            m.site_name,
            m.barn_id,
            m.barn_code,
            m.barn_name,
            m.stage_id,
            m.stage_code,
            m.stage_name,
            m.item_id,
            m.item_code,
            m.item_name,
            m.item_class,
            m.supplier_id,
            m.supplier_code,
            m.supplier_name,
            m.reason_code,
            m.quantity_uom,
            m.currency,
            COUNT(*) FILTER (WHERE m.movement_type = 'waste') AS waste_movements,
            COALESCE(SUM(m.abs_quantity) FILTER (WHERE m.movement_type = 'waste'), 0) AS waste_quantity,
            COALESCE(SUM(m.movement_value) FILTER (WHERE m.movement_type = 'waste'), 0) AS waste_amount,
            COALESCE(SUM(m.abs_quantity) FILTER (WHERE m.movement_type = 'consumption'), 0) AS consumed_quantity,
            COALESCE(SUM(m.movement_value) FILTER (WHERE m.movement_type = 'consumption'), 0) AS consumed_amount,
            CONCAT(
                '/ledger?movement_type=waste&site_id=', m.site_id,
                '&item_id=', m.item_id
            ) AS action_audit_waste_href
        FROM v_bi_ledger_priced_movements m
        WHERE m.movement_type IN ('waste', 'consumption')
        GROUP BY
            m.tenant_id, m.local_month, m.site_id, m.site_code, m.site_name,
            m.barn_id, m.barn_code, m.barn_name, m.stage_id, m.stage_code, m.stage_name,
            m.item_id, m.item_code, m.item_name, m.item_class,
            m.supplier_id, m.supplier_code, m.supplier_name, m.reason_code,
            m.quantity_uom, m.currency;
        """
    )

    # 8. Persisted Kev-0.8B & FinSentQwen-14B Assessments View
    op.execute(
        """
        CREATE OR REPLACE VIEW v_bi_ai_assessments AS
        SELECT
            s.tenant_id,
            s.scope_hash,
            s.kind,
            s.source,
            s.degraded,
            s.overall_health,
            s.consensus_status,
            s.ensemble_risk_score,
            s.primary_bottleneck,
            s.recommended_disposition,
            s.escalate_noul,
            s.payload_jsonb,
            s.evaluated_at
        FROM insights_ai_assessment_snapshot s;
        """
    )

    # 9. Least-Privilege Read-Only BI Role (piggies_bi_ro: SELECT ONLY on v_bi_* views)
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'piggies_bi_ro') THEN
                CREATE ROLE piggies_bi_ro NOSUPERUSER NOCREATEDB NOCREATEROLE INHERIT;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO piggies_bi_ro")
    for view_name in _BI_VIEWS:
        op.execute(f"GRANT SELECT ON {view_name} TO piggies_bi_ro")


def downgrade() -> None:
    conn = op.get_bind()
    if conn.dialect.name == "postgresql":
        for view_name in reversed(_BI_VIEWS):
            op.execute(f"DROP VIEW IF EXISTS {view_name} CASCADE")
        op.execute(f'DROP POLICY IF EXISTS tenant_isolation ON "{_SNAPSHOT_TABLE}"')

    op.drop_index("ix_insights_ai_snapshot_tenant_kind_eval", table_name=_SNAPSHOT_TABLE)
    op.drop_table(_SNAPSHOT_TABLE)
