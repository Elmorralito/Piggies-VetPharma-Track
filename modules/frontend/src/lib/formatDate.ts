/**
 * Workbench date stamps — one shape everywhere.
 *
 * Calendar day: `30/10/2026` (es-CO) / `10/30/2026` (en-US)
 * Instant:      `14/11/2026 · 11:35` (24h, same date part)
 */

export type AppLocale = string;

function intlTag(locale: AppLocale): string {
  return locale === "es_LATAM" ? "es-CO" : "en-US";
}

const DATE_PART: Intl.DateTimeFormatOptions = {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
};

const TIME_PART: Intl.DateTimeFormatOptions = {
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
};

function parseInstant(value: string): Date | null {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** ISO calendar day (`YYYY-MM-DD`) as a UTC date — no clock. */
function parseCalendarDay(value: string): Date | null {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) {
    const date = new Date(`${value}T00:00:00Z`);
    return Number.isNaN(date.getTime()) ? null : date;
  }
  return parseInstant(value);
}

/** Calendar day. Empty → `empty` (default em dash). */
export function formatDate(
  value: string | null | undefined,
  locale: AppLocale,
  empty = "—",
): string {
  if (!value) return empty;
  const date = parseCalendarDay(value);
  if (!date) return value;
  return new Intl.DateTimeFormat(intlTag(locale), {
    ...DATE_PART,
    timeZone: /^\d{4}-\d{2}-\d{2}$/.test(value) ? "UTC" : undefined,
  }).format(date);
}

/** Instant with date · 24h clock. Empty → `empty`. */
export function formatDateTime(
  value: string | null | undefined,
  locale: AppLocale,
  empty = "—",
): string {
  if (!value) return empty;
  const date = parseInstant(value);
  if (!date) return value;
  const tag = intlTag(locale);
  const day = new Intl.DateTimeFormat(tag, DATE_PART).format(date);
  const clock = new Intl.DateTimeFormat(tag, TIME_PART).format(date);
  return `${day} · ${clock}`;
}
