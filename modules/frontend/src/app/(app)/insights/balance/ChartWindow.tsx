"use client";

import type { MessageCatalog } from "@/i18n/messages/en_US";
import type { ChartUnit } from "@/lib/types";

export type WindowPreset =
  | ""
  | "1-day"
  | "3-day"
  | "6-day"
  | "1-week"
  | "3-week"
  | "6-week"
  | "1-month"
  | "3-month"
  | "6-month"
  | "range";

export type WindowUnit = ChartUnit;
export type SpanCount = "1" | "3" | "6";
type WindowMode = "alert" | WindowUnit | "range";

const UNITS: WindowUnit[] = ["day", "week", "month"];
const COUNTS: SpanCount[] = ["1", "3", "6"];
const UNIT_RANK: Record<WindowUnit, number> = { day: 0, week: 1, month: 2 };
const APPROX_DAYS: Record<WindowUnit, number> = { day: 1, week: 7, month: 31 };
const MAX_BUCKETS = 120;

const UNIT_LABEL: Record<WindowUnit, keyof MessageCatalog["tracking"]> = {
  day: "windowDays",
  week: "windowWeeks",
  month: "windowMonths",
};

const SPAN_LABEL: Record<`${SpanCount}-${WindowUnit}`, keyof MessageCatalog["tracking"]> = {
  "1-day": "window1Day",
  "3-day": "window3Days",
  "6-day": "window6Days",
  "1-week": "window1Week",
  "3-week": "window3Weeks",
  "6-week": "window6Weeks",
  "1-month": "window1Month",
  "3-month": "window3Months",
  "6-month": "window6Months",
};

function modeOf(preset: WindowPreset): WindowMode {
  if (preset === "" || preset === "range") return preset === "" ? "alert" : "range";
  const unit = preset.split("-")[1];
  if (unit === "day" || unit === "week" || unit === "month") return unit;
  return "alert";
}

function countOf(preset: WindowPreset): SpanCount {
  const leading = preset.slice(0, 1);
  if (preset !== "range" && (leading === "1" || leading === "3" || leading === "6")) return leading;
  return "3";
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
  copy: MessageCatalog["tracking"];
  length: SpanCount;
  onLength: (length: SpanCount) => void;
  onPreset: (preset: WindowPreset) => void;
  onBucket: (bucket: ChartUnit | "") => void;
  onRangeFrom: (value: string) => void;
  onRangeTo: (value: string) => void;
};

