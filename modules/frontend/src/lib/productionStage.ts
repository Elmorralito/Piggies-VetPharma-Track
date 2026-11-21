import { getTenantDefaultLocale, isLocale, type Locale } from "@/i18n/locales";
import { localizedEntityName } from "@/lib/localeNameOverrides";

export type ProductionStage = {
  id: string;
  code: string;
  name: string;
  name_es: string | null;
  description: string | null;
  applies_to_all: boolean;
  is_active: boolean;
  sort_order: number;
};

export function stageLabel(
  stage: { code: string; name: string; name_es?: string | null },
  locale: string,
  tenantDefault: Locale = getTenantDefaultLocale(),
): string {
  const uiLocale: Locale = isLocale(locale) ? locale : tenantDefault;
  const resolved = localizedEntityName(
    { name: stage.name, name_es: stage.name_es },
    uiLocale,
    tenantDefault,
  );
  return resolved || stage.code;
}

/** Resolve a stored product stage code to the admin’s current label. */
export function stageLabelForCode(
  code: string | null | undefined,
  stages: ProductionStage[],
  locale: string,
): string {
  if (!code) return "";
  const stage = stages.find((row) => row.code === code);
  return stage ? stageLabel(stage, locale) : code;
}

/** Blank stage, or an all-stages tag on either side, does not restrict. */
export function productMatchesBarnStage(
  productStage: string | null | undefined,
  barn: { code: string | null; appliesToAll: boolean } | null,
  stages: ProductionStage[],
): boolean {
  if (!barn?.code || barn.appliesToAll) return true;
  if (!productStage) return true;
  const product = stages.find((stage) => stage.code === productStage);
  if (product?.applies_to_all) return true;
  return productStage === barn.code;
}
