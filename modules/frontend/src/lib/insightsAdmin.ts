/** Insights admin API: settings catalog, overrides, and per-user scope (#149 Phase 4). */

import { apiFetch, newIdempotencyKey } from "@/lib/api";

export type OverrideRow = {
  id: string;
  key: string;
  level: string;
  subject: string;
  value: unknown;
  version: number;
  created_at?: string | null;
};

export type SettingRow = {
  key: string;
  group: string;
  kind: string;
  description: string;
  default: unknown;
  minimum: string | null;
  maximum: string | null;
  override_levels: string[];
  choices: string[] | null;
  tenant_managed: boolean;
  tenant: OverrideRow | null;
  overrides: OverrideRow[];
};

export type ScopeRuleRow = { id: string; dimension: string; value: string };

export type ScopeRow = {
  user_id: string;
  mode: string;
  version: number;
  rules: ScopeRuleRow[];
};

export type ScopeMode = "inherit_grants" | "tenant" | "restricted";

export async function listInsightsSettings(): Promise<SettingRow[]> {
  const body = await apiFetch<{ settings: SettingRow[] }>("insights/settings");
  return body.settings ?? [];
}

export async function saveInsightsOverride(input: {
  key: string;
  level: string;
  subject?: string;
  value: unknown;
  expected_version?: number | null;
}): Promise<OverrideRow> {
  return apiFetch<OverrideRow>("insights/settings/overrides", {
    method: "PUT",
    idempotencyKey: newIdempotencyKey(),
    body: {
      key: input.key,
      level: input.level,
      subject: input.subject ?? "",
      value: input.value,
      ...(input.expected_version != null ? { expected_version: input.expected_version } : {}),
    },
  });
}

export async function revokeInsightsOverride(
  overrideId: string,
  expectedVersion: number,
): Promise<OverrideRow> {
  return apiFetch<OverrideRow>(`insights/settings/overrides/${overrideId}`, {
    method: "DELETE",
    idempotencyKey: newIdempotencyKey(),
    searchParams: { expected_version: String(expectedVersion) },
  });
}

export async function getInsightsScope(userId: string): Promise<ScopeRow> {
  return apiFetch<ScopeRow>(`insights/scope/${userId}`);
}

export async function replaceInsightsScope(
  userId: string,
  input: { mode: ScopeMode; rules: { dimension: string; value: string }[]; expected_version: number },
): Promise<ScopeRow> {
  return apiFetch<ScopeRow>(`insights/scope/${userId}`, {
    method: "PUT",
    idempotencyKey: newIdempotencyKey(),
    body: input,
  });
}

export type AuditEvent = {
  id: string;
  created_at: string;
  aggregate_type: string;
  aggregate_id: string;
  actor_user_id: string | null;
  action: string | null;
  setting_key: string | null;
  before: unknown;
  after: unknown;
};

export type DisplayConfig = {
  landing_route_by_role: Record<string, string>;
  insights_kpi_cards: string[];
  panel_kpi_cards: string[];
};

export async function listInsightsAudit(limit = 50): Promise<AuditEvent[]> {
  const body = await apiFetch<{ items: AuditEvent[] }>("insights/settings/audit", {
    searchParams: { limit: String(limit) },
  });
  return body.items ?? [];
}

export async function getInsightsDisplayConfig(): Promise<DisplayConfig> {
  return apiFetch<DisplayConfig>("insights/display-config");
}

/** Effective tenant-wide value before narrower overrides (catalog default if unset). */
export function tenantEffectiveValue(setting: SettingRow): unknown {
  if (setting.tenant) return setting.tenant.value;
  return setting.default;
}

