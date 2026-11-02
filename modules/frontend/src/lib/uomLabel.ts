import type { Locale } from "@/i18n/locales";

/** Default ``name`` plus optional Spanish label for es_LATAM. */
export type LocalizedUomName = {
  name: string;
  name_es?: string | null;
};

export function uomDisplayName(row: LocalizedUomName, locale: Locale): string {
  if (locale === "es_LATAM" && row.name_es?.trim()) {
    return row.name_es.trim();
  }
  return row.name;
}
