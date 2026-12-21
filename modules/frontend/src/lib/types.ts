import type { components } from "@/types/api";

/** Helper to alias generated OpenAPI schemas while retiring hand-written types incrementally. */
export type ApiSchema<K extends keyof components["schemas"]> = components["schemas"][K];

export type SiteRoleGrant = ApiSchema<"SiteRoleGrantResponse">;

export type SitePermissions = ApiSchema<"SitePermissionsResponse">;

export type AuthContext = Omit<
  ApiSchema<"AuthContextResponse">,
  "display_name" | "display_name_provisional" | "password_changeable"
> &
  Partial<
    Pick<
      ApiSchema<"AuthContextResponse">,
      "display_name" | "display_name_provisional" | "password_changeable"
    >
  >;

/** Tenant toggles from OpenAPI; optional keys remain optional for local defaults / partials. */
export type TenantSettings = Omit<
  ApiSchema<"TenantSettingsResponse">,
  | "feed_weight_uom"
  | "receipt_iva_rate_percent"
  | "receipt_retention_rate_percent"
  | "receipt_other_deduction_rate_percent"
  | "receipt_status_row_tones"
  | "po_status_tones"
  | "correction_audit_field_tones"
  | "procurement_status_highlight_mode"
  | "dashboard_purchasing_enabled"
  | "dashboard_monthly_enabled"
  | "dashboard_stock_enabled"
  | "dashboard_waste_enabled"
  | "dashboard_balance_enabled"
  | "dashboard_deep_analysis_enabled"
> & {
  feed_weight_uom?: string;
  receipt_iva_rate_percent?: string;
  receipt_retention_rate_percent?: string;
  receipt_other_deduction_rate_percent?: string;
  receipt_status_row_tones?: Record<string, string>;
  po_status_tones?: Record<string, string>;
  correction_audit_field_tones?: Record<string, string>;
  procurement_status_highlight_mode?: "chip" | "row" | "none";
  dashboard_purchasing_enabled?: boolean;
  dashboard_monthly_enabled?: boolean;
  dashboard_stock_enabled?: boolean;
  dashboard_waste_enabled?: boolean;
  dashboard_balance_enabled?: boolean;
  dashboard_deep_analysis_enabled?: boolean;
};

export type TrackingGranularity = ApiSchema<"TenantSettingsResponse">["tracking_granularity"];
export type ChartUnit = NonNullable<ApiSchema<"ConsumptionTrackingListResponse">["chart_unit"]>;
export type TrackingToleranceMode = ApiSchema<"TenantSettingsResponse">["tracking_tolerance_mode"];
export type TrackingStatus = ApiSchema<"TrackedMetricResponse">["status"];

export type ChartMetricBand = {
  lower: string | null;
  upper: string | null;
  baseline: string | null;
};

export type ChartPoint = Omit<
  ApiSchema<"ChartPointResponse">,
  "ordered_band" | "received_band" | "consumed_band" | "ratio" | "ratio_band"
> & {
  ordered_band?: ChartMetricBand;
  received_band?: ChartMetricBand;
  consumed_band?: ChartMetricBand;
  ratio?: string | null;
  ratio_band?: ChartMetricBand;
  /** UI alias for OpenAPI `ratio` (balance tables / charts). */
  consumption_purchase_ratio?: string | null;
  consumption_purchase_ratio_band?: ChartMetricBand;
};

export type TrackedMetric = Omit<ApiSchema<"TrackedMetricResponse">, "alerting"> & {
  alerting?: boolean;
};

export type BandRules = Omit<ApiSchema<"BandRulesResponse">, "tolerance_mode"> & {
  tolerance_mode: TrackingToleranceMode;
};

/** Narrower UI row: keep ordered required for table consumers; barn grain uses empty metric. */
export type TrackingRow = Omit<
  ApiSchema<"TrackingRowResponse">,
  "ordered" | "band" | "item_class" | "chart" | "consumed" | "received" | "ratio"
> & {
  item_class?: string;
  ordered: TrackedMetric;
  consumed: TrackedMetric;
  received: TrackedMetric;
  ratio?: TrackedMetric | null;
  /** UI alias for OpenAPI `ratio`. */
  consumption_purchase_ratio?: TrackedMetric;
  band?: BandRules;
  chart: ChartPoint[];
};

export type ConsumptionTracking = Omit<
  ApiSchema<"ConsumptionTrackingListResponse">,
  "chart_unit" | "notes" | "items"
> & {
  chart_unit: ChartUnit | null;
  notes?: string[];
  items: TrackingRow[];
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

export type BinNode = LocationStageFields &
  Omit<
    ApiSchema<"BinResponse">,
    | "storage_kind"
    | "capacity_quantity"
    | "capacity_uom"
    | "production_stage_id"
    | "production_stage_inherited"
    | "effective_production_stage_id"
    | "production_stage_code"
    | "production_stage_name"
    | "production_stage_name_es"
    | "production_stage_applies_to_all"
  > & {
    storage_kind?: BinStorageKind;
    capacity_quantity?: string | null;
    capacity_uom?: string | null;
    updated_at?: string | null;
  };

export type PenNode = LocationStageFields &
  Omit<
    ApiSchema<"PenResponse">,
    | "bins"
    | "production_stage_id"
    | "production_stage_inherited"
    | "effective_production_stage_id"
    | "production_stage_code"
    | "production_stage_name"
    | "production_stage_name_es"
    | "production_stage_applies_to_all"
  > & {
    bins: BinNode[];
  };

export type BarnNode = LocationStageFields &
  Omit<
    ApiSchema<"BarnResponse">,
    | "pens"
    | "feed_storage_mode"
    | "effective_feed_storage_mode"
    | "production_stage_id"
    | "production_stage_inherited"
    | "effective_production_stage_id"
    | "production_stage_code"
    | "production_stage_name"
    | "production_stage_name_es"
    | "production_stage_applies_to_all"
  > & {
    feed_storage_mode?: FeedStorageMode | null;
    feed_storage_mode_inherited?: boolean;
    effective_feed_storage_mode?: FeedStorageMode;
    pens: PenNode[];
  };

export type SiteNode = LocationStageFields &
  Omit<
    ApiSchema<"SiteResponse">,
    | "barns"
    | "feed_storage_mode"
    | "production_stage_id"
    | "production_stage_inherited"
    | "effective_production_stage_id"
    | "production_stage_code"
    | "production_stage_name"
    | "production_stage_name_es"
    | "production_stage_applies_to_all"
  > & {
    feed_storage_mode?: FeedStorageMode;
    barns: BarnNode[];
  };

export type LocationTree = {
  sites: SiteNode[];
};

/** Catalog item from OpenAPI, plus optional medical fields still used by operate screens. */
export type InventoryItem = ApiSchema<"InventoryItemResponse"> & {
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
