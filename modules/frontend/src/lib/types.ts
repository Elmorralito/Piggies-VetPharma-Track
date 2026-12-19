import type { components } from "@/types/api";

/** Helper to alias generated OpenAPI schemas while retiring hand-written types incrementally. */
export type ApiSchema<K extends keyof components["schemas"]> = components["schemas"][K];

export type SiteRoleGrant = ApiSchema<"SiteRoleGrantResponse">;

export type SitePermissions = ApiSchema<"SitePermissionsResponse">;

export type AuthContext = {
  tenant_id: string;
  user_id: string;
  email: string;
  display_name?: string;
  display_name_provisional?: boolean;
  password_changeable?: boolean;
  linked_providers?: string[];
  role_codes: string[];
  site_role_grants: SiteRoleGrant[];
  site_permissions?: SitePermissions[];
};

export type TenantSettings = {
  allow_access_requests: boolean;
  pen_bin_hierarchy_enabled: boolean;
  compliance_module_enabled: boolean;
  replenishment_module_enabled: boolean;
  transfers_module_enabled: boolean;
  ledger_module_enabled: boolean;
  feed_mill_module_enabled: boolean;
  consume_module_enabled: boolean;
  procurement_requests_enabled: boolean;
  procurement_orders_enabled: boolean;
  procurement_receive_enabled: boolean;
  fefo_consume_enabled: boolean;
  count_variance_tolerance: string;
  count_approver_threshold: string | null;
  count_stale_days: number;
  tracking_granularity: TrackingGranularity;
  tracking_lookback_periods: number;
  tracking_tolerance_mode: TrackingToleranceMode;
  tracking_tolerance_value: string;
  default_locale: "en_US" | "es_LATAM";
  session_idle_timeout_minutes: number;
  feed_weight_uom?: string;
  receipt_iva_rate_percent?: string;
  receipt_retention_rate_percent?: string;
  receipt_other_deduction_rate_percent?: string;
  /** State → Calm Workshop tone for stored-receipts rows (merged with defaults server-side). */
  receipt_status_row_tones?: Record<string, string>;
  /** PO header status → tone (same tokens as receipt history). */
  po_status_tones?: Record<string, string>;
  /** Correction-audit field key → Calm Workshop tone. */
  correction_audit_field_tones?: Record<string, string>;
  /** Where to apply status color on PO list + stored receipts: chip | row | none. */
  procurement_status_highlight_mode?: "chip" | "row" | "none";
  dashboard_purchasing_enabled?: boolean;
  dashboard_monthly_enabled?: boolean;
  dashboard_stock_enabled?: boolean;
  dashboard_waste_enabled?: boolean;
  dashboard_balance_enabled?: boolean;
  dashboard_deep_analysis_enabled?: boolean;
};

export type TrackingGranularity = "week" | "month";
export type ChartUnit = "day" | "week" | "month";
export type TrackingToleranceMode = "percent" | "stddev";
export type TrackingStatus = "within" | "above" | "below" | "insufficient_history";

export type ChartMetricBand = {
  baseline: string | null;
  lower: string | null;
  upper: string | null;
};

export type ChartPoint = {
  period_start: string;
  ordered: string;
  received: string;
  consumed: string;
  consumption_purchase_ratio?: string;
  ordered_band?: ChartMetricBand;
  received_band?: ChartMetricBand;
  consumed_band?: ChartMetricBand;
  consumption_purchase_ratio_band?: ChartMetricBand;
};

export type TrackedMetric = {
  current: string;
  baseline: string | null;
  lower: string | null;
  upper: string | null;
  status: TrackingStatus;
  history: Array<{ period_start: string; quantity: string }>;
};

export type BandRules = Omit<ApiSchema<"BandRulesResponse">, "tolerance_mode"> & {
  tolerance_mode: TrackingToleranceMode;
};

export type TrackingRow = {
  item_id: string;
  item_code: string;
  item_name: string;
  item_class?: string;
  quantity_uom: string;
  site_id: string;
  site_code: string;
  site_name: string;
  period_start: string;
  period_end: string;
  period_complete: boolean;
  has_alert: boolean;
  consumed: TrackedMetric;
  ordered: TrackedMetric;
  received: TrackedMetric;
  consumption_purchase_ratio?: TrackedMetric;
  received_from_suppliers: string;
  received_from_transfers: string;
  band?: BandRules;
  chart: ChartPoint[];
};

