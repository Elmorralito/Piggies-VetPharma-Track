import { getActiveLocale, getActiveMessages } from "@/i18n/LocaleProvider";
import {
  ApiClientError,
  type ApiErrorBody,
  guidanceForError,
  hasMappedErrorGuidance,
} from "@/lib/errors";

type ClientOptions = {
  method?: string;
  body?: unknown;
  searchParams?: Record<string, string | string[] | undefined>;
  /** Stable key for one user submit; retries must reuse the same value. */
  idempotencyKey?: string;
  /** Abort in-flight work (skipped for GET coalescing so one caller cannot cancel another). */
  signal?: AbortSignal;
  /** Skip the short GET TTL cache (still coalesces identical in-flight GETs). */
  bypassCache?: boolean;
};

/** Coalesce identical in-flight GETs (Strict Mode double-mount, parallel callers). */
const inflightGets = new Map<string, Promise<unknown>>();

/** Short TTL for successful GETs — covers remount / rapid tab switch without re-hitting the edge. */
const GET_CACHE_TTL_MS = 5_000;
const getCache = new Map<string, { expiresAt: number; value: unknown }>();

/** Isolates GET cache entries per signed-in user + tenant (avoids cross-tenant stale hits). */
let getCacheScope = "";

/** Whether the signed-in viewer is a tenant admin (for MODULE_DISABLED surfacing). */
let viewerIsTenantAdmin = false;

/** Keep MODULE_DISABLED UX in sync with the signed-in membership. */
export function setViewerIsTenantAdmin(value: boolean): void {
  viewerIsTenantAdmin = value;
}

/** Extra clear hooks (e.g. shared reference-data TTL) without importing those modules. */
const getCacheClearHooks: Array<() => void> = [];

/** Paths that must not be served from the client GET cache (privileged / mutable). */
const UNCACHED_GET_PREFIXES = [
  "/api/proxy/admin/",
  "/api/proxy/auth/",
  "/api/proxy/insights/settings",
  "/api/proxy/insights/fx",
  "/api/proxy/insights/jobs",
  "/api/auth/",
];

function buildUrl(path: string, searchParams?: Record<string, string | string[] | undefined>) {
  const url = new URL(path, typeof window === "undefined" ? "http://localhost" : window.location.origin);
  if (searchParams) {
    for (const [key, value] of Object.entries(searchParams)) {
      if (Array.isArray(value)) {
        for (const entry of value) {
          if (entry !== "") url.searchParams.append(key, entry);
        }
        continue;
      }
      if (value !== undefined && value !== "") {
        url.searchParams.set(key, value);
      }
    }
  }
  return `${url.pathname}${url.search}`;
}

function isUncachedGet(requestUrl: string): boolean {
  const pathOnly = requestUrl.split("?")[0] ?? requestUrl;
  return UNCACHED_GET_PREFIXES.some((prefix) => pathOnly === prefix || pathOnly.startsWith(prefix));
}

/** Register a side-effect when the GET cache is cleared (identity change / mutations). */
export function onApiGetCacheClear(hook: () => void): void {
  getCacheClearHooks.push(hook);
}

/** Drop cached GETs (logout, tenant switch, or after identity change). */
export function clearApiGetCache(): void {
  getCache.clear();
  for (const hook of getCacheClearHooks) hook();
}

/**
 * Bind the browser GET cache to the active identity. Changing scope clears prior entries.
 * Call after `/api/auth/me` resolves (and on logout with an empty string).
 */
export function setApiGetCacheScope(scope: string): void {
  if (scope === getCacheScope) return;
  getCacheScope = scope;
  clearApiGetCache();
}

function pruneExpiredGetCache(now = Date.now()): void {
  for (const [key, entry] of getCache) {
    if (entry.expiresAt <= now) getCache.delete(key);
  }
}

function isLocalRateLimitedBody(text: string, parsed: unknown): boolean {
  if (text.trim() === "local_rate_limited") return true;
  const body = parsed as ApiErrorBody | null;
  return body?.error?.message === "local_rate_limited" || body?.error?.error_code === "LOCAL_RATE_LIMITED";
}

