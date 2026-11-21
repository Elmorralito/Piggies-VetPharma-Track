import { getTenantDefaultLocale, type Locale } from "@/i18n/locales";
import { localizedEntityName } from "@/lib/localeNameOverrides";

/** Default ``name`` plus optional Spanish label for es_LATAM. */
export type LocalizedUomName = {
  name: string;
  name_es?: string | null;
};

export function uomDisplayName(
  row: LocalizedUomName,
  locale: Locale,
  tenantDefault: Locale = getTenantDefaultLocale(),
): string {
  return localizedEntityName(row, locale, tenantDefault);
}