export type ConsumptionTracking = {
  granularity: TrackingGranularity;
  lookback_periods: number;
  tolerance_mode: TrackingToleranceMode;
  tolerance_value: string;
  chart_unit: ChartUnit | null;
  chart_from: string | null;
  chart_to: string | null;
  items: TrackingRow[];
  limit: number;
  notes?: string[];
};

export type LocationStageFields = {
  production_stage_id?: string | null;
  production_stage_inherited?: boolean;
  effective_production_stage_id?: string | null;
  production_stage_code?: string | null;
  production_stage_name?: string | null;
  production_stage_name_es?: string | null;
  production_stage_applies_to_all?: boolean;
};

export type FeedStorageMode = "sacks" | "hoppers" | "both";
export type BinStorageKind = "general" | "sack_storage" | "hopper";

export type BinNode = LocationStageFields & {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
  storage_kind?: BinStorageKind;
  capacity_quantity?: string | null;
  capacity_uom?: string | null;
};

export type PenNode = LocationStageFields & {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
  created_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
  bins: BinNode[];
};

export type BarnNode = LocationStageFields & {
  id: string;
  code: string;
  name: string;
  is_active: boolean;
  created_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
  feed_storage_mode?: FeedStorageMode | null;
  feed_storage_mode_inherited?: boolean;
  effective_feed_storage_mode?: FeedStorageMode;
  pens: PenNode[];
};

export type SiteNode = LocationStageFields & {
  id: string;
  code: string;
  name: string;
  timezone: string;
  country_code?: string | null;
  is_active: boolean;
  created_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
  feed_storage_mode?: FeedStorageMode;
  barns: BarnNode[];
};

export type LocationTree = {
  sites: SiteNode[];
};

export type InventoryItem = {
  id: string;
  code: string;
  name: string;
  item_class: string;
  base_uom: string;
  is_active: boolean;
  presentation?: string | null;
  stage_applicability?: string | null;
  supplier_sku?: string | null;
  supplier_id?: string | null;
  unit_price?: string | null;
  currency?: string | null;
  iva_percent?: string | null;
  reference_product_id?: string | null;
  sack_weight?: string | null;
  bulk_density?: string | null;
  tags?: string[];
  created_at?: string | null;
  author_display_name?: string | null;
  author_email?: string | null;
  requires_vfd?: boolean | null;
  withdrawal_days?: number | null;
  storage_condition?: string | null;
  medical?: {
    requires_vfd?: boolean;
    withdrawal_days?: number | null;
    storage_condition?: string | null;
    controlled_schedule?: string | null;
    active_ingredient?: string | null;
  } | null;
};

export type StockOnHand = ApiSchema<"StockOnHandResponse">;

export type BinContents = ApiSchema<"BinContentsResponse">;

export type StorageKindBreakdown = ApiSchema<"StorageKindBreakdownResponse">;

export type SackDerivedCount = ApiSchema<"SackDerivedCountResponse">;

export type HopperLevel = ApiSchema<"HopperLevelResponse">;

export type FeedBinItemBalance = ApiSchema<"FeedBinItemBalanceResponse">;

export type FeedBinStorage = ApiSchema<"FeedBinStorageResponse">;

export type FeedBarnStorage = Omit<
  ApiSchema<"FeedBarnStorageResponse">,
  "effective_feed_storage_mode"
> & {
  effective_feed_storage_mode: FeedStorageMode;
};

export type FeedSiteStorage = Omit<
  ApiSchema<"FeedSiteStorageResponse">,
  "feed_storage_mode" | "barns"
> & {
  feed_storage_mode: FeedStorageMode;
  barns: FeedBarnStorage[];
};

export type FeedStorageSummary = Omit<ApiSchema<"FeedStorageSummaryResponse">, "sites"> & {
  sites: FeedSiteStorage[];
};

export type FeedItemControlSignal = ApiSchema<"FeedItemControlSignalResponse">;

export type FeedOverReceiptSignal = ApiSchema<"FeedOverReceiptSignalResponse">;

export type FeedCountVarianceSignal = ApiSchema<"FeedCountVarianceSignalResponse">;

export type FeedControlSignals = ApiSchema<"FeedControlSignalsResponse">;