function parseRetryAfterSeconds(response: Response): number | undefined {
  const raw = response.headers.get("retry-after");
  if (!raw) return undefined;
  const asInt = Number.parseInt(raw, 10);
  if (Number.isFinite(asInt) && asInt >= 0) return asInt;
  const asDate = Date.parse(raw);
  if (Number.isFinite(asDate)) {
    return Math.max(0, Math.ceil((asDate - Date.now()) / 1000));
  }
  return undefined;
}

async function apiFetchOnce<T>(path: string, options: ClientOptions): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "application/json" };
  if (method !== "GET" && method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    if (options.idempotencyKey) {
      headers["Idempotency-Key"] = options.idempotencyKey;
    }
  }

  const proxyPath = path.startsWith("/api/")
    ? path
    : `/api/proxy/${path.replace(/^\//, "")}`;
  const requestUrl = buildUrl(proxyPath, options.searchParams);

  const response = await fetch(requestUrl, {
    method,
    headers,
    body:
      method === "GET" || method === "HEAD" || options.body === undefined
        ? undefined
        : JSON.stringify(options.body),
    credentials: "same-origin",
    signal: options.signal,
  });

  const text = await response.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text) as unknown;
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    const retryAfter = parseRetryAfterSeconds(response);
    if (response.status === 429 || isLocalRateLimitedBody(text, parsed)) {
      throw new ApiClientError(429, {
        error: {
          error_code: "LOCAL_RATE_LIMITED",
          message: "local_rate_limited",
          details: {
            path: requestUrl,
            method,
            ...(retryAfter !== undefined ? { retry_after_seconds: retryAfter } : {}),
          },
        },
      });
    }
    const errBody = parsed as ApiErrorBody | null;
    if (errBody?.error?.error_code) {
      throw new ApiClientError(response.status, errBody);
    }
    const { common } = getActiveMessages();
    throw new ApiClientError(response.status, {
      error: {
        error_code: "CLIENT_ERROR",
        message:
          text ||
          common.requestFailed.replace("{status}", String(response.status)),
      },
    });
  }

  // Mutations invalidate cached GETs so reload() cannot serve pre-write payloads.
  if (method !== "GET" && method !== "HEAD") {
    clearApiGetCache();
  }

  return parsed as T;
}

/** Browser → same-origin BFF proxy (JWT stays in httpOnly cookie). */
export async function apiFetch<T>(path: string, options: ClientOptions = {}): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  // Abortable GETs stay unshared — coalescing would let one abort cancel siblings.
  if (method !== "GET" || options.signal) {
    return apiFetchOnce<T>(path, options);
  }

  const proxyPath = path.startsWith("/api/")
    ? path
    : `/api/proxy/${path.replace(/^\//, "")}`;
  const requestUrl = buildUrl(proxyPath, options.searchParams);
  const key = `${getCacheScope}:${method}:${requestUrl}`;

  if (!options.bypassCache && !isUncachedGet(requestUrl)) {
    pruneExpiredGetCache();
    const cached = getCache.get(key);
    if (cached && cached.expiresAt > Date.now()) {
      return cached.value as T;
    }
  }

  const existing = inflightGets.get(key);
  if (existing) {
    return existing as Promise<T>;
  }

  const pending = apiFetchOnce<T>(path, options)
    .then((value) => {
      if (!options.bypassCache && !isUncachedGet(requestUrl)) {
        // Store a shallow freeze-friendly copy boundary: callers must not mutate.
        getCache.set(key, { expiresAt: Date.now() + GET_CACHE_TTL_MS, value });
      }
      return value;
    })
    .finally(() => {
      if (inflightGets.get(key) === pending) {
        inflightGets.delete(key);
      }
    });
  inflightGets.set(key, pending);
  return pending;
}

function detailSuffix(details: Record<string, unknown>): string {
  const parts: string[] = [];
  const path = details.path;
  if (typeof path === "string" && path) {
    parts.push(path);
  }
  const retry = details.retry_after_seconds;
  if (typeof retry === "number" && Number.isFinite(retry)) {
    parts.push(`retry in ~${retry}s`);
  }
  return parts.length ? ` (${parts.join("; ")})` : "";
}

