/** Supported UI locales. Default is en_US. Mapped from languages.json (en/es only). */
export const LOCALES = ["en_US", "es_LATAM"] as const;

export type Locale = (typeof LOCALES)[number];

export const DEFAULT_LOCALE: Locale = "en_US";

export const LOCALE_STORAGE_KEY = "vp_locale";

/** Map ISO 639-1 language codes from languages.json → app locale. */
export const LANGUAGE_TO_LOCALE: Record<"en" | "es", Locale> = {
  en: "en_US",
  es: "es_LATAM",
};

export const LOCALE_TO_LANGUAGE: Record<Locale, "en" | "es"> = {
  en_US: "en",
  es_LATAM: "es",
};

export const LOCALE_LABELS: Record<Locale, string> = {
  en_US: "English (US)",
  es_LATAM: "Español (LATAM)",
};

export function isLocale(value: string): value is Locale {
  return (LOCALES as readonly string[]).includes(value);
}

export function resolveLocale(raw: string | null | undefined): Locale {
  if (raw && isLocale(raw)) return raw;
  return DEFAULT_LOCALE;
}
