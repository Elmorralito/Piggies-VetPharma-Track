/** Calendar-month cuts for the dashboard: a month is closed once it is over and open while it runs. */

export type MonthCut = {
  /** `YYYY-MM`. */
  key: string;
  from: string;
  to: string;
  open: boolean;
};

export type MonthInRange = {
  key: string;
  closed: boolean;
  /** A closed month the range covers only in part. */
  partial: boolean;
};

const MAX_MONTHS = 36;

function pad(value: number): string {
  return String(value).padStart(2, "0");
}

function isoDate(year: number, month0: number, day: number): string {
  return `${year}-${pad(month0 + 1)}-${pad(day)}`;
}

function lastDay(year: number, month0: number): number {
  return new Date(Date.UTC(year, month0 + 1, 0)).getUTCDate();
}

function todayIso(today: Date): string {
  return isoDate(today.getFullYear(), today.getMonth(), today.getDate());
}

function parts(iso: string): { year: number; month0: number; day: number } | null {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!match) return null;
  return { year: Number(match[1]), month0: Number(match[2]) - 1, day: Number(match[3]) };
}

function cutOfMonth(year: number, month0: number, today: Date): MonthCut {
  const end = isoDate(year, month0, lastDay(year, month0));
  const now = todayIso(today);
  const open = end >= now;
  return {
    key: `${year}-${pad(month0 + 1)}`,
    from: isoDate(year, month0, 1),
    to: open ? now : end,
    open,
  };
}

/** The current (open) month first, then the closed months before it. */
export function monthCuts(today: Date, count = 12): MonthCut[] {
  const cuts: MonthCut[] = [];
  for (let back = 0; back < count; back += 1) {
    const stamp = new Date(today.getFullYear(), today.getMonth() - back, 1);
    cuts.push(cutOfMonth(stamp.getFullYear(), stamp.getMonth(), today));
  }
  return cuts;
}

/** The key of the month cut that `from`–`to` matches exactly, or an empty string for custom dates. */
export function cutOfRange(from: string, to: string, today: Date): string {
  const start = parts(from);
  if (!start || start.day !== 1 || !to) return "";
  const cut = cutOfMonth(start.year, start.month0, today);
  if (cut.from !== from) return "";
  if (to === cut.to) return cut.key;
  return to === isoDate(start.year, start.month0, lastDay(start.year, start.month0)) ? cut.key : "";
}

/** Every calendar month the range touches, marked closed or open against `today`. */
export function monthsInRange(from: string, to: string, today: Date): MonthInRange[] {
  const start = parts(from);
  const end = parts(to);
  if (!start || !end || to < from) return [];
  const now = todayIso(today);
  const months: MonthInRange[] = [];
  let year = start.year;
  let month0 = start.month0;
  while ((year < end.year || (year === end.year && month0 <= end.month0)) && months.length < MAX_MONTHS) {
    const first = isoDate(year, month0, 1);
    const last = isoDate(year, month0, lastDay(year, month0));
    const closed = last < now;
    months.push({
      key: `${year}-${pad(month0 + 1)}`,
      closed,
      partial: closed && (from > first || to < last),
    });
    month0 += 1;
    if (month0 > 11) {
      month0 = 0;
      year += 1;
    }
  }
  return months;
}
