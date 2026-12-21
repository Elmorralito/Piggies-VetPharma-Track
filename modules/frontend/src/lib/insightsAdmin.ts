/** Insights admin API: settings catalog, overrides, and per-user scope (#149 Phase 4). */

import { apiFetch, apiFetchBlob, newIdempotencyKey } from "@/lib/api";
import { ApiClientError } from "@/lib/errors";

/** Sync export paths → async job kinds (#175). */
const EXPORT_JOB_KIND_BY_PATH: Record<string, string> = {
  "insights/overview/export": "export_overview",
  "insights/stock/export": "export_stock",
  "insights/waste/export": "export_waste",
  "insights/purchasing/export": "export_purchasing",
  "insights/purchasing/monthly/export": "export_purchasing_monthly",
  "insights/expiry/export": "export_expiry",
};

type InsightsJobCreated = { id: string; kind: string; status: string };
type InsightsJobStatus = {
  id: string;
  kind: string;
  status: string;
  filename?: string | null;
  content_type?: string | null;
  row_count?: number | null;
  error_message?: string | null;
};

const JOB_POLL_MS = 500;
const JOB_TIMEOUT_MS = 5 * 60_000;

function searchParamsFromQuery(search: string): Record<string, string | string[]> {
  const params = new URLSearchParams(search);
  const searchParams: Record<string, string | string[]> = {};
  for (const key of new Set(params.keys())) {
    const values = params.getAll(key).filter(Boolean);
    if (values.length === 1) searchParams[key] = values[0];
    else if (values.length > 1) searchParams[key] = values;
  }
  return searchParams;
}

function sleep(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
      return;
    }
    const timer = window.setTimeout(resolve, ms);
    signal?.addEventListener(
      "abort",
      () => {
        window.clearTimeout(timer);
        reject(signal.reason ?? new DOMException("Aborted", "AbortError"));
      },
      { once: true },
    );
  });
}

async function pollInsightsJob(jobId: string, signal?: AbortSignal): Promise<InsightsJobStatus> {
  const deadline = Date.now() + JOB_TIMEOUT_MS;
  while (Date.now() < deadline) {
    const status = await apiFetch<InsightsJobStatus>(`insights/jobs/${jobId}`, {
      bypassCache: true,
      signal,
    });
    if (status.status === "succeeded" || status.status === "failed") {
      return status;
    }
    await sleep(JOB_POLL_MS, signal);
  }
  throw new ApiClientError(408, {
    error: {
      error_code: "CLIENT_ERROR",
      message: "Insights job timed out waiting for the orchestrator",
      details: { job_id: jobId },
    },
  });
}

async function downloadInsightsJobArtifact(jobId: string, fallbackName: string): Promise<void> {
  const { blob, filename } = await apiFetchBlob(`insights/jobs/${jobId}/artifact`);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || fallbackName;
  link.click();
  URL.revokeObjectURL(url);
}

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

export async function saveInsightsOverride(
  input: {
    key: string;
    level: string;
    subject?: string;
    value: unknown;
    expected_version?: number | null;
  },
  idempotencyKey: string = newIdempotencyKey(),
): Promise<OverrideRow> {
  return apiFetch<OverrideRow>("insights/settings/overrides", {
    method: "PUT",
    idempotencyKey,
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
  idempotencyKey: string = newIdempotencyKey(),
): Promise<OverrideRow> {
  return apiFetch<OverrideRow>(`insights/settings/overrides/${overrideId}`, {
    method: "DELETE",
    idempotencyKey,
    searchParams: { expected_version: String(expectedVersion) },
  });
}

export async function getInsightsScope(userId: string): Promise<ScopeRow> {
  return apiFetch<ScopeRow>(`insights/scope/${userId}`);
}

export async function replaceInsightsScope(
  userId: string,
  input: { mode: ScopeMode; rules: { dimension: string; value: string }[]; expected_version: number },
  idempotencyKey: string = newIdempotencyKey(),
): Promise<ScopeRow> {
  return apiFetch<ScopeRow>(`insights/scope/${userId}`, {
    method: "PUT",
    idempotencyKey,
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
  const kind = EXPORT_JOB_KIND_BY_PATH[path];
  if (!kind) {
    throw new ApiClientError(400, {
      error: {
        error_code: "CLIENT_ERROR",
        message: `Unknown Insights export path: ${path}`,
      },
    });
  }
  const created = await apiFetch<InsightsJobCreated>(`insights/jobs/export/${kind}`, {
    method: "POST",
    idempotencyKey: newIdempotencyKey(),
    searchParams: searchParamsFromQuery(search),
  });
  const done = await pollInsightsJob(created.id);
  if (done.status === "failed") {
    throw new ApiClientError(500, {
      error: {
        error_code: "CLIENT_ERROR",
        message: done.error_message || "Insights export job failed",
        details: { job_id: done.id, kind: done.kind },
      },
    });
  }
  await downloadInsightsJobArtifact(done.id, done.filename || `${kind}.csv`);
}

export type FxPolicy = {
  reporting_currency: string | null;
  version: number;
  rates: { id: string; from_currency: string; to_currency: string; rate: string; effective_on: string }[];
};

export function getFxPolicy() {
  return apiFetch<FxPolicy>("insights/fx");
}

export function saveFxPolicy(
  body: { reporting_currency: string | null; expected_version: number },
  idempotencyKey: string = newIdempotencyKey(),
) {
  return apiFetch<FxPolicy>("insights/fx/policy", {
    method: "PUT",
    idempotencyKey,
    body,
  });
}

export function appendFxRate(
  body: {
    from_currency: string;
    to_currency: string;
    rate: string;
    effective_on: string;
  },
  idempotencyKey: string = newIdempotencyKey(),
) {
  return apiFetch<FxPolicy["rates"][number]>("insights/fx/rates", {
    method: "POST",
    idempotencyKey,
    body,
  });
}

export type ConfigTemplate = {
  kind: string;
  format_version: number;
  tenant_id?: string | null;
  overrides: { key: string; level: string; subject: string; value: unknown; expected_version: number | null }[];
};

export async function exportInsightsConfig(
  idempotencyKey: string = newIdempotencyKey(),
): Promise<ConfigTemplate> {
  const created = await apiFetch<InsightsJobCreated>("insights/jobs/export/export_settings", {
    method: "POST",
    idempotencyKey,
  });
  const done = await pollInsightsJob(created.id);
  if (done.status === "failed") {
    throw new ApiClientError(500, {
      error: {
        error_code: "CLIENT_ERROR",
        message: done.error_message || "Insights settings export job failed",
        details: { job_id: done.id },
      },
    });
  }
  const { blob } = await apiFetchBlob(`insights/jobs/${done.id}/artifact`);
  const text = await blob.text();
  return JSON.parse(text) as ConfigTemplate;
}

export async function importInsightsConfig(
  body: ConfigTemplate,
  idempotencyKey: string = newIdempotencyKey(),
): Promise<{ applied: number }> {
  const created = await apiFetch<InsightsJobCreated>("insights/jobs/import/settings", {
    method: "POST",
    idempotencyKey,
    body: {
      tenant_id: body.tenant_id ?? null,
      overrides: body.overrides,
    },
  });
  const done = await pollInsightsJob(created.id);
  if (done.status === "failed") {
    throw new ApiClientError(500, {
      error: {
        error_code: "CLIENT_ERROR",
        message: done.error_message || "Insights settings import job failed",
        details: { job_id: done.id },
      },
    });
  }
  const { blob } = await apiFetchBlob(`insights/jobs/${done.id}/artifact`);
  const text = await blob.text();
  return JSON.parse(text) as { applied: number };
}
