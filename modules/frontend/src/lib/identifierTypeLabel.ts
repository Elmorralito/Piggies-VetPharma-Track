import type { Locale } from "@/i18n/locales";

/** Default ``name`` plus optional Spanish label for es_LATAM. */
export type LocalizedIdentifierTypeName = {
  name: string;
  name_es?: string | null;
};

export function identifierTypeDisplayName(
  type: LocalizedIdentifierTypeName,
  locale: Locale,
): string {
  if (locale === "es_LATAM" && type.name_es?.trim()) {
    return type.name_es.trim();
  }
  return type.name;
}
