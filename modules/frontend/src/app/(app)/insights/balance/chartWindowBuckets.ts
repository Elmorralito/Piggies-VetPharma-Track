import type { ChartUnit } from "@/lib/types";

export type WindowPreset = "" | "day" | "week" | "month" | "range";
export type WindowUnit = ChartUnit;
export type SpanCount = "1" | "3" | "6" | "12";
export type MonthSpan = "" | SpanCount;

export const WINDOW_UNITS: WindowUnit[] = ["day", "week", "month"];
const UNITS = WINDOW_UNITS;
const UNIT_RANK: Record<WindowUnit, number> = { day: 0, week: 1, month: 2 };
export const APPROX_DAYS: Record<WindowUnit, number> = { day: 1, week: 7, month: 31 };
const MAX_BUCKETS = 120;

export function allowedBuckets(args: {
  windowUnit: WindowUnit;
  count?: SpanCount;
  spanDays?: number;
}): WindowUnit[] {
  const spanDays = args.spanDays ?? APPROX_DAYS[args.windowUnit] * Number(args.count ?? 3);
  return UNITS.filter(
    (unit) =>
      UNIT_RANK[unit] <= UNIT_RANK[args.windowUnit] &&
      Math.max(1, Math.floor(spanDays / APPROX_DAYS[unit]) + 1) <= MAX_BUCKETS,
  );
}

/** Months → All: honor an explicit bucket when allowed; otherwise monthly columns. */
export function resolveAllMonthBucket(bucket: ChartUnit | "", spanDays: number): ChartUnit {
  const allowed = allowedBuckets({ windowUnit: "month", spanDays: Math.max(spanDays, 31) });
  if (bucket && allowed.includes(bucket)) return bucket;
  if (allowed.includes("month")) return "month";
  return allowed[allowed.length - 1] ?? "month";
}

/** Old All-history default was week; map that sticky value to month once. */
export function coerceAllHistoryBucket(
  preset: WindowPreset,
  monthCount: MonthSpan,
  bucket: ChartUnit | "",
): ChartUnit | "" {
  if (preset === "month" && monthCount === "" && bucket === "week") return "month";
  return bucket;
}

/** Bucket when entering Months → All: monthly default; keep only an explicit day grouping. */
export function allHistoryEntryBucket(
  current: ChartUnit | "",
  nextBuckets: readonly WindowUnit[],
): ChartUnit {
  if (current === "day" && nextBuckets.includes("day")) return "day";
  if (nextBuckets.includes("month")) return "month";
  return nextBuckets[0] ?? "month";
}
