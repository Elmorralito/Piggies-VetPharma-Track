import {
  createApiClient,
  filenameFromContentDisposition,
  generateIdempotencyKey,
  isApiError,
  type ApiError,
  type QueryParams,
} from "@papita/web-core";

import { getActiveMessages } from "@/i18n/LocaleProvider";
import { ApiClientError, type ApiErrorBody } from "@/lib/errors";
import { formatApiError as formatApiErrorInner } from "@/lib/formatApiError";

export function formatApiError(
  err: unknown,
  opts?: { asAdmin?: boolean },
): { title: string; guidance: string } {
  return formatApiErrorInner(err, {
    asAdmin: opts?.asAdmin,
    viewerIsTenantAdmin,
  });
}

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

const proxyClient = createApiClient({ baseUrl: "/api/proxy", timeoutMs: 0 });
const directApiClient = createApiClient({ baseUrl: "/api", timeoutMs: 0 });

/** Strip empty-string filter values so optional UUID/date/enum query params never hit FastAPI 422. */
function cleanQueryParams(
  searchParams?: Record<string, string | string[] | undefined>,
): QueryParams | undefined {
  if (!searchParams) return undefined;
  const cleaned: Record<string, string | string[]> = {};
  let hasAny = false;
  for (const [key, value] of Object.entries(searchParams)) {
    if (Array.isArray(value)) {
      const nonEmpty = value.filter((entry) => entry !== "");
      if (nonEmpty.length > 0) {
        cleaned[key] = nonEmpty;
        hasAny = true;
      }
      continue;
    }
    if (value !== undefined && value !== "") {
      cleaned[key] = value;
      hasAny = true;
    }
  }
  return hasAny ? cleaned : undefined;
}

function buildUrl(path: string, searchParams?: Record<string, string | string[] | undefined>) {
  const url = new URL(
    path,
    typeof window === "undefined" ? "http://localhost" : window.location.origin,
  );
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
  return UNCACHED_GET_PREFIXES.some(
    (prefix) => pathOnly === prefix || pathOnly.startsWith(prefix),
  );
}

/** Register a side-effect when the GET cache is cleared (identity change / mutations). */
export function onApiGetCacheClear(hook: () => void): () => void {
  getCacheClearHooks.push(hook);
  return () => {
    const idx = getCacheClearHooks.indexOf(hook);
    if (idx !== -1) getCacheClearHooks.splice(idx, 1);
  };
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
  return (
    body?.error?.message === "local_rate_limited" ||
    body?.error?.error_code === "LOCAL_RATE_LIMITED"
  );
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

function toApiClientError(err: ApiError, requestUrl: string, method: string): ApiClientError {
  if (
    err.status === 429 ||
    err.errorCode === "LOCAL_RATE_LIMITED" ||
    err.message === "local_rate_limited"
  ) {
    return new ApiClientError(429, {
      error: {
        error_code: "LOCAL_RATE_LIMITED",
        message: "local_rate_limited",
        details: {
          path: requestUrl,
          method,
          ...(err.retryAfterSeconds !== null
            ? { retry_after_seconds: err.retryAfterSeconds }
            : {}),
        },
        ...(err.correlationId ? { correlation_id: err.correlationId } : {}),
      },
    });
  }
  if (/^HTTP_\d+$/.test(err.errorCode)) {
    const { common } = getActiveMessages();
    return new ApiClientError(err.status, {
      error: {
        error_code: "CLIENT_ERROR",
        message: common.requestFailed.replace("{status}", String(err.status)),
        ...(err.correlationId ? { correlation_id: err.correlationId } : {}),
      },
    });
  }
  return new ApiClientError(err.status, {
    error: {
      error_code: err.errorCode,
      message: err.message,
      details: { ...err.details },
      ...(err.correlationId ? { correlation_id: err.correlationId } : {}),
    },
  });
}

async function authBffFetch<T>(
  requestUrl: string,
  method: string,
  options: ClientOptions,
): Promise<T> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    "X-Requested-With": "XMLHttpRequest",
  };
  if (method !== "GET" && method !== "HEAD") {
    headers["Content-Type"] = "application/json";
    if (options.idempotencyKey) {
      headers["Idempotency-Key"] = options.idempotencyKey;
    }
  }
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
        message: text || common.requestFailed.replace("{status}", String(response.status)),
      },
    });
  }

  return parsed as T;
}

async function apiFetchOnce<T>(path: string, options: ClientOptions): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const isDirectApi = path.startsWith("/api/");
  const proxyPath = isDirectApi ? path : `/api/proxy/${path.replace(/^\//, "")}`;
  const requestUrl = buildUrl(proxyPath, options.searchParams);

  // Direct /api/auth/* BFF mutations (login, OAuth tenant selection) do not carry
  // an Idempotency-Key; keep them on same-origin fetch without bypassing /api/proxy/*.
  if (isDirectApi && method !== "GET" && method !== "HEAD" && !options.idempotencyKey) {
    const result = await authBffFetch<T>(requestUrl, method, options);
    clearApiGetCache();
    return result;
  }

  const client = isDirectApi ? directApiClient : proxyClient;
  const relativePath = isDirectApi
    ? path.replace(/^\/api\/?/, "")
    : path.replace(/^\//, "");
  const query = cleanQueryParams(options.searchParams);
  const reqOpts = { query, signal: options.signal };

  try {
    let result: T;
    if (method === "GET") {
      result = await client.get<T>(relativePath, reqOpts);
    } else if (method === "POST") {
      result = await client.post<T>(relativePath, options.body, {
        ...reqOpts,
        idempotencyKey: options.idempotencyKey ?? "",
      });
    } else if (method === "PUT") {
      result = await client.put<T>(relativePath, options.body, {
        ...reqOpts,
        idempotencyKey: options.idempotencyKey ?? "",
      });
    } else if (method === "PATCH") {
      result = await client.patch<T>(relativePath, options.body, {
        ...reqOpts,
        idempotencyKey: options.idempotencyKey ?? "",
      });
    } else if (method === "DELETE") {
      result = await client.delete<T>(relativePath, {
        ...reqOpts,
        body: options.body,
        idempotencyKey: options.idempotencyKey ?? "",
      });
    } else {
      result = await authBffFetch<T>(requestUrl, method, options);
    }

    // Mutations invalidate cached GETs so reload() cannot serve pre-write payloads.
    if (method !== "GET" && method !== "HEAD") {
      clearApiGetCache();
    }
    return result;
  } catch (err) {
    if (isApiError(err)) {
      throw toApiClientError(err, requestUrl, method);
    }
    throw err;
  }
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

export function newIdempotencyKey(): string {
  return generateIdempotencyKey();
}

/** Browser → BFF proxy for non-JSON bodies (Insights job artifacts). */
export async function apiFetchBlob(
  path: string,
  options: ClientOptions = {},
): Promise<{ blob: Blob; filename: string | null; contentType: string | null }> {
  const method = (options.method ?? "GET").toUpperCase();
  const headers: Record<string, string> = {
    Accept: "*/*",
    "X-Requested-With": "XMLHttpRequest",
  };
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
