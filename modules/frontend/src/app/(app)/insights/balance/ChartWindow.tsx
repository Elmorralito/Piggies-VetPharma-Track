"use client";

import type { MessageCatalog } from "@/i18n/messages/en_US";
import type { ChartUnit } from "@/lib/types";

export type WindowPreset = "" | "day" | "week" | "month" | "range";

export type WindowUnit = ChartUnit;
export type SpanCount = "1" | "3" | "6" | "12";
export type MonthSpan = "" | SpanCount;
type WindowMode = "alert" | WindowUnit | "range";

const UNITS: WindowUnit[] = ["day", "week", "month"];
const UNIT_RANK: Record<WindowUnit, number> = { day: 0, week: 1, month: 2 };
const APPROX_DAYS: Record<WindowUnit, number> = { day: 1, week: 7, month: 31 };
const MAX_BUCKETS = 120;

const UNIT_LABEL: Record<WindowUnit, keyof MessageCatalog["tracking"]> = {
  day: "windowDays",
  week: "windowWeeks",
  month: "windowMonths",
};

const MONTH_COUNT_LABEL: Record<SpanCount, keyof MessageCatalog["tracking"]> = {
  "1": "window1Month",
  "3": "window3Months",
  "6": "window6Months",
  "12": "window12Months",
};

const MODE_HINT: Record<WindowMode, keyof MessageCatalog["tracking"]> = {
  alert: "windowHintAlert",
  day: "windowHintDay",
  week: "windowHintWeek",
  month: "windowHintMonth",
  range: "windowHintRange",
};

function modeOf(preset: WindowPreset): WindowMode {
  if (preset === "" || preset === "range") return preset === "" ? "alert" : "range";
  if (preset === "day" || preset === "week" || preset === "month") return preset;
  return "alert";
}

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

type Props = {
  preset: WindowPreset;
  rangeFrom: string;
  rangeTo: string;
  bucket: ChartUnit | "";
  /** Empty shows every month on record. A count shows that many months through today. */
  monthCount: MonthSpan;
  copy: MessageCatalog["tracking"];
  /** Inclusive history start, so bucket choices stay inside the chart limit. */
  spanFrom?: string;
  /** Resolved chart horizon for the live summary (optional). */
  summaryFrom?: string;
  summaryTo?: string;
  onPreset: (preset: WindowPreset) => void;
  onBucket: (bucket: ChartUnit | "") => void;
  onMonthCount: (count: MonthSpan) => void;
  onRangeFrom: (value: string) => void;
  onRangeTo: (value: string) => void;
  /** Keeps a second copy of these radios from sharing the live group. */
  nameSuffix?: string;
  /** Shared “all in view” control: resets Balance zoom and keeps Compras on the full window. */
  onFitView?: () => void;
  /** True when Balance is already showing the full window (zoom fitted). */
  viewFitted?: boolean;
};

