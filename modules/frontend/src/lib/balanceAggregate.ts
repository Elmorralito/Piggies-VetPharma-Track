import type { ChartMetricBand, ChartPoint, TrackedMetric, TrackingRow } from "./types.ts";

export type PricedLine = {
  itemId: string;
  siteId: string;
  day: string;
  qty: number;
  unitCost: number;
  currency: string;
};

export type AllProductsLabels = { itemCode: string; itemName: string; siteCode: string; siteName: string };

type Metric = "ordered" | "received" | "consumed";
type BandKey = "ordered_band" | "received_band" | "consumed_band";
const METRICS: ReadonlyArray<[Metric, BandKey]> = [
  ["ordered", "ordered_band"],
  ["received", "received_band"],
  ["consumed", "consumed_band"],
];

function sum(values: number[]): number {
  return values.reduce((total, value) => total + value, 0);
}

/** Cost of one base unit of this row, from its own purchase lines inside the charted window. */
export function costPerBaseUnit(
  row: TrackingRow,
  lines: readonly PricedLine[],
  currency?: string,
): { perUnit: number; currency: string } | null {
  const first = row.chart[0]?.period_start;
  if (!first) return null;
  const rowLines = lines.filter(
    (line) =>
      line.itemId === row.item_id &&
      line.siteId === row.site_id &&
      line.qty > 0 &&
      line.day >= first &&
      (currency === undefined || line.currency === currency),
  );
  const baseQty = sum(row.chart.map((point) => Number(point.ordered) || 0));
  const amount = sum(rowLines.map((line) => line.qty * line.unitCost));
  if (rowLines.length === 0 || baseQty <= 0 || amount <= 0) return null;
  return { perUnit: amount / baseQty, currency: rowLines[0].currency };
}

function bandSum(bands: Array<ChartMetricBand | undefined>, prices: number[]): ChartMetricBand {
  const total = (field: keyof ChartMetricBand): string | null => {
    let acc = 0;
    for (let i = 0; i < bands.length; i += 1) {
      const raw = bands[i]?.[field];
      if (raw == null) return null;
      acc += Number(raw) * prices[i];
    }
    return bands.length > 0 ? String(acc) : null;
  };
  return { baseline: total("baseline"), lower: total("lower"), upper: total("upper") };
}

function trackedFrom(points: ChartPoint[], metric: Metric): TrackedMetric {
  const history = points.map((point) => ({
    period_start: point.period_start,
    quantity: point[metric] ?? "0",
  }));
  return {
    current: points[points.length - 1]?.[metric] ?? "0",
    baseline: null,
    lower: null,
    upper: null,
    status: "insufficient_history",
    history,
  };
}

/**
 * One chart row for "All products": each product's ordered/received/consumed is priced from its own
 * purchases and summed per bucket, so kg, sacks and units become comparable as total cost.
 * Returns null when fewer than two products can be priced (a single product has its own chart).
 */
export function aggregateRowsByCost(
  rows: readonly TrackingRow[],
  lines: readonly PricedLine[],
  labels: AllProductsLabels,
): { row: TrackingRow; productCount: number; skippedCount: number } | null {
  const charted = rows.filter((row) => row.chart.length > 0);
  if (charted.length < 2) return null;

  const firstPrice = charted.map((row) => costPerBaseUnit(row, lines)).find((price) => price !== null);
  if (!firstPrice) return null;
  const currency = firstPrice.currency;

  const priced = charted
    .map((row) => ({ row, price: costPerBaseUnit(row, lines, currency) }))
    .filter((entry): entry is { row: TrackingRow; price: { perUnit: number; currency: string } } => entry.price !== null);
  if (priced.length < 2) return null;

  const starts = [...new Set(priced.flatMap(({ row }) => row.chart.map((point) => point.period_start)))].sort();
  const chart: ChartPoint[] = starts.map((start) => {
    const members = priced.flatMap(({ row, price }) => {
      const point = row.chart.find((candidate) => candidate.period_start === start);
      return point ? [{ point, perUnit: price.perUnit }] : [];
    });
    const out: ChartPoint = { period_start: start, ordered: "0", received: "0", consumed: "0" };
    for (const [metric, bandKey] of METRICS) {
      out[metric] = String(sum(members.map(({ point, perUnit }) => (Number(point[metric]) || 0) * perUnit)));
      out[bandKey] = bandSum(
        members.map(({ point }) => point[bandKey]),
        members.map(({ perUnit }) => perUnit),
      );
    }
    return out;
  });

  const template = priced[0].row;
  const row: TrackingRow = {
    ...template,
    item_id: "all-products",
    item_code: labels.itemCode,
    item_name: labels.itemName,
    quantity_uom: currency,
    site_id: "all-sites",
    site_code: labels.siteCode,
    site_name: labels.siteName,
    has_alert: false,
    consumed: trackedFrom(chart, "consumed"),
    ordered: trackedFrom(chart, "ordered"),
    received: trackedFrom(chart, "received"),
    consumption_purchase_ratio: undefined,
    received_from_suppliers: "0",
    received_from_transfers: "0",
    chart,
  };
  return { row, productCount: priced.length, skippedCount: charted.length - priced.length };
}