export function formatApiError(
  err: unknown,
  opts?: { asAdmin?: boolean },
): { title: string; guidance: string } {
  if (err instanceof ApiClientError) {
    // Plain-text Envoy / legacy CLIENT_ERROR wrapping.
    const code =
      err.errorCode === "CLIENT_ERROR" && err.message === "local_rate_limited"
        ? "LOCAL_RATE_LIMITED"
        : err.errorCode;

    if (code === "LOCAL_RATE_LIMITED") {
      const e = getActiveMessages().errors;
      return {
        title: e.localRateLimitedTitle,
        guidance: `${e.localRateLimitedGuidance}${detailSuffix(err.details)}`,
      };
    }

    if (code === "MODULE_DISABLED") {
      // Operators never see this panel — nav already hides disabled modules.
      const asAdmin = opts?.asAdmin ?? viewerIsTenantAdmin;
      if (!asAdmin) {
        return { title: "", guidance: "" };
      }
      const e = getActiveMessages().errors;
      const moduleKey = typeof err.details.module === "string" ? err.details.module.trim() : "";
      const label = (moduleKey && e.moduleLabels[moduleKey]) || moduleKey || e.moduleDisabledFallback;
      return {
        title: e.moduleDisabledTitleNamed.replace("{module}", label),
        guidance: e.moduleDisabledAdminNamed.replaceAll("{module}", label),
      };
    }

    const guidance = guidanceForError(code);
    if (hasMappedErrorGuidance(code)) {
      const withDetails = detailSuffix(err.details);
      return {
        title: code,
        guidance: withDetails ? `${guidance}${withDetails}` : guidance,
      };
    }
    if (getActiveLocale() === "en_US") {
      return {
        title: `${code}: ${err.message}`,
        guidance,
      };
    }
    return { title: code, guidance };
  }
  const { common } = getActiveMessages();
  return {
    title: err instanceof Error ? err.message : common.unexpectedError,
    guidance: common.retryGuidance,
  };
}

export function newIdempotencyKey(): string {
  return crypto.randomUUID();
}

function filenameFromContentDisposition(header: string | null): string | null {
  if (!header) return null;
  const utf = /filename\*=UTF-8''([^;]+)/i.exec(header);
  if (utf?.[1]) {
    try {
      return decodeURIComponent(utf[1].trim());
    } catch {
      return utf[1].trim();
    }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header);
  return plain?.[1]?.trim() || null;
}

/** Browser → BFF proxy for non-JSON bodies (Insights job artifacts). */
export async function apiFetchBlob(
  path: string,
  options: ClientOptions = {},
): Promise<{ blob: Blob; filename: string | null; contentType: string | null }> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = { Accept: "*/*" };
  if (method !== "GET" && method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    if (options.idempotencyKey) {
      headers["Idempotency-Key"] = options.idempotencyKey;
    }
  }
  const proxyPath = path.startsWith("/api/")
    ? path
    : `/api/proxy/${path.replace(/^\//, "")}`;
  const requestUrl = buildUrl(proxyPath, options.searchParams);
  const response = await fetch(requestUrl, {
    method,
    headers,
    body:
      method === "GET" || method === "HEAD" || options.body === undefined
        ? undefined
        : JSON.stringify(options.body),
    credentials: "same-origin",
    signal: options.signal,
  });
  if (!response.ok) {
    const text = await response.text();
    let parsed: unknown = null;
    if (text) {
      try {
        parsed = JSON.parse(text) as unknown;
      } catch {
        parsed = null;
      }
    }
    const errBody = parsed as ApiErrorBody | null;
    if (errBody?.error?.error_code) {
      throw new ApiClientError(response.status, errBody);
    }
    const { common } = getActiveMessages();
    throw new ApiClientError(response.status, {
      error: {
        error_code: "CLIENT_ERROR",
        message: text || common.requestFailed.replace("{status}", String(response.status)),
      },
    });
  }
  const blob = await response.blob();
  return {
    blob,
    filename: filenameFromContentDisposition(response.headers.get("content-disposition")),
    contentType: response.headers.get("content-type"),
  };
}
