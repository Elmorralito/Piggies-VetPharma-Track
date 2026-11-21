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

/**
 * Map browser / Accept-Language tags to a supported app locale.
 * Prefers the first matching language in the list (navigator.languages order).
 */
export function localeFromUserAgent(
  languages: readonly string[] | null | undefined,
): Locale | null {
  if (!languages?.length) return null;
  for (const raw of languages) {
    const tag = raw.trim().toLowerCase();
    if (!tag) continue;
    const primary = tag.split("-")[0] ?? "";
    if (primary === "es") return "es_LATAM";
    if (primary === "en") return "en_US";
  }
  return null;
}

/**
 * Initial UI locale before tenant settings load.
 * Explicit storage wins; otherwise follow the user agent; else default.
 */
export function resolveInitialLocale(stored: string | null | undefined): Locale {
  if (stored && isLocale(stored)) return stored;
  if (typeof navigator !== "undefined") {
    const fromUa = localeFromUserAgent(navigator.languages ?? [navigator.language]);
    if (fromUa) return fromUa;
  }
  return DEFAULT_LOCALE;
}

/** Module-level tenant default for entity-name fallbacks (set from LocaleProvider). */
let tenantDefaultLocale: Locale = DEFAULT_LOCALE;

export function getTenantDefaultLocale(): Locale {
  return tenantDefaultLocale;
}

export function setTenantDefaultLocale(locale: Locale): void {
  tenantDefaultLocale = locale;
}
