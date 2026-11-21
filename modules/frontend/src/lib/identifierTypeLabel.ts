import { getTenantDefaultLocale, type Locale } from "@/i18n/locales";
import { localizedEntityName } from "@/lib/localeNameOverrides";

/** Default ``name`` plus optional Spanish label for es_LATAM. */
export type LocalizedIdentifierTypeName = {
  name: string;
  name_es?: string | null;
};

export function identifierTypeDisplayName(
  type: LocalizedIdentifierTypeName,
  locale: Locale,
  tenantDefault: Locale = getTenantDefaultLocale(),
): string {
  return localizedEntityName(type, locale, tenantDefault);
}
