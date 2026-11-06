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
};

/** Coalesce identical in-flight GETs (Strict Mode double-mount, parallel callers). */
const inflightGets = new Map<string, Promise<unknown>>();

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
  const key = `${method}:${buildUrl(proxyPath, options.searchParams)}`;
  const existing = inflightGets.get(key);
  if (existing) {
    return existing as Promise<T>;
  }

  const pending = apiFetchOnce<T>(path, options).finally(() => {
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

export function formatApiError(err: unknown): { title: string; guidance: string } {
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