/** Chart span: alert window, day/week/month history, or date range — plus optional finer buckets. */
export function ChartWindow({
  preset,
  rangeFrom,
  rangeTo,
  bucket,
  monthCount,
  copy,
  spanFrom = "",
  summaryFrom = "",
  summaryTo = "",
  onPreset,
  onBucket,
  onMonthCount,
  onRangeFrom,
  onRangeTo,
  nameSuffix = "",
  onFitView,
  viewFitted = true,
}: Props) {
  const mode = modeOf(preset);
  const charting =
    preset !== "" && (preset !== "range" || (rangeFrom !== "" && rangeTo !== "" && rangeFrom <= rangeTo));
  const historyDays =
    spanFrom && /^\d{4}-\d{2}-\d{2}$/.test(spanFrom)
      ? Math.max(
          0,
          Math.round((Date.now() - Date.parse(`${spanFrom}T00:00:00Z`)) / 86_400_000),
        )
      : undefined;

  const monthSpanDays = mode === "month" && monthCount ? Number(monthCount) * APPROX_DAYS.month : historyDays;
  const bucketOptions: WindowUnit[] =
    mode === "day" || mode === "week" || mode === "month"
      ? allowedBuckets({ windowUnit: mode, spanDays: monthSpanDays })
      : mode === "range" && rangeFrom && rangeTo && rangeFrom <= rangeTo
        ? allowedBuckets({
            windowUnit: "month",
            spanDays: Math.max(
              0,
              Math.round(
                (Date.parse(`${rangeTo}T00:00:00Z`) - Date.parse(`${rangeFrom}T00:00:00Z`)) /
                  86_400_000,
              ),
            ),
          })
        : [];

  const effectiveBucket: ChartUnit | "" =
    bucket && bucketOptions.includes(bucket)
      ? bucket
      : mode === "day" || mode === "week" || mode === "month"
        ? mode
        : bucketOptions[0] ?? "";

  function chooseMode(next: WindowMode) {
    if (next === "alert") {
      onPreset("");
      onBucket("");
      return;
    }
    if (next === "range") {
      onPreset("range");
      onBucket(bucket || "day");
      return;
    }
    onPreset(next);
    const nextSpan =
      next === "month" && monthCount
        ? Number(monthCount) * APPROX_DAYS.month
        : next === "month" && !monthCount
          ? (historyDays ?? APPROX_DAYS.month * 24)
          : historyDays;
    const nextBuckets = allowedBuckets({ windowUnit: next, spanDays: nextSpan });
    const preferred =
      next === "month" && !monthCount && nextBuckets.includes("week")
        ? "week"
        : next;
    onBucket(bucket && nextBuckets.includes(bucket) ? bucket : preferred);
  }

  const summaryReady =
    Boolean(summaryFrom && summaryTo && summaryFrom <= summaryTo) &&
    (mode === "alert" || charting);
  const bucketLabel =
    effectiveBucket && effectiveBucket in UNIT_LABEL
      ? copy[UNIT_LABEL[effectiveBucket]]
      : copy.windowBucket;

  return (
    <div className="vp-panel space-y-3 border border-line/80 bg-surface-raised/40 px-3 py-3 sm:px-4">
      <div className="space-y-1">
        <h3 className="text-sm font-semibold tracking-tight text-ink">{copy.windowSetupTitle}</h3>
        <p className="text-xs text-ink-muted text-pretty leading-relaxed max-w-prose">
          {copy.windowSetupHelp}
        </p>
      </div>

      <ol className="space-y-3">
        <li className="space-y-1.5">
          <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
            <span className="tabular-nums text-teal-deep">1 · </span>
            {copy.windowStepMode}
          </p>
          <fieldset>
            <legend className="sr-only">{copy.windowLabel}</legend>
            <div className="flex max-w-full flex-wrap gap-px rounded-[2px] bg-line p-px">
              <WindowChoice
                name={`chart-window-mode${nameSuffix}`}
                value="alert"
                checked={mode === "alert"}
                label={copy.windowAlert}
                description={copy.windowTenant}
                onChoose={() => chooseMode("alert")}
              />
              {UNITS.map((unit) => (
                <WindowChoice
                  key={unit}
                  name={`chart-window-mode${nameSuffix}`}
                  value={unit}
                  checked={mode === unit}
                  label={copy[UNIT_LABEL[unit]]}
                  onChoose={() => chooseMode(unit)}
                />
              ))}
              <WindowChoice
                name={`chart-window-mode${nameSuffix}`}
                value="range"
                checked={mode === "range"}
                label={copy.windowDates}
                description={copy.windowRange}
                onChoose={() => chooseMode("range")}
              />
            </div>
          </fieldset>
          <p className="text-xs text-ink-muted text-pretty">{copy[MODE_HINT[mode]]}</p>
        </li>

        {mode === "month" ? (
          <li className="space-y-1.5">
            <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
              <span className="tabular-nums text-teal-deep">2 · </span>
              {copy.windowStepLength}
            </p>
            <fieldset>
              <legend className="sr-only">{copy.windowLast}</legend>
              <div className="flex max-w-full flex-wrap gap-px rounded-[2px] bg-line p-px">
                <WindowChoice
                  name={`chart-month-count${nameSuffix}`}
                  value="all"
                  checked={monthCount === ""}
                  label={copy.windowAll}
                  description={copy.windowAllMonths}
                  onChoose={() => {
                    onMonthCount("");
                    const allBuckets = allowedBuckets({
                      windowUnit: "month",
                      spanDays: historyDays ?? APPROX_DAYS.month * 24,
                    });
                    if (allBuckets.includes("week")) onBucket("week");
                    else if (bucket && !allBuckets.includes(bucket)) onBucket(allBuckets[0] ?? "month");
                  }}
                />
                {(["1", "3", "6", "12"] as const).map((count) => (
                  <WindowChoice
                    key={count}
                    name={`chart-month-count${nameSuffix}`}
                    value={count}
                    checked={monthCount === count}
                    label={copy[MONTH_COUNT_LABEL[count]]}
                    description={copy[MONTH_COUNT_LABEL[count]]}
                    onChoose={() => onMonthCount(count)}
                  />
                ))}
              </div>
            </fieldset>
          </li>
        ) : null}

        {mode === "range" ? (
          <li className="space-y-1.5">
            <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
              <span className="tabular-nums text-teal-deep">2 · </span>
              {copy.windowStepLength}
            </p>
            <div className="flex flex-wrap items-end gap-3">
              <label className="space-y-1">
                <span className="block text-sm font-medium">{copy.windowFrom}</span>
                <input
                  type="date"
                  className="vp-input min-h-10 px-2.5 py-2 text-base sm:text-sm"
                  data-report-from=""
                  value={rangeFrom}
                  max={rangeTo || undefined}
                  onChange={(event) => onRangeFrom(event.target.value)}
                />
              </label>
              <label className="space-y-1">
                <span className="block text-sm font-medium">{copy.windowTo}</span>
                <input
                  type="date"
                  className="vp-input min-h-10 px-2.5 py-2 text-base sm:text-sm"
                  data-report-to=""
                  value={rangeTo}
                  min={rangeFrom || undefined}
                  onChange={(event) => onRangeTo(event.target.value)}
                />
              </label>
            </div>
            {rangeFrom && rangeTo && rangeFrom > rangeTo ? (
              <p className="text-xs text-danger text-pretty" role="status">
                {copy.windowRangeInvalid}
              </p>
            ) : null}
          </li>
        ) : null}

        {bucketOptions.length > 1 ? (
          <li className="space-y-1.5">
            <p className="text-xs font-medium uppercase tracking-wide text-ink-muted">
              <span className="tabular-nums text-teal-deep">
                {mode === "month" || mode === "range" ? "3" : "2"} ·{" "}
              </span>
              {copy.windowStepBucket}
            </p>
            <fieldset>
              <legend className="sr-only">{copy.windowBucket}</legend>
              <div className="flex flex-wrap gap-px rounded-[2px] bg-line p-px">
                {bucketOptions.map((unit) => (
                  <WindowChoice
                    key={unit}
                    name={`chart-window-bucket${nameSuffix}`}
                    value={unit}
                    checked={effectiveBucket === unit}
                    label={copy[UNIT_LABEL[unit]]}
                    onChoose={() => onBucket(unit)}
                  />
                ))}
              </div>
            </fieldset>
            <p className="text-xs text-ink-muted text-pretty">{copy.windowHintBucket}</p>
          </li>
        ) : null}
      </ol>

      {summaryReady ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-teal/40 bg-teal-soft/35 px-2.5 py-2">
          <p className="text-xs text-teal-deep text-pretty m-0" role="status">
            {copy.windowActiveSummary
              .replace("{from}", summaryFrom)
              .replace("{to}", summaryTo)
              .replace("{bucket}", bucketLabel)}
          </p>
          {onFitView ? (
            <button
              type="button"
              className="vp-balance-history__scale shrink-0"
              data-active={viewFitted ? "true" : undefined}
              aria-label={copy.chartViewAllAria}
              title={copy.chartViewAllHelp}
              onClick={onFitView}
            >
              {copy.chartScopeAll}
            </button>
          ) : null}
        </div>
      ) : mode === "range" ? (
        <p className="text-xs text-ink-muted text-pretty" role="status">
          {copy.windowRangeNeeded}
        </p>
      ) : null}
    </div>
  );
}

function WindowChoice({
  name,
  checked,
  label,
  description,
  value,
  onChoose,
}: {
  name: string;
  checked: boolean;
  label: string;
  description?: string;
  value?: string;
  onChoose: () => void;
}) {
  return (
    <label
      className={`inline-flex items-center justify-center min-h-10 px-3 py-1.5 cursor-pointer select-none transition-colors focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-teal ${
        checked
          ? "bg-[var(--teal)] text-[var(--surface-raised)] font-medium"
          : "bg-[var(--surface-raised)] text-ink hover:bg-[var(--surface-sunken)] active:bg-[var(--surface-sunken)]"
      }`}
    >
      <input
        type="radio"
        name={name}
        className="sr-only"
        value={value}
        checked={checked}
        aria-label={description ?? label}
        onChange={onChoose}
      />
      {label}
    </label>
  );
}
