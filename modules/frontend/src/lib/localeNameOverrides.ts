import { LOCALE_LABELS, LOCALES, type Locale } from "@/i18n/locales";

/** DB/API field for a locale-specific display name override. */
export type LocaleOverrideField = "name_es";

export type LocaleNameRow = {
  key: string;
  locale: Locale | "";
  value: string;
};

/** Locales that store an override column. en_US is the `name` column. */
export const LOCALE_OVERRIDE_FIELDS: Partial<Record<Locale, LocaleOverrideField>> = {
  es_LATAM: "name_es",
};

export type StoredLocaleNames = {
  name: string;
  name_es?: string | null;
};

export function newLocaleNameRow(seed?: Partial<LocaleNameRow>): LocaleNameRow {
  return {
    key: seed?.key ?? crypto.randomUUID(),
    locale: seed?.locale ?? "",
    value: seed?.value ?? "",
  };
}

/** Languages the tenant admin can add a name for: every supported locale except the default. */
export function addonLocales(tenantDefault: Locale): Locale[] {
  return LOCALES.filter((loc) => loc !== tenantDefault);
}

function storedValue(stored: StoredLocaleNames, locale: Locale): string {
  if (locale === "es_LATAM") return (stored.name_es ?? "").trim();
  return stored.name.trim();
}

/**
 * The primary name is the tenant's default language.
 * A row appears for another language only when its stored text differs from that default.
 */
export function splitLocaleNames(
  stored: StoredLocaleNames,
  tenantDefault: Locale,
): { primary: string; rows: LocaleNameRow[] } {
  const primary = storedValue(stored, tenantDefault) || stored.name.trim();
  const rows = addonLocales(tenantDefault).flatMap((loc) => {
    const value = storedValue(stored, loc);
    if (!value || value === primary) return [];
    return [newLocaleNameRow({ locale: loc, value })];
  });
  return { primary, rows };
}

/**
 * Writes the default language and each added language back to `name` / `name_es`.
 * `name` keeps the default-language text when English itself was not given, so readers
 * that fall back to `name` still show something.
 */
export function joinLocaleNames(
  primary: string,
  rows: LocaleNameRow[],
  tenantDefault: Locale,
): StoredLocaleNames {
  const byLocale = new Map<Locale, string>();
  const trimmedPrimary = primary.trim();
  if (trimmedPrimary) byLocale.set(tenantDefault, trimmedPrimary);
  for (const row of rows) {
    const value = row.value.trim();
    if (row.locale && value) byLocale.set(row.locale, value);
  }
  const english = byLocale.get("en_US") ?? "";
  const spanish = byLocale.get("es_LATAM") ?? "";
  return {
    name: english || trimmedPrimary,
    name_es: spanish || null,
  };
}

export function availableLocalesForRow(
  rows: LocaleNameRow[],
  rowKey: string,
  tenantDefault: Locale,
): Locale[] {
  const taken = new Set(
    rows.filter((row) => row.key !== rowKey && row.locale).map((row) => row.locale as Locale),
  );
  return addonLocales(tenantDefault).filter((loc) => !taken.has(loc));
}

/** Distinct language names, default language first. Empty when only one language is stored. */
export function formatLocaleNameSummary(stored: StoredLocaleNames, tenantDefault: Locale): string {
  const seen = new Set<string>();
  const parts: string[] = [];
  for (const loc of [tenantDefault, ...addonLocales(tenantDefault)]) {
    const value = storedValue(stored, loc);
    if (!value || seen.has(value)) continue;
    seen.add(value);
    parts.push(`${LOCALE_LABELS[loc]}: ${value}`);
  }
  return parts.length > 1 ? parts.join(" · ") : "";
}

/**
 * Display name for the active UI locale, falling back to the tenant default locale,
 * then any non-empty stored value. Use in workbench lists/forms so tenant default
 * language is enforced when the UI locale has no override.
 */
export function localizedEntityName(
  stored: StoredLocaleNames,
  locale: Locale,
  tenantDefault: Locale = locale,
): string {
  const preferred = storedValue(stored, locale);
  if (preferred) return preferred;
  if (tenantDefault !== locale) {
    const fallback = storedValue(stored, tenantDefault);
    if (fallback) return fallback;
  }
  return stored.name.trim() || (stored.name_es ?? "").trim();
}
