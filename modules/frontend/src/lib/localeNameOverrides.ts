import { LOCALES, type Locale } from "@/i18n/locales";

/** DB/API field for a locale-specific display name override. */
export type LocaleOverrideField = "name_es";

export type LocaleNameRow = {
  key: string;
  locale: Locale | "";
  value: string;
};

/** Locales that store an override column (default name covers en_US). */
export const LOCALE_OVERRIDE_FIELDS: Partial<Record<Locale, LocaleOverrideField>> = {
  es_LATAM: "name_es",
};

export const OVERRIDE_LOCALES = LOCALES.filter((loc) => LOCALE_OVERRIDE_FIELDS[loc]);

export function newLocaleNameRow(seed?: Partial<LocaleNameRow>): LocaleNameRow {
  return {
    key: seed?.key ?? crypto.randomUUID(),
    locale: seed?.locale ?? "",
    value: seed?.value ?? "",
  };
}

export function localeNameRowsFromRecord(
  record: Partial<Record<LocaleOverrideField, string | null | undefined>>,
): LocaleNameRow[] {
  return OVERRIDE_LOCALES.flatMap((loc) => {
    const field = LOCALE_OVERRIDE_FIELDS[loc];
    const value = field ? (record[field] ?? "").trim() : "";
    return value ? [newLocaleNameRow({ locale: loc, value })] : [];
  });
}

export function overrideFromLocaleNameRows(rows: LocaleNameRow[], loc: Locale): string {
  return rows.find((row) => row.locale === loc)?.value.trim() ?? "";
}

export function availableLocalesForRow(rows: LocaleNameRow[], rowKey: string): Locale[] {
  const taken = new Set(
    rows.filter((row) => row.key !== rowKey && row.locale).map((row) => row.locale as Locale),
  );
  return OVERRIDE_LOCALES.filter((loc) => !taken.has(loc));
}
