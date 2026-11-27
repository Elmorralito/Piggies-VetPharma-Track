/**
 * Capability-driven Balance history composition from tenant module flags.
 * Keeps chart style fixed; callers filter metrics, scales, and empty states.
 *
 * Product rules (backend):
 * - Receive UI off + Orders on → PO confirm auto-receives (receipt ledger still fills `received`).
 * - Consume off → `consumed := received` (`consumption_follows_receipts`); plot proxy, do not alert on it.
 */

import type { TenantSettings } from "./types";

export type BalancePlotMetric = "ordered" | "received" | "consumed";
export type BalanceTableMetric = BalancePlotMetric | "consumption_purchase_ratio";
export type BalanceScaleMode = "absolute" | "baseline_pct" | "delta" | "delta_pct" | "log";

const PLOT_ORDER: readonly BalancePlotMetric[] = ["ordered", "received", "consumed"];
const TABLE_ORDER: readonly BalanceTableMetric[] = [
  "ordered",
  "received",
  "consumed",
  "consumption_purchase_ratio",
];
const ALL_SCALES: readonly BalanceScaleMode[] = [
  "absolute",
  "baseline_pct",
  "delta",
  "delta_pct",
  "log",
];

export type BalanceCapabilities = {
  plotMetrics: readonly BalancePlotMetric[];
  tableMetrics: readonly BalanceTableMetric[];
  defaultScale: BalanceScaleMode;
  allowedScales: readonly BalanceScaleMode[];
  showSupplyHemi: boolean;
  showBurnHemi: boolean;
  /** True when burn series is API proxy (consumed follows receipts), not recorded use. */
  consumedIsProxy: boolean;
};

/**
 * Plot / table availability.
 *
 * - Receive UI off still creates receipt ledger rows on PO confirm (auto-receive).
 * - Consume off still fills consumed from received (`_consumed_as_received`).
 */
export function balanceMetricAvailable(metric: string, settings: TenantSettings): boolean {
  const ordersOn = settings.procurement_orders_enabled;
  const receiveOn = settings.procurement_receive_enabled;
  const consumeOn = settings.consume_module_enabled;
  /** Receipts exist via Receive-at-site and/or auto-receive on confirm. */
  const receiptsPossible = receiveOn || ordersOn;
  switch (metric) {
    case "ordered":
      return ordersOn;
    case "received":
      return receiptsPossible;
    case "consumed":
      // Real use, or receipt proxy when Consume is off.
      return consumeOn || receiptsPossible;
    case "consumption_purchase_ratio":
      // Needs recorded use; proxy consume === receive makes ratio meaningless.
      return consumeOn && receiptsPossible;
    default:
      return true;
  }
}

/** Alerting: never alert on consume-follows-receipts as if it were recorded use. */
export function balanceAlertMetricAvailable(metric: string, settings: TenantSettings): boolean {
  switch (metric) {
    case "ordered":
      return settings.procurement_orders_enabled;
    case "received":
      // Auto-receive still posts receipts; alerting on received remains valid.
      return settings.procurement_receive_enabled || settings.procurement_orders_enabled;
    case "consumed":
    case "consumption_purchase_ratio":
      return settings.consume_module_enabled && balanceMetricAvailable(metric, settings);
    default:
      return balanceMetricAvailable(metric, settings);
  }
}

/** Derive plottable series, table metrics, and scale policy from tenant modules. */
export function balanceCapabilities(settings: TenantSettings): BalanceCapabilities {
  const plotMetrics = PLOT_ORDER.filter((metric) => balanceMetricAvailable(metric, settings));
  const tableMetrics = TABLE_ORDER.filter((metric) => balanceMetricAvailable(metric, settings));
  const showBurnHemi = plotMetrics.includes("consumed");
  const showSupplyHemi = plotMetrics.some((metric) => metric === "ordered" || metric === "received");
  const consumedIsProxy = Boolean(
    showBurnHemi && !settings.consume_module_enabled && (settings.procurement_receive_enabled || settings.procurement_orders_enabled),
  );
  const allowedScales = showBurnHemi
    ? ALL_SCALES
    : ALL_SCALES.filter((scale) => scale !== "baseline_pct");
  return {
    plotMetrics,
    tableMetrics,
    defaultScale: showBurnHemi ? "baseline_pct" : "absolute",
    allowedScales,
    showSupplyHemi,
    showBurnHemi,
    consumedIsProxy,
  };
}