/** Chart span: alert window, 1/3/6 unit, or date range — plus an optional finer bucket. */
export function ChartWindow({
  preset,
  rangeFrom,
  rangeTo,
  bucket,
  copy,
  length,
  onLength,
  onPreset,
  onBucket,
  onRangeFrom,
  onRangeTo,
}: Props) {
  const mode = modeOf(preset);
  const count = mode === "day" || mode === "week" || mode === "month" ? countOf(preset) : length;
  const charting =
    preset !== "" && (preset !== "range" || (rangeFrom !== "" && rangeTo !== "" && rangeFrom <= rangeTo));

  const bucketOptions: WindowUnit[] =
    mode === "day" || mode === "week" || mode === "month"
      ? allowedBuckets({ windowUnit: mode, count })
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
    onPreset(`${length}-${next}`);
    const nextBuckets = allowedBuckets({ windowUnit: next, count: length });
    onBucket(bucket && nextBuckets.includes(bucket) ? bucket : next);
  }

  function chooseLength(span: SpanCount) {
    onLength(span);
    if (mode === "day" || mode === "week" || mode === "month") {
      onPreset(`${span}-${mode}`);
      const nextBuckets = allowedBuckets({ windowUnit: mode, count: span });
      if (bucket && !nextBuckets.includes(bucket)) onBucket(mode);
    }
  }

  return (
    <div className="basis-full border-t border-line pt-3 space-y-2">
      <div className="flex flex-wrap items-end gap-x-4 gap-y-2">
        <fieldset className="space-y-1">
          <legend className="block font-medium">{copy.windowLabel}</legend>
          <div className="flex max-w-full flex-wrap gap-px rounded-[2px] bg-line p-px">
            <WindowChoice
              name="chart-window-mode"
              checked={mode === "alert"}
              label={copy.windowAlert}
              description={copy.windowTenant}
              onChoose={() => chooseMode("alert")}
            />
            {UNITS.map((unit) => (
              <WindowChoice
                key={unit}
                name="chart-window-mode"
                checked={mode === unit}
                label={copy[UNIT_LABEL[unit]]}
                onChoose={() => chooseMode(unit)}
              />
            ))}
            <WindowChoice
              name="chart-window-mode"
              checked={mode === "range"}
              label={copy.windowDates}
              description={copy.windowRange}
              onChoose={() => chooseMode("range")}
            />
          </div>
        </fieldset>

        {mode !== "alert" && mode !== "range" ? (
          <fieldset className="space-y-1">
            <legend className="block font-medium text-ink-muted">{copy.windowLast}</legend>
            <div className="flex gap-px rounded-[2px] bg-line p-px">
              {COUNTS.map((span) => {
                const key = `${span}-${mode}` as keyof typeof SPAN_LABEL;
                return (
                  <WindowChoice
                    key={span}
                    name="chart-window-count"
                    checked={count === span}
                    label={span}
                    description={copy[SPAN_LABEL[key]]}
                    numeric
                    onChoose={() => chooseLength(span)}
                  />
                );
              })}
            </div>
          </fieldset>
        ) : null}

        {mode === "range" ? (
          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1">
              <span className="block font-medium">{copy.windowFrom}</span>
              <input
                type="date"
                className="vp-input min-h-10 px-2.5 py-2 text-base sm:text-sm"
                value={rangeFrom}
                max={rangeTo || undefined}
                onChange={(event) => onRangeFrom(event.target.value)}
              />
            </label>
            <label className="space-y-1">
              <span className="block font-medium">{copy.windowTo}</span>
              <input
                type="date"
                className="vp-input min-h-10 px-2.5 py-2 text-base sm:text-sm"
                value={rangeTo}
                min={rangeFrom || undefined}
                onChange={(event) => onRangeTo(event.target.value)}
              />
            </label>
          </div>
        ) : null}

        {bucketOptions.length > 1 ? (
          <fieldset className="space-y-1">
            <legend className="block font-medium text-ink-muted">{copy.windowBucket}</legend>
            <div className="flex gap-px rounded-[2px] bg-line p-px">
              {bucketOptions.map((unit) => (
                <WindowChoice
                  key={unit}
                  name="chart-window-bucket"
                  checked={effectiveBucket === unit}
                  label={copy[UNIT_LABEL[unit]]}
                  onChoose={() => onBucket(unit)}
                />
              ))}
            </div>
          </fieldset>
        ) : null}
      </div>
      {charting ? <p className="text-ink-muted">{copy.windowHelp}</p> : null}
    </div>
  );
}

function WindowChoice({
  name,
  checked,
  label,
  description,
  numeric = false,
  onChoose,
}: {
  name: string;
  checked: boolean;
  label: string;
  description?: string;
  numeric?: boolean;
  onChoose: () => void;
}) {
  return (
    <label
      className={`inline-flex items-center justify-center min-h-10 px-3 py-1.5 cursor-pointer select-none transition-colors focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-teal ${
        numeric ? "min-w-9 text-center tabular-nums" : ""
      } ${
        checked
          ? "bg-[var(--teal)] text-[var(--surface-raised)] font-medium"
          : "bg-[var(--surface-raised)] text-ink hover:bg-[var(--surface-sunken)] active:bg-[var(--surface-sunken)]"
      }`}
    >
      <input
        type="radio"
        name={name}
        className="sr-only"
        checked={checked}
        aria-label={description ?? label}
        onChange={onChoose}
      />
      {label}
    </label>
  );
}