export function parseDraftValue(setting: SettingRow, raw: string): unknown {
  const trimmed = raw.trim();
  if (setting.kind === "bool") {
    if (trimmed === "true") return true;
    if (trimmed === "false") return false;
    throw new Error("bool");
  }
  if (setting.kind === "int") return Number.parseInt(trimmed, 10);
  if (setting.kind === "decimal") return trimmed;
  if (setting.kind === "choice") return trimmed;
  if (setting.kind === "string_map") {
    if (!trimmed) return {};
    let parsed: unknown;
    try {
      parsed = JSON.parse(trimmed) as unknown;
    } catch {
      throw new Error("map");
    }
    if (parsed == null || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("map");
    return parsed;
  }
  if (
    setting.kind === "choice_set" ||
    setting.kind === "int_list" ||
    setting.kind === "ordered_choice_list"
  ) {
    if (!trimmed) return [];
    const parts = trimmed.split(/[\s,]+/).filter(Boolean);
    if (setting.kind === "int_list") return parts.map((part) => Number.parseInt(part, 10));
    return parts;
  }
  return trimmed;
}

export function formatSettingValue(value: unknown): string {
  if (value == null) return "";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (Array.isArray(value)) return value.join(", ");
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export const SCOPE_MODES: readonly ScopeMode[] = ["inherit_grants", "tenant", "restricted"];

export const SCOPE_DIMENSIONS = [
  "site",
  "barn",
  "item",
  "item_class",
  "reference_product",
  "supplier",
  "production_stage",
] as const;

/** Provenance label for an override level (Balance / Insights “set for …”). */
export function overrideProvenanceLabel(
  level: string,
  subject: string,
  copy: { setForSite: string; setForClass: string; setForItem: string; setForTenant: string },
): string {
  if (level === "site") return copy.setForSite.replace("{subject}", subject);
  if (level === "item_class") return copy.setForClass.replace("{subject}", subject);
  if (level === "item") return copy.setForItem.replace("{subject}", subject.slice(0, 8));
  return copy.setForTenant;
}

export type SavedInsightView = {
  id: string;
  name: string;
  route: string;
  params: Record<string, string>;
  shared_with_tenant: boolean;
  is_default: boolean;
  version: number;
  owner_user_id: string;
  mine: boolean;
};

export function listSavedViews() {
  return apiFetch<{ views: SavedInsightView[] }>("insights/saved-views");
}

export function saveSavedView(body: {
  name: string;
  route: string;
  params: Record<string, string>;
  shared_with_tenant: boolean;
}) {
  return apiFetch<SavedInsightView>("insights/saved-views", {
    method: "POST",
    idempotencyKey: newIdempotencyKey(),
    body,
  });
}

export function deleteSavedView(viewId: string, expectedVersion: number) {
  return apiFetch<{ deleted: string }>(`insights/saved-views/${viewId}`, {
    method: "DELETE",
    idempotencyKey: newIdempotencyKey(),
    searchParams: { expected_version: String(expectedVersion) },
  });
}

export function updateSavedView(
  viewId: string,
  body: {
    name: string;
    route: string;
    params: Record<string, string>;
    shared_with_tenant: boolean;
    expected_version: number;
  },
) {
  const { expected_version: expectedVersion, ...rest } = body;
  return apiFetch<SavedInsightView>(`insights/saved-views/${viewId}`, {
    method: "PUT",
    idempotencyKey: newIdempotencyKey(),
    searchParams: { expected_version: String(expectedVersion) },
    body: rest,
  });
}

export async function downloadInsightsCsv(path: string, search: string): Promise<void> {
  const params = new URLSearchParams(search);
  const searchParams: Record<string, string | string[]> = {};
  for (const key of new Set(params.keys())) {
    const values = params.getAll(key).filter(Boolean);
    if (values.length === 1) searchParams[key] = values[0];
    else if (values.length > 1) searchParams[key] = values;
  }
  const file = await apiFetch<{ filename: string; csv: string }>(path, { searchParams });
  const blob = new Blob([file.csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = file.filename;
  link.click();
  URL.revokeObjectURL(url);
}

export type FxPolicy = {
  reporting_currency: string | null;
  version: number;
  rates: { id: string; from_currency: string; to_currency: string; rate: string; effective_on: string }[];
};

export function getFxPolicy() {
  return apiFetch<FxPolicy>("insights/fx");
}

export function saveFxPolicy(body: { reporting_currency: string | null; expected_version: number }) {
  return apiFetch<FxPolicy>("insights/fx/policy", {
    method: "PUT",
    idempotencyKey: newIdempotencyKey(),
    body,
  });
}

export function appendFxRate(body: {
  from_currency: string;
  to_currency: string;
  rate: string;
  effective_on: string;
}) {
  return apiFetch<FxPolicy["rates"][number]>("insights/fx/rates", {
    method: "POST",
    idempotencyKey: newIdempotencyKey(),
    body,
  });
}

export type ConfigTemplate = {
  kind: string;
  format_version: number;
  tenant_id?: string | null;
  overrides: { key: string; level: string; subject: string; value: unknown; expected_version: number | null }[];
};

export function exportInsightsConfig() {
  return apiFetch<ConfigTemplate>("insights/settings/export");
}

export function importInsightsConfig(body: ConfigTemplate) {
  return apiFetch<{ applied: number }>("insights/settings/import", {
    method: "POST",
    idempotencyKey: newIdempotencyKey(),
    body,
  });
}
